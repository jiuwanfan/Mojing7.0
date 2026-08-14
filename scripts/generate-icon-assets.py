from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
MASTER_SIZE = 1024
PNG_SIZES = (256, 128, 64, 48, 32, 24, 20, 16)


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def render_master() -> Image.Image:
    canvas = Image.new("RGBA", (MASTER_SIZE, MASTER_SIZE), (0, 0, 0, 0))

    # A restrained Windows-style tile keeps the mark readable on light and
    # dark desktops while preserving transparent outer corners.
    tile_box = (82, 82, 942, 942)
    tile_size = (tile_box[2] - tile_box[0], tile_box[3] - tile_box[1])
    tile_mask = rounded_mask(tile_size, 210)

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_shape = Image.new("RGBA", tile_size, (19, 93, 91, 54))
    shadow_shape.putalpha(tile_mask)
    shadow.alpha_composite(shadow_shape, (82, 104))
    shadow = shadow.filter(ImageFilter.GaussianBlur(34))
    canvas.alpha_composite(shadow)

    tile = Image.new("RGBA", tile_size, (244, 253, 252, 255))
    tile.putalpha(tile_mask)
    canvas.alpha_composite(tile, (tile_box[0], tile_box[1]))

    border = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle(tile_box, radius=210, outline=(108, 218, 212, 255), width=18)
    canvas.alpha_composite(border)

    nodes = (
        ((250, 230, 476, 456), 58, (31, 190, 182, 255)),
        ((474, 354, 700, 580), 58, (18, 147, 141, 255)),
        ((356, 526, 582, 752), 58, (102, 213, 206, 255)),
    )

    # A very small, soft internal shadow adds separation without introducing
    # glow or 3D styling at normal icon sizes.
    node_shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(node_shadow)
    for box, radius, _ in nodes:
        shifted = (box[0], box[1] + 10, box[2], box[3] + 10)
        shadow_draw.rounded_rectangle(shifted, radius=radius, fill=(12, 92, 89, 40))
    node_shadow = node_shadow.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(node_shadow)

    draw = ImageDraw.Draw(canvas)
    for box, radius, color in nodes:
        draw.rounded_rectangle(box, radius=radius, fill=color)

    return canvas


def save_assets() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = render_master()
    master.save(ASSETS / "mojing-icon-master.png", optimize=True)

    rendered: dict[int, Image.Image] = {}
    for size in PNG_SIZES:
        icon = master.resize((size, size), Image.Resampling.LANCZOS)
        if size <= 32:
            icon = icon.filter(ImageFilter.UnsharpMask(radius=0.7, percent=125, threshold=2))
        icon.save(ASSETS / f"mojing-icon-{size}.png", optimize=True)
        rendered[size] = icon

    # Pillow writes a single ICO containing the listed Windows icon frames.
    master.save(
        ASSETS / "mojing.ico",
        format="ICO",
        sizes=[(size, size) for size in (256, 128, 64, 48, 32, 24, 20, 16)],
        bitmap_format="png",
    )


if __name__ == "__main__":
    save_assets()
