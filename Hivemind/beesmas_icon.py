import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
INK = (22, 24, 29, 255)
TREE = (62, 168, 96, 255)
TRUNK = (120, 72, 30, 255)
STAR = (255, 247, 214, 255)
BAUBLE = (230, 70, 70, 255)


def _hexagon(cx, cy, radius):
    return [(cx + radius * math.cos(math.radians(60 * i - 30)), cy + radius * math.sin(math.radians(60 * i - 30)))
            for i in range(6)]


def _star(cx, cy, outer, inner):
    return [(cx + (outer if i % 2 == 0 else inner) * math.cos(math.radians(36 * i - 90)),
             cy + (outer if i % 2 == 0 else inner) * math.sin(math.radians(36 * i - 90))) for i in range(10)]


def make_icon(size=256):
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    centre = big / 2
    line = round(big * 0.022)
    draw.polygon(_hexagon(centre, centre, big * 0.48), fill=HONEY_DARK)
    draw.polygon(_hexagon(centre, centre, big * 0.43), fill=HONEY)
    floor = centre + big * 0.25
    draw.rectangle([centre - big * 0.04, floor - big * 0.06, centre + big * 0.04, floor + big * 0.02], fill=TRUNK,
                   outline=INK, width=line)
    for top, bottom, half in ((-0.2, 0.0, 0.14), (-0.1, 0.1, 0.19), (0.0, 0.2, 0.24)):
        draw.polygon([(centre, centre + big * top), (centre - big * half, centre + big * bottom),
                      (centre + big * half, centre + big * bottom)], fill=TREE, outline=INK, width=line)
    for dx, dy in ((-0.08, 0.06), (0.1, 0.15), (0.04, -0.03), (-0.13, 0.17)):
        r = big * 0.025
        draw.ellipse([centre + big * dx - r, centre + big * dy - r, centre + big * dx + r, centre + big * dy + r],
                     fill=BAUBLE, outline=INK, width=round(line * 0.6))
    draw.polygon(_star(centre, centre - big * 0.22, big * 0.08, big * 0.035), fill=STAR, outline=INK, width=line)
    return image.resize((size, size), Image.LANCZOS)
