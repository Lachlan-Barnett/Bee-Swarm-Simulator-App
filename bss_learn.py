from difflib import get_close_matches

from PIL import Image

from bss_data import GAME_LIST_ORDER, HOW_TO_GET, RECIPES
from bss_preview import PreviewWindow
from bss_prompt import Cancelled, read_line
from bss_inventory_match import (
    EXTRA_TEMPLATE_SEPARATOR, FULL_NAME_BAND_MIN_HEIGHT, GLYPH_TEMPLATE_DIR, NAME_TEMPLATE_DIR, REFERENCE_CARD_WIDTH,
    TINY_GLYPH_TEMPLATE_DIR, _mask_mismatch, band_difference, glyph_mask, load_glyph_templates, name_band,
    parse_quantity, quantity_glyphs,
    reset_tiny_templates, tiny_quantity_glyphs, to_template_height,
)

GLYPH_FILE_NAMES = {"/": "slash"}
TINY_FONT_MIN_DIGITS = 6
LEARN_MIN_DISTANCE_TO_OTHERS = 0.3


SAME_UNKNOWN_MAX_DIFF = 3.0


def known_item_names():
    names = set(GAME_LIST_ORDER) | set(HOW_TO_GET) | set(RECIPES)
    names |= {ing for recipe in RECIPES.values() for ing, _ in recipe}
    return sorted(names)


def canonical_name(typed):
    names = known_item_names()
    lowered = {n.lower(): n for n in names}
    if typed.lower() in lowered:
        return lowered[typed.lower()]
    match = get_close_matches(typed.title(), names, n=1, cutoff=0.85)
    return match[0] if match else typed.strip()


def save_template(name, band):
    NAME_TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    path = NAME_TEMPLATE_DIR / f"{name}.png"
    n = 2
    while path.exists():
        path = NAME_TEMPLATE_DIR / f"{name}{EXTRA_TEMPLATE_SEPARATOR}{n}.png"
        n += 1
    to_template_height(band).save(path)
    return path


def _looks_like_another_digit(mask, size, char, existing):
    return any(other != char and _mask_mismatch(mask, size, t_mask, t_size) < LEARN_MIN_DISTANCE_TO_OTHERS
               for other, t_mask, t_size in existing)


def _save_glyphs(glyphs, chars, folder):
    folder.mkdir(parents=True, exist_ok=True)
    existing = load_glyph_templates(folder)
    tag = f"learned{len(list(folder.glob('*.png')))}"
    saved = 0
    for i, (comp, char) in enumerate(zip(glyphs, chars)):
        mask, size = glyph_mask(comp)
        if _looks_like_another_digit(mask, size, char, existing):
            continue
        img = Image.new("L", size, 0)
        for x, y in mask:
            img.putpixel((x, y), 255)
        img.save(folder / f"{GLYPH_FILE_NAMES.get(char, char)}_{tag}_{i:02d}.png")
        saved += 1
    return saved


def learn_amount_digits(shot, card, shown):
    digits = sum(c.isdigit() for c in shown.split("/")[0])
    if digits >= TINY_FONT_MIN_DIGITS:
        tiny = tiny_quantity_glyphs(shot, card)
        if len(tiny) != len(shown):
            return False
        _save_glyphs(tiny, list(shown), TINY_GLYPH_TEMPLATE_DIR)
        reset_tiny_templates()
        return True
    pieces = quantity_glyphs(shot, card)
    glyphs = [g for g in pieces if "char" not in g]
    chars = [c for c in shown if c != "/"] if any("char" in g for g in pieces) else list(shown)
    if len(glyphs) != len(chars):
        return False
    _save_glyphs(glyphs, chars, GLYPH_TEMPLATE_DIR)
    return True


class UnreadAmounts:
    def __init__(self):
        self.cards = {}

    def collect(self, shot, rows):
        for row in rows:
            if row["name"] and row["qty"] is None and row["name"] not in self.cards:
                self.cards[row["name"]] = (shot, row["card"])

    def forget(self, names):
        for name in names:
            self.cards.pop(name, None)

    def ask_amounts(self):
        if not self.cards:
            return {}
        print("===== Amounts That Couldn't Be Read =====")
        print("Each card is shown in a small window -- type the amount exactly as the card shows it (e.g. x216 or 5/10),")
        print("press Enter to skip one, or Esc to skip the rest. The scanner learns the digits for next time.")
        amounts = {}
        with PreviewWindow() as window:
            for i, (name, (shot, card)) in enumerate(self.cards.items(), 1):
                top, _, bottom = card
                window.show(shot.crop((0, top, REFERENCE_CARD_WIDTH, bottom)), f"{name} ({i} of {len(self.cards)})")
                try:
                    value, shown = self._ask_one(name)
                except Cancelled:
                    break
                if value is not None:
                    amounts[name] = value
                    learned = learn_amount_digits(shot, card, shown)
                    print(f"  {name} = {value:,}" + ("" if learned else " (couldn't learn its digits from this card)"))
        print()
        return amounts

    def _ask_one(self, name):
        while True:
            shown = read_line(f"{name}: ").strip().lower().replace(",", "").replace(" ", "")
            if not shown:
                return None, ""
            value = parse_quantity(shown)
            if value is not None:
                return value, shown
            print("  Type it like the card shows it, e.g. x216 or 5/10.")


class UnknownCards:
    def __init__(self):
        self.cards = []

    def collect(self, shot, rows):
        for row in rows:
            if row["name"] is not None:
                continue
            top, desc_top, bottom = row["card"]
            if desc_top - top < FULL_NAME_BAND_MIN_HEIGHT:
                continue
            band = name_band(shot, row["card"])
            if any(band_difference(band, seen) <= SAME_UNKNOWN_MAX_DIFF for seen, _ in self.cards):
                continue
            self.cards.append((band, shot.crop((0, top, REFERENCE_CARD_WIDTH, bottom))))

    def ask_names(self):
        if not self.cards:
            return []
        print("===== Unrecognised Items =====")
        print(f"The scan found {len(self.cards)} item(s) it doesn't recognise. Each one is shown in a small window --")
        print("type its name to teach the scanner, press Enter to skip it, or press Esc to skip the rest.")
        learned = []
        with PreviewWindow() as window:
            for i, (band, card) in enumerate(self.cards, 1):
                window.show(card, f"Item {i} of {len(self.cards)}")
                try:
                    typed = read_line(f"Item {i} of {len(self.cards)}: ").strip()
                except Cancelled:
                    break
                if not typed:
                    continue
                name = canonical_name(typed)
                save_template(name, band)
                learned.append(name)
                print(f"  learned {name}")
        print()
        return learned
