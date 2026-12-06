"""生成 MathPrinter 的 macOS 应用图标（1024px PNG + .icns）。"""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
ICONSET = BUILD / "MathPrinter.iconset"
SIZE = 1024
RADIUS = 224


def _gradient() -> Image.Image:
    y, x = np.mgrid[0:SIZE, 0:SIZE]
    t = (x / SIZE * 0.65 + y / SIZE * 0.35).clip(0.0, 1.0)

    start = np.array([10, 132, 255], dtype=float)   # #0A84FF
    end = np.array([94, 92, 230], dtype=float)      # #5E5CE6
    rgb = start[None, None, :] * (1 - t[..., None]) + end[None, None, :] * t[..., None]
    return Image.fromarray(rgb.astype(np.uint8), "RGB").convert("RGBA")


def _curve_points(phase: float, amplitude: float, lift: float) -> list[tuple[float, float]]:
    points = []
    for i in range(241):
        x = 132 + (SIZE - 264) * i / 240
        y = SIZE * 0.56 + lift - amplitude * math.sin((x / SIZE) * math.pi * 3.1 + phase)
        points.append((x, y))
    return points


def make_icon() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)

    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((64, 64, 960, 960), radius=RADIUS, fill=255)

    body = _gradient()

    # 顶部高光，让圆角方块更像 Apple 图标。
    highlight = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(highlight, "RGBA")
    hdraw.rounded_rectangle((64, 64, 960, 960), radius=RADIUS, fill=(255, 255, 255, 0))
    hdraw.ellipse((40, -260, 984, 620), fill=(255, 255, 255, 42))
    body = Image.alpha_composite(body, highlight)

    draw = ImageDraw.Draw(body, "RGBA")

    # 细网格，暗示坐标系。
    for i in range(1, 8):
        offset = 132 + (SIZE - 264) * i / 8
        draw.line((offset, 170, offset, 854), fill=(255, 255, 255, 26), width=3)
        draw.line((170, offset, 854, offset), fill=(255, 255, 255, 26), width=3)

    # 坐标轴。
    draw.line((132, SIZE * 0.58, 892, SIZE * 0.58), fill=(255, 255, 255, 96), width=7)
    draw.line((SIZE * 0.5, 170, SIZE * 0.5, 854), fill=(255, 255, 255, 96), width=7)

    # 两条曲线：一条白色，一条浅青色。先画在独立图层上轻微模糊，
    # 消除折线圆角接头在粗线下产生的锯齿。
    curves = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    curve_draw = ImageDraw.Draw(curves, "RGBA")

    def stroke(points: list[tuple[float, float]], color: tuple[int, int, int, int], radius: int) -> None:
        for x, y in points:
            curve_draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)

    stroke(_curve_points(0.0, 156, 0), (255, 255, 255, 245), 15)
    stroke(_curve_points(math.pi / 2.0, 156, -8), (170, 240, 255, 235), 15)
    body = Image.alpha_composite(body, curves.filter(ImageFilter.GaussianBlur(0.6)))
    draw = ImageDraw.Draw(body, "RGBA")

    # 交点：白心蓝环。
    crossing = (SIZE * 0.5, SIZE * 0.56 - 156 * math.sin(math.pi * 3.1 * 0.5))
    draw.ellipse(
        (
            crossing[0] - 44,
            crossing[1] - 44,
            crossing[0] + 44,
            crossing[1] + 44,
        ),
        fill=(255, 255, 255, 255),
        outline=(10, 132, 255, 255),
        width=18,
    )

    # 轻微外阴影。
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow, "RGBA")
    sdraw.rounded_rectangle((84, 96, 940, 968), radius=RADIUS, fill=(10, 20, 50, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(30))

    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon = Image.alpha_composite(icon, shadow)
    body.putalpha(mask)
    icon = Image.alpha_composite(icon, body)

    png = BUILD / "MathPrinter-1024.png"
    icon.save(png)

    if ICONSET.exists():
        shutil.rmtree(ICONSET)
    ICONSET.mkdir(parents=True)
    for base in (16, 32, 64, 128, 256, 512):
        icon.resize((base, base), Image.LANCZOS).save(ICONSET / f"icon_{base}x{base}.png")
        icon.resize((base * 2, base * 2), Image.LANCZOS).save(
            ICONSET / f"icon_{base}x{base}@2x.png"
        )

    icns = BUILD / "MathPrinter.icns"
    subprocess.run(
        ["iconutil", "-c", "icns", str(ICONSET), "-o", str(icns)],
        check=True,
    )
    print(f"icon: {icns}")
    return icns


if __name__ == "__main__":
    make_icon()
