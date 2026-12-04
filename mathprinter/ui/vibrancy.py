"""macOS 原生窗口外观：亮色标题栏 + 标题栏毛玻璃。"""

from __future__ import annotations

import sys

from .glass import hex_to_rgb


def apply_macos_chrome(root, bg: str = "#F5F5F7") -> bool:
    """尝试启用 macOS 原生标题栏毛玻璃。

    失败时返回 False，界面仍然使用 Pillow 磨砂卡片，不影响可用性。
    """
    if sys.platform != "darwin":
        return False

    try:
        from AppKit import (  # type: ignore
            NSAppearance,
            NSAppearanceNameAqua,
            NSApplication,
            NSColor,
            NSTitlebarSeparatorStyleNone,
            NSVisualEffectBlendingModeBehindWindow,
            NSVisualEffectMaterialHeaderView,
            NSVisualEffectStateActive,
            NSVisualEffectView,
            NSWindowBelow,
            NSWindowTitleHidden,
        )
    except Exception:  # noqa: BLE001 - 未安装 pyobjc
        return False

    try:
        root.update_idletasks()
        root.update()

        app = NSApplication.sharedApplication()
        aqua = NSAppearance.appearanceNamed_(NSAppearanceNameAqua)
        if aqua is not None:
            app.setAppearance_(aqua)

        window = next((item for item in app.windows() if item.title() == root.title()), None)
        if window is None:
            return False

        if aqua is not None:
            window.setAppearance_(aqua)
        window.setTitlebarAppearsTransparent_(True)
        window.setTitleVisibility_(NSWindowTitleHidden)
        window.setMovableByWindowBackground_(True)

        try:
            window.setTitlebarSeparatorStyle_(NSTitlebarSeparatorStyleNone)
        except Exception:  # noqa: BLE001 - 旧系统没有这个 API
            pass

        red, green, blue = hex_to_rgb(bg)
        window.setBackgroundColor_(
            NSColor.colorWithSRGBRed_green_blue_alpha_(
                red / 255.0, green / 255.0, blue / 255.0, 1.0
            )
        )

        parent = window.contentView().superview()
        if parent is not None:
            for view in parent.subviews():
                if view.className() == "NSTitlebarContainerView":
                    effect = NSVisualEffectView.alloc().initWithFrame_(view.bounds())
                    effect.setAutoresizingMask_(view.autoresizingMask())
                    effect.setMaterial_(NSVisualEffectMaterialHeaderView)
                    effect.setBlendingMode_(NSVisualEffectBlendingModeBehindWindow)
                    effect.setState_(NSVisualEffectStateActive)
                    view.addSubview_positioned_relativeTo_(effect, NSWindowBelow, None)
                    # 防止被 Python 垃圾回收
                    root._mp_titlebar_effect = effect
                    break
        return True
    except Exception:  # noqa: BLE001 - 任何原生调用失败都回退到 PIL 方案
        return False
