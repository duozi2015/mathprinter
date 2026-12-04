"""Pillow 生成的磨砂玻璃、圆角卡片与阴影。"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter

from .theme import LIGHT

RGB = tuple[int, int, int]


def hex_to_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def mix(color_a: str, color_b: str, t: float) -> str:
    """在两个 #RRGGBB 之间插值，t=0 返回 a，t=1 返回 b。"""
    t = max(0.0, min(1.0, t))
    a = hex_to_rgb(color_a)
    b = hex_to_rgb(color_b)
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


@lru_cache(maxsize=1)
def frost_texture(size: tuple[int, int] = (1200, 900)) -> Image.Image:
    """一张柔和的彩色磨砂底图，供卡片裁切使用。"""
    w, h = size
    image = Image.new("RGB", size, hex_to_rgb(LIGHT.bg))
    draw = ImageDraw.Draw(image, "RGBA")

    blobs = [
        (0.12, 0.10, 0.42, "#DCEBFF", 120),
        (0.86, 0.18, 0.38, "#FCE7F3", 105),
        (0.68, 0.84, 0.44, "#E8E4FF", 95),
        (0.18, 0.76, 0.36, "#DFF7F1", 95),
        (0.48, 0.46, 0.32, "#FFF1DC", 80),
    ]
    for cx, cy, radius, color, alpha in blobs:
        x, y = cx * w, cy * h
        r = radius * max(w, h)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(*hex_to_rgb(color), alpha))

    image = image.filter(ImageFilter.GaussianBlur(120))

    # 轻微颗粒，消除大面积渐变的色带
    noise = Image.effect_noise(size, 10).convert("RGB")
    image = Image.blend(image, noise, 0.012)
    return image


def _shadow_layer(
    size: tuple[int, int],
    radius: int,
    offset: tuple[int, int],
    blur: int,
    alpha: int,
    inset: int,
) -> Image.Image:
    w, h = size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle(
        [inset, inset + offset[1], w - inset - 1 + offset[0], h - inset - 1 + offset[1]],
        radius=radius,
        fill=(15, 23, 42, alpha),
    )
    return layer.filter(ImageFilter.GaussianBlur(blur))


def card_image(
    size: tuple[int, int],
    radius: int,
    fill: str,
    backdrop: str,
    *,
    border: str | None = None,
    border_width: int = 1,
    shadow: bool = True,
    texture: Image.Image | None = None,
    tint_alpha: float = 0.72,
    top_highlight: bool = True,
) -> tuple[Image.Image, int]:
    """生成一张卡片，返回 (图片, 阴影/内边距)。

    阴影直接合成在 backdrop 上，因此 Canvas 的 bg 必须是同一个颜色。
    """
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    margin = 14 if shadow else 0
    margin = min(margin, max(0, min(w, h) // 4))
    radius = max(2, min(radius, max(2, min(w, h) // 2)))

    canvas = Image.new("RGB", (w, h), hex_to_rgb(backdrop))

    if shadow and w > 2 * margin + 4 and h > 2 * margin + 4:
        shadow_layer = _shadow_layer(
            (w, h),
            radius,
            (0, 3),
            blur=10,
            alpha=30,
            inset=margin,
        )
        canvas = Image.alpha_composite(canvas.convert("RGBA"), shadow_layer).convert("RGB")

    body_w = max(1, w - 2 * margin)
    body_h = max(1, h - 2 * margin)
    body = Image.new("RGBA", (body_w, body_h), (0, 0, 0, 0))

    if texture is not None:
        tex = texture.resize((body_w, body_h)).convert("RGBA")
        body.alpha_composite(tex)
        tint = Image.new("RGBA", (body_w, body_h), (*hex_to_rgb(fill), int(255 * tint_alpha)))
        body.alpha_composite(tint)
    else:
        body = Image.new("RGBA", (body_w, body_h), (*hex_to_rgb(fill), 255))

    body_radius = max(2, min(radius, body_w // 2, body_h // 2))
    mask = Image.new("L", (body_w, body_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, body_w - 1, body_h - 1], radius=body_radius, fill=255
    )
    body.putalpha(mask)

    if border:
        draw = ImageDraw.Draw(body)
        draw.rounded_rectangle(
            [0, 0, body_w - 1, body_h - 1],
            radius=body_radius,
            outline=(*hex_to_rgb(border), 255),
            width=border_width,
        )

    if top_highlight and body_h > 3:
        draw = ImageDraw.Draw(body)
        draw.line(
            [(body_radius, 1), (body_w - body_radius - 1, 1)],
            fill=(255, 255, 255, 170),
            width=1,
        )

    canvas.paste(body, (margin, margin), body)
    return canvas, margin


def rounded_image(
    size: tuple[int, int],
    radius: int,
    fill: str,
    backdrop: str,
    *,
    border: str | None = None,
    border_width: int = 1,
    shadow: bool = False,
    shadow_inset: int = 3,
) -> Image.Image:
    """无纹理的圆角矩形（用于列表行、分段控件、状态胶囊）。"""
    w, h = max(1, int(size[0])), max(1, int(size[1]))
    radius = max(2, min(radius, w // 2, h // 2))
    canvas = Image.new("RGB", (w, h), hex_to_rgb(backdrop))

    if shadow and w > 2 * shadow_inset + 4 and h > 2 * shadow_inset + 4:
        layer = _shadow_layer(
            (w, h),
            radius,
            (0, 2),
            blur=5,
            alpha=36,
            inset=shadow_inset,
        )
        canvas = Image.alpha_composite(canvas.convert("RGBA"), layer).convert("RGB")

    inset = shadow_inset if shadow else 0
    body_w = max(1, w - 2 * inset)
    body_h = max(1, h - 2 * inset)
    body = Image.new("RGBA", (body_w, body_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(body)
    draw.rounded_rectangle(
        [0, 0, body_w - 1, body_h - 1],
        radius=max(2, min(radius, body_w // 2, body_h // 2)),
        fill=(*hex_to_rgb(fill), 255),
        outline=(*hex_to_rgb(border), 255) if border else None,
        width=border_width,
    )
    canvas.paste(body, (inset, inset), body)
    return canvas
