import re

from bee_data import MAX_LEVEL, expected_denominator, known_bee
from bee_ocr import read_lines

TITLE = re.compile(r"(?:^|[^A-Za-z])[xX×]?\s*(?P<name>[A-Za-z][A-Za-z ]*?)\s*\(\s*L\s*[vV]\s*\S?\s*(?P<level>\d[\d ]?)")
PAIR = re.compile(r"(\d[\d,. ]*)\s*/\s*(\d[\d,. ]*)")
WINDOW_LEFT, WINDOW_TOP, WINDOW_RIGHT, WINDOW_BOTTOM = 3, 1, 17, 20
CLOSE_OFFSET = 1.1
ZOOMS = (2, 3)


def _number(text):
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def find_title(lines):
    for line in lines:
        match = TITLE.search(line.text)
        if match and "(" in line.text:
            return line, match
    return None, None


def window_box(title, screen_size):
    x0, y0, x1, y1 = title.box
    unit = max(y1 - y0, 8)
    return (max(0, round(x0 - WINDOW_LEFT * unit)), max(0, round(y0 - WINDOW_TOP * unit)),
            min(screen_size[0], round(x0 + WINDOW_RIGHT * unit)), min(screen_size[1], round(y0 + WINDOW_BOTTOM * unit)))


def close_point(title):
    first = title.words[0]
    if first[0].strip().lower() in ("x", "×"):
        return round((first[1] + first[3]) / 2), round((first[2] + first[4]) / 2)
    x0, y0, _, y1 = title.box
    return round(x0 - CLOSE_OFFSET * (y1 - y0)), round((y0 + y1) / 2)


def bond_pair(lines, level):
    wanted = expected_denominator(level)
    pairs = [(_number(a), _number(b)) for line in lines for a, b in PAIR.findall(line.text)]
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    for progress, needed in pairs:
        if needed == wanted and progress <= needed:
            return progress, needed
    return None


def parse(lines):
    title, match = find_title(lines)
    if title is None:
        return None
    level = _number(match.group("level"))
    if level is None or not 1 <= level <= MAX_LEVEL:
        return None
    raw_name = match.group("name").strip()
    bee = known_bee(raw_name)
    info = {"bee": bee or raw_name.title(), "level": level, "known": bee is not None, "bond": None}
    if level >= MAX_LEVEL:
        return info
    pair = bond_pair(lines, level)
    if pair:
        info["bond"] = pair[0]
    return info


def read_window_picture(picture):
    info = None
    for zoom in ZOOMS:
        info = parse(read_lines(picture, zoom)) or info
        if info and (info["bond"] is not None or info["level"] >= MAX_LEVEL):
            break
    return info


def read_info_window(screen):
    lines = read_lines(screen)
    title, _ = find_title(lines)
    if title is None:
        return None, None, None
    box = window_box(title, screen.size)
    crop = screen.crop(box)
    info = None
    for zoom in ZOOMS:
        info = parse(read_lines(crop, zoom, offset=box[:2])) or info
        if info and (info["bond"] is not None or info["level"] >= MAX_LEVEL):
            break
    if info is None:
        info = parse(lines)
    return info, close_point(title), box
