"""坐标查询、输入解析与画布标注的单元测试。"""

from __future__ import annotations

import math

import pytest
from matplotlib.figure import Figure

from mathprinter import coords, parser, plotter
from mathprinter.model import PlotSpec


def make_curve(
    expression: str,
    mode: str = "cartesian",
    second: str | None = None,
) -> plotter.PlotCurve:
    if mode == "polar":
        expr = parser.parse_expression(expression, "theta")
        return plotter.PlotCurve(
            label=f"r={expression}",
            color="#FF3B30",
            fn=parser.build_function(expr, "theta"),
            mode="polar",
        )
    if mode == "parametric":
        expr_x = parser.parse_expression(expression, "t")
        expr_y = parser.parse_expression(second or "t", "t")
        return plotter.PlotCurve(
            label=f"x={expression}, y={second}",
            color="#248A3D",
            fn=parser.build_function(expr_x, "t"),
            second=parser.build_function(expr_y, "t"),
            mode="parametric",
        )
    expr = parser.parse_expression(expression, "x")
    return plotter.PlotCurve(
        label=expression,
        color="#0071E3",
        fn=parser.build_function(expr, "x"),
    )


def make_spec(**kwargs) -> PlotSpec:
    defaults = dict(
        xmin=-10.0,
        xmax=10.0,
        samples=1000,
        tmin=-10.0,
        tmax=10.0,
    )
    defaults.update(kwargs)
    return PlotSpec(**defaults)


def test_parse_coordinate_supports_math_expressions():
    assert coords.parse_coordinate("pi/2") == pytest.approx(math.pi / 2)
    assert coords.parse_coordinate("sqrt(3)/2") == pytest.approx(math.sqrt(3) / 2)
    assert coords.parse_coordinate("1/4") == pytest.approx(0.25)


def test_parse_coordinate_rejects_symbols():
    with pytest.raises(parser.ExpressionError):
        coords.parse_coordinate("x + 1")


def test_x_query_on_cartesian_curve():
    result = coords.find_points(
        [make_curve("sin(x)")],
        make_spec(),
        "x",
        math.pi / 2,
    )

    assert result.total == 1
    point = result.points[0]
    assert point.x == pytest.approx(math.pi / 2)
    assert point.y == pytest.approx(1.0)
    assert point.label == "sin(x)"


def test_x_query_outside_current_view_is_reported():
    result = coords.find_points([make_curve("sin(x)")], make_spec(), "x", 20.0)

    assert result.points == []
    assert "视野" in result.note


def test_y_query_finds_all_roots_in_view():
    result = coords.find_points(
        [make_curve("sin(x)")],
        make_spec(xmin=-math.pi, xmax=math.pi),
        "y",
        0.0,
    )

    xs = sorted(point.x for point in result.points)
    assert result.total == 3
    assert xs == pytest.approx([-math.pi, 0.0, math.pi], abs=1e-6)
    assert all(point.y == pytest.approx(0.0) for point in result.points)


def test_y_query_finds_tangent_root():
    result = coords.find_points([make_curve("x^2")], make_spec(), "y", 0.0)

    assert result.total == 1
    assert result.points[0].x == pytest.approx(0.0, abs=1e-6)
    assert result.points[0].y == 0.0


def test_parametric_curve_can_be_queried_by_x_and_y():
    curve = make_curve("t", "parametric", "t^2")

    by_x = coords.find_points([curve], make_spec(), "x", 2.0)
    assert by_x.total == 1
    assert (by_x.points[0].x, by_x.points[0].y) == pytest.approx((2.0, 4.0), abs=1e-6)

    by_y = coords.find_points([curve], make_spec(), "y", 4.0)
    xs = sorted(point.x for point in by_y.points)
    assert by_y.total == 2
    assert xs == pytest.approx([-2.0, 2.0], abs=1e-6)


def test_polar_circle_queries_and_dedupes_endpoints():
    curve = make_curve("1", "polar")

    by_x = coords.find_points([curve], make_spec(tmin=0.0, tmax=2 * math.pi), "x", 1.0)
    assert by_x.total == 1
    assert (by_x.points[0].x, by_x.points[0].y) == pytest.approx((1.0, 0.0), abs=1e-6)

    by_y = coords.find_points([curve], make_spec(tmin=0.0, tmax=2 * math.pi), "y", 0.0)
    xs = sorted(point.x for point in by_y.points)
    assert by_y.total == 2
    assert xs == pytest.approx([-1.0, 1.0], abs=1e-6)

    vertical = coords.find_points(
        [curve], make_spec(tmin=0.0, tmax=2 * math.pi), "x", 0.0
    )
    ys = sorted(point.y for point in vertical.points)
    assert vertical.total == 2
    assert ys == pytest.approx([-1.0, 1.0], abs=1e-6)


def test_coordinate_query_can_be_truncated():
    result = coords.find_points(
        [make_curve("sin(x)")],
        make_spec(xmin=-20.0, xmax=20.0),
        "y",
        0.0,
        max_points=2,
    )

    assert result.total > 2
    assert result.truncated
    assert len(result.points) == 2


def test_curve_matching_coordinate_reports_infinite_points():
    result = coords.find_points([make_curve("2")], make_spec(), "y", 2.0)

    assert result.points == []
    assert "重合" in result.note


def test_annotate_query_draws_guide_markers_and_labels():
    fig = Figure()
    ax = fig.add_subplot(111)
    ax.set_xlim(-1.0, 1.0)
    ax.set_ylim(-1.0, 1.0)
    result = coords.find_points(
        [make_curve("sin(x)")],
        make_spec(xmin=-1.0, xmax=1.0),
        "x",
        0.5,
    )

    annotated = coords.annotate_query(ax, result)

    assert annotated == 1
    assert len(ax.texts) == 1
    assert len(ax.lines) == 1  # 查询辅助线
    assert len(ax.collections) == 1  # 彩色标记
    assert "0.5" in ax.texts[0].get_text()


def test_annotate_query_without_points_is_noop():
    fig = Figure()
    ax = fig.add_subplot(111)
    result = coords.QueryResult(axis="x", value=2.0)

    assert coords.annotate_query(ax, result) == 0
    assert len(ax.texts) == 0
    assert len(ax.lines) == 0
