"""启动遮罩的布局、配色与 reduced-motion 测试。"""

from __future__ import annotations

import tkinter as tk

import pytest

from mathprinter.ui import splash
from mathprinter.ui.splash import (
    BLANK_MS,
    BYLINE_FADE_MS,
    FADE_MS,
    GRADIENT,
    HOLD_MS,
    SLIDE_MS,
    TITLE,
    SplashOverlay,
    gradient_color,
)


def _root_or_skip():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("当前环境没有可用的显示器")
    root.withdraw()
    return root


def test_splash_timeline_matches_request():
    assert (BLANK_MS, FADE_MS, HOLD_MS, SLIDE_MS) == (500, 1000, 3000, 1000)
    assert BYLINE_FADE_MS < HOLD_MS


def test_gradient_color_endpoints_and_midpoint():
    assert gradient_color(GRADIENT, 0.0) == GRADIENT[0]
    assert gradient_color(GRADIENT, 1.0) == GRADIENT[-1]
    assert gradient_color(("#000000", "#FFFFFF"), 0.5) == "#808080"
    # 越界值应被夹紧，而不是抛异常
    assert gradient_color(GRADIENT, -1.0) == GRADIENT[0]
    assert gradient_color(GRADIENT, 2.0) == GRADIENT[-1]


def test_reduced_motion_skips_overlay(monkeypatch):
    root = _root_or_skip()
    monkeypatch.setattr(splash, "REDUCED_MOTION", True)
    calls: list[str] = []
    try:
        overlay = SplashOverlay(root, version="9.9.9", on_done=lambda: calls.append("done"))
        assert overlay.canvas is None
        overlay.start()
        assert calls == ["done"]
    finally:
        root.destroy()


def test_overlay_layouts_title_and_byline():
    root = _root_or_skip()
    try:
        overlay = SplashOverlay(root, version="1.3.0")
        assert overlay.canvas is not None
        overlay._width, overlay._height = 1280, 860
        overlay._layout()

        assert len(overlay._title_items) == len(TITLE)
        assert overlay._byline_item is not None
        assert overlay.canvas.itemcget(overlay._byline_item, "text") == "v1.3.0  ·  by douzi2015"

        # 标题完全显现后，所有字母都应变成彩色（不再是背景色）。
        overlay._title_progress = 1.0
        overlay._paint_title()
        fills = {overlay.canvas.itemcget(item, "fill") for item in overlay._title_items}
        assert len(fills) > 1
        assert all(fill.upper() != "#F5F5F7" for fill in fills)
    finally:
        root.destroy()


def test_overlay_finish_removes_canvas_and_calls_done():
    root = _root_or_skip()
    calls: list[str] = []
    try:
        overlay = SplashOverlay(root, version="1.3.0", on_done=lambda: calls.append("done"))
        overlay._width, overlay._height = 1280, 860
        overlay._layout()
        overlay._finish()

        assert overlay.canvas is None
        assert calls == ["done"]
        # 重复 finish 不应重复回调
        overlay._finish()
        assert calls == ["done"]
    finally:
        root.destroy()
