"""生成示例图，用于验证渲染效果（不启动 GUI）。

运行：.venv/bin/python examples/preview.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mathprinter import parser, plotter  # noqa: E402
from mathprinter.app import apply_matplotlib_fonts  # noqa: E402
from mathprinter.model import PlotSpec  # noqa: E402

OUT = Path(__file__).resolve().parent


def curve(text: str, color: str, label: str | None = None, derivative: bool = False):
    expr = parser.parse_expression(text, "x")
    return plotter.PlotCurve(
        label=label or text,
        color=color,
        fn=parser.build_function(expr, "x"),
        derivative=parser.build_function(parser.differentiate(expr, "x"), "x") if derivative else None,
        show_derivative=derivative,
    )


def polar(text: str, color: str, label: str | None = None):
    expr = parser.parse_expression(text, "theta")
    return plotter.PlotCurve(
        label=label or f"r={text}",
        color=color,
        fn=parser.build_function(expr, "theta"),
        mode="polar",
    )


def parametric(x_text: str, y_text: str, color: str):
    return plotter.PlotCurve(
        label=f"x={x_text}, y={y_text}",
        color=color,
        fn=parser.build_function(parser.parse_expression(x_text, "t"), "t"),
        second=parser.build_function(parser.parse_expression(y_text, "t"), "t"),
        mode="parametric",
    )


def save(name: str, curves, spec: PlotSpec) -> None:
    fig = Figure(figsize=(8.2, 5.6), dpi=120)
    FigureCanvasAgg(fig)
    samples = plotter.sample_all(curves, spec)
    plotter.render_figure(fig, samples, spec)
    path = OUT / name
    fig.savefig(path, facecolor=fig.get_facecolor())
    print("saved", path.name)


def main() -> None:
    apply_matplotlib_fonts()

    save(
        "01_cartesian.png",
        [
            curve(r"\frac{\sin x}{x}", "#f38ba8", "sin(x)/x"),
            curve("x^2/20 - 2", "#89b4fa", "x²/20 − 2", derivative=True),
        ],
        PlotSpec(xmin=-15, xmax=15, samples=3000, title="直角坐标 · 多曲线与导数"),
    )

    save(
        "02_discontinuities.png",
        [
            curve("tan(x)", "#f9e2af", "tan(x)"),
            curve("1/x", "#a6e3a1", "1/x"),
        ],
        PlotSpec(xmin=-6.28, xmax=6.28, ymin=-8, ymax=8, samples=4000, title="渐近线断点处理"),
    )

    save(
        "03_polar.png",
        [polar("1 + cos(theta)", "#cba6f7", "r = 1 + cos θ")],
        PlotSpec(tmin=0, tmax=2 * np.pi, samples=2000, title="极坐标 · 心形线"),
    )

    save(
        "04_parametric.png",
        [parametric("sin(3*t)", "sin(4*t)", "#94e2d5")],
        PlotSpec(tmin=0, tmax=2 * np.pi, samples=3000, title="参数方程 · 李萨如图形"),
    )

    save(
        "05_latex_unicode.png",
        [
            curve(r"e^{-x^2}", "#fab387", "e^(−x²)"),
            curve("√x", "#b4befe", "√x"),
        ],
        PlotSpec(xmin=-3, xmax=6, samples=2000, title="LaTeX / Unicode 输入"),
    )

    save(
        "06_extreme_log.png",
        [curve(r"e^{e^{e^{x}}}", "#f38ba8", "e^(e^(e^x))")],
        PlotSpec(
            xmin=-10,
            xmax=10,
            samples=4000,
            log_y=True,
            title="数量级跨度 > 1e6 · 对数纵轴",
        ),
    )

    save(
        "07_linear_ticks.png",
        [curve(r"e^{e^{e^{x}}}", "#f38ba8", "e^(e^(e^x))")],
        PlotSpec(
            xmin=-10,
            xmax=10,
            samples=4000,
            title="线性纵轴 · 刻度显式显示数量级",
        ),
    )


if __name__ == "__main__":
    main()
