import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
COMB = (255, 214, 102, 255)
INK = (22, 24, 29, 255)


def _hexagon(cx, cy, radius):
    return [(cx + radius * math.cos(math.radians(60 * i - 30)), cy + radius * math.sin(math.radians(60 * i - 30)))
            for i in range(6)]


def make_icon(size=256):
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    centre = big / 2
    draw.polygon(_hexagon(centre, centre, big * 0.48), fill=HONEY_DARK)
    draw.polygon(_hexagon(centre, centre, big * 0.43), fill=HONEY)
    cell = big * 0.105
    for dx, dy in ((0, 0), (1.73, 0), (-1.73, 0), (0.87, 1.5), (-0.87, 1.5), (0.87, -1.5), (-0.87, -1.5)):
        cx, cy = centre + dx * cell, centre + dy * cell
        draw.polygon(_hexagon(cx, cy, cell * 0.92), fill=COMB)
        draw.polygon(_hexagon(cx, cy, cell * 0.62), fill=HONEY)
    draw.polygon(_hexagon(centre, centre, cell * 0.62), fill=INK)
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path):
    make_icon(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
