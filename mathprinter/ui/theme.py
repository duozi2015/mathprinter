"""亮色 Apple 风格的设计 token。"""

from __future__ import annotations

from dataclasses import dataclass

from ..model import LIGHT_PALETTE


@dataclass(frozen=True)
class Palette:
    # 背景与表面
    bg: str = "#F5F5F7"
    surface: str = "#FBFBFD"
    surface_alt: str = "#F7F8FA"
    card: str = "#FFFFFF"
    hover: str = "#F5F9FF"

    # 文字
    text: str = "#1D1D1F"
    text_secondary: str = "#6E6E73"
    text_tertiary: str = "#8E8E93"

    # 线与边界
    separator: str = "#E5E5EA"
    border: str = "#D2D2D7"

    # 主色
    accent: str = "#0071E3"
    accent_hover: str = "#0077ED"
    accent_pressed: str = "#0062CC"
    accent_soft: str = "#E8F1FD"

    # 状态
    success: str = "#248A3D"
    success_fill: str = "#34C759"
    success_soft: str = "#EAF7EE"
    danger: str = "#D70015"
    danger_fill: str = "#FF3B30"
    danger_soft: str = "#FDECEA"
    warning: str = "#C93400"
    warning_fill: str = "#FF9500"
    warning_soft: str = "#FFF4E5"

    # 曲线辅助色（仅用于图标/强调）
    purple: str = "#8944AB"
    purple_fill: str = "#AF52DE"
    pink: str = "#D7005A"
    pink_fill: str = "#FF2D55"
    teal: str = "#0071A4"
    teal_fill: str = "#5AC8FA"
    indigo: str = "#3634A3"
    indigo_fill: str = "#5856D6"
    yellow: str = "#B25000"
    yellow_fill: str = "#FFCC00"


LIGHT = Palette()

# 亮色背景下仍然清晰的 8 色曲线调色板
CURVE_PALETTE = LIGHT_PALETTE

FONT = "PingFang SC"
FONT_LATIN = "Helvetica Neue"
MONO = "Menlo"

RADIUS_SM = 10
RADIUS_MD = 14
RADIUS_LG = 18
RADIUS_XL = 24

# 动效时长（秒）
MOTION_FAST = 0.12
MOTION_NORMAL = 0.18
MOTION_SLOW = 0.24
