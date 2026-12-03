"""Generate the ImageView app icon without any external design assets."""

from __future__ import annotations

import math
import os

from PIL import Image, ImageDraw, ImageFilter


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
SIZE = 1024


def _rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    size = SIZE
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Background gradient, clipped to a rounded square.
    top = (33, 40, 50)
    bottom = (8, 10, 13)
    grad = Image.new("RGB", (1, size))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        gd.point((0, y), fill=_lerp(top, bottom, y / (size - 1)))
    grad = grad.resize((size, size))
    image.paste(grad, (0, 0), _rounded_mask(size, 220))

    # Subtle warm halo.
    halo = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse((size * 0.12, size * 0.06, size * 0.88, size * 0.82), fill=(230, 154, 85, 42))
    halo = halo.filter(ImageFilter.GaussianBlur(95))
    image.alpha_composite(Image.composite(halo, Image.new("RGBA", (size, size), (0, 0, 0, 0)), _rounded_mask(size, 220)))

    draw = ImageDraw.Draw(image)
    cx, cy = size * 0.5, size * 0.51
    outer = size * 0.285
    inner = size * 0.108

    # Six aperture blades.
    blade_colors = [
        (247, 183, 116),
        (230, 154, 85),
        (208, 129, 63),
        (238, 170, 99),
        (199, 118, 54),
        (222, 145, 76),
    ]
    for blade in range(6):
        base = math.radians(-90 + blade * 60)
        points = []
        steps = 18
        for step in range(steps + 1):
            angle = base + math.radians(4 + 52 * step / steps)
            points.append((cx + math.cos(angle) * outer, cy + math.sin(angle) * outer))
        a_in = base + math.radians(52)
        points.append((cx + math.cos(a_in) * inner, cy + math.sin(a_in) * inner))
        a_in2 = base + math.radians(8)
        points.append((cx + math.cos(a_in2) * inner, cy + math.sin(a_in2) * inner))
        draw.polygon(points, fill=blade_colors[blade])

    # Dark seams between blades.
    for blade in range(6):
        angle = math.radians(-90 + blade * 60)
        start = (cx + math.cos(angle) * inner * 0.94, cy + math.sin(angle) * inner * 0.94)
        end = (cx + math.cos(angle) * outer * 1.005, cy + math.sin(angle) * outer * 1.005)
        draw.line([start, end], fill=(12, 14, 18, 255), width=int(size * 0.017))

    # Front ring.
    ring_width = int(size * 0.022)
    draw.ellipse(
        (cx - outer, cy - outer, cx + outer, cy + outer),
        outline=(246, 176, 104, 235),
        width=ring_width,
    )

    # Open aperture in the middle.
    draw.regular_polygon((cx, cy, inner * 1.05), n_sides=6, rotation=30, fill=(10, 12, 16, 255))
    draw.regular_polygon(
        (cx, cy, inner * 0.8), n_sides=6, rotation=30, fill=(5, 6, 8, 255)
    )

    # Small top-left glint.
    glint = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glint)
    gd.arc(
        (cx - outer * 0.9, cy - outer * 0.9, cx + outer * 0.9, cy + outer * 0.9),
        198,
        258,
        fill=(255, 242, 218, 150),
        width=int(size * 0.016),
    )
    glint = glint.filter(ImageFilter.GaussianBlur(2))
    image.alpha_composite(glint)

    # Outer hairline.
    draw.rounded_rectangle(
        (2, 2, size - 3, size - 3),
        radius=220,
        outline=(78, 87, 100, 110),
        width=3,
    )

    logo = image.resize((512, 512), Image.Resampling.LANCZOS)
    logo.save(os.path.join(ASSETS, "logo.png"))
    logo.resize((64, 64), Image.Resampling.LANCZOS).save(os.path.join(ASSETS, "logo_64.png"))

    image.save(
        os.path.join(ASSETS, "app.ico"),
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    image.resize((256, 256), Image.Resampling.LANCZOS).save(os.path.join(ASSETS, "app_256.png"))
    print("wrote", os.path.join(ASSETS, "app.ico"))


if __name__ == "__main__":
    main()
