"""tkinter 界面（亮色 Apple 风格）。"""

from __future__ import annotations

import os
import queue
import re
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from PIL import ImageTk

from . import __version__, coords, intersections, parser, plotter, update
from .model import (
    MODE_LABELS,
    MODE_VARIABLES,
    PALETTE,
    Curve,
    PlotSpec,
)
from .ui.glass import rounded_image
from .ui.splash import SplashOverlay
from .ui.theme import (
    FONT,
    LIGHT,
    MONO,
    RADIUS_LG,
    RADIUS_MD,
)
from .ui.vibrancy import apply_macos_chrome
from .ui.widgets import (
    GlassCard,
    PillButton,
    RoundedEntry,
    SegmentedControl,
    StatusPill,
    ToggleSwitch,
)

MODES = list(MODE_LABELS.keys())
MODE_SHORT = {
    "cartesian": "直角坐标",
    "parametric": "参数方程",
    "polar": "极坐标",
}


def apply_matplotlib_fonts() -> None:
    """让 Matplotlib 能显示中文和负号。"""
    matplotlib.rcParams["font.sans-serif"] = [
        "PingFang SC",
        "Heiti SC",
        "Hiragino Sans GB",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    matplotlib.rcParams["axes.unicode_minus"] = False


class MathPrinterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.curves: list[Curve] = []
        self._color_cursor = 0
        self._summary = ""
        self._log_prompt_signature: tuple | None = None
        self._frost = None
        self._tool_mode: str | None = None
        self._chrome_done = False
        self._intersections: list[intersections.Intersection] = []
        self._query_result: coords.QueryResult | None = None
        self._splash: SplashOverlay | None = None
        self._splash_active = False
        self._update_busy = False
        self._update_auto_checked = False
        self._update_queue: queue.Queue = queue.Queue()
        self._update_poll_job = None
        self._update_last_percent = -1

        apply_matplotlib_fonts()
        self._configure_window()
        self._build_style()
        self._create_variables()
        self._build_ui()
        self._bind_events()
        self._on_mode_change()
        self._refresh_curve_list()
        self._draw_placeholder()

        # 先盖住主界面，再在窗口映射后应用原生标题栏
        self._start_splash()
        self.root.after(80, self._apply_chrome)

    # ------------------------------------------------------------------ #
    # 初始化
    # ------------------------------------------------------------------ #

    def _configure_window(self) -> None:
        self.root.title("MathPrinter · 数学绘图")
        self.root.geometry("1280x860")
        self.root.minsize(1080, 720)
        self.root.configure(bg=LIGHT.bg)

    def _build_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Light.Vertical.TScrollbar",
            background=LIGHT.border,
            troughcolor=LIGHT.surface_alt,
            bordercolor=LIGHT.surface_alt,
            arrowcolor=LIGHT.text_tertiary,
            arrowsize=0,
            width=8,
        )
        style.map(
            "Light.Vertical.TScrollbar",
            background=[("active", "#B8B8C0")],
        )

    def _create_variables(self) -> None:
        self.mode_var = tk.StringVar(value=MODE_LABELS["cartesian"])
        self.expr1_var = tk.StringVar()
        self.expr2_var = tk.StringVar()
        self.x_min_var = tk.StringVar(value="-10")
        self.x_max_var = tk.StringVar(value="10")
        self.t_min_var = tk.StringVar(value="0")
        self.t_max_var = tk.StringVar(value=f"{2 * np.pi:.4f}")
        self.samples_var = tk.StringVar(value="2000")
        self.auto_y_var = tk.BooleanVar(value=True)
        self.y_min_var = tk.StringVar()
        self.y_max_var = tk.StringVar()
        self.log_y_var = tk.BooleanVar(value=False)
        self.query_axis_var = tk.StringVar(value="x")
        self.query_value_var = tk.StringVar()

    def _apply_chrome(self) -> None:
        if self._chrome_done:
            return
        self._chrome_done = apply_macos_chrome(self.root, bg=LIGHT.bg)
        if not self._chrome_done:
            # 窗口可能还没完全映射，再试一次；失败则使用 Pillow 方案
            self.root.after(260, self._retry_chrome)

    def _retry_chrome(self) -> None:
        if self._chrome_done:
            return
        self._chrome_done = apply_macos_chrome(self.root, bg=LIGHT.bg)

    # ------------------------------------------------------------------ #
    # 启动动画
    # ------------------------------------------------------------------ #

    def _start_splash(self) -> None:
        self._splash_active = True
        self._splash = SplashOverlay(
            self.root,
            version=__version__,
            on_done=self._on_splash_done,
        )
        self._splash.start()

    def _on_splash_done(self) -> None:
        self._splash_active = False
        self._splash = None
        try:
            self.expr1_entry.focus_set()
        except tk.TclError:
            pass
        self._schedule_auto_update_check()

    def _splash_blocks_input(self) -> bool:
        """遮罩真正显示时才拦截回车，隐藏窗口（测试）不拦截。"""
        splash = self._splash
        if not self._splash_active or splash is None or splash.canvas is None:
            return False
        try:
            return bool(splash.canvas.winfo_ismapped())
        except tk.TclError:
            return False

    # ------------------------------------------------------------------ #
    # 自动更新
    # ------------------------------------------------------------------ #

    def _update_debug(self, message: str) -> None:
        if os.environ.get("MATHPINTER_UPDATE_DEBUG") == "1":
            print(f"[update] {message}", file=sys.stderr, flush=True)

    def _schedule_auto_update_check(self) -> None:
        if self._update_auto_checked:
            return
        self._update_auto_checked = True
        enabled = update.auto_check_enabled()
        self._update_debug(
            f"scheduled auto check: enabled={enabled} frozen={getattr(sys, 'frozen', False)!r}"
        )
        if not enabled:
            return
        try:
            self.root.after(700, self._maybe_auto_update)
        except tk.TclError:
            pass

    def _maybe_auto_update(self) -> None:
        self._update_debug("auto check timer fired")
        if update.auto_check_enabled():
            self.check_updates(manual=False)

    def check_updates(self, *, manual: bool = False) -> None:
        """检查更新；网络请求放在后台线程，UI 只通过队列接收结果。"""
        if self._update_busy:
            if manual:
                self._set_status("正在检查或下载更新，请稍候…", kind="neutral")
            return

        self._update_debug(f"checking updates (manual={manual})")
        self._update_busy = True
        self._update_last_percent = -1
        try:
            self.update_button.set_enabled(False)
        except tk.TclError:
            pass
        if manual:
            self._set_status("正在检查更新…", kind="neutral")

        settings = update.load_settings()
        skipped = str(settings.get("skipped_version") or "")
        threading.Thread(
            target=self._update_check_worker,
            args=(manual, skipped),
            daemon=True,
            name="mathprinter-update-check",
        ).start()
        self._ensure_update_poll()

    def _update_check_worker(self, manual: bool, skipped: str) -> None:
        try:
            release = update.fetch_latest_release()
            newer = update.is_newer(release.version, __version__)
            self._update_debug(
                f"check result: latest={release.version} newer={newer}"
            )
        except Exception as exc:  # noqa: BLE001 - 统一交给 UI 展示
            self._update_debug(f"check failed: {exc}")
            self._update_queue.put(
                ("check_error", {"manual": manual, "message": str(exc)})
            )
            return
        self._update_queue.put(
            (
                "checked",
                {
                    "manual": manual,
                    "skipped": skipped,
                    "release": release,
                    "newer": newer,
                },
            )
        )

    def _ensure_update_poll(self) -> None:
        if self._update_poll_job is not None:
            return
        try:
            self._update_poll_job = self.root.after(100, self._poll_update_queue)
        except tk.TclError:
            self._update_poll_job = None

    def _poll_update_queue(self) -> None:
        self._update_poll_job = None
        try:
            while True:
                kind, payload = self._update_queue.get_nowait()
                self._handle_update_event(kind, payload)
        except queue.Empty:
            pass

        if self._update_busy:
            try:
                self._update_poll_job = self.root.after(100, self._poll_update_queue)
            except tk.TclError:
                self._update_poll_job = None

    def _handle_update_event(self, kind: str, payload: dict) -> None:
        if kind == "progress":
            total = payload.get("total")
            done = int(payload.get("done") or 0)
            if isinstance(total, int) and total > 0:
                percent = min(100, int(done * 100 / total))
                if percent != self._update_last_percent:
                    self._update_last_percent = percent
                    self._set_status(
                        f"正在下载 v{payload.get('version', '')}… {percent}%",
                        kind="neutral",
                    )
            return

        if kind == "check_error":
            if payload.get("manual"):
                self._finish_update(f"检查更新失败：{payload.get('message', '')}", error=True)
            else:
                self._finish_update()
            return

        if kind == "checked":
            self._handle_checked_update(payload)
            return

        if kind == "download_error":
            self._finish_update(f"下载更新失败：{payload.get('message', '')}", error=True)
            return

        if kind == "downloaded":
            self._handle_downloaded_update(payload)

    def _handle_checked_update(self, payload: dict) -> None:
        release: update.ReleaseInfo = payload["release"]
        manual = bool(payload.get("manual"))
        skipped = str(payload.get("skipped") or "")
        self._update_debug(
            f"handle checked: version={release.version} manual={manual} "
            f"newer={payload.get('newer')} skipped={skipped!r}"
        )
        self._remember_last_check()

        if not payload.get("newer"):
            if manual:
                self._finish_update(
                    f"✓ 已是最新版本（v{__version__}）", kind="success"
                )
            else:
                self._finish_update()
            return

        if not manual and skipped == release.version:
            self._finish_update()
            return

        note = re.sub(r"\s+", " ", release.notes or "").strip()
        if len(note) > 520:
            note = note[:517] + "…"
        message = (
            f"发现新版本 v{release.version}（当前 v{__version__}）。\n\n"
            + (f"{note}\n\n" if note else "")
            + "「是」下载并安装\n"
            + "「否」稍后提醒\n"
            + "「取消」跳过这个版本"
        )
        answer = messagebox.askyesnocancel("发现新版本", message, parent=self.root)

        if answer is None:
            try:
                update.update_settings(
                    skipped_version=release.version, last_check=update.now_iso()
                )
            except OSError:
                pass
            self._finish_update(f"已跳过 v{release.version}", kind="neutral")
            return

        if not answer:
            self._finish_update(
                f"发现 v{release.version}，可稍后点击「检查更新」", kind="neutral"
            )
            return

        try:
            update.update_settings(skipped_version="", last_check=update.now_iso())
        except OSError:
            pass
        self._set_status(f"正在下载 v{release.version}…", kind="neutral")
        threading.Thread(
            target=self._update_download_worker,
            args=(release,),
            daemon=True,
            name="mathprinter-update-download",
        ).start()

    def _update_download_worker(self, release: update.ReleaseInfo) -> None:
        def report(done: int, total: int | None) -> None:
            self._update_queue.put(
                (
                    "progress",
                    {"version": release.version, "done": done, "total": total},
                )
            )

        try:
            dmg = update.download_update(release, progress=report)
            update.verify_dmg(dmg)
            app_path = update.freeze_app_path()
            installable = bool(app_path and update.can_auto_install(app_path))
        except Exception as exc:  # noqa: BLE001 - 统一交给 UI 展示
            self._update_queue.put(("download_error", {"message": str(exc)}))
            return

        self._update_queue.put(
            (
                "downloaded",
                {
                    "release": release,
                    "dmg": str(dmg),
                    "app": str(app_path) if app_path is not None else None,
                    "installable": installable,
                },
            )
        )

    def _handle_downloaded_update(self, payload: dict) -> None:
        release: update.ReleaseInfo = payload["release"]
        dmg = payload["dmg"]
        self._remember_last_check()

        if payload.get("installable"):
            answer = messagebox.askyesno(
                "安装更新",
                f"v{release.version} 已下载并通过 SHA-256 校验。\n\n"
                "现在退出并安装吗？安装完成后应用会自动重新打开。",
                parent=self.root,
            )
            if answer:
                try:
                    log_path = update.launch_install_helper(dmg, payload.get("app"))
                except Exception as exc:  # noqa: BLE001
                    self._open_dmg_fallback(
                        dmg,
                        f"无法启动自动安装：{exc}\n\n已为你打开安装包，请手动拖入 Applications。",
                    )
                    return
                self._set_status("正在退出并安装更新…", kind="neutral")
                try:
                    self.root.after(250, self.root.destroy)
                except tk.TclError:
                    pass
                # 日志位置便于排查安装脚本问题。
                self._update_last_log = log_path
                return

        self._open_dmg_fallback(
            dmg,
            f"v{release.version} 已下载并通过 SHA-256 校验。\n\n"
            "安装包已在 Finder 中打开，请把 MathPrinter 拖入 Applications。",
        )

    def _open_dmg_fallback(self, dmg: str, message: str) -> None:
        try:
            update.open_path(dmg)
        except Exception as exc:  # noqa: BLE001
            self._finish_update(f"无法打开安装包：{exc}", error=True)
            return
        messagebox.showinfo("更新已下载", message, parent=self.root)
        self._finish_update("已下载更新，等待手动安装", kind="neutral")

    def _remember_last_check(self) -> None:
        try:
            path = update.settings_path()
            update.update_settings(last_check=update.now_iso())
            self._update_debug(f"settings saved: {path}")
        except OSError as exc:
            self._update_debug(f"settings save failed: {exc}")

    def _finish_update(
        self, message: str | None = None, *, error: bool = False, kind: str | None = None
    ) -> None:
        self._update_busy = False
        try:
            self.update_button.set_enabled(True)
        except tk.TclError:
            pass
        if message is not None:
            self._set_status(message, error=error, kind=kind)

    # ------------------------------------------------------------------ #
    # 布局
    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        from .ui.glass import frost_texture

        self._frost = frost_texture()

        # 外层不再套一层 GlassCard：macOS 上多层 Canvas 嵌套会拖慢
        # Matplotlib 画布的窗口重绘。窗口底色本身已经是浅色。
        main = tk.Frame(self.root, bg=LIGHT.bg)
        main.grid(row=0, column=0, sticky="nsew", padx=18, pady=18)
        main.configure(bg=LIGHT.bg)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        self._build_header(main)
        self._build_body(main)
        self._build_status_bar(main)

    def _build_header(self, parent: tk.Frame) -> None:
        self.header_card = GlassCard(
            parent,
            backdrop=LIGHT.bg,
            fill=LIGHT.card,
            radius=RADIUS_LG,
            padding=18,
            shadow=False,
            texture=self._frost,
            border=LIGHT.separator,
        )
        self.header_card.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))

        header = self.header_card.inner
        header.configure(bg=LIGHT.card)
        header.columnconfigure(0, weight=1)

        # 标题行
        title_row = tk.Frame(header, bg=LIGHT.card)
        title_row.grid(row=0, column=0, sticky="ew")

        tk.Label(
            title_row,
            text="MathPrinter",
            bg=LIGHT.card,
            fg=LIGHT.text,
            font=(FONT, 22, "bold"),
        ).pack(side="left")
        tk.Label(
            title_row,
            text="数学绘图 · 本地计算",
            bg=LIGHT.card,
            fg=LIGHT.text_secondary,
            font=(FONT, 11),
        ).pack(side="left", padx=(10, 0), pady=(9, 0))

        tk.Label(
            title_row,
            text=f"v{__version__}",
            bg=LIGHT.card,
            fg=LIGHT.text_tertiary,
            font=(MONO, 10),
        ).pack(side="right", padx=(10, 0), pady=(5, 0))

        self.update_button = PillButton(
            title_row,
            text="检查更新",
            variant="ghost",
            command=lambda: self.check_updates(manual=True),
            width=86,
            height=30,
            font=(FONT, 10),
            backdrop=LIGHT.card,
        )
        self.update_button.pack(side="right", padx=(10, 2), pady=(2, 0))

        tk.Label(
            title_row,
            text="本地计算 · 安全解析",
            bg=LIGHT.accent_soft,
            fg=LIGHT.accent,
            font=(FONT, 10),
            padx=10,
            pady=3,
        ).pack(side="right", pady=(4, 0))

        # 设置行 1：模式、范围、采样
        settings1 = tk.Frame(header, bg=LIGHT.card)
        settings1.grid(row=1, column=0, sticky="ew", pady=(14, 0))

        self.mode_control = SegmentedControl(
            settings1,
            values=[MODE_LABELS[key] for key in MODES],
            display_values=[MODE_SHORT[key] for key in MODES],
            variable=self.mode_var,
            command=self._on_mode_change,
            backdrop=LIGHT.card,
            width=330,
            height=36,
        )
        self.mode_control.grid(row=0, column=0, sticky="w")

        x_group = tk.Frame(settings1, bg=LIGHT.card)
        x_group.grid(row=0, column=1, padx=(20, 0))
        tk.Label(
            x_group, text="x 范围", bg=LIGHT.card, fg=LIGHT.text_secondary, font=(FONT, 11)
        ).pack(side="left", padx=(0, 8))
        self.x_min_input = RoundedEntry(
            x_group,
            textvariable=self.x_min_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.x_min_input.pack(side="left")
        tk.Label(x_group, text="~", bg=LIGHT.card, fg=LIGHT.text_tertiary, font=(FONT, 12)).pack(
            side="left", padx=6
        )
        self.x_max_input = RoundedEntry(
            x_group,
            textvariable=self.x_max_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.x_max_input.pack(side="left")

        self.trange_frame = tk.Frame(settings1, bg=LIGHT.card)
        self.trange_frame.grid(row=0, column=2, padx=(18, 0))
        self.trange_label = tk.Label(
            self.trange_frame,
            text="t 范围",
            bg=LIGHT.card,
            fg=LIGHT.text_secondary,
            font=(FONT, 11),
        )
        self.trange_label.pack(side="left", padx=(0, 8))
        self.t_min_input = RoundedEntry(
            self.trange_frame,
            textvariable=self.t_min_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.t_min_input.pack(side="left")
        tk.Label(
            self.trange_frame, text="~", bg=LIGHT.card, fg=LIGHT.text_tertiary, font=(FONT, 12)
        ).pack(side="left", padx=6)
        self.t_max_input = RoundedEntry(
            self.trange_frame,
            textvariable=self.t_max_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.t_max_input.pack(side="left")

        samples_group = tk.Frame(settings1, bg=LIGHT.card)
        samples_group.grid(row=0, column=3, padx=(18, 0))
        tk.Label(
            samples_group,
            text="采样",
            bg=LIGHT.card,
            fg=LIGHT.text_secondary,
            font=(FONT, 11),
        ).pack(side="left", padx=(0, 8))
        self.samples_input = RoundedEntry(
            samples_group,
            textvariable=self.samples_var,
            width=66,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.samples_input.pack(side="left")
        stepper = tk.Frame(samples_group, bg=LIGHT.card)
        stepper.pack(side="left", padx=(4, 0))
        PillButton(
            stepper,
            text="+",
            variant="ghost",
            width=24,
            height=16,
            font=(FONT, 10, "bold"),
            backdrop=LIGHT.card,
            command=lambda: self._bump_samples(100),
        ).pack()
        PillButton(
            stepper,
            text="−",
            variant="ghost",
            width=24,
            height=16,
            font=(FONT, 10, "bold"),
            backdrop=LIGHT.card,
            command=lambda: self._bump_samples(-100),
        ).pack(pady=(2, 0))

        # 设置行 2：纵轴
        settings2 = tk.Frame(header, bg=LIGHT.card)
        settings2.grid(row=2, column=0, sticky="ew", pady=(10, 0))

        self.auto_y_switch = ToggleSwitch(
            settings2,
            variable=self.auto_y_var,
            command=self._toggle_y_range,
            backdrop=LIGHT.card,
        )
        self.auto_y_switch.pack(side="left")
        tk.Label(
            settings2,
            text="自动纵轴",
            bg=LIGHT.card,
            fg=LIGHT.text_secondary,
            font=(FONT, 11),
        ).pack(side="left", padx=(8, 12))

        self.y_min_input = RoundedEntry(
            settings2,
            textvariable=self.y_min_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.y_min_input.pack(side="left")
        tk.Label(
            settings2, text="~", bg=LIGHT.card, fg=LIGHT.text_tertiary, font=(FONT, 12)
        ).pack(side="left", padx=6)
        self.y_max_input = RoundedEntry(
            settings2,
            textvariable=self.y_max_var,
            width=72,
            height=34,
            justify="center",
            backdrop=LIGHT.card,
        )
        self.y_max_input.pack(side="left")

        self.log_y_switch = ToggleSwitch(
            settings2,
            variable=self.log_y_var,
            command=self._toggle_log_y,
            backdrop=LIGHT.card,
        )
        self.log_y_switch.pack(side="left", padx=(24, 8))
        tk.Label(
            settings2,
            text="对数纵轴",
            bg=LIGHT.card,
            fg=LIGHT.text_secondary,
            font=(FONT, 11),
        ).pack(side="left")

        tk.Label(
            settings2,
            text="数量级跨度过大时会自动询问",
            bg=LIGHT.card,
            fg=LIGHT.text_tertiary,
            font=(FONT, 10),
        ).pack(side="left", padx=(16, 0))

        # 表达式行
        input_row = tk.Frame(header, bg=LIGHT.card)
        input_row.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        input_row.columnconfigure(1, weight=3)
        input_row.columnconfigure(3, weight=2)

        self.expr1_label = tk.Label(
            input_row, text="y =", bg=LIGHT.card, fg=LIGHT.text, font=(FONT, 16, "bold")
        )
        self.expr1_label.grid(row=0, column=0, padx=(0, 10))

        self.expr1_input = RoundedEntry(
            input_row,
            textvariable=self.expr1_var,
            height=44,
            font=(MONO, 14),
            backdrop=LIGHT.card,
            fill=LIGHT.card,
            radius=RADIUS_MD,
            padding=12,
        )
        self.expr1_input.grid(row=0, column=1, sticky="ew")
        self.expr1_entry = self.expr1_input.entry

        self.expr2_label = tk.Label(
            input_row, text="y(t) =", bg=LIGHT.card, fg=LIGHT.text, font=(FONT, 16, "bold")
        )
        self.expr2_label.grid(row=0, column=2, padx=(14, 10))

        self.expr2_input = RoundedEntry(
            input_row,
            textvariable=self.expr2_var,
            height=44,
            font=(MONO, 14),
            backdrop=LIGHT.card,
            fill=LIGHT.card,
            radius=RADIUS_MD,
            padding=12,
        )
        self.expr2_input.grid(row=0, column=3, sticky="ew")
        self.expr2_entry = self.expr2_input.entry

        self.draw_button = PillButton(
            input_row,
            text="绘制 ↵",
            variant="primary",
            command=self.on_draw,
            width=132,
            height=44,
            font=(FONT, 13, "bold"),
            backdrop=LIGHT.card,
        )
        self.draw_button.grid(row=0, column=4, padx=(14, 0))

        # 提示行
        hint_row = tk.Frame(header, bg=LIGHT.card)
        hint_row.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        tk.Label(
            hint_row,
            text="支持：sin(x)/x    2x^2-3    \\frac{\\sin x}{x}    √x    x²    e^(-x^2)    |x|",
            bg=LIGHT.card,
            fg=LIGHT.text_tertiary,
            font=(FONT, 10),
        ).pack(side="left")
        tk.Label(
            hint_row,
            text="回车绘制 · 工具栏可缩放 / 保存 PNG",
            bg=LIGHT.card,
            fg=LIGHT.text_tertiary,
            font=(FONT, 10),
        ).pack(side="right")

    def _build_body(self, parent: tk.Frame) -> None:
        body = tk.Frame(parent, bg=LIGHT.bg)
        body.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 8))
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self.sidebar_card = GlassCard(
            body,
            backdrop=LIGHT.bg,
            fill=LIGHT.surface_alt,
            radius=RADIUS_LG,
            padding=14,
            shadow=True,
            texture=self._frost,
            border=LIGHT.separator,
            width=340,
        )
        self.sidebar_card.grid(row=0, column=0, sticky="ns", padx=(0, 14))
        self._build_sidebar(self.sidebar_card.inner)

        # 图表卡片用「背景 GlassCard + 同级内容 Frame」而不是把 Matplotlib
        # 画布嵌进 Canvas window item：后者在 macOS 上拖动窗口会明显变慢。
        plot_host = tk.Frame(body, bg=LIGHT.bg)
        plot_host.grid(row=0, column=1, sticky="nsew")

        self.plot_card_bg = GlassCard(
            plot_host,
            backdrop=LIGHT.bg,
            fill=LIGHT.card,
            radius=RADIUS_LG,
            padding=12,
            shadow=True,
            border=LIGHT.separator,
        )
        self.plot_card_bg.place(x=0, y=0, relwidth=1, relheight=1)

        self.plot_card = tk.Frame(plot_host, bg=LIGHT.card)
        self.plot_card.place(x=26, y=26, relwidth=1, relheight=1, width=-52, height=-52)
        self._build_plot(self.plot_card)

    def _build_sidebar(self, parent: tk.Frame) -> None:
        parent.configure(bg=LIGHT.surface_alt)
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        header = tk.Frame(parent, bg=LIGHT.surface_alt)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(
            header,
            text="曲线列表",
            bg=LIGHT.surface_alt,
            fg=LIGHT.text,
            font=(FONT, 14, "bold"),
        ).pack(side="left")
        self.count_label = tk.Label(
            header,
            text="0 条",
            bg=LIGHT.surface_alt,
            fg=LIGHT.text_tertiary,
            font=(FONT, 10),
        )
        self.count_label.pack(side="right")

        list_wrap = tk.Frame(parent, bg=LIGHT.surface_alt)
        list_wrap.grid(row=1, column=0, sticky="nsew")
        list_wrap.columnconfigure(0, weight=1)
        list_wrap.rowconfigure(0, weight=1)

        self.list_canvas = tk.Canvas(
            list_wrap, bg=LIGHT.surface_alt, highlightthickness=0, bd=0
        )
        self.list_canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            list_wrap,
            orient="vertical",
            command=self.list_canvas.yview,
            style="Light.Vertical.TScrollbar",
        )
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(2, 0))
        self.list_canvas.configure(yscrollcommand=scrollbar.set)

        self.list_inner = tk.Frame(self.list_canvas, bg=LIGHT.surface_alt)
        self._list_window = self.list_canvas.create_window(
            (0, 0), window=self.list_inner, anchor="nw"
        )

        self.list_inner.bind(
            "<Configure>",
            lambda _event: self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")),
        )
        self.list_canvas.bind(
            "<Configure>",
            lambda event: self.list_canvas.itemconfigure(self._list_window, width=event.width),
        )
        self.list_canvas.bind("<Enter>", lambda _event: self._bind_mousewheel(True))
        self.list_canvas.bind("<Leave>", lambda _event: self._bind_mousewheel(False))

        footer = tk.Frame(parent, bg=LIGHT.surface_alt)
        footer.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        tk.Label(
            footer,
            text="坐标查询 · 输入 x 或 y 的值",
            bg=LIGHT.surface_alt,
            fg=LIGHT.text_tertiary,
            font=(FONT, 9),
        ).pack(anchor="w", pady=(0, 4))

        query_row = tk.Frame(footer, bg=LIGHT.surface_alt)
        query_row.pack(fill="x")

        self.query_axis_control = SegmentedControl(
            query_row,
            values=["x", "y"],
            display_values=["x =", "y ="],
            variable=self.query_axis_var,
            backdrop=LIGHT.surface_alt,
            width=96,
            height=32,
        )
        self.query_axis_control.pack(side="left")

        self.query_input = RoundedEntry(
            query_row,
            textvariable=self.query_value_var,
            width=96,
            height=32,
            font=(MONO, 11),
            backdrop=LIGHT.surface_alt,
        )
        self.query_input.pack(side="left", fill="x", expand=True, padx=(6, 6))
        self.query_entry = self.query_input.entry
        self.query_entry.bind("<Return>", self._on_query_return)

        self.query_button = PillButton(
            query_row,
            text="查找",
            variant="secondary",
            command=self.on_query_point,
            width=60,
            height=32,
            font=(FONT, 10, "bold"),
            backdrop=LIGHT.surface_alt,
        )
        self.query_button.pack(side="left")

        tk.Label(
            footer,
            text="支持 pi/2、sqrt(3)、1/2 等写法",
            bg=LIGHT.surface_alt,
            fg=LIGHT.text_tertiary,
            font=(FONT, 9),
        ).pack(anchor="w", pady=(4, 9))

        tk.Label(
            footer,
            text="交点 · 使用当前可见曲线",
            bg=LIGHT.surface_alt,
            fg=LIGHT.text_tertiary,
            font=(FONT, 9),
        ).pack(anchor="w", pady=(0, 4))

        self.intersect_button = PillButton(
            footer,
            text="求交点",
            variant="primary",
            command=self.on_find_intersections,
            width=250,
            height=38,
            font=(FONT, 11, "bold"),
            backdrop=LIGHT.surface_alt,
        )
        self.intersect_button.pack(fill="x", pady=(0, 8))

        actions = tk.Frame(footer, bg=LIGHT.surface_alt)
        actions.pack(fill="x")
        self.clear_marks_button = PillButton(
            actions,
            text="清除标记",
            variant="secondary",
            command=self.on_clear_intersections,
            width=118,
            height=34,
            font=(FONT, 10),
            backdrop=LIGHT.surface_alt,
        )
        self.clear_marks_button.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.clear_button = PillButton(
            actions,
            text="清空全部",
            variant="secondary",
            command=self.on_clear,
            width=118,
            height=34,
            font=(FONT, 10),
            backdrop=LIGHT.surface_alt,
        )
        self.clear_button.pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _build_plot(self, parent: tk.Frame) -> None:
        parent.configure(bg=LIGHT.card)
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        self.figure = Figure(figsize=(7.4, 5.6), dpi=100, facecolor=LIGHT.card)
        self.canvas = FigureCanvasTkAgg(self.figure, master=parent)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

        toolbar_frame = tk.Frame(parent, bg=LIGHT.card)
        toolbar_frame.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        toolbar_frame.columnconfigure(0, weight=1)

        # 创建默认工具栏对象以复用它的 zoom/pan/home/save 方法，但不显示它
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame, pack_toolbar=False)
        self.toolbar.update()
        self.toolbar.pack_forget()

        tk.Label(
            toolbar_frame,
            text="拖拽平移 · 滚轮缩放 · 保存为 PNG",
            bg=LIGHT.card,
            fg=LIGHT.text_tertiary,
            font=(FONT, 10),
        ).grid(row=0, column=0, sticky="w")

        buttons = tk.Frame(toolbar_frame, bg=LIGHT.card)
        buttons.grid(row=0, column=1, sticky="e")

        self.zoom_button = PillButton(
            buttons,
            text="缩放",
            variant="secondary",
            command=self._tool_zoom,
            width=64,
            height=30,
            font=(FONT, 11),
            backdrop=LIGHT.card,
        )
        self.zoom_button.pack(side="left", padx=(0, 6))

        self.pan_button = PillButton(
            buttons,
            text="平移",
            variant="secondary",
            command=self._tool_pan,
            width=64,
            height=30,
            font=(FONT, 11),
            backdrop=LIGHT.card,
        )
        self.pan_button.pack(side="left", padx=(0, 6))

        self.home_button = PillButton(
            buttons,
            text="复位",
            variant="secondary",
            command=self._tool_home,
            width=64,
            height=30,
            font=(FONT, 11),
            backdrop=LIGHT.card,
        )
        self.home_button.pack(side="left", padx=(0, 6))

        self.save_button = PillButton(
            buttons,
            text="保存",
            variant="secondary",
            command=self._tool_save,
            width=64,
            height=30,
            font=(FONT, 11),
            backdrop=LIGHT.card,
        )
        self.save_button.pack(side="left")

    def _build_status_bar(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg=LIGHT.bg)
        bar.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 14))

        self.status_pill = StatusPill(bar, backdrop=LIGHT.bg)
        self.status_pill.pack(side="left")
        self.status_label = self.status_pill.label

        self.summary_label = tk.Label(
            bar,
            text="",
            bg=LIGHT.bg,
            fg=LIGHT.text_tertiary,
            anchor="e",
            font=(MONO, 10),
        )
        self.summary_label.pack(side="right")

    # ------------------------------------------------------------------ #
    # 事件与模式
    # ------------------------------------------------------------------ #

    def _bind_events(self) -> None:
        self.root.bind("<Return>", lambda _event: self.on_draw())
        self.root.bind("<F5>", lambda _event: self.on_draw())

    def _bind_mousewheel(self, active: bool) -> None:
        if active:
            self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        else:
            self.root.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        self.list_canvas.yview_scroll(int(-event.delta), "units")

    def mode_key(self) -> str:
        current = self.mode_var.get()
        for key, label in MODE_LABELS.items():
            if label == current:
                return key
        return "cartesian"

    def _on_mode_change(self) -> None:
        mode = self.mode_key()
        if mode == "parametric":
            self.expr1_label.configure(text="x(t) =")
            self.expr2_label.grid()
            self.expr2_input.grid()
            self.expr1_input.grid_configure(columnspan=1)
            self.trange_label.configure(text="t 范围")
            self.trange_frame.grid()
        elif mode == "polar":
            self.expr1_label.configure(text="r(θ) =")
            self.expr2_label.grid_remove()
            self.expr2_input.grid_remove()
            self.expr1_input.grid_configure(columnspan=3)
            self.trange_label.configure(text="θ 范围")
            self.trange_frame.grid()
        else:
            self.expr1_label.configure(text="y =")
            self.expr2_label.grid_remove()
            self.expr2_input.grid_remove()
            self.expr1_input.grid_configure(columnspan=3)
            self.trange_frame.grid_remove()

        if mode == "cartesian":
            self.x_min_var.set("-10")
            self.x_max_var.set("10")
        else:
            self.t_min_var.set("0")
            self.t_max_var.set(f"{2 * np.pi:.4f}")
        self.expr1_entry.focus_set()

    def _toggle_y_range(self) -> None:
        enabled = not self.auto_y_var.get()
        self.y_min_input.set_enabled(enabled)
        self.y_max_input.set_enabled(enabled)
        self._render()

    def _toggle_log_y(self) -> None:
        self._render()

    def _bump_samples(self, delta: int) -> None:
        try:
            value = int(float(self.samples_var.get()))
        except (TypeError, ValueError):
            value = 2000
        value = max(100, min(20000, value + delta))
        self.samples_var.set(str(value))

    # ------------------------------------------------------------------ #
    # 曲线列表
    # ------------------------------------------------------------------ #

    def _refresh_curve_list(self) -> None:
        for child in self.list_inner.winfo_children():
            child.destroy()

        self.count_label.configure(text=f"{len(self.curves)} 条")
        if not self.curves:
            tk.Label(
                self.list_inner,
                text="还没有曲线\n\n输入表达式后点击「绘制」\n或直接按回车",
                bg=LIGHT.surface_alt,
                fg=LIGHT.text_tertiary,
                justify="left",
                anchor="w",
                font=(FONT, 11),
            ).pack(fill="x", padx=8, pady=18)
            return

        for curve in self.curves:
            self._build_curve_row(curve)

    def _build_curve_row(self, curve: Curve) -> None:
        row = tk.Canvas(
            self.list_inner,
            bg=LIGHT.surface_alt,
            highlightthickness=0,
            bd=0,
            height=58,
        )
        row.pack(fill="x", pady=3)

        content = tk.Frame(row, bg=LIGHT.card)
        window = row.create_window(8, 5, window=content, anchor="nw")

        def draw_row(event=None) -> None:
            width = max(1, row.winfo_width())
            height = max(1, row.winfo_height())
            image = rounded_image(
                (width, height),
                RADIUS_MD,
                LIGHT.card,
                LIGHT.surface_alt,
                border=LIGHT.separator,
            )
            row._image = ImageTk.PhotoImage(image, master=row)
            row.delete("bg")
            row.create_image(0, 0, image=row._image, anchor="nw", tags="bg")
            row.tag_lower("bg")
            row.coords(window, 8, 5)
            row.itemconfigure(window, width=max(1, width - 16), height=max(1, height - 10))

        row.bind("<Configure>", draw_row)

        visible_var = tk.BooleanVar(value=curve.visible)
        tk.Checkbutton(
            content,
            variable=visible_var,
            command=lambda c=curve, v=visible_var: self._toggle_visible(c, v),
            bg=LIGHT.card,
            activebackground=LIGHT.card,
            selectcolor=LIGHT.card,
            highlightthickness=0,
            bd=0,
        ).pack(side="left")

        dot = tk.Canvas(content, width=10, height=10, bg=LIGHT.card, highlightthickness=0, bd=0)
        dot.create_oval(1, 1, 9, 9, fill=curve.color, outline="")
        dot.pack(side="left", padx=(2, 8))

        label_wrap = tk.Frame(content, bg=LIGHT.card, width=1)
        label_wrap.pack(side="left", fill="x", expand=True)
        label_font = tkfont.Font(family=MONO, size=10)
        label = tk.Label(
            label_wrap,
            text=curve.label,
            bg=LIGHT.card,
            fg=LIGHT.text if curve.visible else LIGHT.text_tertiary,
            anchor="w",
            font=label_font,
            cursor="hand2",
        )
        label.pack(fill="x")
        label.bind("<Button-1>", lambda _event, c=curve: self._edit_curve(c))
        label_wrap.bind("<Button-1>", lambda _event, c=curve: self._edit_curve(c))

        def fit_label(_event=None) -> None:
            available = max(20, label_wrap.winfo_width())
            text = curve.label
            if label_font.measure(text) > available:
                while text and label_font.measure(text + "…") > available:
                    text = text[:-1]
                text += "…"
            if label.cget("text") != text:
                label.configure(text=text)

        label_wrap.bind("<Configure>", fit_label)

        if curve.mode == "cartesian":
            derivative_var = tk.BooleanVar(value=curve.show_derivative)
            tk.Checkbutton(
                content,
                text="f′",
                variable=derivative_var,
                command=lambda c=curve, v=derivative_var: self._toggle_derivative(c, v),
                bg=LIGHT.card,
                activebackground=LIGHT.card,
                selectcolor=LIGHT.card,
                fg=LIGHT.text_secondary,
                activeforeground=LIGHT.text,
                highlightthickness=0,
                bd=0,
                font=(FONT, 9),
            ).pack(side="left", padx=(0, 2))

        PillButton(
            content,
            text="×",
            variant="ghost",
            width=28,
            height=28,
            font=(FONT, 12),
            backdrop=LIGHT.card,
            text_color=LIGHT.danger_fill,
            command=lambda c=curve: self._delete_curve(c),
        ).pack(side="left")

    def _toggle_visible(self, curve: Curve, var: tk.BooleanVar) -> None:
        curve.visible = var.get()
        self._refresh_curve_list()
        self._render()

    def _toggle_derivative(self, curve: Curve, var: tk.BooleanVar) -> None:
        curve.show_derivative = var.get()
        self._render()

    def _delete_curve(self, curve: Curve) -> None:
        if curve in self.curves:
            self.curves.remove(curve)
        self._refresh_curve_list()
        self._render()

    def _edit_curve(self, curve: Curve) -> None:
        self.mode_var.set(MODE_LABELS[curve.mode])
        self._on_mode_change()
        self.expr1_var.set(curve.expressions[0])
        if len(curve.expressions) > 1:
            self.expr2_var.set(curve.expressions[1])
        if curve in self.curves:
            self.curves.remove(curve)
        self._refresh_curve_list()
        self._render()
        self.expr1_entry.focus_set()

    def on_clear(self) -> None:
        if not self.curves:
            return
        if not messagebox.askyesno("清空曲线", "确定要删除全部曲线吗？", parent=self.root):
            return
        self.curves.clear()
        self._refresh_curve_list()
        self._draw_placeholder()
        self._set_status("已清空曲线列表", kind="neutral")

    def on_clear_intersections(self) -> None:
        if not self._intersections and self._query_result is None:
            self._set_status("当前没有标记", kind="neutral")
            return
        self._intersections = []
        self._query_result = None
        self._render()
        self._set_status("已清除标记", kind="neutral")

    def _prepare_visible(self) -> tuple[list[plotter.PlotCurve], list[str]]:
        prepared: list[plotter.PlotCurve] = []
        errors: list[str] = []
        for curve in self.curves:
            if not curve.visible:
                continue
            try:
                prepared.append(self._prepare(curve))
            except parser.ExpressionTimeout:
                errors.append(f"{curve.label}: 解析超时")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{curve.label}: {exc}")
        return prepared, errors

    def on_find_intersections(self) -> None:
        visible_count = sum(1 for curve in self.curves if curve.visible)
        if visible_count < 2:
            self._set_status("至少需要两条可见曲线才能求交点", error=True)
            return

        try:
            spec = self._read_spec()
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return

        prepared, errors = self._prepare_visible()
        if len(prepared) < 2:
            message = "；".join(errors) if errors else "至少需要两条可解析的可见曲线"
            self._set_status(message[:160], error=True)
            return

        self._set_status("正在寻找交点…", kind="neutral")
        self.root.update_idletasks()
        try:
            result = intersections.find_intersections(prepared, spec)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"求交点失败：{exc}", error=True)
            return

        points = [
            point
            for point in result.points
            if not spec.log_y or point.y > 0
        ]
        self._intersections = points

        if not points:
            self._render()
            if result.points and spec.log_y:
                note = "交点位于对数纵轴的 y ≤ 0 区域，当前不可见"
            else:
                note = result.note or "没有找到交点"
            self._set_status(note, kind="neutral")
            return

        self._render(keep_intersections=True)
        if result.truncated:
            suffix = f"（共 {result.total} 个，已截断）"
        elif len(points) > intersections.MAX_LABELS:
            suffix = f"（标注前 {intersections.MAX_LABELS} 个）"
        else:
            suffix = ""
        if result.note:
            suffix += f" · {result.note}"
        self._set_status(f"✓ 找到 {len(points)} 个交点{suffix}", kind="success")

    def _on_query_return(self, _event=None):
        self.on_query_point()
        return "break"

    def _parse_query_input(self) -> tuple[str, str]:
        """读取查询输入；允许直接写 ``x=2`` / ``y=pi/2``。"""
        raw = self.query_value_var.get().strip()
        if not raw:
            raise ValueError("请输入坐标值")

        match = re.match(r"^([xXyY])\s*=\s*(.*)$", raw)
        if match:
            axis = match.group(1).lower()
            raw = match.group(2).strip()
            if not raw:
                raise ValueError("请在等号后输入坐标值")
            self.query_axis_var.set(axis)
        else:
            axis = self.query_axis_var.get()
        return axis, raw

    def on_query_point(self) -> None:
        visible = [curve for curve in self.curves if curve.visible]
        if not visible:
            self._set_status("请先绘制至少一条可见曲线", error=True)
            return

        try:
            spec = self._read_spec()
            axis, raw = self._parse_query_input()
            value = coords.parse_coordinate(raw)
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return

        prepared, errors = self._prepare_visible()
        if not prepared:
            message = "；".join(errors) if errors else "没有可解析的可见曲线"
            self._set_status(message[:160], error=True)
            return

        self._set_status("正在查找坐标点…", kind="neutral")
        self.root.update_idletasks()
        try:
            result = coords.find_points(prepared, spec, axis, value)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"坐标查询失败：{exc}", error=True)
            return

        self._intersections = []
        self._query_result = result

        exact, decimal = intersections.format_value(value)
        value_text = exact if exact is not None else decimal
        prefix = f"{axis} = {value_text}"

        if not result.points:
            self._render(keep_query=True)
            note = result.note or "没有找到可见曲线上的点"
            self._set_status(f"{prefix}：{note}", kind="neutral")
            return

        self._render(keep_query=True)
        curve_count = len({point.curve for point in result.points})
        suffix = ""
        if result.truncated:
            suffix = f"（共 {result.total} 个，已截断）"
        elif len(result.points) > intersections.MAX_LABELS:
            suffix = f"（标注前 {intersections.MAX_LABELS} 个）"
        if result.note:
            suffix += f" · {result.note}"
        self._set_status(
            f"✓ {prefix} 在 {curve_count} 条曲线上找到 {len(result.points)} 个点{suffix}",
            kind="success",
        )

    # ------------------------------------------------------------------ #
    # 绘制
    # ------------------------------------------------------------------ #

    def on_draw(self) -> None:
        if self._splash_blocks_input():
            return
        self._set_status("正在解析表达式…", kind="neutral")
        self.root.update_idletasks()
        if not self._add_current_curve():
            return
        self._render()

    def _add_current_curve(self) -> bool:
        mode = self.mode_key()
        first = self.expr1_var.get().strip()
        second = self.expr2_var.get().strip()

        if not first:
            self._set_status("请先输入一个表达式", error=True)
            return False
        if mode == "parametric" and not second:
            self._set_status("参数方程需要 x(t) 和 y(t) 两个表达式", error=True)
            return False

        expressions = (first, second) if mode == "parametric" else (first,)
        key = (mode, expressions)

        for curve in self.curves:
            if curve.key() == key:
                curve.visible = True
                self._refresh_curve_list()
                return True

        try:
            self._validate(mode, expressions)
            self._summary = self._summarize(mode, expressions)
        except parser.ExpressionError as exc:
            self._set_status(str(exc), error=True)
            return False
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"表达式有误：{exc}", error=True)
            return False

        curve = Curve(
            mode=mode,
            expressions=expressions,
            color=PALETTE[self._color_cursor % len(PALETTE)],
            label=self._label_for(mode, expressions),
        )
        self._color_cursor += 1
        self.curves.append(curve)
        self._refresh_curve_list()
        self.summary_label.configure(text=self._summary)
        return True

    def _validate(self, mode: str, expressions: tuple[str, ...]) -> None:
        if mode == "parametric":
            for expression in expressions:
                parser.parse_expression(expression, "t")
        else:
            parser.parse_expression(expressions[0], MODE_VARIABLES[mode])

    def _summarize(self, mode: str, expressions: tuple[str, ...]) -> str:
        try:
            if mode == "parametric":
                expr = parser.parse_expression(expressions[0], "t")
            else:
                expr = parser.parse_expression(expressions[0], MODE_VARIABLES[mode])
            if expr.count_ops() <= 40:
                expr = parser.simplify_expression(expr)
            text = str(expr)
        except Exception:  # noqa: BLE001 - 化简失败不影响绘图
            return ""
        if len(text) > 90:
            text = text[:87] + "…"
        return f"SymPy: {text}"

    def _label_for(self, mode: str, expressions: tuple[str, ...]) -> str:
        if mode == "parametric":
            return f"x={expressions[0]}, y={expressions[1]}"
        if mode == "polar":
            return f"r={expressions[0]}"
        return f"y={expressions[0]}"

    def _prepare(self, curve: Curve) -> plotter.PlotCurve:
        variable = MODE_VARIABLES[curve.mode]

        if curve.mode == "parametric":
            expr_x = parser.parse_expression(curve.expressions[0], "t")
            expr_y = parser.parse_expression(curve.expressions[1], "t")
            return plotter.PlotCurve(
                label=curve.label,
                color=curve.color,
                fn=parser.build_function(expr_x, "t"),
                second=parser.build_function(expr_y, "t"),
                mode="parametric",
            )

        expr = parser.parse_expression(curve.expressions[0], variable)
        derivative = None
        if curve.show_derivative and curve.mode == "cartesian":
            derivative = parser.build_function(parser.differentiate(expr, "x"), "x")

        return plotter.PlotCurve(
            label=curve.label,
            color=curve.color,
            fn=parser.build_function(expr, variable),
            mode=curve.mode,
            derivative=derivative,
            show_derivative=curve.show_derivative,
        )

    def _read_spec(self) -> PlotSpec:
        def read_float(var: tk.StringVar, name: str) -> float:
            try:
                return float(var.get())
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} 必须是数字") from exc

        x_min = read_float(self.x_min_var, "x 最小值")
        x_max = read_float(self.x_max_var, "x 最大值")
        if x_min >= x_max:
            raise ValueError("x 范围需要满足：最小值 < 最大值")

        t_min = read_float(self.t_min_var, "t/θ 最小值")
        t_max = read_float(self.t_max_var, "t/θ 最大值")
        if t_min >= t_max:
            raise ValueError("t/θ 范围需要满足：最小值 < 最大值")

        try:
            samples = int(float(self.samples_var.get()))
        except (TypeError, ValueError) as exc:
            raise ValueError("采样点数必须是整数") from exc
        samples = max(50, min(20000, samples))

        y_min = y_max = None
        if not self.auto_y_var.get():
            y_min = read_float(self.y_min_var, "y 最小值")
            y_max = read_float(self.y_max_var, "y 最大值")
            if y_min >= y_max:
                raise ValueError("y 范围需要满足：最小值 < 最大值")

        return PlotSpec(
            xmin=x_min,
            xmax=x_max,
            ymin=y_min,
            ymax=y_max,
            samples=samples,
            tmin=t_min,
            tmax=t_max,
            log_y=self.log_y_var.get(),
        )

    def _render(
        self,
        *,
        keep_intersections: bool = False,
        keep_query: bool = False,
    ) -> None:
        if not keep_intersections:
            self._intersections = []
        if not keep_query:
            self._query_result = None
        if not self.curves:
            self._draw_placeholder()
            return

        try:
            spec = self._read_spec()
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return

        prepared, errors = self._prepare_visible()

        if not prepared:
            self._draw_placeholder()
            if errors:
                self._set_status("; ".join(errors)[:160], error=True)
            return

        try:
            samples = plotter.sample_all(prepared, spec)

            if not spec.log_y and plotter.suggests_log_scale(samples):
                signature = self._render_signature(prepared, spec)
                if signature != self._log_prompt_signature:
                    self._log_prompt_signature = signature
                    accepted = messagebox.askyesno(
                        "对数纵轴",
                        "检测到曲线数值跨越多个数量级\n"
                        "（最大值 / 最小值 > 1,000,000）。\n\n"
                        "是否切换到对数纵轴？",
                        parent=self.root,
                    )
                    if accepted:
                        self.log_y_var.set(True)
                        spec.log_y = True

            ax = plotter.render_figure(self.figure, samples, spec)
            if keep_intersections and self._intersections:
                intersections.annotate_axes(ax, self._intersections)
            if keep_query and self._query_result is not None and self._query_result.points:
                coords.annotate_query(ax, self._query_result)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"绘制失败：{exc}", error=True)
            return

        self.canvas.draw_idle()

        if errors:
            self._set_status("部分曲线绘制失败：" + "; ".join(errors)[:120], error=True)
        else:
            suffix = "（对数纵轴）" if spec.log_y else ""
            self._set_status(f"✓ 已绘制 {len(prepared)} 条曲线{suffix}", kind="success")

    def _render_signature(self, prepared: list[plotter.PlotCurve], spec: PlotSpec) -> tuple:
        return (
            tuple((curve.mode, curve.label) for curve in prepared),
            round(spec.xmin, 9),
            round(spec.xmax, 9),
            round(spec.tmin, 9),
            round(spec.tmax, 9),
            spec.samples,
            spec.ymin,
            spec.ymax,
        )

    def _draw_placeholder(self) -> None:
        self._intersections = []
        self._query_result = None
        self.figure.clear()
        self.figure.patch.set_facecolor(LIGHT.card)
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(LIGHT.card)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)

        ax.text(
            0.5,
            0.56,
            "输入表达式，点击「绘制」",
            transform=ax.transAxes,
            ha="center",
            va="center",
            color=LIGHT.text,
            fontsize=18,
            fontweight=600,
        )
        ax.text(
            0.5,
            0.46,
            "例如  sin(x)/x      2x^2 - 3      \\frac{\\sin x}{x}",
            transform=ax.transAxes,
            ha="center",
            va="center",
            color=LIGHT.text_tertiary,
            fontsize=12,
        )
        self.canvas.draw_idle()
        self._set_status("准备就绪", kind="neutral")

    # ------------------------------------------------------------------ #
    # 工具栏
    # ------------------------------------------------------------------ #

    def _tool_zoom(self) -> None:
        self.toolbar.zoom()
        self._tool_mode = "zoom" if "zoom" in getattr(self.toolbar, "mode", "") else None
        self._sync_tool_buttons()

    def _tool_pan(self) -> None:
        self.toolbar.pan()
        self._tool_mode = "pan" if "pan" in getattr(self.toolbar, "mode", "") else None
        self._sync_tool_buttons()

    def _tool_home(self) -> None:
        self.toolbar.home()
        self._tool_mode = None
        self._sync_tool_buttons()

    def _tool_save(self) -> None:
        self.toolbar.save_figure()

    def _sync_tool_buttons(self) -> None:
        for mode, button in (("zoom", self.zoom_button), ("pan", self.pan_button)):
            button.set_variant("primary" if self._tool_mode == mode else "secondary")

    # ------------------------------------------------------------------ #
    # 状态
    # ------------------------------------------------------------------ #

    def _set_status(self, message: str, error: bool = False, kind: str | None = None) -> None:
        if kind is None:
            kind = "error" if error else "success"
        self.status_pill.set(message, kind)


def main() -> None:
    root = tk.Tk()
    MathPrinterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
