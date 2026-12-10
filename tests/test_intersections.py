"""交点检测、分数格式化和画布标注的单元测试。"""

from __future__ import annotations

import math

import numpy as np
import pytest
from matplotlib.figure import Figure

from mathprinter import intersections, parser, plotter
from mathprinter.model import PlotSpec


def make_curve(expression: str, mode: str = "cartesian") -> plotter.PlotCurve:
    if mode == "polar":
        expr = parser.parse_expression(expression, "theta")
        return plotter.PlotCurve(
            label=expression,
            color="#000000",
            fn=parser.build_function(expr, "theta"),
            mode="polar",
        )
    expr = parser.parse_expression(expression, "x")
    return plotter.PlotCurve(
        label=expression,
        color="#000000",
        fn=parser.build_function(expr, "x"),
    )


def make_spec(**kwargs) -> PlotSpec:
    defaults = dict(
        xmin=-10.0,
        xmax=10.0,
        samples=1000,
        tmin=-math.pi,
        tmax=math.pi,
    )
    defaults.update(kwargs)
    return PlotSpec(**defaults)


def test_line_and_parabola_intersections_are_found():
    result = intersections.find_intersections(
        [make_curve("x"), make_curve("x^2")],
        make_spec(),
    )

    assert result.total == 2
    assert not result.truncated
    points = sorted((point.x, point.y) for point in result.points)
    assert points[0] == pytest.approx((0.0, 0.0))
    assert points[1] == pytest.approx((1.0, 1.0))


def test_parallel_lines_have_no_intersection():
    result = intersections.find_intersections(
        [make_curve("x"), make_curve("x + 1")],
        make_spec(),
    )

    assert result.points == []
    assert result.total == 0


def test_tangent_intersection_is_found():
    result = intersections.find_intersections(
        [make_curve("x^2"), make_curve("0")],
        make_spec(),
    )

    assert result.total == 1
    assert result.points[0].x == pytest.approx(0.0, abs=1e-7)
    assert result.points[0].y == pytest.approx(0.0, abs=1e-7)


def test_sin_and_cos_intersections_use_pi_form():
    result = intersections.find_intersections(
        [make_curve("sin(x)"), make_curve("cos(x)")],
        make_spec(xmin=-math.pi, xmax=math.pi),
    )

    assert result.total == 2
    exact_forms = [intersections.format_point(point.x, point.y)[0] for point in result.points]
    assert "(π/4, √2/2)" in exact_forms
    assert "(-3π/4, -√2/2)" in exact_forms


def test_polar_circle_and_x_axis_intersections():
    result = intersections.find_intersections(
        [make_curve("1", mode="polar"), make_curve("0")],
        make_spec(),
    )

    points = sorted((round(point.x, 6), round(point.y, 6)) for point in result.points)
    assert points == [(-1.0, 0.0), (1.0, 0.0)]


def test_overlapping_curves_report_infinite_intersections():
    result = intersections.find_intersections(
        [make_curve("sin(x)"), make_curve("sin(x)")],
        make_spec(),
    )

    assert result.points == []
    assert "重合" in result.note


def test_results_are_deduplicated_and_can_be_truncated():
    result = intersections.find_intersections(
        [make_curve("sin(x)"), make_curve("cos(x)")],
        make_spec(xmin=-20.0, xmax=20.0),
        max_points=2,
    )

    assert result.total > 2
    assert result.truncated
    assert len(result.points) == 2
    assert len({(round(point.x, 9), round(point.y, 9)) for point in result.points}) == 2


@pytest.mark.parametrize(
    ("value", "exact"),
    [
        (0.0, "0"),
        (0.5, "1/2"),
        (1.0 / 3.0, "1/3"),
        (math.pi / 4.0, "π/4"),
        (-math.pi / 2.0, "-π/2"),
        (math.sqrt(2.0) / 2.0, "√2/2"),
        (math.e, "e"),
    ],
)
def test_format_value_exact_forms(value, exact):
    exact_form, decimal = intersections.format_value(value)

    assert exact_form == exact
    assert decimal


def test_arbitrary_decimal_does_not_invent_a_fraction():
    exact, decimal = intersections.format_value(0.123456789)

    assert exact is None
    assert decimal == "0.123457"


@pytest.mark.parametrize(
    ("value", "exact"),
    [
        (math.pi / 6.0, "π/6"),
        (3.0 * math.pi / 4.0, "3π/4"),
        (7.0 * math.pi / 6.0, "7π/6"),
        (2.0 * math.pi, "2π"),
    ],
)
def test_simple_pi_multiples_remain_exact(value, exact):
    exact_form, decimal = intersections.format_value(value)

    assert exact_form == exact
    assert decimal


@pytest.mark.parametrize(
    "value",
    [
        13.0 * math.pi / 6.0,
        19.0 * math.pi / 6.0,
        11.0 * math.pi / 4.0,
        -11.0 * math.pi / 4.0,
    ],
)
def test_large_pi_multiples_fall_back_to_decimal(value):
    exact_form, decimal = intersections.format_value(value)

    assert exact_form is None
    assert decimal


def test_format_point_returns_exact_and_decimal():
    exact, decimal = intersections.format_point(math.pi / 4.0, math.sqrt(2.0) / 2.0)

    assert exact == "(π/4, √2/2)"
    assert decimal == "(0.785398, 0.707107)"


def test_annotate_axes_draws_markers_and_labels():
    fig = Figure()
    ax = fig.add_subplot(111)
    points = [intersections.Intersection(math.pi / 4.0, math.sqrt(2.0) / 2.0)]

    annotated = intersections.annotate_axes(ax, points)

    assert annotated == 1
    assert len(ax.lines) == 1
    assert len(ax.texts) == 1
    text = ax.texts[0].get_text()
    assert "π/4" in text
    assert "0.785398" in text


def test_annotate_axes_without_points_is_noop():
    fig = Figure()
    ax = fig.add_subplot(111)

    assert intersections.annotate_axes(ax, []) == 0
    assert len(ax.lines) == 0
    assert len(ax.texts) == 0
