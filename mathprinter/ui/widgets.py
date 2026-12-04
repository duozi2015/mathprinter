"""亮色 Apple 风格的基础控件。"""

from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, Sequence

from PIL import ImageTk

from .anim import Animator, REDUCED_MOTION
from .glass import card_image, frost_texture, hex_to_rgb, mix, rounded_image
from .theme import (
    FONT,
    LIGHT,
    MONO,
    MOTION_FAST,
    MOTION_NORMAL,
    RADIUS_LG,
    RADIUS_SM,
)


def round_rect_points(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    radius: float,
    steps: int = 8,
) -> list[float]:
    """生成圆角矩形的多边形顶点，供 Canvas 绘制。"""
    radius = max(0.0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points: list[float] = []

    def arc(cx: float, cy: float, start: float, end: float) -> None:
        for i in range(steps + 1):
            angle = start + (end - start) * (i / steps)
            points.extend([cx + radius * math.cos(angle), cy + radius * math.sin(angle)])

    arc(x1 + radius, y1 + radius, math.pi, math.pi * 1.5)
    arc(x2 - radius, y1 + radius, math.pi * 1.5, math.pi * 2)
    arc(x2 - radius, y2 - radius, 0.0, math.pi * 0.5)
    arc(x1 + radius, y2 - radius, math.pi * 0.5, math.pi)
    return points


class GlassCard(tk.Canvas):
    """带圆角、阴影和可选磨砂纹理的卡片。"""

    def __init__(
        self,
        master,
        *,
        backdrop: str = LIGHT.surface,
        fill: str = LIGHT.card,
        radius: int = RADIUS_LG,
        padding: int = 14,
        shadow: bool = True,
        texture=None,
        border: str | None = LIGHT.separator,
        **kwargs,
    ) -> None:
        super().__init__(
            master,
            bg=backdrop,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self.backdrop = backdrop
        self.fill = fill
        self.radius = radius
        self.padding = padding
        self.shadow = shadow
        self.border = border
        self.texture = texture

        self.inner = tk.Frame(self, bg=fill, highlightthickness=0, bd=0)
        self._window = self.create_window(0, 0, window=self.inner, anchor="nw")
        self._image = None
        self._margin = 14 if shadow else 0
        self._last_size: tuple[int, int] | None = None
        self._redraw_job: str | None = None
        self.bind("<Configure>", self._on_configure)
        self.bind("<Destroy>", self._on_destroy, add="+")

    def _on_destroy(self, _event=None) -> None:
        if self._redraw_job is not None:
            try:
                self.after_cancel(self._redraw_job)
            except Exception:  # noqa: BLE001
                pass
            self._redraw_job = None

    def _on_configure(self, event) -> None:
        size = (max(1, event.width), max(1, event.height))
        if size == self._last_size:
            return
        self._last_size = size

        # 先用 Canvas 多边形占位，拖动窗口时保持流畅；
        # 停止拖动后再生成一次磨砂图片（PhotoImage 转换在 macOS 上较慢）。
        self._draw_fallback(size)
        if self._redraw_job is not None:
            try:
                self.after_cancel(self._redraw_job)
            except Exception:  # noqa: BLE001
                pass
        self._redraw_job = self.after(90, self._redraw)

    def _draw_fallback(self, size: tuple[int, int]) -> None:
        w, h = size
        margin = 14 if self.shadow else 0
        margin = min(margin, max(0, min(w, h) // 4))
        if w <= 2 * margin + 4 or h <= 2 * margin + 4:
            margin = 0
        self.delete("card-fallback")
        points = round_rect_points(
            margin,
            margin,
            max(margin + 1, w - margin - 1),
            max(margin + 1, h - margin - 1),
            self.radius,
        )
        self.create_polygon(
            points,
            fill=self.fill,
            outline=self.border or "",
            width=1,
            tags="card-fallback",
        )
        self.tag_lower("card-fallback", self._window)

    def _redraw(self) -> None:
        self._redraw_job = None
        if self._last_size is None:
            return
        size = self._last_size

        image, margin = card_image(
            size,
            self.radius,
            self.fill,
            self.backdrop,
            border=self.border,
            shadow=self.shadow,
            texture=self.texture,
        )
        self._margin = margin
        self._image = ImageTk.PhotoImage(image, master=self)
        self.delete("card-bg")
        self.delete("card-fallback")
        self.create_image(0, 0, image=self._image, anchor="nw", tags="card-bg")
        self.tag_lower("card-bg")

        inset = margin + self.padding
        width = max(1, size[0] - 2 * inset)
        height = max(1, size[1] - 2 * inset)
        self.coords(self._window, inset, inset)
        self.itemconfigure(self._window, width=width, height=height)


class RoundedEntry(tk.Frame):
    """圆角输入框：Canvas 画背景，内部放原生 Entry。"""

    def __init__(
        self,
        master,
        *,
        textvariable: tk.StringVar | None = None,
        width: int = 90,
        height: int = 34,
        font: tuple | None = None,
        backdrop: str = LIGHT.card,
        fill: str = LIGHT.card,
        border: str = LIGHT.separator,
        radius: int = RADIUS_SM,
        padding: int = 10,
        justify: str = "left",
        **kwargs,
    ) -> None:
        super().__init__(master, bg=backdrop, highlightthickness=0, bd=0, **kwargs)
        self.backdrop = backdrop
        self.fill = fill
        self.border = border
        self.radius = radius
        self.padding = padding
        self._height = height
        self._focused = False
        self._image = None

        self.canvas = tk.Canvas(
            self,
            bg=backdrop,
            highlightthickness=0,
            bd=0,
            width=width,
            height=height,
        )
        self.canvas.pack(fill="both", expand=True)

        self.entry = tk.Entry(
            self.canvas,
            textvariable=textvariable,
            bd=0,
            relief="flat",
            bg=fill,
            fg=LIGHT.text,
            insertbackground=LIGHT.accent,
            selectbackground=LIGHT.accent,
            selectforeground="#FFFFFF",
            highlightthickness=0,
            font=font or (FONT, 13),
            justify=justify,
        )
        self._window = self.canvas.create_window(
            padding,
            max(2, (height - 24) // 2),
            window=self.entry,
            anchor="nw",
            width=max(10, width - 2 * padding),
            height=max(18, height - 12),
        )
        self._last_width = width
        self._redraw()
        self.canvas.bind("<Configure>", self._on_configure)
        self.entry.bind("<FocusIn>", self._on_focus_in, add="+")
        self.entry.bind("<FocusOut>", self._on_focus_out, add="+")

    def _on_configure(self, event) -> None:
        width = max(1, event.width)
        if width == self._last_width:
            return
        self._last_width = width
        self.canvas.coords(self._window, self.padding, max(2, (self._height - 24) // 2))
        self.canvas.itemconfigure(
            self._window,
            width=max(10, width - 2 * self.padding),
            height=max(18, self._height - 12),
        )
        self._redraw()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _event=None) -> None:
        self._focused = False
        self._redraw()

    def _redraw(self) -> None:
        # 控件尚未映射时 winfo_width() 会返回 1，此时退回请求宽度。
        width = self.canvas.winfo_width()
        if width <= 1:
            width = int(self.canvas["width"])
        width = max(1, width)
        height = max(1, self._height)
        border = LIGHT.accent if self._focused else self.border
        image = rounded_image(
            (width, height),
            self.radius,
            self.fill,
            self.backdrop,
            border=border,
            border_width=2 if self._focused else 1,
        )
        self._image = ImageTk.PhotoImage(image, master=self.canvas)
        self.canvas.delete("bg")
        self.canvas.create_image(0, 0, image=self._image, anchor="nw", tags="bg")
        self.canvas.tag_lower("bg")

    def focus_set(self) -> None:  # type: ignore[override]
        self.entry.focus_set()

    def get(self) -> str:
        return self.entry.get()

    def set_enabled(self, enabled: bool) -> None:
        self.entry.configure(state="normal" if enabled else "disabled")
        self.fill = LIGHT.card if enabled else LIGHT.surface_alt
        self.entry.configure(bg=self.fill)
        self._redraw()


class PillButton(tk.Canvas):
    """胶囊按钮，支持 primary / secondary / ghost / danger。"""

    def __init__(
        self,
        master,
        *,
        text: str = "",
        command: Callable[[], None] | None = None,
        variant: str = "primary",
        width: int = 120,
        height: int = 38,
        font: tuple | None = None,
        backdrop: str = LIGHT.card,
        radius: int | None = None,
        text_color: str | None = None,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=backdrop,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=True,
        )
        self.text = text
        self.command = command
        self.variant = variant
        self.font = font or (FONT, 12, "bold")
        self.backdrop = backdrop
        self._text_color_override = text_color
        self.radius = height // 2 if radius is None else radius
        self._enabled = True
        self._hover = False
        self._pressed = False
        self._size = (width, height)
        self._fill = self._base_fill()
        self._animator = Animator(self)

        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Key-space>", self._on_key)
        self.bind("<Key-Return>", self._on_key)
        self.bind("<FocusIn>", lambda _e: self._draw())
        self.bind("<FocusOut>", lambda _e: self._draw())

        self._draw()

    # -- 颜色 --------------------------------------------------------- #

    def _base_fill(self) -> str:
        if not self._enabled:
            return "#E8E8ED"
        return {
            "primary": LIGHT.accent,
            "danger": LIGHT.danger_fill,
            "secondary": LIGHT.card,
            "ghost": self.backdrop,
        }.get(self.variant, LIGHT.accent)

    def _hover_fill(self) -> str:
        if not self._enabled:
            return "#E8E8ED"
        return {
            "primary": LIGHT.accent_hover,
            "danger": "#FF5A52",
            "secondary": LIGHT.hover,
            "ghost": LIGHT.hover,
        }.get(self.variant, LIGHT.accent_hover)

    def _pressed_fill(self) -> str:
        if not self._enabled:
            return "#DCDCE1"
        return {
            "primary": LIGHT.accent_pressed,
            "danger": "#D70015",
            "secondary": LIGHT.accent_soft,
            "ghost": LIGHT.accent_soft,
        }.get(self.variant, LIGHT.accent_pressed)

    def _text_color(self) -> str:
        if not self._enabled:
            return LIGHT.text_tertiary
        if self._text_color_override is not None:
            return self._text_color_override
        return {
            "primary": "#FFFFFF",
            "danger": "#FFFFFF",
            "secondary": LIGHT.text,
            "ghost": LIGHT.text_secondary,
        }.get(self.variant, "#FFFFFF")

    # -- 绘制 --------------------------------------------------------- #

    def _on_configure(self, event) -> None:
        size = (max(1, event.width), max(1, event.height))
        if size == self._size:
            return
        self._size = size
        self._draw()

    def _draw(self) -> None:
        width, height = self._size
        self.delete("all")

        border = None
        if self.variant == "secondary" and self._enabled:
            border = LIGHT.separator
        if self._enabled and self.focus_get() is self:
            border = LIGHT.accent

        # 轻微投影
        if self.variant in {"primary", "danger"} and self._enabled:
            shadow = round_rect_points(2, 3, width - 2, height - 1, self.radius)
            self.create_polygon(shadow, fill="#DDE7F5", outline="")

        points = round_rect_points(1, 1, width - 1, height - 1, self.radius)
        self.create_polygon(
            points,
            fill=self._fill,
            outline=border or self._fill,
            width=2 if border else 1,
        )

        y = height / 2 + (1 if self._pressed else 0)
        self.create_text(
            width / 2,
            y,
            text=self.text,
            fill=self._text_color(),
            font=self.font,
        )

    # -- 动画 --------------------------------------------------------- #

    def _tween_fill(self, target: str) -> None:
        start = self._fill

        def frame(t: float) -> None:
            self._fill = mix(start, target, t)
            self._draw()

        self._animator.tween(f"fill-{id(self)}", MOTION_FAST, frame)

    def _on_enter(self, _event=None) -> None:
        if not self._enabled:
            return
        self._hover = True
        self._tween_fill(self._hover_fill())

    def _on_leave(self, _event=None) -> None:
        if not self._enabled:
            return
        self._hover = False
        self._pressed = False
        self._tween_fill(self._base_fill())

    def _on_press(self, _event=None) -> None:
        if not self._enabled:
            return
        self._pressed = True
        self.focus_set()
        self._tween_fill(self._pressed_fill())

    def _on_release(self, _event=None) -> None:
        if not self._enabled:
            return
        was_pressed = self._pressed
        self._pressed = False
        self._tween_fill(self._hover_fill() if self._hover else self._base_fill())
        if was_pressed and self.command is not None:
            self.command()

    def _on_key(self, _event=None) -> None:
        if self._enabled and self.command is not None:
            self.command()
        return "break"

    # -- 状态 --------------------------------------------------------- #

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._fill = self._base_fill()
        self._draw()

    def set_variant(self, variant: str) -> None:
        self.variant = variant
        self._fill = self._base_fill()
        self._draw()


class ToggleSwitch(tk.Canvas):
    """Apple 风格开关，绑定 BooleanVar。"""

    def __init__(
        self,
        master,
        *,
        variable: tk.BooleanVar,
        backdrop: str = LIGHT.card,
        command: Callable[[], None] | None = None,
        width: int = 46,
        height: int = 26,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=backdrop,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=True,
        )
        self.variable = variable
        self.command = command
        self.backdrop = backdrop
        self._width = width
        self._height = height
        self._t = 1.0 if variable.get() else 0.0
        self._animator = Animator(self)
        self._internal = False

        self.bind("<Button-1>", self._toggle)
        self.bind("<Key-space>", self._toggle)
        self.bind("<Key-Return>", self._toggle)
        self.bind("<Configure>", self._on_configure)
        self._trace = variable.trace_add("write", self._on_variable)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._draw()

    def _on_destroy(self, _event=None) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:  # noqa: BLE001
            pass
        self._animator.cancel_all()

    def _on_configure(self, event) -> None:
        if (event.width, event.height) != (self._width, self._height):
            self._width = max(1, event.width)
            self._height = max(1, event.height)
            self._draw()

    def _on_variable(self, *_args) -> None:
        if self._internal:
            return
        self._animate_to(1.0 if self.variable.get() else 0.0)

    def _toggle(self, _event=None) -> None:
        self._internal = True
        try:
            self.variable.set(not self.variable.get())
        finally:
            self._internal = False
        self._animate_to(1.0 if self.variable.get() else 0.0)
        if self.command is not None:
            self.command()
        return "break"

    def _animate_to(self, target: float) -> None:
        start = self._t

        def frame(t: float) -> None:
            self._t = start + (target - start) * t
            self._draw()

        self._animator.tween(f"thumb-{id(self)}", MOTION_NORMAL, frame)

    def _draw(self) -> None:
        self.delete("all")
        w, h = self._width, self._height
        radius = (h - 6) / 2
        track_fill = mix(LIGHT.separator, LIGHT.success_fill, self._t)
        self.create_polygon(
            round_rect_points(1, 3, w - 1, h - 3, radius),
            fill=track_fill,
            outline="",
        )

        diameter = h - 8
        x = 4 + self._t * (w - 8 - diameter)
        y = 4
        self.create_oval(x + 0.5, y + 1.5, x + diameter + 0.5, y + diameter + 1.5, fill="#D2D2D7", outline="")
        self.create_oval(x, y, x + diameter, y + diameter, fill="#FFFFFF", outline="#FFFFFF")


class SegmentedControl(tk.Canvas):
    """三段式分段控件，选中胶囊会滑动。"""

    def __init__(
        self,
        master,
        *,
        values: Sequence[str],
        display_values: Sequence[str] | None = None,
        variable: tk.StringVar,
        command: Callable[[], None] | None = None,
        backdrop: str = LIGHT.card,
        width: int = 360,
        height: int = 36,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=backdrop,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self.values = list(values)
        self.display_values = list(display_values or values)
        self.variable = variable
        self.command = command
        self.backdrop = backdrop
        self._width = width
        self._height = height
        self._track_image = None
        self._pill_image = None
        self._pill_x = 0.0
        self._animator = Animator(self)
        self._internal = False
        self._index = self._current_index()

        self.bind("<Button-1>", self._on_click)
        self.bind("<Configure>", self._on_configure)
        self._trace = variable.trace_add("write", self._on_variable)
        self.bind("<Destroy>", self._on_destroy, add="+")
        self._redraw()

    def _on_destroy(self, _event=None) -> None:
        try:
            self.variable.trace_remove("write", self._trace)
        except Exception:  # noqa: BLE001
            pass
        self._animator.cancel_all()

    def _current_index(self) -> int:
        current = self.variable.get()
        try:
            return self.values.index(current)
        except ValueError:
            return 0

    def _segment_width(self) -> float:
        return max(1.0, (self._width - 6) / max(1, len(self.values)))

    def _pill_size(self) -> tuple[int, int]:
        seg = self._segment_width()
        return max(10, int(seg - 6)), max(10, self._height - 10)

    def _pill_target(self, index: int) -> float:
        return 3 + index * self._segment_width() + 3

    def _on_configure(self, event) -> None:
        if (event.width, event.height) == (self._width, self._height):
            return
        self._width = max(1, event.width)
        self._height = max(1, event.height)
        self._pill_x = self._pill_target(self._index)
        self._redraw()

    def _on_variable(self, *_args) -> None:
        if self._internal:
            return
        index = self._current_index()
        if index != self._index:
            self._index = index
            self._animate_pill(index)

    def _on_click(self, event) -> None:
        index = int(max(0, min(len(self.values) - 1, (event.x - 3) // self._segment_width())))
        if index == self._index:
            return
        self._index = index
        self._internal = True
        try:
            self.variable.set(self.values[index])
        finally:
            self._internal = False
        self._animate_pill(index)
        if self.command is not None:
            self.command()

    def _animate_pill(self, index: int) -> None:
        start = self._pill_x
        target = self._pill_target(index)

        def frame(t: float) -> None:
            self._pill_x = start + (target - start) * t
            if self._pill_item is not None:
                self.coords(self._pill_item, self._pill_x, 5)
            self._update_text_colors()

        self._animator.tween(f"pill-{id(self)}", MOTION_NORMAL, frame)

    def _redraw(self) -> None:
        self.delete("all")
        self._pill_item = None

        track = rounded_image(
            (self._width, self._height),
            self._height // 2,
            "#F2F2F7",
            self.backdrop,
            border=LIGHT.separator,
        )
        self._track_image = ImageTk.PhotoImage(track, master=self)
        self.create_image(0, 0, image=self._track_image, anchor="nw")

        pill_w, pill_h = self._pill_size()
        pill = rounded_image(
            (pill_w, pill_h),
            pill_h // 2,
            "#FFFFFF",
            "#F2F2F7",
            border=LIGHT.separator,
            shadow=True,
            shadow_inset=2,
        )
        self._pill_image = ImageTk.PhotoImage(pill, master=self)
        self._pill_x = self._pill_target(self._index)
        self._pill_item = self.create_image(self._pill_x, 5, image=self._pill_image, anchor="nw")

        seg = self._segment_width()
        self._text_items: list[int] = []
        for index, label in enumerate(self.display_values):
            x = 3 + index * seg + seg / 2
            item = self.create_text(
                x,
                self._height / 2,
                text=label,
                fill=LIGHT.text,
                font=(FONT, 12, "bold" if index == self._index else "normal"),
            )
            self._text_items.append(item)
        self._update_text_colors()

    def _update_text_colors(self) -> None:
        for index, item in enumerate(getattr(self, "_text_items", [])):
            selected = index == self._index
            self.itemconfigure(
                item,
                fill=LIGHT.text if selected else LIGHT.text_secondary,
                font=(FONT, 12, "bold" if selected else "normal"),
            )


class StatusPill(tk.Frame):
    """圆角状态胶囊；保留 tk.Label 的 cget('fg') 兼容性。"""

    def __init__(self, master, *, backdrop: str = LIGHT.surface) -> None:
        super().__init__(master, bg=backdrop, highlightthickness=0, bd=0)
        self.backdrop = backdrop
        self._fill = "#F2F2F7"
        self._fg = LIGHT.text_secondary
        self._animator = Animator(self)

        self.canvas = tk.Canvas(self, bg=backdrop, highlightthickness=0, bd=0)
        self.canvas.place(x=0, y=0, relwidth=1, relheight=1)

        self.label = tk.Label(
            self,
            text="准备就绪",
            bg=self._fill,
            fg=self._fg,
            font=(FONT, 11),
            padx=12,
            pady=4,
        )
        self.label.pack(padx=2, pady=2)
        self.bind("<Configure>", self._redraw)

    def _redraw(self, _event=None) -> None:
        width = max(1, self.winfo_width())
        height = max(1, self.winfo_height())
        self.canvas.delete("all")
        points = round_rect_points(0, 0, width - 1, height - 1, height / 2)
        self.canvas.create_polygon(points, fill=self._fill, outline="")

    def set(self, message: str, kind: str = "neutral") -> None:
        target_fill, target_fg = {
            "neutral": ("#F2F2F7", LIGHT.text_secondary),
            "success": (LIGHT.success_soft, LIGHT.success),
            "error": (LIGHT.danger_soft, LIGHT.danger),
            "warning": (LIGHT.warning_soft, LIGHT.warning),
        }.get(kind, ("#F2F2F7", LIGHT.text_secondary))

        # 文字与前景色立即切换，只对背景色做补间，保证状态可即时读取。
        self.label.configure(text=message, fg=target_fg)
        self._fg = target_fg
        start_fill = self._fill

        def frame(t: float) -> None:
            self._fill = mix(start_fill, target_fill, t)
            self.label.configure(bg=self._fill)
            self._redraw()

        if REDUCED_MOTION:
            self._fill = target_fill
            self.label.configure(bg=self._fill)
            self._redraw()
        else:
            self._animator.tween(f"status-{id(self)}", 0.15, frame)
