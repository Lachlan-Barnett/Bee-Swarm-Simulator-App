"""Reads buffs by hovering each buff tile in the game and reading the box Bee Swarm Simulator shows.

The box sits with its top-left corner at the cursor: the buff's name (with its stack count, e.g. "(x39)"), a line
for each effect, then the time left (16:51:59, 2:29:32 or 18s). Buffs that don't run out have no time line.

Every line in the box is white and centred, so the box is found as a stack of centred white lines under the cursor.
The game behind it can be any colour (at night it's as dark as the box), so the box's background isn't used.
"""
import re
import statistics
import time
from dataclasses import dataclass, field

from PIL import Image, ImageChops, ImageGrab, ImageOps, ImageStat

import read_debug
from bee_ocr import read_lines

SETTLE_SECONDS = 0.06
RETRY_SECONDS = 0.1
BOX_SEARCH = (520, 280)
WHITE_MIN = 200
# Searched for the box's first line: from just above the cursor to this many tiles below it
TITLE_REACH = 0.45
# Letters are under half a tile tall; anything taller is a tile's white picture
LETTER_MAX_TILE_SHARE = 0.45
# Letters end within this many letter heights of the baseline (descenders like g and p cross it)
BASELINE_SLACK = 0.25
# A title sits on the dark box, so most of the strip just around it is dark (tile labels sit on bright tiles)
DARK_MAX = 90
TITLE_DARK_SHARE = 0.6
# Lines of a box: centred on the title within this many line heights, and starting within this many below the last
CENTRE_SLACK = 0.9
LINE_GAP = 1.4
MAX_LINE_HEIGHT = 1.7
WORD_GAP = 1.0
ROW_GAP = 2.0
MIN_LINE_SHARE = 0.6
MIN_GLYPH_HEIGHT = 3
GLYPH_MAX_WIDTH = 2.5
PAD = 6
OCR_ZOOMS = (2, 3)
MISSES_TO_STOP = 2
MAX_TILES = 40
CURSOR_SLACK = 12
SAME_TITLE_DIFF = 3.0
NAME_WITH_STACKS = re.compile(r"^(?P<name>.*?[A-Za-z].*?)\s*[(\[{]\s*[xX×]\s*(?P<stacks>[\dlIi|oO,.]+)\s*[)\]}]?\s*$")
# The reader takes 1s for l, I or | and 0s for O, e.g. "(xlOOO)" for (x1000) or "xl.24" for x1.24, so a word made of
# digits and those letters is a number when it has a real digit in it or follows x or +
NUMBERISH = re.compile(r"(?<![A-Za-z])([xX×+]?)([\dlIi|oO][\dlIi|oO.,]*)(?=[%)\]}\s]|$)")
DIGIT_LOOKALIKES = str.maketrans({"l": "1", "I": "1", "i": "1", "|": "1", "o": "0", "O": "0", "S": "5", "B": "8"})
SMALL_DIGIT_LOOKALIKES = str.maketrans({"l": "1", "i": "1", "|": "1", "o": "0"})
# A stray letter or two from the tile edge before the name, e.g. "r - Focus"
JUNK_BEFORE_NAME = re.compile(r"^[^A-Za-z]*(?:[A-Za-z]{1,2}\s*[-–—|:•]+\s*)?")
TIMER_LINE = re.compile(r"^(?:(\d{1,3})[:.;,])?(\d{1,2})[:.;,](\d{2})$")
TIMER_UNITS = re.compile(r"^(?=\d)(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$")
TIMER_AT_END = re.compile(r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})\s*$")
TIMER_MAX_LETTERS = 3


class MouseLocked(Exception):
    pass


@dataclass
class Buff:
    name: str
    stacks: str = ""
    effects: list = field(default_factory=list)
    seconds_left: int = None
    image: Image.Image = None


# ---------- finding the box ----------

def white_mask(image):
    r, g, b = image.convert("RGB").split()
    return ImageChops.darker(ImageChops.darker(r, g), b).point(lambda v: 255 if v >= WHITE_MIN else 0)


def glyphs(mask):
    """Boxes (x0, y0, x1, y1) around each patch of white pixels."""
    width = mask.width
    white = {i for i, v in enumerate(mask.getdata()) if v}
    boxes = []
    while white:
        stack = [white.pop()]
        xs, ys = [], []
        while stack:
            i = stack.pop()
            y, x = divmod(i, width)
            xs.append(x)
            ys.append(y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    j = (y + dy) * width + x + dx
                    if j in white and 0 <= x + dx < width:
                        white.remove(j)
                        stack.append(j)
        if max(ys) - min(ys) + 1 >= MIN_GLYPH_HEIGHT:
            boxes.append((min(xs), min(ys), max(xs) + 1, max(ys) + 1))
    return boxes


def segments(boxes, line_height=None):
    """Glyphs joined into runs of text: side by side on the same line, with gaps no wider than a word space.

    With line_height, anything bigger than a letter (the game's white menu icons show through the box) is left out,
    and a run never grows taller than a line, so it can't bridge two lines."""
    if line_height:
        limit = MAX_LINE_HEIGHT * line_height
        boxes = [b for b in boxes if b[3] - b[1] <= limit and b[2] - b[0] <= GLYPH_MAX_WIDTH * line_height]
    runs = []
    for box in sorted(boxes):
        for run in runs:
            height = run[3] - run[1]
            overlap = min(run[3], box[3]) - max(run[1], box[1])
            taller = max(run[3], box[3]) - min(run[1], box[1])
            if line_height and taller > MAX_LINE_HEIGHT * line_height:
                continue
            if overlap >= 0.5 * min(height, box[3] - box[1]) and box[0] - run[2] <= max(4, WORD_GAP * height):
                run[:] = [run[0], min(run[1], box[1]), max(run[2], box[2]), max(run[3], box[3])]
                break
        else:
            runs.append(list(box))
    return [tuple(run) for run in runs]


def _dark_share(image, box):
    x0, y0, x1, y1 = box
    ring = image.crop((max(0, x0 - 3), max(0, y0 - 3), min(image.width, x1 + 3), min(image.height, y1 + 3)))
    darkest = ImageChops.lighter(ImageChops.lighter(*ring.split()[:2]), ring.split()[2])
    histogram = darkest.histogram()
    return sum(histogram[:DARK_MAX + 1]) / max(1, sum(histogram))


def find_title(grab, cursor, size):
    """The box's first line (x0, y0, x1, y1), or None when no box is showing under the cursor."""
    cx, cy = cursor
    region = (max(0, cx - 4), max(0, cy - 4), grab.width, min(grab.height, round(cy + TITLE_REACH * size)))
    letters = [b for b in glyphs(white_mask(grab.crop(region))) if b[3] - b[1] <= LETTER_MAX_TILE_SHARE * size]
    runs = segments(letters)
    runs = [(x0 + region[0], y0 + region[1], x1 + region[0], y1 + region[1]) for x0, y0, x1, y1 in runs]
    letters = [(x0 + region[0], y0 + region[1], x1 + region[0], y1 + region[1]) for x0, y0, x1, y1 in letters]
    for run in sorted(runs, key=lambda r: (r[1], r[0])):
        run = on_one_baseline(run, letters)
        height = run[3] - run[1]
        if run[2] - run[0] >= 2 * height and _dark_share(grab, run) >= TITLE_DARK_SHARE:
            return run
    return None


def on_one_baseline(run, letters):
    """The run trimmed to the letters standing on its most common baseline: bits of a white tile picture beside the
    title get caught up in it, and they never line up with the text."""
    inside = [b for b in letters if b[0] >= run[0] and b[2] <= run[2] and b[1] >= run[1] and b[3] <= run[3]]
    if len(inside) < 3:
        return run
    baseline = statistics.median_high(b[3] for b in inside)
    height = statistics.median_high(b[3] - b[1] for b in inside)
    kept = [b for b in inside if abs(b[3] - baseline) <= BASELINE_SLACK * height
            or (b[3] > baseline and b[1] < baseline)]
    kept_runs = segments(kept)
    return max(kept_runs, key=lambda r: r[2] - r[0]) if kept_runs else run


def box_lines(grab, title):
    """Every line in the box, top to bottom: the title, then the nearest centred line straight under the last."""
    height = title[3] - title[1]
    centre = (title[0] + title[2]) / 2
    slack = CENTRE_SLACK * height + 4
    region = (0, title[1], grab.width, grab.height)
    runs = segments(glyphs(white_mask(grab.crop(region))), height)
    runs = [(x0, y0 + region[1], x1, y1 + region[1]) for x0, y0, x1, y1 in runs]
    lines = [title]
    while True:
        last = lines[-1]
        seeds = sorted((r for r in runs if last[3] - 2 <= r[1] <= last[3] + LINE_GAP * height and r[1] > last[1]
                        and MIN_LINE_SHARE * height <= r[3] - r[1] <= MAX_LINE_HEIGHT * height), key=lambda r: r[1])
        for seed in seeds:
            row = [r for r in runs if min(r[3], seed[3]) - max(r[1], seed[1]) >= 0.5 * min(r[3] - r[1], seed[3] - seed[1])]
            line = centred_line(row, centre, height)
            if abs(_middle(line) - centre) <= slack:
                lines.append(line)
                break
        else:
            return lines


def _middle(run):
    return (run[0] + run[2]) / 2


def _union(*runs):
    return (min(r[0] for r in runs), min(r[1] for r in runs), max(r[2] for r in runs), max(r[3] for r in runs))


def centred_line(row, centre, height):
    """The line through the box's centre from the pieces on one row. Words after a % sign can sit further apart than a
    word space, so pieces up to ROW_GAP line heights away are added, but only while they bring the line closer to the
    centre: a line's own words balance out around it, a menu icon showing through on one side doesn't."""
    line = min(row, key=lambda r: abs(_middle(r) - centre))
    rest = [r for r in row if r != line]
    while True:
        left = [r for r in rest if r[2] <= line[0] + 1 and line[0] - r[2] <= ROW_GAP * height]
        right = [r for r in rest if r[0] >= line[2] - 1 and r[0] - line[2] <= ROW_GAP * height]
        options = [(r,) for r in left + right] + [(a, b) for a in left for b in right]
        best, best_off = None, abs(_middle(line) - centre)
        for option in options:
            off = abs(_middle(_union(line, *option)) - centre)
            if off < best_off:
                best, best_off = option, off
        if best is None:
            return line
        line = _union(line, *best)
        rest = [r for r in rest if r not in best]


# ---------- reading the text ----------

def _seconds(hours, minutes, seconds):
    hours, minutes, seconds = (int(part) if part else 0 for part in (hours, minutes, seconds))
    if seconds >= 60 or (hours and minutes >= 60):
        return None
    return hours * 3600 + minutes * 60 + seconds


def parse_seconds(text):
    """The time in a line that is only a timer, allowing for the reader's usual slips (12.48, l2:48, O5:22, Is)."""
    squashed = text.replace(" ", "")
    if not squashed or sum(c.isalpha() for c in squashed) > TIMER_MAX_LETTERS:
        return None
    match = TIMER_LINE.match(squashed.translate(DIGIT_LOOKALIKES))
    if match:
        return _seconds(*match.groups())
    match = TIMER_UNITS.match(squashed.lower().translate(SMALL_DIGIT_LOOKALIKES))
    return _seconds(*match.groups()) if match and any(match.groups()) else None


def find_timer(lines):
    """(seconds, the lines without the timer); looks from the bottom, since the time left is the box's last line."""
    for index in range(len(lines) - 1, -1, -1):
        seconds = parse_seconds(lines[index])
        if seconds is not None:
            return seconds, lines[:index] + lines[index + 1:]
        match = TIMER_AT_END.search(lines[index])
        if match and _seconds(*match.groups()) is not None:
            rest = lines[index][:match.start()].strip()
            return _seconds(*match.groups()), lines[:index] + ([rest] if rest else []) + lines[index + 1:]
    return None, lines


def _fix_number(match):
    prefix, body = match.groups()
    if prefix or any(c.isdigit() for c in body):
        return prefix + body.translate(DIGIT_LOOKALIKES)
    return match.group(0)


def tidy(text):
    return NUMBERISH.sub(_fix_number, text.strip())


def parse(lines):
    if not lines:
        return None
    first = NAME_WITH_STACKS.match(lines[0])
    name = first.group("name") if first else lines[0]
    stacks = first.group("stacks").translate(DIGIT_LOOKALIKES) if first else ""
    buff = Buff(name=JUNK_BEFORE_NAME.sub("", name).strip() or name.strip(), stacks=stacks)
    buff.seconds_left, buff.effects = find_timer(lines[1:])
    return buff


def _padded(image, fill):
    out = Image.new("RGB", (image.width + 2 * PAD * 2, image.height + 2 * PAD * 2), fill)
    out.paste(image, (PAD * 2, PAD * 2))
    return out


def read_one_line(picture, want_timer):
    """A line the reader skipped when reading the whole box. Lines of only digits are the ones it skips most, so it
    tries the line on its own a few ways; for the last line, the first reading that makes a time wins."""
    inverted = ImageOps.invert(picture.convert("L")).convert("RGB")
    tries = [(picture, 2), (_padded(picture, (0, 0, 0)), 3), (_padded(inverted, (255, 255, 255)), 3),
             (_padded(picture, (0, 0, 0)), 2), (picture, 3)]
    fallback = ""
    for image, zoom in tries:
        text = tidy(" ".join(line.text for line in read_lines(image, zoom)))
        if not text:
            continue
        if not want_timer or parse_seconds(text) is not None:
            return text
        fallback = fallback or text
    return fallback


def read_lines_in_box(grab, lines):
    """The text of each box line: the box is read whole, and any line that reading missed is read on its own."""
    left = max(0, min(l[0] for l in lines) - PAD)
    top = max(0, lines[0][1] - PAD)
    crop = grab.crop((left, top, min(grab.width, max(l[2] for l in lines) + PAD), min(grab.height, lines[-1][3] + PAD)))
    texts = [""] * len(lines)
    for zoom in OCR_ZOOMS:
        for found in read_lines(crop, zoom):
            middle = (found.box[1] + found.box[3]) / 2 + top
            index = min(range(len(lines)), key=lambda i: abs((lines[i][1] + lines[i][3]) / 2 - middle))
            if not texts[index]:
                texts[index] = tidy(found.text)
        if all(texts):
            break
    for index, line in enumerate(lines):
        last = index == len(lines) - 1
        if not texts[index] or (last and index and parse_seconds(texts[index]) is None and _looks_like_timer(texts[index])):
            x0, y0, x1, y1 = line
            picture = grab.crop((max(0, x0 - PAD), max(0, y0 - PAD), min(grab.width, x1 + PAD), min(grab.height, y1 + PAD)))
            texts[index] = read_one_line(picture, last and index > 0) or texts[index]
    return texts


def _looks_like_timer(text):
    return sum(c.isalpha() for c in text) <= TIMER_MAX_LETTERS


def read_photo(photo):
    """(buff or None, the lines read, the box's line rectangles) for one hover photo."""
    if photo["title"] is None:
        return None, [], []
    lines = box_lines(photo["grab"], photo["title"])
    texts = read_lines_in_box(photo["grab"], lines)
    return parse([t for t in texts if t]), texts, lines


# ---------- hovering ----------

def same_title(a, b):
    if a is None or b is None or a.size != b.size:
        return False
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3 <= SAME_TITLE_DIFF


def hover_all(row, origin, hover, check_stop, cursor_at=None):
    """Hover every tile in the row (size, top, phase from buffs.find_row) and photograph each buff's box.

    `origin` is the screen position of the image the row was found in. Only a quick look for the box's title happens
    here, to know when the row has ended; read_all reads the photos once the mouse is back with the player."""
    size, top, phase = row
    photos, misses, last_title = [], 0, None
    for index in range(MAX_TILES):
        check_stop()
        left = round(phase + (index - 1) * size) if phase > size / 2 else round(phase + index * size)
        left = max(0, left)
        centre = (origin[0] + round(left + size / 2), origin[1] + round(top + size * 0.4))
        hover(centre)
        time.sleep(SETTLE_SECONDS)
        if cursor_at is not None:
            x, y = cursor_at()
            if abs(x - centre[0]) > CURSOR_SLACK or abs(y - centre[1]) > CURSOR_SLACK:
                raise MouseLocked("The game is holding the mouse in the middle of the screen, so it can't hover the "
                                  "buffs. Turn off Shift Lock (or zoom out of first person), then press Read buffs "
                                  "again.")
        # One photo from the tile's top-left corner down past the box, so the tile and its box are from the same moment
        corner = (origin[0] + left, origin[1] + round(top))
        bbox = (*corner, centre[0] + BOX_SEARCH[0], centre[1] + BOX_SEARCH[1])
        cursor = (centre[0] - corner[0], centre[1] - corner[1])
        grab = ImageGrab.grab(bbox=bbox).convert("RGB")
        title = find_title(grab, cursor, size)
        if title is None or same_title(grab.crop(title), last_title):
            # No box yet, or still the last buff's: give the game a moment longer
            time.sleep(RETRY_SECONDS)
            grab = ImageGrab.grab(bbox=bbox).convert("RGB")
            title = find_title(grab, cursor, size)
        photos.append({"grab": grab, "cursor": cursor, "title": title, "left": left, "size": size,
                       "tile": grab.crop((0, 0, round(size), round(size)))})
        if title is None:
            misses += 1
            if misses >= MISSES_TO_STOP:
                break
            continue
        misses, last_title = 0, grab.crop(title)
    return photos


def read_all(photos, known_names=(), row_shot=None, row=None):
    """Read every photographed box, and save each photo marked up in screenshots/buffs with what was read.

    row_shot is the photo the buff row was found in; it's saved with each hovered tile numbered."""
    out = read_debug.folder("buffs")
    if row_shot is not None and row is not None:
        size, top = row[0], row[1]
        read_debug.save_marked(out / "buff_row.png", row_shot,
                               [((p["left"], top, p["left"] + size, top + size), "lime" if p["title"] else "red",
                                 str(n)) for n, p in enumerate(photos, 1)])
    known = {name.lower(): name for name in known_names}
    found, notes = [], []
    for number, photo in enumerate(photos, 1):
        grab, (cx, cy) = photo["grab"], photo["cursor"]
        read_debug.save(out / f"buff_{number:02d}.png", grab)
        buff, texts, lines = read_photo(photo)
        if buff is not None:
            buff.name = known.get(buff.name.lower(), buff.name)
        marks = [((cx - 3, cy - 3, cx + 3, cy + 3), "magenta", "")]
        marks += [(line, "lime" if buff else "red", text) for line, text in zip(lines, texts)]
        if lines:
            marks.append(((min(l[0] for l in lines) - PAD, lines[0][1] - PAD, max(l[2] for l in lines) + PAD,
                           lines[-1][3] + PAD), "yellow", ""))
        read_debug.save_marked(out / f"buff_{number:02d}_read.png", grab, marks)
        if photo["title"] is None:
            notes.append(f"photo {number}: no box under the cursor")
            continue
        notes.append(f"photo {number}: {describe(buff)}\n    read: " + " | ".join(texts))
        if buff is not None and all(b.name != buff.name for b in found):
            buff.image = photo["tile"]
            found.append(buff)
    (out / "buffs_read.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
    return found


def describe(buff):
    if buff is None:
        return "nothing read"
    stacks = f" (x{buff.stacks})" if buff.stacks else ""
    timer = format_time(buff.seconds_left) if buff.seconds_left is not None else "no timer"
    return f"{buff.name}{stacks}, {timer}"


def format_time(seconds):
    if seconds is None:
        return "—"
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"
