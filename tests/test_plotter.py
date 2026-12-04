"""plotter 的单元测试（先于实现编写）。"""

import matplotlib
import numpy as np
import pytest
from matplotlib.figure import Figure

from mathprinter import plotter
from mathprinter.model import LIGHT_THEME, PlotSpec


def make_curve(**kwargs):
    defaults = dict(label="f(x)", color="#f38ba8", fn=lambda x: np.zeros_like(x))
    defaults.update(kwargs)
    return plotter.PlotCurve(**defaults)


def make_spec(**kwargs):
    defaults = dict(xmin=-1.0, xmax=1.0, samples=11)
    defaults.update(kwargs)
    return PlotSpec(**defaults)


def test_cartesian_sampling_points_and_values():
    curve = make_curve(fn=lambda x: x**2)
    samples = plotter.sample_all([curve], make_spec())

    assert len(samples) == 1
    sample = samples[0]
    assert len(sample.x) == 11
    np.testing.assert_allclose(sample.x[[0, -1]], [-1.0, 1.0])
    np.testing.assert_allclose(sample.y, sample.x**2)


def test_derivative_curve_is_added_dashed():
    curve = make_curve(
        fn=lambda x: x**2,
        derivative=lambda x: 2 * x,
        show_derivative=True,
    )
    samples = plotter.sample_all([curve], make_spec())

    assert len(samples) == 2
    assert samples[1].dashed is True
    np.testing.assert_allclose(samples[1].y, 2 * samples[1].x)


def test_break_discontinuities_inserts_nan():
    y = np.array([1.0, 2.0, 3.0, 1000.0, 4.0, 5.0])
    broken = plotter.break_discontinuities(y)
    assert np.isnan(broken[3])
    assert not np.isnan(broken[0])


def test_tan_discontinuities_are_broken():
    x = np.linspace(-3, 3, 4001)
    y = np.tan(x)
    broken = plotter.break_discontinuities(y)
    # 每个渐近线附近都应该出现 NaN
    assert np.isnan(broken).sum() >= 2


def test_auto_ylim_contains_data_and_avoids_outlier():
    y = np.linspace(0, 1, 1000)
    y[500] = 1e6
    low, high = plotter.auto_ylim([plotter.Sample(x=np.arange(y.size), y=y, label="", color="#fff")])
    assert low < 0.5 < high
    assert high < 1e6


def test_auto_ylim_constant_curve():
    y = np.full(100, 42.0)
    low, high = plotter.auto_ylim([plotter.Sample(x=np.arange(100), y=y, label="", color="#fff")])
    assert low < 42.0 < high


def test_auto_ylim_does_not_cross_zero_for_positive_data():
    values = np.logspace(-3, 3, 1000)
    low, high = plotter.auto_ylim([sample_with(values)])
    assert low >= 0.0
    assert high > 0.0


def test_polar_unit_circle():
    curve = make_curve(fn=lambda theta: np.ones_like(theta), mode="polar")
    spec = make_spec(tmin=0.0, tmax=2 * np.pi, samples=720)
    sample = plotter.sample_all([curve], spec)[0]

    np.testing.assert_allclose(sample.x**2 + sample.y**2, 1.0, atol=1e-9)
    assert sample.mode == "polar"


def test_parametric_circle():
    curve = make_curve(
        fn=lambda t: np.cos(t),
        second=lambda t: np.sin(t),
        mode="parametric",
    )
    spec = make_spec(tmin=0.0, tmax=2 * np.pi, samples=720)
    sample = plotter.sample_all([curve], spec)[0]

    np.testing.assert_allclose(sample.x**2 + sample.y**2, 1.0, atol=1e-9)


def test_parametric_requires_second_expression():
    curve = make_curve(fn=lambda t: t, mode="parametric")
    with pytest.raises(ValueError):
        plotter.sample_all([curve], make_spec())


def test_render_figure_draws_lines_and_limits():
    curve = make_curve(fn=lambda x: x, derivative=lambda x: np.ones_like(x), show_derivative=True)
    spec = make_spec(xmin=-2, xmax=2, samples=50)
    samples = plotter.sample_all([curve], spec)

    fig = Figure()
    ax = plotter.render_figure(fig, samples, spec)

    assert len(ax.lines) == 2
    assert ax.get_xlim() == pytest.approx((-2.0, 2.0))
    assert ax.get_legend() is not None


def test_render_respects_fixed_ylim():
    curve = make_curve(fn=lambda x: x**2)
    spec = make_spec(xmin=-1, xmax=1, samples=50, ymin=-3, ymax=7)
    samples = plotter.sample_all([curve], spec)

    fig = Figure()
    ax = plotter.render_figure(fig, samples, spec)
    assert ax.get_ylim() == pytest.approx((-3.0, 7.0))


def test_empty_samples_do_not_crash():
    fig = Figure()
    ax = plotter.render_figure(fig, [], make_spec())
    assert len(ax.lines) == 0


def test_render_figure_uses_light_theme_by_default():
    fig = Figure()
    ax = plotter.render_figure(fig, [], make_spec())

    assert fig.get_facecolor() == matplotlib.colors.to_rgba(LIGHT_THEME.fig_bg)
    assert ax.get_facecolor() == matplotlib.colors.to_rgba(LIGHT_THEME.axes_bg)
    assert ax.xaxis.label.get_color() == LIGHT_THEME.muted


def test_title_is_not_clipped_by_figure_top():
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    fig = Figure(figsize=(8.2, 5.6), dpi=100)
    FigureCanvasAgg(fig)
    ax = plotter.render_figure(fig, [], make_spec(title="MathPrinter"))
    fig.canvas.draw()

    title_top = ax.title.get_window_extent(fig.canvas.get_renderer()).y1
    assert title_top <= fig.bbox.y1


def sample_with(values, mode="cartesian"):
    values = np.asarray(values, dtype=float)
    return plotter.Sample(
        x=np.arange(values.size, dtype=float),
        y=values,
        label="数据",
        color="#f38ba8",
        mode=mode,
    )


def test_suggests_log_scale_for_large_positive_range():
    values = np.logspace(-6, 2, 200)
    assert plotter.suggests_log_scale([sample_with(values)])


def test_no_log_suggestion_when_values_are_not_all_positive():
    values = np.logspace(-6, 2, 200)
    values[0] = 0.0
    assert not plotter.suggests_log_scale([sample_with(values)])

    values[0] = -1.0
    assert not plotter.suggests_log_scale([sample_with(values)])


def test_no_log_suggestion_for_normal_range():
    values = np.linspace(1.0, 100.0, 200)
    assert not plotter.suggests_log_scale([sample_with(values)])


def test_auto_log_ylim_uses_log_percentiles():
    values = np.logspace(-6, 6, 1000)
    low, high = plotter.auto_log_ylim([sample_with(values)])

    expected_low, expected_high = 10 ** np.percentile(np.log10(values), [5, 95])
    assert low == pytest.approx(expected_low)
    assert high == pytest.approx(expected_high)
    assert low < 1.0 < high


def test_render_with_log_y_axis():
    values = 10.0 ** np.linspace(-6, 6, 200)
    spec = PlotSpec(xmin=0, xmax=1, samples=200, log_y=True)

    fig = Figure()
    ax = plotter.render_figure(fig, [sample_with(values)], spec)

    assert ax.get_yscale() == "log"
    low, high = ax.get_ylim()
    assert low > 0
    assert low < 1.0 < high


def test_log_axis_masks_non_positive_values():
    sample = sample_with([-1.0, 1.0, 10.0, 100.0])
    spec = PlotSpec(xmin=0, xmax=3, samples=4, log_y=True)

    fig = Figure()
    ax = plotter.render_figure(fig, [sample], spec)

    assert np.isnan(ax.lines[0].get_ydata()[0])
    assert ax.lines[0].get_ydata()[1] == 1.0


def test_log_axis_rejects_non_positive_fixed_limits():
    sample = sample_with([1.0, 10.0])
    spec = PlotSpec(xmin=0, xmax=1, samples=2, log_y=True, ymin=-1, ymax=10)

    with pytest.raises(ValueError):
        plotter.render_figure(Figure(), [sample], spec)


def test_large_linear_axis_uses_explicit_scientific_labels():
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    values = 10.0 ** np.linspace(0, 25, 100)
    spec = PlotSpec(xmin=0, xmax=1, samples=100)

    fig = Figure()
    FigureCanvasAgg(fig)
    ax = plotter.render_figure(fig, [sample_with(values)], spec)
    fig.canvas.draw()

    labels = [tick.get_text() for tick in ax.get_yticklabels()]
    assert any("e" in label for label in labels)
    assert ax.yaxis.get_offset_text().get_text() == ""
