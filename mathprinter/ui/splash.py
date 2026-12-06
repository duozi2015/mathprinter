"""启动时的全窗口渐显 / 左滑动画。

时间轴：
    0.0s ~ 0.5s   空白
    0.5s ~ 1.5s   “MathPrinter” 彩色渐显
    1.5s ~ 1.9s   版本号 + byline 灰色渐显（标题保持不动）
    1.5s ~ 4.5s   标题保持
    4.5s ~ 5.5s   整个遮罩向左滑出，露出主界面
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from typing import Callable, Sequence

from .anim import Animator, REDUCED_MOTION, ease_in_out_cubic, ease_out_cubic
from .glass import mix
from .theme import FONT_LATIN, LIGHT

TITLE = "MathPrinter"
BYLINE = "by douzi2015"

# 蓝色 → 靛蓝 → 紫色 → 粉色，与图标和亮色主题保持同一套 Apple 系统色。
GRADIENT: tuple[str, ...] = ("#0A84FF", "#5E5CE6", "#BF5AF2", "#FF375F")

BLANK_MS = 500
FADE_MS = 1000
HOLD_MS = 3000
BYLINE_FADE_MS = 400
SLIDE_MS = 1000


def gradient_color(stops: Sequence[str], t: float) -> str:
    """在多个颜色停靠点之间插值；t=0 返回第一个颜色，t=1 返回最后一个。"""
    if not stops:
        return LIGHT.text
    if len(stops) == 1:
        return stops[0]
    t = max(0.0, min(1.0, t))
    scaled = t * (len(stops) - 1)
    index = min(len(stops) - 2, int(scaled))
    local = scaled - index
    return mix(stops[index], stops[index + 1], local)


class SplashOverlay:
    """覆盖在主界面之上的启动动画。

    动画结束（或 ``MATHPINTER_REDUCED_MOTION=1``）后自动销毁遮罩并调用
    ``on_done``，不会长期占用焦点或拦截事件。
    """

    def __init__(
        self,
        root: tk.Misc,
        *,
        version: str,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        self.root = root
        self.version = version
        self.on_done = on_done

        self.canvas: tk.Canvas | None = None
        self._animator: Animator | None = None
        self._jobs: dict[str, None] = {}
        self._started = False
        self._finished = False
        self._width = 0
        self._height = 0
        self._title_progress = 0.0
        self._byline_progress = 0.0
        self._title_items: list[int] = []
        self._byline_item: int | None = None
        self._title_font: tkfont.Font | None = None
        self._byline_font: tkfont.Font | None = None

        # 减少动效时完全不创建遮罩，避免启动时多一帧闪烁。
        if REDUCED_MOTION:
            return

        self.canvas = tk.Canvas(
            root,
            bg=LIGHT.bg,
            highlightthickness=0,
            bd=0,
            takefocus=0,
        )
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self._raise_canvas()
        self._animator = Animator(self.canvas)
        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<Destroy>", self._on_destroy, add="+")

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #

    def _raise_canvas(self) -> None:
        # Canvas.lift / tkraise 在 tkinter 里被重定向为画布 item 的 tag_raise，
        # 这里直接调用 Tk 的窗口 raise 命令。
        if self.canvas is not None:
            try:
                self.canvas.tk.call("raise", self.canvas._w)
            except tk.TclError:
                pass

    def start(self) -> None:
        """开始计时；窗口映射后会由 ``<Configure>`` 自动触发。"""
        if self.canvas is None:
            self._finish()
            return
        # 正常启动时窗口还没映射，等 <Configure>；如果遮罩是在运行中创建
        # 的，则直接开始，避免永远等不到第一次 Configure。
        if self.canvas.winfo_ismapped():
            self._width = max(1, self.canvas.winfo_width())
            self._height = max(1, self.canvas.winfo_height())
            self._layout()
            self._schedule_begin()

    def destroy(self) -> None:
        """立即结束动画并移除遮罩。"""
        self._finish()

    def _finish(self, *, notify: bool = True) -> None:
        if self._finished:
            return
        self._finished = True
        self._cancel_jobs()
        if self._animator is not None:
            self._animator.cancel_all()

        canvas = self.canvas
        self.canvas = None
        if canvas is not None:
            try:
                canvas.destroy()
            except Exception:  # noqa: BLE001 - 窗口可能已经销毁
                pass

        if notify and self.on_done is not None:
            self.on_done()

    def _on_destroy(self, _event=None) -> None:
        # 窗口被用户直接关闭时，不再回调 on_done。
        if self._finished:
            return
        self._finished = True
        self._cancel_jobs()
        if self._animator is not None:
            self._animator.cancel_all()

    # ------------------------------------------------------------------ #
    # 计时
    # ------------------------------------------------------------------ #

    def _after(self, delay_ms: int, callback: Callable[[], None]) -> None:
        if self.canvas is None or self._finished:
            return

        def run() -> None:
            self._jobs.pop(job, None)
            if not self._finished:
                callback()

        try:
            job = self.canvas.after(delay_ms, run)
        except tk.TclError:
            return
        self._jobs[job] = None

    def _cancel_jobs(self) -> None:
        canvas = self.canvas
        if canvas is None:
            self._jobs.clear()
            return
        for job in list(self._jobs):
            try:
                canvas.after_cancel(job)
            except Exception:  # noqa: BLE001
                pass
        self._jobs.clear()

    def _schedule_begin(self) -> None:
        if self._started or self._finished:
            return
        self._started = True
        # 把键盘焦点留在遮罩上，避免用户在启动动画期间往输入框里打字。
        if self.canvas is not None:
            try:
                self.canvas.focus_set()
            except tk.TclError:
                pass
        self._after(BLANK_MS, self._begin_fade)

    def _begin_fade(self) -> None:
        if self._finished or self.canvas is None or self._animator is None:
            return
        if not self._title_items:
            self._layout()
        self._animator.tween(
            "title-fade",
            FADE_MS / 1000.0,
            self._on_title_frame,
            easing=ease_in_out_cubic,
            on_done=self._on_title_done,
        )

    def _on_title_frame(self, t: float) -> None:
        self._title_progress = t
        self._paint_title()

    def _on_title_done(self) -> None:
        self._title_progress = 1.0
        self._paint_title()
        self._begin_byline_fade()
        self._after(HOLD_MS, self._begin_slide)

    def _begin_byline_fade(self) -> None:
        if self._finished or self.canvas is None or self._animator is None:
            return
        if self._byline_item is None:
            self._layout()
        self._animator.tween(
            "byline-fade",
            BYLINE_FADE_MS / 1000.0,
            self._on_byline_frame,
            easing=ease_out_cubic,
        )

    def _on_byline_frame(self, t: float) -> None:
        self._byline_progress = t
        self._paint_byline()

    def _begin_slide(self) -> None:
        if self._finished or self.canvas is None or self._animator is None:
            return
        self._raise_canvas()

        def frame(t: float) -> None:
            if self.canvas is None:
                return
            width = max(1, self._width)
            self.canvas.place_configure(x=-int(round(width * t)))

        self._animator.tween(
            "slide",
            SLIDE_MS / 1000.0,
            frame,
            easing=ease_in_out_cubic,
            on_done=lambda: self._finish(),
        )

    # ------------------------------------------------------------------ #
    # 绘制
    # ------------------------------------------------------------------ #

    def _on_configure(self, event) -> None:
        if self._finished:
            return
        width = max(1, int(event.width))
        height = max(1, int(event.height))
        if (width, height) != (self._width, self._height):
            self._width = width
            self._height = height
            self._layout()
        self._schedule_begin()

    def _layout(self) -> None:
        if self.canvas is None or self._width <= 1 or self._height <= 1:
            return

        self.canvas.delete("splash")
        self._title_items = []
        self._byline_item = None

        width, height = self._width, self._height
        title_size = max(48, min(108, int(width * 0.082)))
        byline_size = max(12, min(16, int(width / 90)))

        self._title_font = tkfont.Font(
            root=self.root,
            family=FONT_LATIN,
            size=title_size,
            weight="bold",
        )
        self._byline_font = tkfont.Font(
            root=self.root,
            family=FONT_LATIN,
            size=byline_size,
        )

        title_ascent = self._title_font.metrics("ascent")
        title_descent = self._title_font.metrics("descent")
        title_height = title_ascent + title_descent
        title_center_y = height * 0.47
        title_top = title_center_y - title_height / 2

        total_width = self._title_font.measure(TITLE)
        start_x = (width - total_width) / 2

        for index, char in enumerate(TITLE):
            x = start_x + self._title_font.measure(TITLE[:index])
            target = gradient_color(GRADIENT, index / max(1, len(TITLE) - 1))
            item = self.canvas.create_text(
                x,
                title_top,
                text=char,
                anchor="nw",
                font=self._title_font,
                fill=mix(LIGHT.bg, target, self._title_progress),
                tags="splash",
            )
            self._title_items.append(item)

        byline_ascent = self._byline_font.metrics("ascent")
        byline_descent = self._byline_font.metrics("descent")
        byline_height = byline_ascent + byline_descent
        byline_y = title_top + title_height + 24 + byline_height / 2
        self._byline_item = self.canvas.create_text(
            width / 2,
            byline_y,
            text=f"v{self.version}  ·  {BYLINE}",
            anchor="center",
            font=self._byline_font,
            fill=mix(LIGHT.bg, LIGHT.text_tertiary, self._byline_progress),
            tags="splash",
        )

    def _paint_title(self) -> None:
        if self.canvas is None:
            return
        progress = self._title_progress
        count = max(1, len(self._title_items) - 1)
        for index, item in enumerate(self._title_items):
            target = gradient_color(GRADIENT, index / count)
            self.canvas.itemconfigure(item, fill=mix(LIGHT.bg, target, progress))

    def _paint_byline(self) -> None:
        if self.canvas is None or self._byline_item is None:
            return
        self.canvas.itemconfigure(
            self._byline_item,
            fill=mix(LIGHT.bg, LIGHT.text_tertiary, self._byline_progress),
        )
