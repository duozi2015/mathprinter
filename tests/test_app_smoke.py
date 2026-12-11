"""界面冒烟测试：需要可用的 GUI 环境，无显示时自动跳过。"""

import tkinter as tk

import pytest


def test_app_can_draw_and_save(tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("当前环境没有可用的显示器")

    root.withdraw()
    try:
        from mathprinter.app import MathPrinterApp

        app = MathPrinterApp(root)
        app.expr1_var.set(r"\frac{\sin x}{x}")
        app.on_draw()

        assert len(app.curves) == 1
        assert len(app.figure.axes) == 1
        assert len(app.figure.axes[0].lines) == 1

        root.update()
        output = tmp_path / "smoke.png"
        app.figure.savefig(output)
        assert output.stat().st_size > 1000
    finally:
        root.destroy()


def test_invalid_expression_is_rejected(tmp_path):
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("当前环境没有可用的显示器")

    root.withdraw()
    try:
        from mathprinter.app import MathPrinterApp
        from mathprinter.ui.theme import LIGHT

        app = MathPrinterApp(root)
        app.expr1_var.set("sin(")
        app.on_draw()

        assert app.curves == []
        assert app.status_label.cget("fg") == LIGHT.danger
    finally:
        root.destroy()


def _new_root_or_skip():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("当前环境没有可用的显示器")
    root.withdraw()
    return root


def test_log_axis_prompt_accept(monkeypatch):
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    calls = []

    def fake_ask(*args, **kwargs):
        calls.append(1)
        return True

    monkeypatch.setattr(app_module.messagebox, "askyesno", fake_ask)

    try:
        app = app_module.MathPrinterApp(root)
        app.expr1_var.set("10^x")
        app.x_min_var.set("-6")
        app.x_max_var.set("6")
        app.on_draw()

        assert len(calls) == 1
        assert app.log_y_var.get() is True
        assert app.figure.axes[0].get_yscale() == "log"

        # 已切换为对数轴，不应重复弹窗
        app.on_draw()
        assert len(calls) == 1
    finally:
        root.destroy()


def test_log_axis_prompt_decline_is_remembered(monkeypatch):
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    calls = []

    def fake_ask(*args, **kwargs):
        calls.append(1)
        return False

    monkeypatch.setattr(app_module.messagebox, "askyesno", fake_ask)

    try:
        app = app_module.MathPrinterApp(root)
        app.expr1_var.set("10^x")
        app.x_min_var.set("-6")
        app.x_max_var.set("6")
        app.on_draw()

        assert len(calls) == 1
        assert app.log_y_var.get() is False
        assert app.figure.axes[0].get_yscale() == "linear"

        app.on_draw()
        assert len(calls) == 1
    finally:
        root.destroy()


def test_find_intersections_from_app():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp

        app = MathPrinterApp(root)
        app.expr1_var.set("x")
        app.on_draw()
        app.expr1_var.set("x^2")
        app.on_draw()

        app.on_find_intersections()
        root.update()

        assert len(app._intersections) == 2
        assert app.status_label.cget("text").startswith("✓")
        assert len(app.figure.axes[0].texts) >= 2

        app.on_clear_intersections()
        assert app._intersections == []
        assert len(app.figure.axes[0].texts) == 0
    finally:
        root.destroy()


def test_find_intersections_needs_two_visible_curves():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp
        from mathprinter.ui.theme import LIGHT

        app = MathPrinterApp(root)
        app.expr1_var.set("x")
        app.on_draw()

        app.on_find_intersections()

        assert app.status_label.cget("fg") == LIGHT.danger
    finally:
        root.destroy()


def test_nested_exponential_uses_log_axis(monkeypatch):
    """回归：e^{e^{e^{x}}} 跨越数十个数量级，必须切到对数轴。"""
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *a, **k: True)

    try:
        app = app_module.MathPrinterApp(root)
        app.expr1_var.set(r"e^{e^{e^{x}}}")
        app.on_draw()

        ax = app.figure.axes[0]
        assert ax.get_yscale() == "log"
        low, high = ax.get_ylim()
        assert low > 0
        assert high < 1e12  # 5%~95% 分位不会跟着 1e74 的离群值跑飞
        assert low < 10 < high
    finally:
        root.destroy()


def test_query_point_from_app():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp

        app = MathPrinterApp(root)
        app.expr1_var.set("sin(x)")
        app.on_draw()

        app.query_axis_var.set("x")
        app.query_value_var.set("pi/2")
        app.on_query_point()
        root.update()

        assert app._query_result is not None
        assert app._query_result.total == 1
        assert app.status_label.cget("text").startswith("✓")
        assert len(app.figure.axes[0].texts) == 1
        assert len(app.figure.axes[0].collections) == 1
    finally:
        root.destroy()


def test_query_input_prefix_overrides_axis_control(monkeypatch):
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    # x^2 在采样网格上的最小值接近 0，会触发对数轴询问；这里只测 y 查询。
    monkeypatch.setattr(app_module.messagebox, "askyesno", lambda *a, **k: False)

    try:
        from mathprinter.app import MathPrinterApp

        app = MathPrinterApp(root)
        app.expr1_var.set("x^2")
        app.on_draw()

        app.query_axis_var.set("x")
        app.query_value_var.set("y=4")
        app.on_query_point()
        root.update()

        assert app.query_axis_var.get() == "y"
        assert app._query_result is not None
        assert app._query_result.axis == "y"
        assert app._query_result.total == 2
    finally:
        root.destroy()


def test_query_needs_visible_curve():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp
        from mathprinter.ui.theme import LIGHT

        app = MathPrinterApp(root)
        app.query_value_var.set("1")
        app.on_query_point()

        assert app.status_label.cget("fg") == LIGHT.danger
        assert app._query_result is None
    finally:
        root.destroy()


def test_query_invalid_coordinate_is_rejected():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp
        from mathprinter.ui.theme import LIGHT

        app = MathPrinterApp(root)
        app.expr1_var.set("sin(x)")
        app.on_draw()

        app.query_value_var.set("x + 1")
        app.on_query_point()

        assert app.status_label.cget("fg") == LIGHT.danger
    finally:
        root.destroy()


def test_clear_marks_also_clears_coordinate_query():
    root = _new_root_or_skip()
    try:
        from mathprinter.app import MathPrinterApp

        app = MathPrinterApp(root)
        app.expr1_var.set("sin(x)")
        app.on_draw()

        app.query_value_var.set("0")
        app.on_query_point()
        root.update()
        assert app._query_result is not None
        assert len(app.figure.axes[0].texts) > 0

        app.on_clear_intersections()
        assert app._query_result is None
        assert len(app.figure.axes[0].texts) == 0
    finally:
        root.destroy()


def test_auto_update_respects_environment_gate(monkeypatch):
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    try:
        app = app_module.MathPrinterApp(root)
        calls = []
        monkeypatch.setattr(app_module.update, "auto_check_enabled", lambda: False)
        monkeypatch.setattr(app, "check_updates", lambda **kwargs: calls.append(kwargs))

        app._maybe_auto_update()
        assert calls == []

        monkeypatch.setattr(app_module.update, "auto_check_enabled", lambda: True)
        app._maybe_auto_update()
        assert calls == [{"manual": False}]
    finally:
        root.destroy()


def test_update_button_and_skip_flow(monkeypatch):
    root = _new_root_or_skip()
    from mathprinter import app as app_module

    try:
        app = app_module.MathPrinterApp(root)
        assert app.update_button.text == "检查更新"

        saved = {}
        monkeypatch.setattr(app, "_remember_last_check", lambda: None)
        monkeypatch.setattr(
            app_module.messagebox,
            "askyesnocancel",
            lambda *args, **kwargs: None,
        )
        monkeypatch.setattr(
            app_module.update,
            "update_settings",
            lambda **changes: saved.update(changes),
        )

        release = app_module.update.ReleaseInfo(
            version="1.5.0",
            tag="v1.5.0",
            title="MathPrinter v1.5.0",
            page_url="https://example.com",
            notes="本次更新说明",
            dmg_url="https://example.com/MathPrinter-1.5.0.dmg",
            dmg_name="MathPrinter-1.5.0.dmg",
            sha256="a" * 64,
        )
        app._update_busy = True
        app._handle_checked_update(
            {
                "manual": True,
                "skipped": "",
                "release": release,
                "newer": True,
            }
        )

        assert saved["skipped_version"] == "1.5.0"
        assert app.status_label.cget("text") == "已跳过 v1.5.0"
        assert app._update_busy is False
    finally:
        root.destroy()
