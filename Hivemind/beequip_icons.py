from PIL import Image

from bee_data import DATA_DIR

ICON_DIR = DATA_DIR / "beequip_icons"
ICON_SIZE = (32, 32)
MATCH_MAX_DIFF = 30
NAME_SEPARATOR = "__"


def _normalise(image):
    return image.convert("RGB").resize(ICON_SIZE, Image.LANCZOS)


def _difference(a, b):
    return sum(abs(p - q) for p, q in zip(a.tobytes(), b.tobytes())) / (ICON_SIZE[0] * ICON_SIZE[1] * 3)


def known_icons():
    if not ICON_DIR.exists():
        return []
    return [(path.stem.split(NAME_SEPARATOR)[0], Image.open(path).convert("RGB")) for path in sorted(ICON_DIR.glob("*.png"))]


def match(icon, icons=None):
    if icon is None:
        return None
    small = _normalise(icon)
    scored = [(_difference(small, known), name) for name, known in (icons if icons is not None else known_icons())]
    best = min(scored, default=None)
    return best[1] if best and best[0] <= MATCH_MAX_DIFF else None


def learn(icon, name):
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    count = len(list(ICON_DIR.glob(f"{name}{NAME_SEPARATOR}*.png")))
    _normalise(icon).save(ICON_DIR / f"{name}{NAME_SEPARATOR}{count}.png")
