"""Saves what a scan saw, marked up with what the text reader found, so a bad read can be traced to its photo."""
from PIL import ImageDraw

from app_paths import APP_DIR

SCREENSHOT_DIR = APP_DIR / "screenshots"
PNG_COMPRESSION = 1
LABEL_HEIGHT = 12
LABEL_CHAR_WIDTH = 6


def folder(name):
    """The scan's own screenshots folder, emptied so it only holds the most recent scan."""
    path = SCREENSHOT_DIR / name
    path.mkdir(parents=True, exist_ok=True)
    for old in path.iterdir():
        if old.is_file():
            old.unlink()
    return path


def save(path, image):
    image.save(path, compress_level=PNG_COMPRESSION)


def save_marked(path, image, marks):
    """marks: (box, colour, label) for each thing read; the label is written beside its box, so the text stays clear."""
    marked = image.convert("RGB").copy()
    draw = ImageDraw.Draw(marked)
    for box, colour, label in marks:
        x0, y0, x1, y1 = (round(v) for v in box)
        draw.rectangle([x0, y0, x1, y1], outline=colour, width=2)
        if label:
            left = x1 + 4 if x1 + 4 + LABEL_CHAR_WIDTH * len(label) <= marked.width else max(0, x0 - 4 - LABEL_CHAR_WIDTH * len(label))
            draw.rectangle([left, y0, left + LABEL_CHAR_WIDTH * len(label) + 4, y0 + LABEL_HEIGHT], fill="black")
            draw.text((left + 2, y0), label, fill=colour)
    save(path, marked)
