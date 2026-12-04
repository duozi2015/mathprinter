"""采样与 Matplotlib 渲染（纯计算，不依赖 tkinter）。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from .model import LIGHT_THEME, PlotSpec, PlotTheme

__all__ = [
    "PlotCurve",
    "Sample",
    "sample_all",
    "break_discontinuities",
    "auto_ylim",
    "auto_log_ylim",
    "suggests_log_scale",
    "render_figure",
]

LOG_RATIO_THRESHOLD = 1e6


@dataclass
class PlotCurve:
    """已解析、可直接求值的曲线。"""

    label: str
    color: str
    fn: Callable[[np.ndarray], np.ndarray]
    mode: str = "cartesian"
    second: Callable[[np.ndarray], np.ndarray] | None = None
    derivative: Callable[[np.ndarray], np.ndarray] | None = None
    show_derivative: bool = False


@dataclass
class Sample:
    """一条待绘制的数据序列。"""

    x: np.ndarray
    y: np.ndarray
    label: str
    color: str
    dashed: bool = False
    mode: str = "cartesian"


def sample_all(curves: list[PlotCurve], spec: PlotSpec) -> list[Sample]:
    """按模式生成所有曲线的采样数据。"""
    samples: list[Sample] = []
    count = max(2, int(spec.samples))

    for curve in curves:
        if curve.mode == "cartesian":
            x = np.linspace(spec.xmin, spec.xmax, count)
            y = break_discontinuities(_evaluate(curve.fn, x))
            samples.append(Sample(x=x, y=y, label=curve.label, color=curve.color))

            if curve.show_derivative and curve.derivative is not None:
                dy = break_discontinuities(_evaluate(curve.derivative, x))
                samples.append(
                    Sample(
                        x=x,
                        y=dy,
                        label=f"{curve.label} 的导数",
                        color=curve.color,
                        dashed=True,
                    )
                )

        elif curve.mode == "polar":
            theta = np.linspace(spec.tmin, spec.tmax, count)
            radius = _evaluate(curve.fn, theta)
            samples.append(
                Sample(
                    x=radius * np.cos(theta),
                    y=radius * np.sin(theta),
                    label=curve.label,
                    color=curve.color,
                    mode="polar",
                )
            )

        elif curve.mode == "parametric":
            if curve.second is None:
                raise ValueError("参数方程需要 x(t) 和 y(t) 两个表达式")
            t = np.linspace(spec.tmin, spec.tmax, count)
            samples.append(
                Sample(
                    x=_evaluate(curve.fn, t),
                    y=_evaluate(curve.second, t),
                    label=curve.label,
                    color=curve.color,
                    mode="parametric",
                )
            )

        else:
            raise ValueError(f"未知绘图模式：{curve.mode}")

    return samples


def _evaluate(fn: Callable[[np.ndarray], np.ndarray], values: np.ndarray) -> np.ndarray:
    result = np.asarray(fn(values), dtype=float)
    if result.shape != values.shape:
        try:
            result = np.broadcast_to(result, values.shape).astype(float)
        except ValueError as exc:
            raise ValueError("表达式的求值结果与采样点数量不一致") from exc
    return result


def break_discontinuities(y: np.ndarray) -> np.ndarray:
    """在纵向跳变处插入 NaN，避免 tan/1/x 的渐近线被画成竖线。"""
    values = np.asarray(y, dtype=float).copy()
    finite = np.isfinite(values)
    if finite.sum() < 2:
        return values

    data = values[finite]
    low, high = np.percentile(data, [2, 98])
    span = high - low
    if not np.isfinite(span) or span <= 0:
        span = max(abs(float(high)), 1.0)

    diffs = np.diff(values)
    jumps = np.isfinite(diffs) & (np.abs(diffs) > 0.5 * span)
    values[1:][jumps] = np.nan
    return values


def auto_ylim(samples: list[Sample]) -> tuple[float, float]:
    """用分位数确定纵轴范围，避免渐近线把图压扁。"""
    values = _finite_values(samples)
    if values.size == 0:
        return (-1.0, 1.0)

    low, high = np.percentile(values, [2, 98])
    low = float(low)
    high = float(high)
    if not np.isfinite(low) or not np.isfinite(high):
        return (-1.0, 1.0)
    if high - low < 1e-9:
        center = float(np.median(values))
        padding = max(1.0, abs(center) * 0.1)
        low, high = center - padding, center + padding
    padding = 0.12 * (high - low)
    low -= padding
    high += padding
    # 全正/全负数据不把坐标轴扩到无意义的另一侧
    if np.all(values >= 0):
        low = max(0.0, low)
    if np.all(values <= 0):
        high = min(0.0, high)
    return (low, high)


def _finite_values(samples: list[Sample]) -> np.ndarray:
    chunks = []
    for sample in samples:
        values = np.asarray(sample.y, dtype=float)
        values = values[np.isfinite(values)]
        if values.size:
            chunks.append(values)
    if not chunks:
        return np.empty(0, dtype=float)
    return np.concatenate(chunks)


def suggests_log_scale(samples: list[Sample], threshold: float = LOG_RATIO_THRESHOLD) -> bool:
    """数据全部为正、且最大/最小跨越多个数量级时，建议使用对数纵轴。"""
    values = _finite_values(samples)
    if values.size == 0 or np.any(values <= 0):
        return False
    return float(values.max()) / float(values.min()) > threshold


def auto_log_ylim(
    samples: list[Sample],
    low_percentile: float = 5,
    high_percentile: float = 95,
) -> tuple[float, float] | None:
    """用 log10 的分位数确定对数纵轴范围。"""
    values = _finite_values(samples)
    values = values[values > 0]
    if values.size == 0:
        return None

    logs = np.log10(values)
    low, high = np.percentile(logs, [low_percentile, high_percentile])
    low = float(low)
    high = float(high)
    if not np.isfinite(low) or not np.isfinite(high):
        return None
    if high - low < 1e-9:  # 常数函数：上下各扩展半个数量级
        low -= 0.5
        high += 0.5
    return (10.0**low, 10.0**high)


def render_figure(
    fig: Figure,
    samples: list[Sample],
    spec: PlotSpec,
    theme: PlotTheme = LIGHT_THEME,
) -> "Axes":
    """清空并重绘 Figure，返回新建的 Axes。"""
    fig.clear()
    fig.patch.set_facecolor(theme.fig_bg)
    fig.subplots_adjust(left=0.09, right=0.97, top=0.88, bottom=0.11)

    ax = fig.add_subplot(111)
    _style_axes(ax, theme)
    if spec.log_y:
        ax.set_yscale("log")

    for sample in samples:
        y = _mask_non_positive(sample.y) if spec.log_y else sample.y
        ax.plot(
            sample.x,
            y,
            color=sample.color,
            linewidth=2.2,
            linestyle="--" if sample.dashed else "-",
            alpha=0.55 if sample.dashed else 1.0,
            label=sample.label or None,
            zorder=2 if sample.dashed else 3,
        )

    if samples:
        _apply_limits(ax, samples, spec)
    else:
        ax.set_xlim(spec.xmin, spec.xmax)
        if spec.log_y:
            ax.set_ylim(1.0, 10.0)
        else:
            ax.set_ylim(-1.0, 1.0)

    if spec.log_y:
        ax.grid(True, which="minor", color=theme.grid, linewidth=0.6, alpha=0.3)
    else:
        _use_explicit_scientific_ticks(ax)

    _style_spines(ax, theme)

    labelled = [line for line in ax.lines if line.get_label() and not line.get_label().startswith("_")]
    if labelled:
        ax.legend(
            loc="best",
            facecolor=theme.legend_bg,
            edgecolor=theme.border,
            framealpha=0.95,
            fontsize=10,
            labelcolor=theme.text,
            fancybox=True,
            borderpad=0.6,
            labelspacing=0.5,
            handlelength=1.8,
        )

    if spec.title:
        ax.set_title(spec.title, color=theme.text, fontsize=14, pad=14, fontweight=600)
    ax.set_xlabel("x", color=theme.muted, fontsize=10, labelpad=6)
    ax.set_ylabel("y", color=theme.muted, fontsize=10, labelpad=6)
    return ax


def _apply_limits(ax, samples: list[Sample], spec: PlotSpec) -> None:
    non_cartesian = any(sample.mode != "cartesian" for sample in samples)
    if non_cartesian:
        xs = np.concatenate([sample.x[np.isfinite(sample.x)] for sample in samples])
        if xs.size:
            low, high = float(np.min(xs)), float(np.max(xs))
        else:
            low, high = -1.0, 1.0
        if high - low < 1e-9:
            low, high = low - 1.0, high + 1.0
        padding = 0.05 * (high - low)
        ax.set_xlim(low - padding, high + padding)
    else:
        ax.set_xlim(spec.xmin, spec.xmax)

    if spec.ymin is not None and spec.ymax is not None:
        if spec.log_y and (spec.ymin <= 0 or spec.ymax <= 0):
            raise ValueError("对数纵轴要求 y 范围为正数")
        ax.set_ylim(spec.ymin, spec.ymax)
    elif spec.log_y:
        limits = auto_log_ylim(samples)
        ax.set_ylim(*(limits if limits is not None else (1.0, 10.0)))
    else:
        ax.set_ylim(*auto_ylim(samples))


def _mask_non_positive(values) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    return np.where(array > 0, array, np.nan)


def _use_explicit_scientific_ticks(ax) -> None:
    """数量级很大/很小时直接写 1.5e24，避免刻度旁的 1e25 偏移量被忽略。"""
    for axis in (ax.xaxis, ax.yaxis):
        low, high = axis.get_view_interval()
        magnitude = max(abs(low), abs(high))
        if magnitude >= 1e4 or 0 < magnitude < 1e-3:
            axis.set_major_formatter(FuncFormatter(_format_scientific_tick))
            axis.get_offset_text().set_visible(False)


def _format_scientific_tick(value: float, _position=None) -> str:
    if value == 0:
        return "0"
    mantissa, exponent = f"{value:.2e}".split("e")
    mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}e{int(exponent)}"


def _style_axes(ax, theme: PlotTheme) -> None:
    ax.set_facecolor(theme.axes_bg)
    ax.set_axisbelow(True)
    ax.grid(True, color=theme.grid, linewidth=0.8, linestyle="-", alpha=0.9)
    ax.tick_params(colors=theme.muted, labelsize=9, length=0, pad=7)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=9))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=8))
    for spine in ax.spines.values():
        spine.set_color(theme.border)
        spine.set_linewidth(1.0)


def _style_spines(ax, theme: PlotTheme) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    x_low, x_high = ax.get_xlim()
    y_low, y_high = ax.get_ylim()
    if x_low < 0 < x_high:
        ax.spines["left"].set_position(("data", 0))
    if y_low < 0 < y_high:
        ax.spines["bottom"].set_position(("data", 0))
    ax.spines["left"].set_color(theme.border)
    ax.spines["bottom"].set_color(theme.border)
