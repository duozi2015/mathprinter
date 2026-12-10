"""按 x / y 坐标查询可见曲线上的对应点。

与交点检测不同，这里只需要一条曲线：

- 输入 ``x = a``：直角坐标直接求 ``(a, f(a))``；参数方程 / 极坐标在参数
  区间内解 ``x(t) = a``，再取对应的 ``y``。
- 输入 ``y = b``：直角坐标在 x 区间内解 ``f(x) = b``；参数方程 / 极坐标
  在参数区间内解 ``y(t) = b``，再取对应的 ``x``。

求根采用“采样找变号 + 二分精修”，并额外用黄金分割捕捉相切解（例如
``y=x^2`` 与 ``y=0`` 在 ``x=0`` 处的切点）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np
from matplotlib.axes import Axes

from . import parser, plotter
from .intersections import MAX_LABELS, format_point
from .model import LIGHT_THEME, PlotSpec, PlotTheme

__all__ = [
    "QueryPoint",
    "QueryResult",
    "parse_coordinate",
    "find_points",
    "annotate_query",
    "MAX_QUERY_POINTS",
]

MAX_QUERY_POINTS = 32
_MAX_ROOTS_PER_CURVE = 256
_SAMPLE_CAP = 8000
_SAMPLE_FLOOR = 3000
_DEDUPE_RTOL = 1e-6
_ROOT_RTOL = 1e-9
_RESIDUAL_RTOL = 1e-6


@dataclass(frozen=True)
class QueryPoint:
    """一条可见曲线上与查询坐标对应的点。"""

    x: float
    y: float
    curve: int = 0
    label: str = ""
    color: str = LIGHT_THEME.accent


@dataclass
class QueryResult:
    """坐标查询结果。"""

    axis: str
    value: float
    points: list[QueryPoint] = field(default_factory=list)
    total: int = 0
    truncated: bool = False
    note: str = ""


# --------------------------------------------------------------------------- #
# 输入解析
# --------------------------------------------------------------------------- #


def parse_coordinate(text: str) -> float:
    """把用户输入解析成实数，支持 ``pi/2``、``sqrt(3)``、``1/2`` 等写法。"""
    expr = parser.parse_expression(text, "x")
    if expr.free_symbols:
        raise parser.ExpressionError("坐标必须是具体数字，例如 2、pi/2、sqrt(3)")
    if expr.is_real is False:
        raise parser.ExpressionError("坐标必须是实数")
    try:
        value = float(expr.evalf())
    except (TypeError, ValueError, OverflowError) as exc:
        raise parser.ExpressionError("坐标不是有效数字") from exc
    if not math.isfinite(value):
        raise parser.ExpressionError("坐标超出可表示范围")
    return value


# --------------------------------------------------------------------------- #
# 公共入口
# --------------------------------------------------------------------------- #


def find_points(
    curves: list[plotter.PlotCurve],
    spec: PlotSpec,
    axis: str,
    value: float,
    *,
    max_points: int = MAX_QUERY_POINTS,
) -> QueryResult:
    """在若干可见曲线上查找 x 或 y 坐标等于 ``value`` 的点。"""
    axis = str(axis).lower()
    if axis not in {"x", "y"}:
        raise ValueError("坐标轴只能是 x 或 y")

    result = QueryResult(axis=axis, value=float(value))
    if not math.isfinite(value):
        result.note = "坐标必须是有限数字"
        return result
    if not curves:
        result.note = "至少需要一条可见曲线"
        return result

    points: list[QueryPoint] = []
    notes: list[str] = []
    hidden_log = 0

    for index, curve in enumerate(curves):
        # 直角坐标的 x 查询不需要求根，直接代入即可。
        if curve.mode == "cartesian" and axis == "x":
            if not (spec.xmin - 1e-9 <= value <= spec.xmax + 1e-9):
                notes.append("x 不在当前视野内")
                continue
            y = _eval_scalar(curve.fn, value)
            if not math.isfinite(y):
                continue
            if spec.log_y and y <= 0:
                hidden_log += 1
                continue
            points.append(QueryPoint(value, y, index, curve.label, curve.color))
            continue

        roots, note = _component_roots(curve, spec, axis, value)
        if note:
            notes.append(note)
        for parameter in roots:
            point = _point_for_parameter(curve, axis, value, parameter)
            if point is None:
                continue
            if spec.log_y and point[1] <= 0:
                hidden_log += 1
                continue
            points.append(QueryPoint(point[0], point[1], index, curve.label, curve.color))

    if hidden_log:
        notes.append("部分点位于对数纵轴 y ≤ 0 区域，已隐藏")

    points = _dedupe_points(points, spec)
    result.total = len(points)
    result.truncated = result.total > max_points
    if result.truncated:
        points = points[:max_points]
    result.points = points
    result.note = "；".join(dict.fromkeys(note for note in notes if note))
    return result


# --------------------------------------------------------------------------- #
# 曲线分量与求根
# --------------------------------------------------------------------------- #


def _domain(curve: plotter.PlotCurve, spec: PlotSpec) -> tuple[float, float]:
    if curve.mode == "cartesian":
        return (spec.xmin, spec.xmax)
    return (spec.tmin, spec.tmax)


def _sample_count(spec: PlotSpec) -> int:
    return max(_SAMPLE_FLOOR, min(_SAMPLE_CAP, int(spec.samples)))


def _component_values(
    curve: plotter.PlotCurve,
    axis: str,
    parameters: np.ndarray,
) -> np.ndarray:
    """返回曲线上由参数决定的 x 或 y 分量。"""
    parameters = np.asarray(parameters, dtype=float)
    if axis == "x":
        if curve.mode == "polar":
            radius = _values(curve.fn, parameters)
            return radius * np.cos(parameters)
        return _values(curve.fn, parameters)

    if curve.mode == "cartesian":
        return _values(curve.fn, parameters)
    if curve.mode == "parametric":
        if curve.second is None:
            return np.full(parameters.shape, np.nan)
        return _values(curve.second, parameters)
    # polar: y = r(θ)·sin(θ)
    radius = _values(curve.fn, parameters)
    return radius * np.sin(parameters)


def _values(fn, parameters: np.ndarray) -> np.ndarray:
    shape = np.shape(parameters)
    try:
        result = np.asarray(fn(parameters), dtype=float)
    except Exception:  # noqa: BLE001 - 单条曲线求值失败视为无效
        return np.full(shape, np.nan)
    if result.shape != shape:
        try:
            result = np.broadcast_to(result, shape).astype(float)
        except ValueError:
            return np.full(shape, np.nan)
    result = np.array(result, dtype=float, copy=True)
    result[~np.isfinite(result)] = np.nan
    return result


def _eval_scalar(fn, value: float) -> float:
    result = _values(fn, np.asarray([value], dtype=float))
    return float(result[0]) if result.size else math.nan


def _eval_component(curve: plotter.PlotCurve, axis: str, parameter: float) -> float:
    result = _component_values(curve, axis, np.asarray([parameter], dtype=float))
    return float(result[0]) if result.size else math.nan


def _component_roots(
    curve: plotter.PlotCurve,
    spec: PlotSpec,
    axis: str,
    target: float,
) -> tuple[list[float], str]:
    low, high = _domain(curve, spec)
    count = _sample_count(spec)
    parameters = np.linspace(low, high, count)
    values = _component_values(curve, axis, parameters)
    difference = values - target

    finite = np.isfinite(difference)
    if finite.sum() < 2:
        return [], "曲线在查询范围内没有有效值"

    scale = max(1.0, abs(target), float(np.nanmax(np.abs(values[finite]))))
    zero_tolerance = _ROOT_RTOL * scale
    residual_tolerance = _RESIDUAL_RTOL * scale

    # 整条曲线都落在查询坐标上时，有无穷多个点。
    if float(np.mean(np.abs(difference[finite]) <= zero_tolerance)) > 0.9:
        return [], "曲线与查询坐标重合（无穷多个点）"

    roots: list[float] = []
    capped = False

    # 1) 采样点正好落在解上。
    hits = np.nonzero(finite & (np.abs(difference) <= zero_tolerance))[0]
    if hits.size > _MAX_ROOTS_PER_CURVE:
        hits = hits[:_MAX_ROOTS_PER_CURVE]
        capped = True
    roots.extend(float(parameters[index]) for index in hits)

    # 2) 穿越型解：相邻采样点的符号不同。
    left = difference[:-1]
    right = difference[1:]
    both = np.isfinite(left) & np.isfinite(right)
    crossing = both & (left * right < 0)
    for index in np.nonzero(crossing)[0]:
        if len(roots) >= _MAX_ROOTS_PER_CURVE:
            capped = True
            break
        root = _bisect_component(
            curve,
            axis,
            target,
            float(parameters[index]),
            float(parameters[index + 1]),
            residual_tolerance,
        )
        if root is not None:
            roots.append(root)

    # 3) 相切型解：|component-target| 在内部达到接近 0 的局部极小值。
    absolute = np.abs(difference)
    for index in range(1, len(difference) - 1):
        if len(roots) >= _MAX_ROOTS_PER_CURVE:
            capped = True
            break
        if not (finite[index - 1] and finite[index] and finite[index + 1]):
            continue
        before = absolute[index - 1]
        current = absolute[index]
        after = absolute[index + 1]
        if not (np.isfinite(before) and np.isfinite(current) and np.isfinite(after)):
            continue
        if current > before or current > after:
            continue
        neighbour = max(before, after)
        if current > 0.5 * max(neighbour, zero_tolerance):
            continue

        root = _golden_component(
            curve,
            axis,
            target,
            float(parameters[index - 1]),
            float(parameters[index + 1]),
        )
        if root is None:
            continue
        residual = abs(_eval_component(curve, axis, root) - target)
        if math.isfinite(residual) and residual <= residual_tolerance:
            roots.append(root)

    return _dedupe_roots(roots, low, high), (
        "解过多，只保留前 256 个" if capped else ""
    )


def _bisect_component(
    curve: plotter.PlotCurve,
    axis: str,
    target: float,
    low: float,
    high: float,
    residual_tolerance: float,
) -> float | None:
    f_low = _eval_component(curve, axis, low) - target
    f_high = _eval_component(curve, axis, high) - target
    if not (math.isfinite(f_low) and math.isfinite(f_high)):
        return None
    if f_low == 0:
        return low
    if f_high == 0:
        return high
    if f_low * f_high > 0:
        return None

    for _ in range(80):
        middle = 0.5 * (low + high)
        f_middle = _eval_component(curve, axis, middle) - target
        if not math.isfinite(f_middle):
            return None
        if abs(f_middle) <= residual_tolerance * 1e-3:
            break
        if f_low * f_middle <= 0:
            high = middle
            f_high = f_middle
        else:
            low = middle
            f_low = f_middle
        if high - low <= 1e-13 * max(1.0, abs(low), abs(high)):
            break

    root = 0.5 * (low + high)
    residual = abs(_eval_component(curve, axis, root) - target)
    if not math.isfinite(residual) or residual > residual_tolerance:
        return None
    return root


def _golden_component(
    curve: plotter.PlotCurve,
    axis: str,
    target: float,
    low: float,
    high: float,
    iterations: int = 60,
) -> float | None:
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return None

    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    a, b = low, high
    c = b - ratio * (b - a)
    d = a + ratio * (b - a)
    f_c = abs(_eval_component(curve, axis, c) - target)
    f_d = abs(_eval_component(curve, axis, d) - target)
    if not (math.isfinite(f_c) and math.isfinite(f_d)):
        return None

    for _ in range(iterations):
        if f_c < f_d:
            b, d, f_d = d, c, f_c
            c = b - ratio * (b - a)
            f_c = abs(_eval_component(curve, axis, c) - target)
        else:
            a, c, f_c = c, d, f_d
            d = a + ratio * (b - a)
            f_d = abs(_eval_component(curve, axis, d) - target)
        if not (math.isfinite(f_c) and math.isfinite(f_d)):
            return None

    return 0.5 * (a + b)


def _point_for_parameter(
    curve: plotter.PlotCurve,
    axis: str,
    value: float,
    parameter: float,
) -> tuple[float, float] | None:
    if curve.mode == "cartesian":
        if axis == "x":
            y = _eval_scalar(curve.fn, value)
            return (value, _clean(y)) if math.isfinite(y) else None
        return (_clean(parameter), value)

    if curve.mode == "parametric":
        if curve.second is None:
            return None
        if axis == "x":
            y = _eval_scalar(curve.second, parameter)
            return (value, _clean(y)) if math.isfinite(y) else None
        x = _eval_scalar(curve.fn, parameter)
        return (_clean(x), value) if math.isfinite(x) else None

    if curve.mode == "polar":
        radius = _eval_scalar(curve.fn, parameter)
        if not math.isfinite(radius):
            return None
        if axis == "x":
            return (value, _clean(radius * math.sin(parameter)))
        return (_clean(radius * math.cos(parameter)), value)

    return None


def _clean(coordinate: float) -> float:
    """把数值噪声级别的小量归零，避免标签出现 ``1e-08``。"""
    if abs(coordinate) <= 1e-7:
        return 0.0
    return coordinate


def _dedupe_roots(roots: list[float], low: float, high: float) -> list[float]:
    usable = sorted(
        root
        for root in roots
        if math.isfinite(root) and low - 1e-9 <= root <= high + 1e-9
    )
    if not usable:
        return []

    tolerance = 1e-7 * max(1.0, high - low)
    kept: list[float] = []
    for root in usable:
        if kept and abs(root - kept[-1]) <= tolerance:
            continue
        kept.append(root)
    return kept


def _dedupe_points(points: list[QueryPoint], spec: PlotSpec) -> list[QueryPoint]:
    usable = [
        point
        for point in points
        if math.isfinite(point.x) and math.isfinite(point.y)
    ]
    if not usable:
        return []

    x_span = max(1.0, spec.xmax - spec.xmin)
    ys = [point.y for point in usable]
    y_span = max(1.0, max(ys) - min(ys))
    tolerance_x = _DEDUPE_RTOL * x_span
    tolerance_y = _DEDUPE_RTOL * y_span

    usable.sort(key=lambda point: (point.curve, point.x, point.y))
    kept: list[QueryPoint] = []
    for point in usable:
        duplicate = False
        for previous in reversed(kept[-32:]):
            if previous.curve != point.curve:
                if previous.curve < point.curve:
                    break
                continue
            if (
                abs(point.x - previous.x) <= tolerance_x
                and abs(point.y - previous.y) <= tolerance_y
            ):
                duplicate = True
                break
        if not duplicate:
            kept.append(point)

    kept.sort(key=lambda point: (point.x, point.y, point.curve))
    return kept


# --------------------------------------------------------------------------- #
# 画布标注
# --------------------------------------------------------------------------- #


def annotate_query(
    ax: Axes,
    result: QueryResult,
    theme: PlotTheme = LIGHT_THEME,
    *,
    max_labels: int = MAX_LABELS,
) -> int:
    """画出查询坐标的辅助线、彩色标记和“精确形式 + 小数”标签。"""
    points = result.points
    if not points:
        return 0

    if result.axis == "x":
        ax.axvline(
            result.value,
            color=theme.accent,
            linewidth=1.0,
            linestyle=(0, (4, 3)),
            alpha=0.5,
            zorder=1.5,
        )
    else:
        ax.axhline(
            result.value,
            color=theme.accent,
            linewidth=1.0,
            linestyle=(0, (4, 3)),
            alpha=0.5,
            zorder=1.5,
        )

    xs = [point.x for point in points]
    ys = [point.y for point in points]
    colors = [point.color or theme.accent for point in points]
    ax.scatter(
        xs,
        ys,
        s=46,
        facecolors=colors,
        edgecolors="#FFFFFF",
        linewidths=1.3,
        zorder=8,
        clip_on=True,
    )

    x_low, x_high = ax.get_xlim()
    middle = 0.5 * (x_low + x_high)
    annotated = 0
    for index, point in enumerate(points):
        if index >= max_labels:
            break
        exact, decimal = format_point(point.x, point.y)
        text = f"{exact}\n{decimal}" if exact is not None and exact != decimal else decimal
        above = index % 2 == 0
        left_side = point.x > middle
        x_offset = -11 if left_side else 11
        y_offset = 11 if above else -13
        ax.annotate(
            text,
            (point.x, point.y),
            xytext=(x_offset, y_offset),
            textcoords="offset points",
            fontsize=7.2,
            color=theme.text,
            ha="right" if left_side else "left",
            va="bottom" if above else "top",
            bbox=dict(
                boxstyle="round,pad=0.22",
                facecolor=theme.legend_bg,
                edgecolor=theme.border,
                alpha=0.94,
                linewidth=0.8,
            ),
            zorder=9,
            clip_on=False,
        )
        annotated += 1
    return annotated
