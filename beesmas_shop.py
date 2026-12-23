"""Reads the item a Beesmas shop is showing: its name and what it costs, from the shop's text."""
import difflib
import re

from PIL import ImageGrab, ImageOps

import bee_ocr
from bss_data import DISPLAY_NAMES, GAME_LIST_ORDER
from honey_tracker import roblox_window

# The part of the game searched for the shop's text, as shares of the window: below the honey counter and clear
# of the chat and Items menu on the left
SEARCH_BOX = (0.18, 0.14, 1.0, 1.0)
ZOOM = 2
SUFFIXES = {"k": 10 ** 3, "m": 10 ** 6, "b": 10 ** 9, "t": 10 ** 12, "q": 10 ** 15}
NUMBER = re.compile(r"[x×]?(\d[\d,.]*)([kmbtq]?)[x×]?", re.IGNORECASE)
DOTTED_THOUSANDS = re.compile(r"\d{1,3}(\.\d{3})+")
DIGIT_LOOKALIKES = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1"})
LOOKS_NUMERIC = re.compile(r"[x×]?[\dOolI|][\dOolI|,.]*[kmbtq]?[x×]?", re.IGNORECASE)
LEADING_LABEL = re.compile(r"^(cost|costs|price|requires?)\s*[:\-]?\s*", re.IGNORECASE)
NOT_A_COST = ("owned", "own", "have", "you have", "level", "lvl", "limit", "stock", "left", "sold", "purchase", "buy",
              "max", "amount", "quantity", "day", "days", "hour", "hours", "min", "mins", "sec", "secs", "per", "bees",
              "gifted", "slots", "%")
NOT_A_NAME = {"purchase", "buy", "cost", "costs", "price", "sold out", "owned", "equip", "equipped", "close", "exit",
              "next", "back", "free", "beesmas"}
NAME_MIN_LETTERS = 3
NAME_LINES_ABOVE = 12
KNOWN_MATCH = 0.82
KNOWN = ["Honey"] + GAME_LIST_ORDER
# The reader often drops a long number ("5,000,000,000 Honey" comes out as "Honey"), so a row like that is read
# again on its own, these ways in turn, until the number shows up
REREAD_ZOOMS = (3, 2, 4, 5, 6)
REREAD_REACH = 14
REREAD_PAD = 0.4
REREAD_MAX_WORDS = 4
BW_CUTOFF = 150
BW_BORDER = 16


def grab_game():
    """(a photo of the whole game window, None) or (None, why it couldn't be taken)."""
    window = roblox_window()
    if window is None:
        return None, "Roblox isn't open"
    if window.isMinimized:
        return None, "Roblox is minimised"
    left, top = max(window.left, 0), max(window.top, 0)
    right, bottom = window.left + window.width, window.top + window.height
    if right - left < 100 or bottom - top < 100:
        return None, "the Roblox window is too small"
    return ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True).convert("RGB"), None


def to_number(token):
    match = NUMBER.fullmatch(token)
    if not match:
        return None
    digits, suffix = match.groups()
    if suffix:
        digits = digits.replace(",", "")
        try:
            return round(float(digits) * SUFFIXES[suffix.lower()])
        except ValueError:
            return None
    if DOTTED_THOUSANDS.fullmatch(digits):
        digits = digits.replace(".", "")
    digits = digits.replace(",", "").rstrip(".")
    return int(digits) if digits.isdigit() else None


def number_in(token):
    """The amount a word shows, fixing letters the reader takes for digits, or None if it isn't a number."""
    if not LOOKS_NUMERIC.fullmatch(token):
        return None
    if not any(c.isdigit() for c in token) and token[:1] not in ("x", "×"):
        return None
    head, tail = (token[:-1], token[-1]) if token[-1].lower() in SUFFIXES else (token, "")
    return to_number(head.translate(DIGIT_LOOKALIKES) + tail)


def proper_name(raw):
    """The game's spelling of a resource, or the reading tidied up if it isn't one Hivemind knows."""
    words = re.sub(r"[^A-Za-z'\- ]", " ", raw).split()
    text = " ".join(words)
    if not text:
        return None
    lowered = {name.lower(): name for name in KNOWN}
    lowered.update({shown.lower(): name for name, shown in DISPLAY_NAMES.items()})
    for guess in (text.lower(), text.lower().rstrip("s")):
        if guess in lowered:
            return lowered[guess]
    close = difflib.get_close_matches(text.lower(), list(lowered), n=1, cutoff=KNOWN_MATCH)
    if close:
        return lowered[close[0]]
    # One of something reads "Snowflake" and fifty read "Snowflakes", so both are kept under the one name
    last = words[-1]
    if len(last) > 3 and last.endswith("s") and not last.endswith("ss"):
        words[-1] = last[:-1]
    return " ".join(word[:1].upper() + word[1:] for word in words)


def costs_in(text):
    """Every (resource, amount) a line shows, whether written "x25 Red Extract", "25 Red Extract", several of those
    in a row, or "Honey: 1,000,000"."""
    text = LEADING_LABEL.sub("", text.strip())
    tokens = [t for t in re.split(r"\s+", text.replace("+", " ")) if t]
    numbers = [number_in(t.strip(":")) for t in tokens]
    if not any(n is not None for n in numbers):
        return []
    pairs = []
    if numbers[0] is None and numbers[-1] is not None and sum(n is not None for n in numbers) == 1:
        pairs.append((" ".join(tokens[:-1]).rstrip(":- "), numbers[-1]))
    else:
        for token, number in zip(tokens, numbers):
            if number is not None:
                pairs.append(["", number])
            elif pairs and token.lower() not in ("x", "×"):
                pairs[-1][0] = (pairs[-1][0] + " " + token).strip()
    found = []
    for raw, amount in pairs:
        if amount <= 0 or not raw or raw.lower().startswith(NOT_A_COST) or sum(c.isalpha() for c in raw) < 2:
            continue
        name = proper_name(raw)
        if name:
            found.append((name, amount))
    return found


def is_name(line):
    text = line.text.strip()
    letters = sum(c.isalpha() for c in text)
    return (letters >= NAME_MIN_LETTERS and not any(c.isdigit() for c in text)
            and text.lower().strip(" :!.") not in NOT_A_NAME and letters >= len(text.replace(" ", "")) * 0.7)


def read_shop(image):
    """{"name", "costs", "marks"} for the item on show, or None if no item and cost could be found. marks are
    (box, kind, text) for each line read, in the photo's own pixels."""
    w, h = image.size
    box = (round(w * SEARCH_BOX[0]), round(h * SEARCH_BOX[1]), round(w * SEARCH_BOX[2]), round(h * SEARCH_BOX[3]))
    lines = bee_ocr.read_lines(image.crop(box), zoom=ZOOM, offset=box[:2])
    marks, cost_lines, costs = [], [], {}
    left_edge = min((l.box[0] for l in lines if costs_in(l.text)), default=None)
    for line in lines:
        found = costs_in(line.text) or (reread(image, box, line) if lost_number(line, left_edge) else [])
        if found:
            cost_lines.append(line)
            for name, amount in found:
                costs[name] = amount
            marks.append((line.box, "cost", "; ".join(f"{n} {a:,}" for n, a in found)))
    if not costs:
        return {"name": None, "costs": {}, "marks": marks + [(l.box, "other", l.text) for l in lines]}
    # The item's name is the biggest wordy line just above its costs, over the same part of the screen
    first = min(cost_lines, key=lambda l: l.box[1])
    left, right = min(l.box[0] for l in cost_lines), max(l.box[2] for l in cost_lines)
    reach = first.height * NAME_LINES_ABOVE
    width = right - left
    names = [l for l in lines if l not in cost_lines and is_name(l) and first.box[1] - reach <= l.box[1] < first.box[1]
             and l.box[2] >= left - width and l.box[0] <= right + width]
    name = max(names, key=lambda l: (round(l.height), l.box[1]), default=None)
    for line in lines:
        if line is name:
            marks.append((line.box, "name", line.text))
        elif line not in cost_lines:
            marks.append((line.box, "other", line.text))
    return {"name": tidy_title(name.text) if name else None, "costs": costs, "marks": marks}


def lost_number(line, left_edge):
    """Whether a line looks like a cost whose number the reader dropped: a resource Hivemind knows on its own, or a
    short line starting well right of where the other costs start."""
    text = line.text.strip()
    if any(c.isdigit() for c in text) or not 0 < len(text.split()) <= REREAD_MAX_WORDS:
        return False
    if proper_name(text) in KNOWN:
        return True
    return left_edge is not None and line.box[0] - left_edge > line.height


def reread(image, box, line):
    pad = line.height * REREAD_PAD
    crop = image.crop((round(max(box[0], line.box[0] - line.height * REREAD_REACH)), round(line.box[1] - pad),
                       round(line.box[2] + line.height), round(line.box[3] + pad)))
    grey = crop.convert("L")
    contrast = ImageOps.expand(grey.point(lambda v: 0 if v > BW_CUTOFF else 255), BW_BORDER, fill=255).convert("RGB")
    for picture in (crop, contrast):
        for zoom in REREAD_ZOOMS:
            for again in bee_ocr.read_lines(picture, zoom=zoom):
                found = costs_in(again.text)
                if found:
                    return found
    return []


def tidy_title(text):
    return " ".join(text.replace("|", "I").split()).strip(" :.-")
