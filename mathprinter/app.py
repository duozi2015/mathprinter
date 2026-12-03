"""tkinter 界面。"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from . import parser, plotter
from .model import (
    DARK_THEME,
    MODE_LABELS,
    MODE_VARIABLES,
    PALETTE,
    Curve,
    PlotSpec,
)

# UI 配色（Catppuccin Mocha 风格）
BG = "#1e1e2e"
PANEL = "#181825"
FIELD = "#11111b"
FG = "#cdd6f4"
MUTED = "#9399b2"
BORDER = "#45475a"
ACCENT = "#89b4fa"
ACCENT_HOVER = "#b4befe"
DANGER = "#f38ba8"
OK = "#a6e3a1"

MODES = list(MODE_LABELS.keys())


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

        apply_matplotlib_fonts()
        self._configure_window()
        self._build_style()
        self._create_variables()
        self._build_ui()
        self._bind_events()
        self._on_mode_change()
        self._refresh_curve_list()
        self._draw_placeholder()

    # ------------------------------------------------------------------ #
    # 初始化
    # ------------------------------------------------------------------ #

    def _configure_window(self) -> None:
        self.root.title("MathPrinter · 数学绘图")
        self.root.geometry("1280x820")
        self.root.minsize(1040, 680)
        self.root.configure(bg=BG)

    def _build_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=BG, foreground=FG, bordercolor=BORDER)
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Helvetica", 10))
        style.configure("Title.TLabel", background=BG, foreground=FG, font=("Helvetica", 13, "bold"))
        style.configure("TButton", padding=(12, 6))
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="#11111b",
            padding=(18, 7),
            font=("Helvetica", 12, "bold"),
            borderwidth=0,
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_HOVER), ("pressed", "#74c7ec")],
        )
        style.configure(
            "TEntry",
            fieldbackground=FIELD,
            foreground=FG,
            insertcolor=FG,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
        )
        style.map("TEntry", fieldbackground=[("disabled", PANEL)])
        style.configure(
            "TCombobox",
            fieldbackground=FIELD,
            background=FIELD,
            foreground=FG,
            arrowcolor=FG,
            bordercolor=BORDER,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", FIELD)],
            foreground=[("readonly", FG)],
            selectbackground=[("readonly", FIELD)],
            selectforeground=[("readonly", FG)],
        )
        style.configure(
            "TSpinbox",
            fieldbackground=FIELD,
            foreground=FG,
            arrowcolor=FG,
            bordercolor=BORDER,
        )
        style.configure("TCheckbutton", background=BG, foreground=FG)
        style.map("TCheckbutton", background=[("active", BG)])
        style.configure("Vertical.TScrollbar", background=BG, troughcolor=PANEL, arrowcolor=MUTED)

        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#11111b")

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

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        self._build_header()

        body = ttk.Frame(self.root, padding=(14, 0, 14, 8))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_side_panel(body)
        self._build_canvas(body)
        self._build_status_bar()

    def _build_header(self) -> None:
        header = ttk.Frame(self.root, padding=(14, 12, 14, 6))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(3, weight=1)

        settings = ttk.Frame(header)
        settings.grid(row=0, column=0, columnspan=4, sticky="ew")
        for column in range(14):
            settings.columnconfigure(column, weight=0)

        ttk.Label(settings, text="模式").grid(row=0, column=0, padx=(0, 6))
        self.mode_combo = ttk.Combobox(
            settings,
            textvariable=self.mode_var,
            values=[MODE_LABELS[key] for key in MODES],
            state="readonly",
            width=20,
        )
        self.mode_combo.grid(row=0, column=1, padx=(0, 18))

        ttk.Label(settings, text="x 范围").grid(row=0, column=2, padx=(0, 6))
        ttk.Entry(settings, textvariable=self.x_min_var, width=7).grid(row=0, column=3)
        ttk.Label(settings, text="~", foreground=MUTED).grid(row=0, column=4, padx=4)
        ttk.Entry(settings, textvariable=self.x_max_var, width=7).grid(row=0, column=5, padx=(0, 18))

        self.trange_frame = ttk.Frame(settings)
        self.trange_frame.grid(row=0, column=6, padx=(0, 18))
        self.trange_label = ttk.Label(self.trange_frame, text="t 范围")
        self.trange_label.grid(row=0, column=0, padx=(0, 6))
        ttk.Entry(self.trange_frame, textvariable=self.t_min_var, width=7).grid(row=0, column=1)
        ttk.Label(self.trange_frame, text="~", foreground=MUTED).grid(row=0, column=2, padx=4)
        ttk.Entry(self.trange_frame, textvariable=self.t_max_var, width=7).grid(row=0, column=3)

        ttk.Label(settings, text="采样").grid(row=0, column=7, padx=(0, 6))
        ttk.Spinbox(
            settings,
            from_=100,
            to=20000,
            increment=100,
            textvariable=self.samples_var,
            width=7,
        ).grid(row=0, column=8, padx=(0, 18))

        self.auto_y_check = ttk.Checkbutton(
            settings,
            text="自动纵轴",
            variable=self.auto_y_var,
            command=self._toggle_y_range,
        )
        self.auto_y_check.grid(row=0, column=9, padx=(0, 6))
        self.y_min_entry = ttk.Entry(settings, textvariable=self.y_min_var, width=7, state="disabled")
        self.y_min_entry.grid(row=0, column=10)
        ttk.Label(settings, text="~", foreground=MUTED).grid(row=0, column=11, padx=4)
        self.y_max_entry = ttk.Entry(settings, textvariable=self.y_max_var, width=7, state="disabled")
        self.y_max_entry.grid(row=0, column=12)

        self.log_y_check = ttk.Checkbutton(
            settings,
            text="对数纵轴",
            variable=self.log_y_var,
            command=self._toggle_log_y,
        )
        self.log_y_check.grid(row=0, column=13, padx=(14, 0))

        inputbar = ttk.Frame(header)
        inputbar.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        inputbar.columnconfigure(1, weight=3)
        inputbar.columnconfigure(3, weight=2)

        self.expr1_label = ttk.Label(inputbar, text="y =", style="Title.TLabel")
        self.expr1_label.grid(row=0, column=0, padx=(0, 8))
        self.expr1_entry = ttk.Entry(
            inputbar, textvariable=self.expr1_var, font=("Menlo", 13), style="TEntry"
        )
        self.expr1_entry.grid(row=0, column=1, sticky="ew")

        self.expr2_label = ttk.Label(inputbar, text="y(t) =", style="Title.TLabel")
        self.expr2_label.grid(row=0, column=2, padx=(14, 8))
        self.expr2_entry = ttk.Entry(
            inputbar, textvariable=self.expr2_var, font=("Menlo", 13), style="TEntry"
        )
        self.expr2_entry.grid(row=0, column=3, sticky="ew")

        self.draw_button = ttk.Button(
            inputbar, text="绘制 ↵", style="Accent.TButton", command=self.on_draw
        )
        self.draw_button.grid(row=0, column=4, padx=(14, 0))

        hint = ttk.Frame(header)
        hint.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        ttk.Label(
            hint,
            text="支持：sin(x)/x    2x^2-3    \\frac{\\sin x}{x}    √x    x²    e^(-x^2)    |x|",
            style="Muted.TLabel",
        ).pack(side="left")
        ttk.Label(
            hint,
            text="回车绘制 · 工具栏可缩放 / 保存 PNG",
            style="Muted.TLabel",
        ).pack(side="right")

    def _build_side_panel(self, body: ttk.Frame) -> None:
        panel = tk.Frame(body, bg=PANEL, width=300)
        panel.grid(row=0, column=0, sticky="nsw", padx=(0, 12))
        panel.grid_propagate(False)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        header = tk.Frame(panel, bg=PANEL)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        tk.Label(
            header, text="曲线列表", bg=PANEL, fg=FG, font=("Helvetica", 13, "bold")
        ).pack(side="left")
        self.count_label = tk.Label(header, text="0 条", bg=PANEL, fg=MUTED, font=("Helvetica", 10))
        self.count_label.pack(side="right")

        self.list_canvas = tk.Canvas(panel, bg=PANEL, highlightthickness=0, width=290)
        self.list_canvas.grid(row=1, column=0, sticky="nsew", padx=(6, 0))
        scrollbar = ttk.Scrollbar(panel, orient="vertical", command=self.list_canvas.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")

        self.list_inner = tk.Frame(self.list_canvas, bg=PANEL)
        self._list_window = self.list_canvas.create_window((0, 0), window=self.list_inner, anchor="nw")
        self.list_canvas.configure(yscrollcommand=scrollbar.set)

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

        footer = tk.Frame(panel, bg=PANEL)
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=10)
        ttk.Button(footer, text="清空全部", command=self.on_clear).pack(fill="x")

    def _build_canvas(self, body: ttk.Frame) -> None:
        container = ttk.Frame(body)
        container.grid(row=0, column=1, sticky="nsew")
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)

        self.figure = Figure(figsize=(7.4, 5.6), dpi=100, facecolor=BG)
        self.canvas = FigureCanvasTkAgg(self.figure, master=container)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

        toolbar_frame = ttk.Frame(container)
        toolbar_frame.grid(row=1, column=0, sticky="ew")
        self.toolbar = NavigationToolbar2Tk(self.canvas, toolbar_frame, pack_toolbar=False)
        self.toolbar.update()
        self.toolbar.pack(side="left", fill="x", expand=True)

    def _build_status_bar(self) -> None:
        bar = ttk.Frame(self.root, padding=(14, 6, 14, 10))
        bar.grid(row=2, column=0, sticky="ew")

        self.summary_label = tk.Label(
            bar, text="", bg=BG, fg=MUTED, anchor="e", font=("Menlo", 10)
        )
        self.summary_label.pack(side="right")

        self.status_label = tk.Label(
            bar, text="准备就绪", bg=BG, fg=MUTED, anchor="w", font=("Helvetica", 11)
        )
        self.status_label.pack(side="left")

    def _bind_events(self) -> None:
        self.root.bind("<Return>", lambda _event: self.on_draw())
        self.root.bind("<F5>", lambda _event: self.on_draw())
        self.mode_combo.bind("<<ComboboxSelected>>", lambda _event: self._on_mode_change())

    def _bind_mousewheel(self, active: bool) -> None:
        if active:
            self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        else:
            self.root.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        self.list_canvas.yview_scroll(int(-event.delta), "units")

    # ------------------------------------------------------------------ #
    # 模式与控件状态
    # ------------------------------------------------------------------ #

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
            self.expr2_entry.grid()
            self.expr1_entry.grid_configure(columnspan=1)
            self.trange_label.configure(text="t 范围")
            self.trange_frame.grid()
        elif mode == "polar":
            self.expr1_label.configure(text="r(θ) =")
            self.expr2_label.grid_remove()
            self.expr2_entry.grid_remove()
            self.expr1_entry.grid_configure(columnspan=3)
            self.trange_label.configure(text="θ 范围")
            self.trange_frame.grid()
        else:
            self.expr1_label.configure(text="y =")
            self.expr2_label.grid_remove()
            self.expr2_entry.grid_remove()
            self.expr1_entry.grid_configure(columnspan=3)
            self.trange_frame.grid_remove()

        if mode == "cartesian":
            self.x_min_var.set("-10")
            self.x_max_var.set("10")
        else:
            self.t_min_var.set("0")
            self.t_max_var.set(f"{2 * np.pi:.4f}")
        self.expr1_entry.focus_set()

    def _toggle_y_range(self) -> None:
        state = "disabled" if self.auto_y_var.get() else "normal"
        self.y_min_entry.configure(state=state)
        self.y_max_entry.configure(state=state)
        self._render()

    def _toggle_log_y(self) -> None:
        self._render()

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
                bg=PANEL,
                fg=MUTED,
                justify="left",
                anchor="w",
                font=("Helvetica", 11),
            ).pack(fill="x", padx=12, pady=16)
            return

        for index, curve in enumerate(self.curves):
            self._build_curve_row(index, curve)

    def _build_curve_row(self, index: int, curve: Curve) -> None:
        row = tk.Frame(self.list_inner, bg=PANEL)
        row.pack(fill="x", padx=8, pady=2)

        visible_var = tk.BooleanVar(value=curve.visible)
        tk.Checkbutton(
            row,
            variable=visible_var,
            command=lambda c=curve, v=visible_var: self._toggle_visible(c, v),
            bg=PANEL,
            activebackground=PANEL,
            selectcolor=FIELD,
            highlightthickness=0,
            bd=0,
        ).pack(side="left")

        swatch = tk.Frame(row, bg=curve.color, width=12, height=12)
        swatch.pack(side="left", padx=(0, 6))
        swatch.pack_propagate(False)

        text = curve.label if len(curve.label) <= 22 else curve.label[:21] + "…"
        label = tk.Label(
            row,
            text=text,
            bg=PANEL,
            fg=FG if curve.visible else MUTED,
            anchor="w",
            font=("Menlo", 10),
        )
        label.pack(side="left", fill="x", expand=True)
        label.bind("<Button-1>", lambda _event, c=curve: self._edit_curve(c))

        if curve.mode == "cartesian":
            derivative_var = tk.BooleanVar(value=curve.show_derivative)
            tk.Checkbutton(
                row,
                text="f′",
                variable=derivative_var,
                command=lambda c=curve, v=derivative_var: self._toggle_derivative(c, v),
                bg=PANEL,
                activebackground=PANEL,
                selectcolor=FIELD,
                fg=MUTED,
                activeforeground=FG,
                highlightthickness=0,
                bd=0,
                font=("Helvetica", 9),
            ).pack(side="left")

        tk.Button(
            row,
            text="✎",
            command=lambda c=curve: self._edit_curve(c),
            bg=PANEL,
            fg=MUTED,
            activebackground=BORDER,
            activeforeground=FG,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=("Helvetica", 11),
        ).pack(side="left", padx=(6, 0))

        tk.Button(
            row,
            text="✕",
            command=lambda c=curve: self._delete_curve(c),
            bg=PANEL,
            fg=DANGER,
            activebackground=BORDER,
            activeforeground=FG,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=("Helvetica", 11),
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
        self._set_status("已清空曲线列表", error=False)

    # ------------------------------------------------------------------ #
    # 绘制
    # ------------------------------------------------------------------ #

    def on_draw(self) -> None:
        self._set_status("正在解析表达式…", error=False)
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

    def _render(self) -> None:
        if not self.curves:
            self._draw_placeholder()
            return

        try:
            spec = self._read_spec()
        except ValueError as exc:
            self._set_status(str(exc), error=True)
            return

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

            plotter.render_figure(self.figure, samples, spec)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"绘制失败：{exc}", error=True)
            return

        self.canvas.draw_idle()

        if errors:
            self._set_status("部分曲线绘制失败：" + "; ".join(errors)[:120], error=True)
        else:
            suffix = "（对数纵轴）" if spec.log_y else ""
            self._set_status(f"✓ 已绘制 {len(prepared)} 条曲线{suffix}", error=False)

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
        self.figure.clear()
        self.figure.patch.set_facecolor(BG)
        ax = self.figure.add_subplot(111)
        ax.set_facecolor(PANEL)
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)

        ax.text(
            0.5,
            0.54,
            "输入表达式，点击「绘制」",
            transform=ax.transAxes,
            ha="center",
            va="center",
            color=FG,
            fontsize=18,
            fontweight=600,
        )
        ax.text(
            0.5,
            0.44,
            "例如  sin(x)/x      2x^2 - 3      \\frac{\\sin x}{x}",
            transform=ax.transAxes,
            ha="center",
            va="center",
            color=MUTED,
            fontsize=12,
        )
        self.canvas.draw_idle()
        self._set_status("准备就绪", error=False)

    def _set_status(self, message: str, error: bool = False) -> None:
        self.status_label.configure(text=message, fg=DANGER if error else OK)


def main() -> None:
    root = tk.Tk()
    MathPrinterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
