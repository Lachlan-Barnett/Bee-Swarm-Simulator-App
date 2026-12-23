from PIL import Image

from app_paths import APP_DIR
from bss_honey import locate_honey_number

ICON_DIR = APP_DIR / "data" / "buff_icons"
ICON_SIZE = (24, 24)
MATCH_MAX_DIFF = 26
NOT_A_BUFF = "not a buff"
NAME_SEPARATOR = "__"
LABEL_SHARE = 0.38
# Measured on a 1920-wide game: honey digits 14 px tall, buff tiles 38 px, starting 9 px under the digits
TILE_PER_DIGIT_HEIGHT = 2.7
ROW_GAP_PER_DIGIT_HEIGHT = 0.65
TOP_SEARCH_PER_DIGIT_HEIGHT = 0.5
MIN_HONEY_BOX_SHAPE = 3
EDGE_SEARCH_TILES = 12
LAYOUT_VERSION = "2"
VERSION_FILE = "layout.txt"
RETIRED_FOLDER = "old layout"
MAX_TILES = 40
SPACING_RANGE = (0.92, 1.15)
FIT_STEP = 0.5
FIT_TILES = 14


def _normalise(image):
    return image.convert("RGB").resize(ICON_SIZE, Image.LANCZOS)


def _difference(a, b):
    return sum(abs(p - q) for p, q in zip(a.tobytes(), b.tobytes())) / (ICON_SIZE[0] * ICON_SIZE[1] * 3)


def retire_old_icons():
    """Icons taught before the row was measured properly were cut from the wrong place, so set them aside."""
    marker = ICON_DIR / VERSION_FILE
    if not ICON_DIR.exists() or (marker.exists() and marker.read_text().strip() == LAYOUT_VERSION):
        return
    old = list(ICON_DIR.glob("*.png"))
    if old:
        (ICON_DIR / RETIRED_FOLDER).mkdir(exist_ok=True)
        for path in old:
            path.replace(ICON_DIR / RETIRED_FOLDER / path.name)
    marker.write_text(LAYOUT_VERSION)


def known_icons():
    retire_old_icons()
    if not ICON_DIR.exists():
        return []
    return [(p.stem.split(NAME_SEPARATOR)[0], _normalise(Image.open(p))) for p in sorted(ICON_DIR.glob("*.png"))]


def known_names():
    retire_old_icons()
    return sorted({p.stem.split(NAME_SEPARATOR)[0] for p in ICON_DIR.glob("*.png")}) if ICON_DIR.exists() else []


def match(icon, icons):
    small = _normalise(icon)
    best = min(((_difference(small, known), name) for name, known in icons), default=None)
    return best[1] if best and best[0] <= MATCH_MAX_DIFF else None


def learn(icon, name):
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    retire_old_icons()
    count = len(list(ICON_DIR.glob(f"{name}{NAME_SEPARATOR}*.png")))
    _normalise(icon).save(ICON_DIR / f"{name}{NAME_SEPARATOR}{count}.png")


def edge_profile(shot, top, size):
    band = shot.crop((0, round(top + size * 0.1), shot.width, round(top + size * 0.9))).convert("L")
    pixels = band.load()
    return [sum(abs(pixels[x + 1, y] - pixels[x, y]) for y in range(band.height)) for x in range(band.width - 1)]


def fit_spacing(profile, guess):
    best = (-1, guess, 0.0)
    spacing = guess * SPACING_RANGE[0]
    while spacing <= guess * SPACING_RANGE[1]:
        phase = 0.0
        while phase < spacing:
            edges = [profile[round(phase + k * spacing)] for k in range(1, FIT_TILES)
                     if round(phase + k * spacing) < len(profile)]
            score = sum(edges) / len(edges) if edges else 0
            if score > best[0]:
                best = (score, spacing, phase)
            phase += FIT_STEP
        spacing += FIT_STEP / FIT_TILES
    return best[1], best[2]


def edge_strength(shot, y, width):
    if y < 0 or y + 1 >= shot.height:
        return 0
    pair = shot.crop((0, y, width, y + 2)).convert("L").load()
    return sum(abs(pair[x, 1] - pair[x, 0]) for x in range(width))


def snap_top(shot, top, size, reach):
    """Line the row up with the tiles' top and bottom edges, which are the strongest lines across that strip."""
    width = min(shot.width, round(size * EDGE_SEARCH_TILES))
    options = range(round(top - reach), round(top + reach) + 1)
    return max(options, key=lambda y: edge_strength(shot, y - 1, width) + edge_strength(shot, round(y + size) - 1, width))


def find_row(shot):
    box = locate_honey_number(shot)
    if box is None:
        return None
    height = box[3] - box[1]
    if box[2] - box[0] < MIN_HONEY_BOX_SHAPE * height:
        return None
    size = TILE_PER_DIGIT_HEIGHT * height
    top = box[3] + ROW_GAP_PER_DIGIT_HEIGHT * height
    if top + size > shot.height:
        return None
    top = snap_top(shot, top, size, TOP_SEARCH_PER_DIGIT_HEIGHT * height)
    spacing, phase = fit_spacing(edge_profile(shot, top, size), size)
    return spacing, top, phase


def read_buffs(shot, icons=None):
    row = find_row(shot)
    if row is None:
        return [], None
    size, top, phase = row
    icons = known_icons() if icons is None else icons
    found, unknown = [], None
    for index in range(MAX_TILES):
        left = round(phase + (index - 1) * size) if phase > size / 2 else round(phase + index * size)
        left, right = max(0, left), left + round(size)
        if right > shot.width:
            break
        tile = shot.crop((left, round(top), right, round(top + size)))
        name = match(tile.crop((0, 0, tile.width, round(tile.height * (1 - LABEL_SHARE)))), icons)
        if name is None:
            # A buff it hasn't learned yet (Read buffs on the Buffs tab teaches them), or the game past the row's end
            unknown = unknown or tile
            continue
        if name == NOT_A_BUFF:
            break
        found.append(name)
    return found, unknown


def icon_part(tile):
    return tile.crop((0, 0, tile.width, round(tile.height * (1 - LABEL_SHARE))))


def teach(tile, name):
    learn(icon_part(tile), name)


def remember(tile, name):
    """Learn a tile read by hovering, unless it already matches that name."""
    if match(icon_part(tile), known_icons()) != name:
        teach(tile, name)
