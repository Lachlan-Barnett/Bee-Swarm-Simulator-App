import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from app_paths import APP_DIR


TEMPLATE_DIR = APP_DIR / "templates"
NAME_TEMPLATE_DIR = TEMPLATE_DIR / "names"
GLYPH_TEMPLATE_DIR = TEMPLATE_DIR / "glyphs"
TINY_GLYPH_TEMPLATE_DIR = TEMPLATE_DIR / "glyphs_tiny"

BAND_PROBE_XS = (300, 302, 304, 306)
MIN_CARD_SHADE = 200
NAME_BRIGHTER_BY = range(3, 17)
SHADE_TOLERANCE = 3
NAME_BAND_HEIGHTS = range(12, 37)
DESC_BAND_HEIGHTS = range(40, 57)

NAME_X0, NAME_X1 = 100, 300
REFERENCE_CARD_WIDTH = 310
NAME_TEMPLATE_HEIGHT = 32
FULL_NAME_BAND_MIN_HEIGHT = 28
NAME_MATCH_MAX_DIFF = 6.0
NAME_MIN_MARGIN = 2.0
EXTRA_TEMPLATE_SEPARATOR = "__"

QTY_X0, QTY_X1 = 0, 96
TEXT_FILL = (243, 243, 251)
TEXT_FILL_TOLERANCE = 6
MIN_GLYPH_HEIGHT = 5
MAX_GLYPH_GAP = 6
GLYPH_SIZE_SLACK = 1
GLYPH_MAX_ASPECT_DIFF = 0.15
GLYPH_MATCH_MAX_DIFF = 0.25
TINY_GLYPH_MATCH_MAX_DIFF = 0.55
GLYPH_MIN_MARGIN = 0.1
TINY_UPSCALE = 4
TINY_LIGHT = 190
TINY_MAX_TINT = 25
PANEL_SHADES = [(212, 221, 218), (234, 238, 237), (244, 247, 246)]
PANEL_SHADE_TOLERANCE = 4

DISPLAY_ALIASES = {"Coconuts": "Coconut", "Magic Beans": "Magic Bean"}
GLYPH_FILE_CHARS = {"slash": "/"}


def find_cards(im):
    gray = im.convert("L")
    if gray.width <= max(BAND_PROBE_XS):
        return []
    shades = [max(gray.getpixel((x, y)) for x in BAND_PROBE_XS) for y in range(gray.height)]

    runs, start = [], 0
    for y in range(1, len(shades) + 1):
        if y == len(shades) or abs(shades[y] - shades[start]) > SHADE_TOLERANCE:
            runs.append((start, y, shades[start]))
            start = y

    cards = []
    for (a0, a1, a_shade), (b0, b1, b_shade) in zip(runs, runs[1:]):
        if (min(a_shade, b_shade) >= MIN_CARD_SHADE and a1 - a0 in NAME_BAND_HEIGHTS and b1 - b0 in DESC_BAND_HEIGHTS
                and a_shade - b_shade in NAME_BRIGHTER_BY):
            cards.append((a0, b0, b1))
    return cards


def name_band(im, card):
    top, desc_top, _ = card
    return im.crop((NAME_X0, top, NAME_X1, desc_top)).convert("L")


def _mean_abs_diff(a, b):
    if a.size != b.size:
        return float("inf")
    return sum(abs(p - q) for p, q in zip(a.tobytes(), b.tobytes())) / (a.width * a.height)


def load_name_templates():
    return {p.stem: Image.open(p).convert("L") for p in NAME_TEMPLATE_DIR.glob("*.png")}


def template_item_name(stem):
    return stem.split(EXTRA_TEMPLATE_SEPARATOR)[0]


def bottom_rows(im, height):
    return im.crop((0, im.height - height, im.width, im.height))


def to_template_height(band):
    if band.height >= NAME_TEMPLATE_HEIGHT:
        return bottom_rows(band, NAME_TEMPLATE_HEIGHT)
    padded = Image.new("L", (band.width, NAME_TEMPLATE_HEIGHT), band.getpixel((0, 0)))
    padded.paste(band, (0, NAME_TEMPLATE_HEIGHT - band.height))
    return padded


def band_difference(a, b):
    rows = min(a.height, b.height)
    return _mean_abs_diff(bottom_rows(a, rows), bottom_rows(b, rows))


def match_name(band, templates):
    best_per_item = {}
    for stem, tmpl in templates.items():
        item = template_item_name(stem)
        best_per_item[item] = min(best_per_item.get(item, float("inf")), band_difference(band, tmpl))
    scores = sorted((diff, item) for item, diff in best_per_item.items())
    if not scores or scores[0][0] > NAME_MATCH_MAX_DIFF:
        return None
    if len(scores) > 1 and scores[1][0] - scores[0][0] < NAME_MIN_MARGIN:
        return None
    return DISPLAY_ALIASES.get(scores[0][1], scores[0][1])


def _is_fill(px):
    return all(abs(c - f) <= TEXT_FILL_TOLERANCE for c, f in zip(px, TEXT_FILL))


def _is_tiny_light(px):
    return min(px) >= TINY_LIGHT and max(px) - min(px) <= TINY_MAX_TINT


EIGHT_NEIGHBOURS = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
FOUR_NEIGHBOURS = [(-1, 0), (1, 0), (0, -1), (0, 1)]


def _components(im, box, is_text=_is_fill, neighbours=EIGHT_NEIGHBOURS):
    x0, y0, x1, y1 = box
    px = im.load()
    seen, comps = set(), []
    for y in range(y0, y1):
        for x in range(x0, x1):
            if (x, y) in seen or not is_text(px[x, y]):
                continue
            stack, pts = [(x, y)], []
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop()
                pts.append((cx, cy))
                for dx, dy in neighbours:
                    nx, ny = cx + dx, cy + dy
                    if x0 <= nx < x1 and y0 <= ny < y1 and (nx, ny) not in seen and is_text(px[nx, ny]):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            comps.append({"pts": pts, "box": (min(xs), min(ys), max(xs) + 1, max(ys) + 1)})
    return comps


def _thin_slashes(fragments):
    fragments = sorted(fragments, key=lambda c: c["box"][0])
    clusters = []
    for frag in fragments:
        if clusters and frag["box"][0] - clusters[-1][-1]["box"][2] <= 1:
            clusters[-1].append(frag)
        else:
            clusters.append([frag])
    slashes = []
    for cluster in clusters:
        pts = [p for frag in cluster for p in frag["pts"]]
        box = (min(f["box"][0] for f in cluster), min(f["box"][1] for f in cluster),
               max(f["box"][2] for f in cluster), max(f["box"][3] for f in cluster))
        if len(cluster) > 1 and box[3] - box[1] >= MIN_GLYPH_HEIGHT:
            slashes.append({"pts": pts, "box": box, "char": "/"})
    return slashes


def quantity_glyphs(im, card):
    top, desc_top, bottom = card
    all_comps = _components(im, (QTY_X0, desc_top, QTY_X1, min(bottom, im.height)))
    comps = [c for c in all_comps if c["box"][3] - c["box"][1] >= MIN_GLYPH_HEIGHT]
    comps += _thin_slashes([c for c in all_comps if c["box"][3] - c["box"][1] < MIN_GLYPH_HEIGHT])
    if not comps:
        return []
    comps.sort(key=lambda c: c["box"][2], reverse=True)

    anchor = comps[0]["box"]
    line = [comps[0]]
    for c in comps[1:]:
        b = c["box"]
        overlap = min(b[3], anchor[3]) - max(b[1], anchor[1])
        if overlap < 0.5 * min(b[3] - b[1], anchor[3] - anchor[1]):
            continue
        if line[-1]["box"][0] - b[2] > MAX_GLYPH_GAP:
            break
        line.append(c)
    return list(reversed(line))


def glyph_mask(comp):
    x0, y0, x1, y1 = comp["box"]
    return frozenset((x - x0, y - y0) for x, y in comp["pts"]), (x1 - x0, y1 - y0)


def load_glyph_templates(folder=GLYPH_TEMPLATE_DIR):
    templates = []
    for p in folder.glob("*.png"):
        label = p.stem.split("_")[0]
        im = Image.open(p).convert("L")
        pts = frozenset((x, y) for y in range(im.height) for x in range(im.width) if im.getpixel((x, y)) > 127)
        templates.append((GLYPH_FILE_CHARS.get(label, label), pts, im.size))
    return templates


def _rescale_mask(mask, size, new_size):
    im = Image.new("L", size, 0)
    for x, y in mask:
        im.putpixel((x, y), 255)
    im = im.resize(new_size, Image.BILINEAR)
    return frozenset((x, y) for y in range(im.height) for x in range(im.width) if im.getpixel((x, y)) >= 128)


def _mask_mismatch(a, a_size, b, b_size):
    if abs(a_size[0] - b_size[0]) > GLYPH_SIZE_SLACK or abs(a_size[1] - b_size[1]) > GLYPH_SIZE_SLACK:
        if abs(a_size[0] / a_size[1] - b_size[0] / b_size[1]) > GLYPH_MAX_ASPECT_DIFF:
            return float("inf")
        a, a_size = _rescale_mask(a, a_size, b_size), b_size
    best = float("inf")
    for dx in range(-GLYPH_SIZE_SLACK, GLYPH_SIZE_SLACK + 1):
        for dy in range(-GLYPH_SIZE_SLACK, GLYPH_SIZE_SLACK + 1):
            shifted = {(x + dx, y + dy) for x, y in b}
            best = min(best, len(a ^ shifted) / max(len(a), len(b)))
    return best


def classify_glyph(comp, templates, max_diff=GLYPH_MATCH_MAX_DIFF):
    if "char" in comp:
        return comp["char"]
    mask, size = glyph_mask(comp)
    per_char = {}
    for char, t_mask, t_size in templates:
        per_char[char] = min(per_char.get(char, float("inf")), _mask_mismatch(mask, size, t_mask, t_size))
    ranked = sorted(per_char.items(), key=lambda kv: kv[1])
    if not ranked or ranked[0][1] > max_diff:
        return None
    if len(ranked) > 1 and ranked[1][1] - ranked[0][1] < GLYPH_MIN_MARGIN:
        return None
    return ranked[0][0]


def tiny_quantity_glyphs(im, card):
    _, desc_top, bottom = card
    region = im.crop((QTY_X0, desc_top, QTY_X1, min(bottom, im.height)))
    px = region.load()
    for y in range(region.height):
        for x in range(region.width):
            if any(all(abs(c - p) <= PANEL_SHADE_TOLERANCE for c, p in zip(px[x, y], shade)) for shade in PANEL_SHADES):
                px[x, y] = (0, 0, 0)
    s = TINY_UPSCALE
    big = region.resize((region.width * s, region.height * s), Image.BICUBIC)
    comps = [c for c in _components(big, (0, 0, big.width, big.height), _is_tiny_light, FOUR_NEIGHBOURS)
             if 4 * s <= c["box"][3] - c["box"][1] <= 12 * s and c["box"][2] - c["box"][0] <= 9 * s]
    if not comps:
        return []
    comps.sort(key=lambda c: c["box"][2], reverse=True)
    anchor_bottom = comps[0]["box"][3]
    line = [comps[0]]
    for c in comps[1:]:
        if abs(c["box"][3] - anchor_bottom) > 2 * s:
            continue
        if line[-1]["box"][0] - c["box"][2] > MAX_GLYPH_GAP * s:
            break
        line.append(c)
    return list(reversed(line))


_tiny_templates = None


def load_tiny_glyph_templates():
    global _tiny_templates
    if _tiny_templates is None:
        _tiny_templates = load_glyph_templates(TINY_GLYPH_TEMPLATE_DIR) if TINY_GLYPH_TEMPLATE_DIR.exists() else []
    return _tiny_templates


def reset_tiny_templates():
    global _tiny_templates
    _tiny_templates = None


def parse_quantity(raw):
    if "?" in raw or not raw:
        return None
    if raw.startswith("x") and raw[1:].isdigit():
        return int(raw[1:])
    parts = raw.split("/")
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        return int(parts[0])
    return None


def read_quantity(im, card, glyph_templates):
    chars = [classify_glyph(c, glyph_templates) for c in quantity_glyphs(im, card)]
    raw = "".join(c or "?" for c in chars)
    qty = parse_quantity(raw)
    if qty is None and raw:
        tiny = [classify_glyph(c, load_tiny_glyph_templates(), TINY_GLYPH_MATCH_MAX_DIFF) for c in tiny_quantity_glyphs(im, card)]
        tiny_raw = "".join(c or "?" for c in tiny)
        tiny_qty = parse_quantity(tiny_raw)
        if tiny_qty is not None:
            return tiny_raw, tiny_qty
        if tiny_raw:
            raw = tiny_raw
    return raw, qty


def process_image(im, name_templates=None, glyph_templates=None):
    name_templates = name_templates if name_templates is not None else load_name_templates()
    glyph_templates = glyph_templates if glyph_templates is not None else load_glyph_templates()
    rows = []
    for card in find_cards(im):
        name = match_name(name_band(im, card), name_templates)
        qty_raw, qty = read_quantity(im, card, glyph_templates) if name else ("", None)
        rows.append({"card": card, "name": name, "qty_raw": qty_raw, "qty": qty})
    return rows


def _debug_font():
    try:
        return ImageFont.truetype("arial.ttf", 14)
    except OSError:
        return ImageFont.load_default()


def build_debug_image(im, rows):
    annotated = im.convert("RGB")
    draw = ImageDraw.Draw(annotated)
    font = _debug_font()
    for row in rows:
        top, desc_top, bottom = row["card"]
        draw.rectangle([NAME_X0, top, NAME_X1, desc_top - 1], outline="red", width=2)
        for c in quantity_glyphs(im, row["card"]) if row["name"] else []:
            draw.rectangle(list(c["box"]), outline="lime", width=1)
        label = f"{row['name'] or '(not tracked)'} | {row['qty_raw']!r} -> {row['qty']}"
        draw.rectangle([NAME_X0, desc_top + 2, NAME_X0 + 200, desc_top + 18], fill="black")
        draw.text((NAME_X0 + 2, desc_top + 2), label, fill="yellow", font=font)
    return annotated


def record_positions(positions, rows, screen_index):
    for card_index, row in enumerate(rows):
        if row["name"]:
            key = (-screen_index, card_index)
            positions[row["name"]] = min(positions.get(row["name"], key), key)
