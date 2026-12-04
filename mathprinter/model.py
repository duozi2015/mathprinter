"""数据结构与主题配色。"""

from __future__ import annotations

from dataclasses import dataclass, field


# 亮色背景下辨识度较高的 8 色（Apple 系统色系）
LIGHT_PALETTE = [
    "#0071E3",
    "#FF3B30",
    "#248A3D",
    "#FF9500",
    "#AF52DE",
    "#0096C7",
    "#FF2D55",
    "#5856D6",
]

# 深色背景下辨识度较高的 8 色
DARK_PALETTE = [
    "#f38ba8",
    "#89b4fa",
    "#a6e3a1",
    "#f9e2af",
    "#cba6f7",
    "#94e2d5",
    "#fab387",
    "#b4befe",
]

PALETTE = LIGHT_PALETTE

MODE_LABELS = {
    "cartesian": "直角坐标 y=f(x)",
    "parametric": "参数方程 x(t), y(t)",
    "polar": "极坐标 r(θ)",
}

MODE_VARIABLES = {
    "cartesian": "x",
    "parametric": "t",
    "polar": "theta",
}


@dataclass
class Curve:
    """界面上的一条曲线（尚未解析）。"""

    mode: str = "cartesian"
    expressions: tuple[str, ...] = ()
    color: str = PALETTE[0]
    visible: bool = True
    show_derivative: bool = False
    label: str = ""

    def key(self) -> tuple[str, tuple[str, ...]]:
        return (self.mode, self.expressions)


@dataclass
class PlotSpec:
    """一次绘制的视野与采样参数。"""

    xmin: float = -10.0
    xmax: float = 10.0
    ymin: float | None = None
    ymax: float | None = None
    samples: int = 2000
    tmin: float = 0.0
    tmax: float = 6.283185307179586  # 2π
    title: str = "MathPrinter"
    log_y: bool = False


@dataclass
class PlotTheme:
    fig_bg: str = "#1e1e2e"
    axes_bg: str = "#181825"
    text: str = "#cdd6f4"
    muted: str = "#9399b2"
    grid: str = "#313244"
    border: str = "#45475a"
    accent: str = "#89b4fa"
    legend_bg: str = "#181825"


DARK_THEME = PlotTheme()

# 亮色图表主题：白底、浅灰网格、Apple 蓝强调色
LIGHT_THEME = PlotTheme(
    fig_bg="#FFFFFF",
    axes_bg="#FFFFFF",
    text="#1D1D1F",
    muted="#6E6E73",
    grid="#E5E5EA",
    border="#D2D2D7",
    accent="#0071E3",
    legend_bg="#FFFFFF",
)
