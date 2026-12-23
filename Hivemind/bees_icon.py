import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
COMB = (255, 214, 102, 255)
INK = (22, 24, 29, 255)
WING = (235, 245, 255, 255)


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
    wing = big * 0.13
    for side in (-1, 1):
        cx = centre + side * big * 0.12
        draw.ellipse([cx - wing, centre - big * 0.25, cx + wing, centre - big * 0.25 + wing * 1.6], fill=WING, outline=INK,
                     width=round(big * 0.015))
    body = [centre - big * 0.22, centre - big * 0.12, centre + big * 0.22, centre + big * 0.2]
    stripes = Image.new("RGBA", image.size, COMB)
    stripe_draw = ImageDraw.Draw(stripes)
    step = (body[2] - body[0]) / 5
    for i in (1, 3):
        stripe_draw.rectangle([body[0] + step * i, 0, body[0] + step * (i + 1), big], fill=INK)
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).ellipse(body, fill=255)
    image.paste(stripes, (0, 0), mask)
    draw.ellipse(body, outline=INK, width=round(big * 0.025))
    stinger = big * 0.09
    top = centre + big * 0.3
    draw.polygon([(centre, top - stinger * 0.9), (centre - stinger, top), (centre + stinger, top)], fill=INK)
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path):
    make_icon(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
