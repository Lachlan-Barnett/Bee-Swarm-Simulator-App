import json
import re
from collections import namedtuple

from bee_data import DATA_DIR, load_json, save_json

OWNED_PATH = DATA_DIR / "amulets_owned.json"
READ_ZOOM = 2
COLUMN_GAP_WIDTHS = 0.8
WORD_GAP_HEIGHTS = 2.5
LAST_READ_NAME = "amulet_last_read.png"
CLOSE_CALL = 0.1
MIN_UNKNOWN_NAME = 4
NOT_RATED = "Not rated"
GOOD_LINES = 3
KEY_PASSIVE_POINTS = 8
STAT_AFTER = re.compile(r"(?P<sign>[+x×*-])\s*(?P<value>\d[\d,]*(?:\.\d+)?)\s*(?P<pct>%?)\s*(?P<name>[A-Za-z][A-Za-z \-']*)")
DIGIT_LOOKALIKES = re.compile(r"(?<=[+x×*\d.,])[lI|](?=[\d.,%])|(?<=[+x×*])[lI|](?=\s)")
ZERO_LOOKALIKES = re.compile(r"(?<=\d)[oO](?=[\d%])")
FIVE_LOOKALIKES = re.compile(r"(?<=\d[.,])[sS](?=[\s\d%])|(?<=[+x×*])[sS](?=[.,\d%])")
SIDE_LABEL = re.compile(r"^\W*(old|new)\W*$", re.IGNORECASE)
BUTTON_LABEL = re.compile(r"keep old|replace", re.IGNORECASE)
STAT_BEFORE = re.compile(r"(?P<name>[A-Za-z][A-Za-z \-']*?)\s*:?\s*(?P<sign>[+x×*-])\s*(?P<value>\d[\d,]*(?:\.\d+)?)\s*(?P<pct>%?)\s*$")

_FILE = json.loads((DATA_DIR / "amulets.json").read_text(encoding="utf-8"))
STATS = _FILE["stats"]
PASSIVES = _FILE["passives"]
COLOURS = _FILE["colours"]
AMULET_TYPES = _FILE["amulet_types"]
GENERAL = _FILE["general"]
SOURCES = _FILE["sources"]
ALIASES = sorted(((alias, name) for name, info in STATS.items() for alias in info["aliases"]), key=lambda a: -len(a[0]))

Stat = namedtuple("Stat", "name value text")
Amulet = namedtuple("Amulet", "kind stats passives")


def canonical(text):
    lowered = " ".join(text.lower().replace("-", " - ").split()).replace(" - ", "-")
    for alias, name in ALIASES:
        if alias in lowered:
            return name
    return None


def amount(sign, value, pct):
    number = float(value.replace(",", ""))
    if sign in "x×*":
        return number - 1
    if pct:
        number /= 100
    return -number if sign == "-" else number


def clean(text):
    return FIVE_LOOKALIKES.sub("5", ZERO_LOOKALIKES.sub("0", DIGIT_LOOKALIKES.sub("1", text)))


def parse_stat(text, allow_unknown=False):
    text = clean(text)
    for pattern in (STAT_AFTER, STAT_BEFORE):
        match = pattern.search(text)
        if match:
            value = amount(match.group("sign"), match.group("value"), match.group("pct"))
            name = canonical(match.group("name"))
            if name == "Capacity" and match.group("sign") == "+" and not match.group("pct"):
                name = "Flat Capacity"
            if name:
                return Stat(name, value, text.strip())
            raw = " ".join(match.group("name").split()).title()
            if allow_unknown and len(raw) >= MIN_UNKNOWN_NAME:
                return Stat(raw, value, text.strip())
    return None


def amulet_kind(text):
    lowered = text.lower()
    return next((kind for kind in AMULET_TYPES if kind.lower() in lowered), None)


def passive_in(text):
    lowered = text.lower()
    return next((passive for passive in PASSIVES if passive.lower() in lowered), None)


def build_amulet(texts):
    kind, stats, passives = None, [], []
    for text in texts:
        kind = kind or amulet_kind(text)
        passive = passive_in(text)
        if passive and passive not in passives:
            passives.append(passive)
            continue
        stat = parse_stat(text, allow_unknown=True)
        if stat:
            stats.append(stat)
    return Amulet(kind, stats, passives)


def useful(line, allow_unknown=False):
    return bool(parse_stat(line.text, allow_unknown) or passive_in(line.text) or amulet_kind(line.text))


def split_columns(lines):
    if not lines:
        return []
    centres = sorted((line.box[0] + line.box[2]) / 2 for line in lines)
    gaps = [(b - a, (a + b) / 2) for a, b in zip(centres, centres[1:])]
    widest = max(gaps, default=(0, 0))
    typical_width = sorted(line.box[2] - line.box[0] for line in lines)[len(lines) // 2]
    if widest[0] < typical_width * COLUMN_GAP_WIDTHS:
        return [lines]
    cut = widest[1]
    return [[line for line in lines if (line.box[0] + line.box[2]) / 2 < cut],
            [line for line in lines if (line.box[0] + line.box[2]) / 2 >= cut]]


def pieces(line):
    from bee_ocr import Line

    groups = [[line.words[0]]]
    for word in line.words[1:]:
        if word[1] - groups[-1][-1][3] > WORD_GAP_HEIGHTS * line.height:
            groups.append([word])
        else:
            groups[-1].append(word)
    if len(groups) == 1:
        return [line]
    return [Line(" ".join(w[0] for w in group), group) for group in groups]


def centre_x(line):
    return (line.box[0] + line.box[2]) / 2


def panel_columns(lines):
    labels = {}
    for line in lines:
        match = SIDE_LABEL.match(line.text.strip())
        if match:
            labels.setdefault(match.group(1).lower(), line)
    if "old" not in labels or "new" not in labels:
        return None
    old, new = labels["old"], labels["new"]
    reach = abs(centre_x(new) - centre_x(old))
    top = min(old.box[1], new.box[1])
    buttons = [line.box[1] for line in lines if BUTTON_LABEL.search(line.text) and line.box[1] > top]
    bottom = min(buttons, default=top + reach * 2)
    left, right = min(old.box[0], new.box[0]) - reach, max(old.box[2], new.box[2]) + reach
    columns = [[], []]
    for line in lines:
        x = centre_x(line)
        if top < line.box[1] < bottom and left <= x <= right and line not in (old, new) and useful(line, True):
            columns[abs(x - centre_x(new)) < abs(x - centre_x(old))].append(line)
    return columns


def read_amulets(image):
    from bee_ocr import read_lines

    lines = [piece for line in read_lines(image, READ_ZOOM) for piece in pieces(line)]
    kind = next((amulet_kind(line.text) for line in lines if amulet_kind(line.text)), None)
    columns = panel_columns(lines) or split_columns([line for line in lines
                                                     if parse_stat(line.text) or passive_in(line.text)])
    amulets = [build_amulet(line.text for line in sorted(column, key=lambda l: l.box[1])) for column in columns]
    return [Amulet(a.kind or kind, a.stats, a.passives) for a in amulets if a.stats or a.passives]


def weight(stat_name, colour):
    return COLOURS[colour]["weights"].get(stat_name, 0)


def stat_score(stat, colour):
    return weight(stat.name, colour) * stat.value / STATS.get(stat.name, {}).get("typical", 1)


def score(amulet, colour):
    passives = COLOURS[colour]["passives"]
    return sum(stat_score(s, colour) for s in amulet.stats) + sum(passives.get(p, 0) for p in amulet.passives)


def good_lines(amulet, colour):
    return sum(1 for s in amulet.stats if weight(s.name, colour) >= 2)


def importance(stat_name, colour):
    if stat_name not in STATS:
        return NOT_RATED
    value = weight(stat_name, colour)
    return "Key" if value >= 2.5 else "High" if value >= 2 else "Some" if value >= 1 else "Little" if value > 0 else "None"


def key_passive(colour):
    wanted = COLOURS[colour]["passives"]
    top = max(wanted.values(), default=0)
    leaders = [name for name, points in wanted.items() if points == top]
    return leaders[0] if top >= KEY_PASSIVE_POINTS and len(leaders) == 1 else None


def compare(old, new, colour):
    old_score, new_score = score(old, colour), score(new, colour)
    main = key_passive(colour)
    reasons = []
    if main and main in old.passives and main not in new.passives:
        verdict = "Keep your old amulet"
        reasons.append(f"The new one loses {main}, the passive that matters most for a {colour.lower()} hive.")
    elif main and main in new.passives and main not in old.passives:
        verdict = "Take the new amulet"
        reasons.append(f"The new one has {main}, the passive that matters most for a {colour.lower()} hive.")
    elif abs(new_score - old_score) <= CLOSE_CALL * max(abs(old_score), abs(new_score), 1):
        verdict = "It's a close call"
        reasons.append("Both score about the same for your hive, so go with whichever fixes your bottleneck.")
    elif new_score > old_score:
        verdict = "Take the new amulet"
    else:
        verdict = "Keep your old amulet"
    reasons.append(f"Score for a {colour.lower()} hive: old {old_score:.1f}, new {new_score:.1f}.")
    for label, amulet in (("old", old), ("new", new)):
        count = good_lines(amulet, colour)
        if count >= GOOD_LINES:
            reasons.append(f"The {label} one has {count} lines that matter a lot for {colour.lower()}; the guides say that's "
                           "worth keeping.")
    return verdict, reasons


def rows(amulets, colour):
    names = []
    for amulet in amulets:
        for stat in amulet.stats:
            if stat.name not in names:
                names.append(stat.name)
    table = []
    for name in sorted(names, key=lambda n: -weight(n, colour)):
        values = []
        for amulet in amulets:
            found = [s for s in amulet.stats if s.name == name]
            values.append(found[0].text if found else "")
        table.append((name, *values, importance(name, colour)))
    for passive in PASSIVES:
        values = [passive if passive in a.passives else "" for a in amulets]
        if any(values):
            points = COLOURS[colour]["passives"].get(passive, 0)
            table.append((f"Passive: {passive}", *values, "Key" if points >= 8 else "Some" if points else "None"))
    return table


def to_json(amulet):
    return {"kind": amulet.kind, "stats": [list(s) for s in amulet.stats], "passives": amulet.passives}


def from_json(data):
    return Amulet(data["kind"], [Stat(*s) for s in data["stats"]], data["passives"])


def load_owned():
    return {kind: from_json(data) for kind, data in load_json(OWNED_PATH, {}).items()}


def save_owned(owned):
    save_json(OWNED_PATH, {kind: to_json(amulet) for kind, amulet in owned.items()})
