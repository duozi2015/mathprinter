"""曲线交点检测、分数/小数格式化与画布标注。

检测分两条路径：

- 两条直角坐标曲线：在采样网格上找 ``f(x) - g(x)`` 的变号点，再用二分法
  求根；同时用黄金分割寻找“相切但不穿越”的局部极小值。
- 含参数方程 / 极坐标的曲线：把曲线看成折线，向量化求线段交点，再用
  二维牛顿迭代在参数空间里精修。

所有数值最终都会尝试用 SymPy ``nsimplify`` 还原成 ``π/4``、``1/2``、
``√2/2`` 这类形式；失败时只显示小数。
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
import re

import numpy as np
import sympy as sp
from matplotlib.axes import Axes

from . import plotter
from .model import LIGHT_THEME, PlotSpec, PlotTheme

__all__ = [
    "Intersection",
    "IntersectionResult",
    "find_intersections",
    "format_value",
    "format_point",
    "annotate_axes",
    "MAX_INTERSECTIONS",
    "MAX_LABELS",
]

MAX_INTERSECTIONS = 48
MAX_LABELS = 24
_SAMPLE_CAP = 8000
_SAMPLE_FLOOR = 3000
_DEDUPE_RTOL = 1e-6


@dataclass(frozen=True)
class Intersection:
    """一个交点及其所属曲线下标。"""

    x: float
    y: float
    first: int = 0
    second: int = 1


@dataclass
class IntersectionResult:
    """交点检测结果。"""

    points: list[Intersection]
    total: int = 0
    truncated: bool = False
    note: str = ""


# --------------------------------------------------------------------------- #
# 公共入口
# --------------------------------------------------------------------------- #


def find_intersections(
    curves: list[plotter.PlotCurve],
    spec: PlotSpec,
    *,
    max_points: int = MAX_INTERSECTIONS,
    samples: int | None = None,
) -> IntersectionResult:
    """找出若干条曲线两两之间的交点。

    ``curves`` 应当只包含可见的主曲线（不要包含导数虚线）。
    """
    if len(curves) < 2:
        return IntersectionResult([], 0, note="至少需要两条曲线")

    count = samples or min(_SAMPLE_CAP, max(_SAMPLE_FLOOR, int(spec.samples) * 2))
    count = max(4, int(count))
    sample_spec = replace(spec, samples=count)

    # 交点只关心主曲线，不把 f′ 虚线算进去。
    main_curves = [replace(curve, show_derivative=False) for curve in curves]
    sampled = plotter.sample_all(main_curves, sample_spec)
    params = [_parameter_values(curve, sample_spec, count) for curve in main_curves]

    candidates: list[Intersection] = []
    notes: list[str] = []

    for first in range(len(main_curves)):
        for second in range(first + 1, len(main_curves)):
            a = main_curves[first]
            b = main_curves[second]
            if a.mode == "cartesian" and b.mode == "cartesian":
                found, note = _cartesian_intersections(a, b, sample_spec, count)
            else:
                found = _polyline_intersections(
                    sampled[first],
                    sampled[second],
                    params[first],
                    params[second],
                    a,
                    b,
                    sample_spec,
                )
                note = ""
            candidates.extend(
                Intersection(float(x), float(y), first, second) for x, y in found
            )
            if note:
                notes.append(note)

    points = _dedupe(candidates, sample_spec)
    total = len(points)
    truncated = total > max_points
    if truncated:
        points = points[:max_points]

    note = "；".join(dict.fromkeys(notes))
    return IntersectionResult(points, total, truncated, note)


# --------------------------------------------------------------------------- #
# 直角坐标：变号 + 二分 / 相切 + 黄金分割
# --------------------------------------------------------------------------- #


def _cartesian_intersections(
    first: plotter.PlotCurve,
    second: plotter.PlotCurve,
    spec: PlotSpec,
    count: int,
) -> tuple[list[tuple[float, float]], str]:
    x = np.linspace(spec.xmin, spec.xmax, count)
    ya = plotter.break_discontinuities(plotter._evaluate(first.fn, x))
    yb = plotter.break_discontinuities(plotter._evaluate(second.fn, x))
    diff = ya - yb

    finite = np.isfinite(diff)
    if finite.sum() < 3:
        return [], ""

    y_values = np.concatenate([ya[finite], yb[finite]])
    y_scale = max(1.0, float(np.percentile(np.abs(y_values), 95)))

    # 两条曲线几乎处处重合：离散交点没有意义。
    if float(np.mean(np.abs(diff[finite]) <= 1e-12 * y_scale)) > 0.9:
        return [], "两条曲线几乎完全重合（无穷多个交点）"

    points: list[tuple[float, float]] = []

    # 1) 穿越型交点：相邻采样点符号不同（包含采样点正好落在零点）。
    left = diff[:-1]
    right = diff[1:]
    both = np.isfinite(left) & np.isfinite(right)
    crossing = both & (np.sign(left) != np.sign(right))
    for index in np.nonzero(crossing)[0]:
        lo = float(x[index])
        hi = float(x[index + 1])
        if left[index] == 0:
            root = lo
        elif right[index] == 0:
            root = hi
        else:
            root = _bisect_root(first.fn, second.fn, lo, hi)
        if root is None:
            continue
        y = _mid_y(first.fn, second.fn, root)
        if _plausible_point(root, y, spec, y_scale):
            points.append((root, y))

    # 2) 相切型交点：|f-g| 在区间内部有一个接近 0 的局部极小值。
    abs_diff = np.abs(diff)
    for index in range(1, len(diff) - 1):
        before = abs_diff[index - 1]
        current = abs_diff[index]
        after = abs_diff[index + 1]
        if not (np.isfinite(before) and np.isfinite(current) and np.isfinite(after)):
            continue
        if current == 0 or diff[index - 1] == 0 or diff[index + 1] == 0:
            continue  # 已经由穿越检测处理
        if np.sign(diff[index - 1]) != np.sign(diff[index + 1]):
            continue
        if current > before or current > after:
            continue
        # 只保留明显的局部凹陷；真正的相切由后面的黄金分割精修确认。
        # 用较大的邻居判断，避免偶对称采样出现两个相等极小值时漏检。
        neighbour = max(before, after)
        if current > 0.5 * max(neighbour, 1e-12):
            continue

        root, minimum = _golden_min_abs(
            first.fn, second.fn, float(x[index - 1]), float(x[index + 1])
        )
        if root is None or minimum > 1e-8 * y_scale:
            continue
        y = _mid_y(first.fn, second.fn, root)
        if _plausible_point(root, y, spec, y_scale):
            points.append((root, y))

    return points, ""


def _plausible_point(x: float, y: float, spec: PlotSpec, y_scale: float) -> bool:
    if not (math.isfinite(x) and math.isfinite(y)):
        return False
    if x < spec.xmin - 1e-9 or x > spec.xmax + 1e-9:
        return False
    return abs(y) <= max(1.0, y_scale) * 1e6


def _eval_scalar(fn, value: float) -> float:
    try:
        result = np.asarray(fn(np.asarray([value], dtype=float)), dtype=float).ravel()
    except Exception:  # noqa: BLE001 - 单点求值失败视为无效
        return math.nan
    return float(result[0]) if result.size else math.nan


def _difference(first, second, value: float) -> float:
    return _eval_scalar(first, value) - _eval_scalar(second, value)


def _mid_y(first, second, value: float) -> float:
    ya = _eval_scalar(first, value)
    yb = _eval_scalar(second, value)
    if math.isfinite(ya) and math.isfinite(yb):
        return 0.5 * (ya + yb)
    if math.isfinite(ya):
        return ya
    if math.isfinite(yb):
        return yb
    return math.nan


def _bisect_root(first, second, low: float, high: float) -> float | None:
    f_low = _difference(first, second, low)
    f_high = _difference(first, second, high)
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
        f_middle = _difference(first, second, middle)
        if not math.isfinite(f_middle):
            return None
        if f_middle == 0:
            return middle
        if f_low * f_middle <= 0:
            high = middle
            f_high = f_middle
        else:
            low = middle
            f_low = f_middle
        if high - low <= 1e-13 * max(1.0, abs(low), abs(high)):
            break
    return 0.5 * (low + high)


def _golden_min_abs(
    first,
    second,
    low: float,
    high: float,
    iterations: int = 60,
) -> tuple[float | None, float]:
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low:
        return None, math.inf

    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    a, b = low, high
    c = b - ratio * (b - a)
    d = a + ratio * (b - a)
    f_c = abs(_difference(first, second, c))
    f_d = abs(_difference(first, second, d))
    if not (math.isfinite(f_c) and math.isfinite(f_d)):
        return None, math.inf

    for _ in range(iterations):
        if f_c < f_d:
            b, d, f_d = d, c, f_c
            c = b - ratio * (b - a)
            f_c = abs(_difference(first, second, c))
        else:
            a, c, f_c = c, d, f_d
            d = a + ratio * (b - a)
            f_d = abs(_difference(first, second, d))
        if not (math.isfinite(f_c) and math.isfinite(f_d)):
            return None, math.inf

    root = 0.5 * (a + b)
    return root, abs(_difference(first, second, root))


# --------------------------------------------------------------------------- #
# 折线（参数方程 / 极坐标）：向量化线段求交 + 参数空间精修
# --------------------------------------------------------------------------- #


def _polyline_intersections(
    first_sample: plotter.Sample,
    second_sample: plotter.Sample,
    first_params: np.ndarray,
    second_params: np.ndarray,
    first_curve: plotter.PlotCurve,
    second_curve: plotter.PlotCurve,
    spec: PlotSpec,
) -> list[tuple[float, float]]:
    x1 = np.asarray(first_sample.x, dtype=float)
    y1 = np.asarray(first_sample.y, dtype=float)
    x2 = np.asarray(second_sample.x, dtype=float)
    y2 = np.asarray(second_sample.y, dtype=float)
    if x1.size < 2 or x2.size < 2:
        return []

    a1x, a1y = x1[:-1], y1[:-1]
    b1x, b1y = x1[1:], y1[1:]
    a2x, a2y = x2[:-1], y2[:-1]
    b2x, b2y = x2[1:], y2[1:]
    r_x_all = b1x - a1x
    r_y_all = b1y - a1y
    s_x_all = b2x - a2x
    s_y_all = b2y - a2y

    found: list[tuple[float, float]] = []
    chunk = 128
    n1 = a1x.size
    n2 = a2x.size

    for start in range(0, n1, chunk):
        stop = min(start + chunk, n1)
        r_x = r_x_all[start:stop, None]
        r_y = r_y_all[start:stop, None]
        s_x = s_x_all[None, :]
        s_y = s_y_all[None, :]

        q_x = a2x[None, :] - a1x[start:stop, None]
        q_y = a2y[None, :] - a1y[start:stop, None]

        denominator = r_x * s_y - r_y * s_x
        scale = np.hypot(r_x, r_y) * np.hypot(s_x, s_y)
        valid = np.isfinite(denominator) & np.isfinite(q_x) & np.isfinite(q_y)
        valid &= np.abs(denominator) > 1e-12 * np.maximum(scale, 1e-12)

        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            t = (q_x * s_y - q_y * s_x) / denominator
            u = (q_x * r_y - q_y * r_x) / denominator
        valid &= np.isfinite(t) & np.isfinite(u)
        valid &= (t >= -1e-9) & (t <= 1.0 + 1e-9)
        valid &= (u >= -1e-9) & (u <= 1.0 + 1e-9)

        rows, cols = np.nonzero(valid)
        for row, col in zip(rows.tolist(), cols.tolist()):
            index = start + row
            t_value = float(t[row, col])
            u_value = float(u[row, col])
            px = float(a1x[index] + t_value * r_x_all[index])
            py = float(a1y[index] + t_value * r_y_all[index])

            refined = _refine_parameter_intersection(
                first_curve,
                second_curve,
                first_params,
                second_params,
                index,
                col,
                t_value,
                u_value,
                spec,
            )
            found.append(refined if refined is not None else (px, py))

    return found


def _parameter_values(
    curve: plotter.PlotCurve,
    spec: PlotSpec,
    count: int,
) -> np.ndarray:
    if curve.mode == "cartesian":
        return np.linspace(spec.xmin, spec.xmax, count)
    return np.linspace(spec.tmin, spec.tmax, count)


def _domain(curve: plotter.PlotCurve, spec: PlotSpec) -> tuple[float, float]:
    if curve.mode == "cartesian":
        return (spec.xmin, spec.xmax)
    return (spec.tmin, spec.tmax)


def _point_at(curve: plotter.PlotCurve, value: float) -> tuple[float, float] | None:
    if curve.mode == "cartesian":
        y = _eval_scalar(curve.fn, value)
        if not math.isfinite(y):
            return None
        return (value, y)
    if curve.mode == "parametric":
        if curve.second is None:
            return None
        x = _eval_scalar(curve.fn, value)
        y = _eval_scalar(curve.second, value)
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        return (x, y)
    if curve.mode == "polar":
        radius = _eval_scalar(curve.fn, value)
        if not math.isfinite(radius):
            return None
        return (radius * math.cos(value), radius * math.sin(value))
    return None


def _tangent_at(
    curve: plotter.PlotCurve,
    value: float,
    bounds: tuple[float, float],
) -> tuple[float, float] | None:
    step = 1e-6 * max(1.0, abs(value))
    low = max(bounds[0], value - step)
    high = min(bounds[1], value + step)
    if high <= low:
        return None
    point_low = _point_at(curve, low)
    point_high = _point_at(curve, high)
    if point_low is None or point_high is None:
        return None
    span = high - low
    return (
        (point_high[0] - point_low[0]) / span,
        (point_high[1] - point_low[1]) / span,
    )


def _refine_parameter_intersection(
    first: plotter.PlotCurve,
    second: plotter.PlotCurve,
    first_params: np.ndarray,
    second_params: np.ndarray,
    first_index: int,
    second_index: int,
    first_fraction: float,
    second_fraction: float,
    spec: PlotSpec,
) -> tuple[float, float] | None:
    if first_index + 1 >= first_params.size or second_index + 1 >= second_params.size:
        return None

    first_bounds = _domain(first, spec)
    second_bounds = _domain(second, spec)
    s = float(
        first_params[first_index]
        + first_fraction * (first_params[first_index + 1] - first_params[first_index])
    )
    t = float(
        second_params[second_index]
        + second_fraction * (second_params[second_index + 1] - second_params[second_index])
    )

    for _ in range(14):
        point_a = _point_at(first, s)
        point_b = _point_at(second, t)
        if point_a is None or point_b is None:
            return None

        fx = point_a[0] - point_b[0]
        fy = point_a[1] - point_b[1]
        scale = max(1.0, abs(point_a[0]), abs(point_a[1]), abs(point_b[0]), abs(point_b[1]))
        if math.hypot(fx, fy) <= 1e-12 * scale:
            return (0.5 * (point_a[0] + point_b[0]), 0.5 * (point_a[1] + point_b[1]))

        tangent_a = _tangent_at(first, s, first_bounds)
        tangent_b = _tangent_at(second, t, second_bounds)
        if tangent_a is None or tangent_b is None:
            return None

        a = tangent_a[0]
        b = -tangent_b[0]
        c = tangent_a[1]
        d = -tangent_b[1]
        determinant = a * d - b * c
        if abs(determinant) <= 1e-14 * max(1.0, abs(a), abs(b), abs(c), abs(d)):
            return None

        delta_s = (-d * fx + b * fy) / determinant
        delta_t = (c * fx - a * fy) / determinant
        s = min(max(s + delta_s, first_bounds[0]), first_bounds[1])
        t = min(max(t + delta_t, second_bounds[0]), second_bounds[1])

    return None


# --------------------------------------------------------------------------- #
# 去重
# --------------------------------------------------------------------------- #


def _dedupe(points: list[Intersection], spec: PlotSpec) -> list[Intersection]:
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
    tol_x = _DEDUPE_RTOL * x_span
    tol_y = _DEDUPE_RTOL * y_span

    usable.sort(key=lambda point: (point.x, point.y))
    kept: list[Intersection] = []
    for point in usable:
        duplicate = False
        for previous in reversed(kept[-32:]):
            if abs(point.x - previous.x) <= tol_x and abs(point.y - previous.y) <= tol_y:
                duplicate = True
                break
        if not duplicate:
            kept.append(point)
    return kept


# --------------------------------------------------------------------------- #
# 分数 / 小数格式化
# --------------------------------------------------------------------------- #

_CONST_SETS = (
    (sp.pi,),
    (sp.pi, sp.E),
    (sp.pi, sp.E, sp.sqrt(2), sp.sqrt(3)),
)
_SUPERSCRIPTS = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def format_value(value: float) -> tuple[str | None, str]:
    """返回 ``(分数/π 形式或 None, 小数)``。"""
    decimal = _format_decimal(value)
    exact = _exact_form(value)
    return exact, decimal


def format_point(x: float, y: float) -> tuple[str | None, str]:
    """返回 ``(精确点或 None, 小数坐标)``。"""
    exact_x, decimal_x = format_value(x)
    exact_y, decimal_y = format_value(y)
    exact = f"({exact_x}, {exact_y})" if exact_x is not None and exact_y is not None else None
    return exact, f"({decimal_x}, {decimal_y})"


def _format_decimal(value: float) -> str:
    if not math.isfinite(value):
        return "—"
    if value == 0:
        return "0"
    magnitude = abs(value)
    if magnitude >= 1e6 or magnitude < 1e-4:
        return f"{value:.6g}"
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _exact_form(value: float) -> str | None:
    if not math.isfinite(value):
        return None
    if abs(value) < 1e-12:
        return "0"

    best: tuple[tuple[int, int], sp.Expr] | None = None
    for constants in _CONST_SETS:
        try:
            expression = sp.nsimplify(value, constants, tolerance=1e-9)
        except Exception:  # noqa: BLE001 - 某些数值无法化简
            continue
        if not expression.is_real:
            continue
        try:
            approximation = float(expression)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(approximation):
            continue
        if abs(approximation - value) > 1e-6 * max(1.0, abs(value)):
            continue
        if not _is_nice(expression):
            continue
        score = (sp.count_ops(expression), len(str(expression)))
        if best is None or score < best[0]:
            best = (score, expression)

    if best is None:
        return None
    return _to_unicode(best[1])


_PI_DENOMINATORS = frozenset({1, 2, 3, 4, 6})
_PI_MAX_NUMERATOR = 12
_PI_MAX_ABS_COEFFICIENT = 2.0


def _is_simple_pi_multiple(expression: sp.Expr) -> bool:
    """只接受 ``π/6``、``3π/4``、``2π`` 这类简单倍数。

    像 ``19π/6``、``11π/4`` 这样的交点坐标虽然数值上确实等于 π 的倍数，
    但对读图帮助不大，直接退回小数更清楚。
    """
    coefficient = sp.simplify(expression / sp.pi)
    if not coefficient.is_Rational:
        return False
    numerator = int(coefficient.p)
    denominator = int(coefficient.q)
    if denominator not in _PI_DENOMINATORS:
        return False
    if abs(numerator) > _PI_MAX_NUMERATOR:
        return False
    return abs(coefficient) <= _PI_MAX_ABS_COEFFICIENT


def _is_nice(expression: sp.Expr) -> bool:
    if expression.is_Rational:
        return abs(int(expression.p)) <= 10_000 and int(expression.q) <= 64
    if expression.is_Integer:
        return abs(int(expression)) <= 1_000_000
    if sp.count_ops(expression) > 5:
        return False
    if expression.atoms(sp.Function):
        return False
    if expression.is_Add and len(expression.args) > 1:
        return False
    if expression.has(sp.pi):
        return _is_simple_pi_multiple(expression)
    numerator, denominator = expression.as_numer_denom()
    if denominator.free_symbols or not denominator.is_Rational:
        return False
    if abs(int(denominator)) > 64:
        return False
    if numerator.is_Integer and abs(int(numerator)) > 10_000:
        return False
    return not (expression.free_symbols - {sp.pi, sp.E})


def _to_unicode(expression: sp.Expr) -> str:
    text = str(expression)
    text = re.sub(
        r"sqrt\(([^()]+)\)",
        lambda match: "√"
        + (
            match.group(1)
            if re.fullmatch(r"[0-9A-Za-zπ]+", match.group(1))
            else f"({match.group(1)})"
        ),
        text,
    )
    text = text.replace("pi", "π").replace("E", "e")
    # 2*pi -> 2π，避免出现 2·π 这种不自然的写法。
    text = text.replace("*π", "π").replace("π*", "π")
    text = text.replace("*e", "e").replace("e*", "e")
    text = text.replace("**", "^")
    text = re.sub(r"\^([-0-9]+)", lambda match: match.group(1).translate(_SUPERSCRIPTS), text)
    text = text.replace("*", "·")
    return text


# --------------------------------------------------------------------------- #
# 画布标注
# --------------------------------------------------------------------------- #


def annotate_axes(
    ax: Axes,
    points: list[Intersection],
    theme: PlotTheme = LIGHT_THEME,
    *,
    max_labels: int = MAX_LABELS,
) -> int:
    """在 ``ax`` 上画出交点标记和“分数 + 小数”标签。"""
    if not points:
        return 0

    xs = [point.x for point in points]
    ys = [point.y for point in points]
    ax.plot(
        xs,
        ys,
        linestyle="none",
        marker="o",
        markersize=6.5,
        markerfacecolor="#FFFFFF",
        markeredgecolor=theme.accent,
        markeredgewidth=1.6,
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
