"""Finds the quest log's pieces by colour: each quest's title sits on a near-white strip, and each goal is a bar,
green for the part done and red for the rest. A finished goal is green all the way across (its green varies between
quests), so a bar with no red left in it is done. All the text is dark navy, so each piece is read with only its dark
pixels kept, black on white."""
import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from PIL import Image, ImageChops, ImageOps, ImageStat

from bee_ocr import read_lines

NUMBER_TOKEN = re.compile(r"^/?[\dOoIl|][\dOoIl|.,/]*$")
SEPARATOR = re.compile(r"[.,/]")
DIGIT_LOOKALIKES = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"})

TITLE = (229, 240, 247)
PANEL = (150, 195, 222)
FRAMES = ((74, 113, 135), (84, 133, 148))
COLOUR_SLACK = 9
# Bar greens are bright (the grass behind the log is dark); bar red is a strong orange-red
GREEN_MIN = 180
GREEN_LEAD = 50
RED_MIN = 200
RED_LEAD = 80
# A bar with less than this share of red is finished (a thin sliver can be anti-aliasing at the bar's edge)
DONE_RED_SHARE = 0.02
# The log sits at the left; text out past this (on a 1080-high screen) is the game world behind it
PANEL_WIDTH = 380
REFERENCE_HEIGHT = 1080
# A row belongs to a piece when this share of the log's width is that piece's colour (text covers the rest)
ROW_SHARE = 0.22
# Rows of text can dip under that share for a row or two
ROW_GAP = 3
MIN_PIECE_HEIGHT = 12
FRAME_REACH = 6
# Text patterns: the same piece in two photos differs by about 1 (0-255), two different pieces by 9 or more
PATTERN_SIZE = (160, 24)
SAME_PATTERN_DIFF = 4
# A screen that draws the log a fraction of a pixel differently each scroll blurs that gap, so a looser pattern match
# also counts when the two readings' words mostly agree too
CLOSE_PATTERN_DIFF = 12
# How tall a goal bar and a title strip are on a 1080-high screen; smaller pieces are enlarged to this before
# reading, since text a few pixels tall breaks apart when it's made black and white
FULL_SIZE_HEIGHT = {"goal": 40, "title": 30, "other": 40}
ENLARGE_FROM = 1.15
TEXT_DARK_MAX = 120
# Ways each piece is read: (how dark a pixel must be to count as text, or None for the photo as it is; zoom)
# "grey" is the photo in greyscale with its contrast stretched. Full-size text reads best made black and white (the
# bar's green/red edge can't eat a letter); enlarged small-screen text breaks apart that way, so it's read as it is
READ_FIRST = ((120, 2), (120, 3))
READ_MORE = ((150, 3), (90, 3), (None, 2))
SMALL_FIRST = ((None, 2), (None, 3))
SMALL_MORE = (("grey", 2), ("grey", 3), (150, 2))
OTHER_FIRST = ((None, 2), (None, 3))
OTHER_MORE = ((120, 2),)
COMPLETE = re.compile(r"\b[Cc]omplete[l!|1I]?(?=\s*$)")
PAD = 8


@dataclass
class Piece:
    kind: str
    box: tuple
    whole: bool
    done: bool = False
    # Runs into the top or bottom of the picture, as a tightly cropped screenshot of the log does
    at_edge: bool = False
    text: str = ""


def _matches(image, colour):
    """A greyscale picture: 255 where the pixel is within COLOUR_SLACK of colour on every channel."""
    flat = Image.new("RGB", image.size, colour)
    diff = ImageChops.difference(image, flat)
    r, g, b = diff.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return worst.point(lambda v: 255 if v <= COLOUR_SLACK else 0)


def _green(image):
    r, g, b = image.split()
    bright = g.point(lambda v: 255 if v >= GREEN_MIN else 0)
    over_red = ImageChops.subtract(g, r).point(lambda v: 255 if v >= GREEN_LEAD else 0)
    over_blue = ImageChops.subtract(g, b).point(lambda v: 255 if v >= GREEN_LEAD else 0)
    return ImageChops.multiply(ImageChops.multiply(bright, over_red), over_blue)


def _red(image):
    r, g, b = image.split()
    bright = r.point(lambda v: 255 if v >= RED_MIN else 0)
    over_green = ImageChops.subtract(r, g).point(lambda v: 255 if v >= RED_LEAD else 0)
    over_blue = ImageChops.subtract(r, b).point(lambda v: 255 if v >= RED_LEAD else 0)
    return ImageChops.multiply(ImageChops.multiply(bright, over_green), over_blue)


def _columns(mask, band):
    """The left and right edge of where the mask is set within the band's rows."""
    shares = [v / 255 for v in mask.crop(band).resize((mask.width, 1), Image.BOX).getdata()]
    on = [x for x, share in enumerate(shares) if share >= 0.5]
    return (on[0], on[-1] + 1) if on else (band[0], band[2])


def _row_shares(mask):
    return [v / 255 for v in mask.resize((1, mask.height), Image.BOX).getdata()]


def _runs(rows, gap):
    """(start, end) of each run of True rows, bridging gaps up to gap rows long."""
    runs, start, last = [], None, None
    for y, on in enumerate(rows):
        if on:
            if start is None:
                start = y
            elif y - last > gap + 1:
                runs.append((start, last + 1))
                start = y
            last = y
    if start is not None:
        runs.append((start, last + 1))
    return runs


def find_pieces(image, whole_screen=True):
    """The log's titles and goal bars, top to bottom. whole_screen is for the scan's own photos, where the log is at
    the left of a full-height screen; a pasted screenshot can be cropped any way, so all of it is searched."""
    width = min(image.width, round(PANEL_WIDTH * image.height / REFERENCE_HEIGHT)) if whole_screen else image.width
    log = image.convert("RGB").crop((0, 0, width, image.height))
    green, red, title = _green(log), _red(log), _matches(log, TITLE)
    bar = ImageChops.lighter(green, red)
    background = [p + sum(f) for p, *f in zip(_row_shares(_matches(log, PANEL)),
                                               *(_row_shares(_matches(log, colour)) for colour in FRAMES))]
    pieces = []
    for kind, mask in (("goal", bar), ("title", title)):
        rows = [share >= ROW_SHARE for share in _row_shares(mask)]
        for start, end in _runs(rows, ROW_GAP):
            if end - start < MIN_PIECE_HEIGHT:
                continue
            whole = framed(background, start, end, log.height)
            left, right = _columns(mask, (0, start, width, end))
            piece = Piece(kind, (left, start, right, end), whole, at_edge=start == 0 or end >= log.height)
            if kind == "goal":
                band = piece.box
                reds, greens = (sum(m.crop(band).histogram()[255:]) for m in (red, green))
                piece.done = reds < DONE_RED_SHARE * max(1, reds + greens)
            pieces.append(piece)
    pieces += unknown_pieces(pieces, background, log.height, width)
    return sorted(pieces, key=lambda p: p.box[1])


def framed(background, start, end, height):
    """Whether rows start..end have the log's background just above and just below them, so they're a whole piece.
    "Just" allows a few rows (more on bigger screens): edges blend into the background, more so on smaller screens."""
    reach = max(2, round(FRAME_REACH * height / REFERENCE_HEIGHT))
    above = background[max(0, start - reach):start]
    below = background[end:min(height, end + reach)]
    return bool(above) and bool(below) and max(above) >= ROW_SHARE and max(below) >= ROW_SHARE


def text_pattern(image, box):
    """The piece's dark text at a fixed size: the same title or goal in two photos gives the same pattern even when
    the reader reads it differently, so photos can be stitched on what they show rather than on what was read."""
    # Across the log's whole width, not the piece's own edges, which can come out a pixel or two different each photo
    width = min(image.width, round(PANEL_WIDTH * image.height / REFERENCE_HEIGHT))
    return dark_text(image.crop((0, box[1], width, box[3]))).convert("L").resize(PATTERN_SIZE, Image.BOX)


def pattern_difference(a, b):
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def same_pattern(a, b):
    return pattern_difference(a, b) <= SAME_PATTERN_DIFF


def log_showing(image):
    """Whether the quest log is open: at least one title strip or goal bar with the log's background above and
    below it. Bright green grass can look like a bar, but it's never framed by the log."""
    return any(p.whole and p.kind in ("goal", "title") for p in find_pieces(image))


def unknown_pieces(pieces, background, height, width):
    """Anything inside the log that's neither its background nor a title strip or bar: a quest drawn in colours this
    hasn't seen (an event's, say). It's read as plain text rather than skipped, and marked "other" in the photos."""
    rows = [share >= ROW_SHARE for share in background]
    if not any(rows):
        return []
    first, last = rows.index(True), height - 1 - rows[::-1].index(True)
    covered = [False] * height
    for piece in pieces:
        for y in range(max(0, piece.box[1] - ROW_GAP), min(height, piece.box[3] + ROW_GAP)):
            covered[y] = True
    loose = [first <= y <= last and not rows[y] and not covered[y] for y in range(height)]
    found = []
    for start, end in _runs(loose, ROW_GAP):
        if end - start >= MIN_PIECE_HEIGHT:
            whole = framed(background, start, end, height)
            found.append(Piece("other", (0, start, width, end), whole))
    return found


def dark_text(image, darkest=TEXT_DARK_MAX):
    """Only the dark navy text, black on white, so the bar's colours and edges can't confuse the reader."""
    r, g, b = image.convert("RGB").split()
    brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    text = brightest.point(lambda v: 0 if v <= darkest else 255)
    out = Image.new("L", (text.width + 2 * PAD, text.height + 2 * PAD), 255)
    out.paste(text, (PAD, PAD))
    return out.convert("RGB")


def _read(crop, darkest, zoom):
    if darkest is None:
        image = crop
    elif darkest == "grey":
        image = ImageOps.autocontrast(crop.convert("L"), cutoff=1).convert("RGB")
    else:
        image = dark_text(crop, darkest)
    lines = read_lines(image, zoom)
    return " ".join(" ".join(line.text.split()) for line in sorted(lines, key=lambda l: (round(l.box[1] / 6), l.box[0])))


def read_piece(image, piece):
    """The piece's text. It's read two ways first; if those agree and no number came out mangled, that's it.
    Otherwise it's read a few more ways and the reading most of them agree on wins: each way slips on different
    letters (one takes an 8 for a 3, another a 3 for an a), so they rarely slip on the same one."""
    crop = image.crop(piece.box)
    enlarge = FULL_SIZE_HEIGHT[piece.kind] / max(1, crop.height)
    small = enlarge >= ENLARGE_FROM
    if small:
        crop = crop.resize((round(crop.width * enlarge), round(crop.height * enlarge)), Image.LANCZOS)
    tidy = tidy_title if piece.kind == "title" else tidy_goal
    if piece.kind == "other":
        first, more = OTHER_FIRST, OTHER_MORE
    else:
        first, more = (SMALL_FIRST, SMALL_MORE) if small else (READ_FIRST, READ_MORE)
    readings = [tidy(_read(crop, darkest, zoom)) for darkest, zoom in first]
    if readings[0].lower() != readings[1].lower() or not readings[0] or garbled(readings[0]):
        readings += [tidy(_read(crop, darkest, zoom)) for darkest, zoom in more]
    piece.text = agreed(readings)
    return piece


def agreed(readings):
    """The reading most of the others agree with: the commonest one if any two match exactly, otherwise the one
    closest to all the rest. Mangled numbers count against a reading."""
    readings = [r for r in readings if r]
    if not readings:
        return ""
    counts = Counter(r.lower() for r in readings)
    best, count = counts.most_common(1)[0]
    if count >= 2 and not garbled(best):
        return next(r for r in readings if r.lower() == best)

    def support(reading):
        similar = sum(SequenceMatcher(None, reading.lower(), other.lower()).ratio() for other in readings)
        return similar - garbled(reading)
    return max(readings, key=support)


def garbled(text):
    """How many numbers in the text the reader mangled past fixing ("a.ooo.ooo.ooo")."""
    return sum(1 for t in text.split() if re.search(r"[.,]", t.strip(".,!")) and re.search(r"[A-Za-z]", t))


def tidy_goal(text):
    text = tidy_numbers(text)
    text = COMPLETE.sub("Complete!", text)
    return text[:1].upper() + text[1:]


def tidy_title(text):
    """Titles are "Brown Bear: White-Pepp-Pinap"; the reader often takes the colon for a full stop."""
    if ":" not in text:
        text = re.sub(r"^([^.]{2,30})\.\s+(?=\S)", r"\1: ", text, count=1)
    return text


def _is_number(token):
    """A number as the reader may write it: digits, or O/o/I/l standing in for them, in groups split by . or , ."""
    return bool(NUMBER_TOKEN.match(token)) and (any(c.isdigit() for c in token) or SEPARATOR.search(token) is not None)


def _last_group(token):
    return re.split(r"[.,/]", token)[-1]


def _regroup(number):
    """Thousands split with commas, wherever the reader put (or lost) them: "61.569858" is 61,569,858. Short numbers
    with a point, like 1.5, are left as they are."""
    digits = re.sub(r"[.,]", "", number)
    if not digits.isdigit() or len(digits) < 4:
        return number
    return f"{int(digits):,}"


def tidy_numbers(text):
    """Numbers come out as "74.25 0.000" or "IO.OOO.OOO": the pieces are joined back up, letters that look like
    digits become digits, and the thousands are split with commas (125,000,000 and 2,769,862/125,000,000)."""
    tokens = text.split()
    joined = []
    for token in tokens:
        if joined and _is_number(joined[-1]) and (_is_number(token) or SEPARATOR.match(token)) \
                and (len(_last_group(joined[-1])) < 3 or token[0] in ".,"):
            joined[-1] += token
        else:
            joined.append(token)
    out = []
    for token in joined:
        if _is_number(token):
            trail = token[-1] if token[-1] in ".," and len(_last_group(token[:-1])) == 3 else ""
            body = token[:-1] if trail else token
            body = body.translate(DIGIT_LOOKALIKES)
            body = "/".join(_regroup(part) for part in body.split("/"))
            token = body + trail
        out.append(token)
    return " ".join(out)
