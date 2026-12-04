"""自定义亮色控件的冒烟测试；无显示环境自动跳过。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import tkinter as tk

from mathprinter.ui.theme import LIGHT
from mathprinter.ui.widgets import RoundedEntry, SegmentedControl, StatusPill, ToggleSwitch


def _root_or_skip():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("当前环境没有可用的显示器")
    root.withdraw()
    return root


def test_rounded_entry_draws_full_width_background():
    root = _root_or_skip()
    try:
        entry = RoundedEntry(root, width=90, height=34)
        entry.pack()
        root.update()
        assert entry._image.width() == 90
        assert entry._image.height() == 34
    finally:
        root.destroy()


def test_segmented_control_updates_variable_and_command():
    root = _root_or_skip()
    try:
        variable = tk.StringVar(value="a")
        calls = []
        control = SegmentedControl(
            root,
            values=["a", "b", "c"],
            variable=variable,
            command=lambda: calls.append(variable.get()),
            width=300,
            height=36,
        )
        control.pack()
        root.update()

        control._on_click(SimpleNamespace(x=200))
        assert variable.get() == "c"
        assert calls == ["c"]
    finally:
        root.destroy()


def test_toggle_switch_toggles_boolean_variable():
    root = _root_or_skip()
    try:
        variable = tk.BooleanVar(value=False)
        switch = ToggleSwitch(root, variable=variable)
        switch.pack()
        root.update()

        switch._toggle()
        assert variable.get() is True
        switch._toggle()
        assert variable.get() is False
    finally:
        root.destroy()


def test_status_pill_updates_foreground_immediately():
    root = _root_or_skip()
    try:
        pill = StatusPill(root)
        pill.pack()
        root.update()

        pill.set("出错了", "error")
        assert pill.label.cget("fg") == LIGHT.danger
        assert pill.label.cget("text") == "出错了"
    finally:
        root.destroy()
