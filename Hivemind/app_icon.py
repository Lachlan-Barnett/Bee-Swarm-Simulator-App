import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
COMB = (255, 214, 102, 255)
INK = (22, 24, 29, 255)
SPARK = (255, 247, 214, 255)


def _hexagon(cx, cy, radius, turn=-30):
    return [(cx + radius * math.cos(math.radians(60 * i + turn)), cy + radius * math.sin(math.radians(60 * i + turn)))
            for i in range(6)]


def make_icon(size=256):
    """Six honeycomb cells linked to a glowing centre: the hive thinking as one."""
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    centre = big / 2
    line = round(big * 0.022)
    draw.polygon(_hexagon(centre, centre, big * 0.48), fill=HONEY_DARK)
    draw.polygon(_hexagon(centre, centre, big * 0.43), fill=INK)
    ring = big * 0.25
    nodes = [(centre + ring * math.cos(math.radians(60 * i - 90)), centre + ring * math.sin(math.radians(60 * i - 90)))
             for i in range(6)]
    for i, (x, y) in enumerate(nodes):
        nx, ny = nodes[(i + 1) % 6]
        draw.line([(x, y), (nx, ny)], fill=HONEY_DARK, width=line)
        draw.line([(centre, centre), (x, y)], fill=HONEY, width=line)
    cell = big * 0.075
    for x, y in nodes:
        draw.polygon(_hexagon(x, y, cell), fill=COMB)
        draw.polygon(_hexagon(x, y, cell * 0.55), fill=HONEY)
    draw.polygon(_hexagon(centre, centre, cell * 1.35), fill=HONEY)
    draw.polygon(_hexagon(centre, centre, cell * 0.8), fill=SPARK)
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path):
    make_icon(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
