import math

from PIL import Image, ImageDraw

HONEY = (245, 184, 46, 255)
HONEY_DARK = (176, 116, 8, 255)
INK = (22, 24, 29, 255)
BULB = (255, 247, 214, 255)
GLOW = (255, 214, 102, 255)
BASE = (143, 152, 168, 255)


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
    bulb_y, bulb_r = centre - big * 0.06, big * 0.19
    for angle in range(-150, -20, 26):
        a = math.radians(angle)
        inner, outer = bulb_r * 1.22, bulb_r * 1.5
        draw.line([(centre + inner * math.cos(a), bulb_y + inner * math.sin(a)),
                   (centre + outer * math.cos(a), bulb_y + outer * math.sin(a))], fill=INK, width=line)
    neck = big * 0.085
    draw.ellipse([centre - bulb_r, bulb_y - bulb_r, centre + bulb_r, bulb_y + bulb_r], fill=BULB, outline=INK, width=line)
    draw.polygon([(centre - bulb_r * 0.75, bulb_y + bulb_r * 0.6), (centre + bulb_r * 0.75, bulb_y + bulb_r * 0.6),
                  (centre + neck, bulb_y + bulb_r * 1.25), (centre - neck, bulb_y + bulb_r * 1.25)],
                 fill=BULB, outline=INK, width=line)
    inset = line * 1.2
    draw.polygon([(centre - bulb_r * 0.72 + inset, bulb_y + bulb_r * 0.4), (centre + bulb_r * 0.72 - inset, bulb_y + bulb_r * 0.4),
                  (centre + bulb_r * 0.75 - inset, bulb_y + bulb_r * 0.6), (centre + neck - inset, bulb_y + bulb_r * 1.25 - inset),
                  (centre - neck + inset, bulb_y + bulb_r * 1.25 - inset), (centre - bulb_r * 0.75 + inset, bulb_y + bulb_r * 0.6)],
                 fill=BULB)
    filament = [(centre - bulb_r * 0.35, bulb_y + bulb_r * 0.2), (centre - bulb_r * 0.15, bulb_y - bulb_r * 0.15),
                (centre, bulb_y + bulb_r * 0.15), (centre + bulb_r * 0.15, bulb_y - bulb_r * 0.15),
                (centre + bulb_r * 0.35, bulb_y + bulb_r * 0.2)]
    draw.line(filament, fill=GLOW, width=round(line * 1.3), joint="curve")
    base_top = bulb_y + bulb_r * 1.25
    for i in range(3):
        top = base_top + i * big * 0.035
        inset = i * big * 0.008
        draw.rounded_rectangle([centre - neck - big * 0.01 + inset, top, centre + neck + big * 0.01 - inset,
                                top + big * 0.03], radius=big * 0.012, fill=BASE, outline=INK, width=round(line * 0.7))
    return image.resize((size, size), Image.LANCZOS)


def save_ico(path):
    make_icon(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
