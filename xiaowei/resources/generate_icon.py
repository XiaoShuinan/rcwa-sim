from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def rounded_rectangle_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def vertical_gradient(size: int, top_color: tuple[int, int, int], bottom_color: tuple[int, int, int]) -> Image.Image:
    image = Image.new("RGBA", (size, size), 0)
    px = image.load()
    for y in range(size):
        t = y / max(size - 1, 1)
        color = tuple(int(top_color[i] * (1 - t) + bottom_color[i] * t) for i in range(3))
        for x in range(size):
            px[x, y] = (*color, 255)
    return image


def build_icon(size: int = 1024) -> Image.Image:
    background = vertical_gradient(size, (231, 241, 255), (116, 159, 255))
    mask = rounded_rectangle_mask(size, size // 4)
    icon = Image.new("RGBA", (size, size), 0)
    icon.paste(background, (0, 0), mask)

    glow = Image.new("RGBA", (size, size), 0)
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((size * 0.58, size * 0.10, size * 1.05, size * 0.58), fill=(255, 255, 255, 48))
    glow = glow.filter(ImageFilter.GaussianBlur(size // 18))
    icon.alpha_composite(glow)

    draw = ImageDraw.Draw(icon)
    white = (255, 255, 255, 255)
    soft_white = (255, 255, 255, 160)

    # Stylized blaze sawtooth
    points = [
        (size * 0.18, size * 0.66),
        (size * 0.35, size * 0.34),
        (size * 0.35, size * 0.68),
        (size * 0.54, size * 0.36),
        (size * 0.54, size * 0.68),
        (size * 0.74, size * 0.38),
        (size * 0.74, size * 0.68),
        (size * 0.86, size * 0.68),
    ]
    draw.line(points, fill=white, width=size // 18, joint="curve")

    # Film layer ribbon
    ribbon = [
        (size * 0.15, size * 0.55),
        (size * 0.34, size * 0.25),
        (size * 0.53, size * 0.29),
        (size * 0.73, size * 0.31),
        (size * 0.89, size * 0.47),
    ]
    draw.line(ribbon, fill=soft_white, width=size // 26, joint="curve")

    # Micro sparkle
    draw.ellipse((size * 0.72, size * 0.17, size * 0.80, size * 0.25), fill=white)
    draw.ellipse((size * 0.77, size * 0.23, size * 0.83, size * 0.29), fill=(255, 255, 255, 170))

    return icon


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    asset_dir = root / "assets"
    asset_dir.mkdir(parents=True, exist_ok=True)

    icon = build_icon()
    png_path = asset_dir / "xiaowei.png"
    ico_path = asset_dir / "xiaowei.ico"
    icon.save(png_path)
    icon.save(ico_path, sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    print(png_path)
    print(ico_path)


if __name__ == "__main__":
    main()
