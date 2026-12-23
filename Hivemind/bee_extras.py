import re
from difflib import get_close_matches

from bee_ocr import read_lines

ZOOM = 2
NAME_CUTOFF = 0.6
SIDE_REACH = 0.6
SIDE_INSIDE = 0.3
MUTATION_TAG = re.compile(r"m\W*u\W*t\W*a\W*t\W*[il1]\W*o\W*n", re.IGNORECASE)
BEEQUIP_TAG = re.compile(r"q\W*u\W*[il1]\W*p", re.IGNORECASE)
MUTATION_VALUE = re.compile(r"(\d+(?:\.\d+)?)")
BELOW_TAG_LINES = 4
ICON_GAP = 0.15
ICON_HEIGHT = 1.0
MUTATIONS = {"energy": "Energy", "attack": "Attack", "gather": "Gather Amount", "convert": "Convert Amount",
             "ability": "Ability Rate"}
BEEQUIPS = [
    "Autumn Sunhat", "Bandage", "Bang Snap", "Bead Lizard", "Beekeeper's Mask", "Beesmas Top", "Beret", "Bottle Cap",
    "Bubble Light", "Camo Bandana", "Camphor Lip Balm", "Candy Ring", "Charm Bracelet", "Demon Talisman",
    "Electric Candle", "Elf Cap", "Festive Wreath", "Icicles", "Kazoo", "Paper Angel", "Paperclip", "Pink Eraser",
    "Pink Shades", "Poinsettia", "Reindeer Antlers", "Rose Headband", "Single Mitten", "Smiley Sticker",
    "Snow Tiara", "Sweatband", "Thimble", "Toy Drum", "Toy Horn", "Warm Scarf", "Whistle",
]


def known_beequip(text):
    cleaned = " ".join(re.sub(r"[^A-Za-z' ]", " ", text or "").split())
    if not cleaned:
        return None
    match = get_close_matches(cleaned.lower(), [b.lower() for b in BEEQUIPS], n=1, cutoff=NAME_CUTOFF)
    return next(b for b in BEEQUIPS if b.lower() == match[0]) if match else None


def side_box(box, size):
    width = box[2] - box[0]
    return (max(0, round(box[0] - SIDE_REACH * width)), box[1],
            min(size[0], round(box[0] + SIDE_INSIDE * width)), box[3])


def read_mutation(lines):
    tag = next((line for line in lines if MUTATION_TAG.search(line.text.replace(" ", ""))), None)
    if tag is None:
        return None
    height = max(tag.height, 8)
    below = sorted((line for line in lines if 0 < line.box[1] - tag.box[1] <= BELOW_TAG_LINES * height
                    and line.box[0] < tag.box[2] and line.box[2] > tag.box[0]), key=lambda l: l.box[1])
    for line in below:
        words = re.sub(r"[^a-z ]", " ", line.text.lower()).split()
        stat = next((MUTATIONS[key] for word in words for key in MUTATIONS
                     if get_close_matches(word, [key], n=1, cutoff=NAME_CUTOFF)), None)
        value = MUTATION_VALUE.search(line.text)
        if stat:
            return f"+{value.group(1)}% {stat}" if value else stat
    return "Mutation (unread)"


def beequip_icon(lines, side):
    tag = next((line for line in lines if BEEQUIP_TAG.search(line.text.replace(" ", ""))), None)
    if tag is None:
        return None
    width = tag.box[2] - tag.box[0]
    left = max(0, round(tag.box[0] - ICON_GAP * width))
    right = min(side.width, round(tag.box[2] + ICON_GAP * width))
    top = round(tag.box[3] + ICON_GAP * tag.height)
    bottom = min(side.height, round(top + ICON_HEIGHT * (right - left)))
    if bottom - top < 8 or right - left < 8:
        return None
    return side.crop((left, top, right, bottom))


def read_extras(side):
    if side is None:
        return None, None
    lines = read_lines(side, ZOOM)
    return read_mutation(lines), beequip_icon(lines, side)
