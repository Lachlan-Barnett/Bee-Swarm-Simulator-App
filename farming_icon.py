import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
INK = (22, 24, 29, 255)
BAR = (255, 247, 214, 255)
ARROW = (98, 211, 148, 255)


def _hexagon(cx, cy, radius):
    return [(cx + radius * math.cos(math.radians(60 * i - 30)), cy + radius * math.sin(math.radians(60 * i - 30)))
            for i in range(6)]


def make_icon(size=256):
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    centre = big / 2
    line = round(big * 0.025)
    draw.polygon(_hexagon(centre, centre, big * 0.48), fill=HONEY_DARK)
    draw.polygon(_hexagon(centre, centre, big * 0.43), fill=HONEY)
    floor = centre + big * 0.2
    bar_width = big * 0.1
    for i, height in enumerate((0.14, 0.23, 0.32)):
        left = centre - big * 0.2 + i * big * 0.14
        draw.rounded_rectangle([left, floor - big * height, left + bar_width, floor], radius=big * 0.015,
                               fill=BAR, outline=INK, width=line)
    draw.line([(centre - big * 0.24, floor + line), (centre + big * 0.24, floor + line)], fill=INK, width=line)
    tail = (centre - big * 0.2, centre - big * 0.02)
    head = (centre + big * 0.16, centre - big * 0.26)
    draw.line([tail, head], fill=INK, width=round(line * 2.6))
    draw.line([tail, head], fill=ARROW, width=round(line * 1.4))
    tip = big * 0.08
    angle = math.atan2(head[1] - tail[1], head[0] - tail[0])
    wings = [(head[0] - tip * math.cos(angle - a), head[1] - tip * math.sin(angle - a)) for a in (0.55, -0.55)]
    draw.polygon([(head[0] + tip * 0.3 * math.cos(angle), head[1] + tip * 0.3 * math.sin(angle)), *wings],
                 fill=ARROW, outline=INK, width=round(line * 0.8))
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path):
    make_icon(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
