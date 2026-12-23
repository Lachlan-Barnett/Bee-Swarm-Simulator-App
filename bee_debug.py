from PIL import ImageDraw

from app_paths import APP_DIR

SCREENSHOT_DIR = APP_DIR / "screenshots" / "hive"
PNG_COMPRESSION = 1
CELL_COLOUR = "cyan"
HIVE_COLOUR = "lime"
SLOT_COLOUR = "red"
CLICK_COLOUR = "magenta"
WINDOW_COLOUR = "yellow"


def clear_screenshots():
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    for old in SCREENSHOT_DIR.glob("*.png"):
        old.unlink()


def _save(image, name):
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    image.save(SCREENSHOT_DIR / f"{name}.png", compress_level=PNG_COMPRESSION)


def _banner(draw, text):
    draw.rectangle([0, 0, 12 + 7 * len(text), 24], fill="black")
    draw.text((6, 6), text, fill="white")


def save_hive_shot(name, shot, seen, positions, note):
    _save(shot, f"{name}_raw")
    debug = shot.copy()
    draw = ImageDraw.Draw(debug)
    for colour, key in ((CELL_COLOUR, "cells"), (HIVE_COLOUR, "hive")):
        for x, y, w, h in seen.get(key, []):
            draw.rectangle([x - w / 2, y - h / 2, x + w / 2, y + h / 2], outline=colour, width=2 if key == "cells" else 3)
    if "hive_x" in seen:
        draw.line([seen["hive_x"], 0, seen["hive_x"], debug.height], fill=HIVE_COLOUR, width=1)
    for (column, row), (x, y) in (positions or {}).items():
        draw.ellipse([x - 6, y - 6, x + 6, y + 6], fill=SLOT_COLOUR, outline="white")
        draw.text((x + 7, y - 6), f"{column + 1}-{row + 1}", fill="white")
    _banner(draw, note)
    _save(debug, name)


def save_slot_shot(slot, shot, point, box, close_point, note):
    debug = shot.copy()
    draw = ImageDraw.Draw(debug)
    x, y = point
    draw.line([x - 14, y, x + 14, y], fill=CLICK_COLOUR, width=3)
    draw.line([x, y - 14, x, y + 14], fill=CLICK_COLOUR, width=3)
    if box:
        draw.rectangle(box, outline=WINDOW_COLOUR, width=3)
    if close_point:
        cx, cy = close_point
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], outline=WINDOW_COLOUR, width=3)
    _banner(draw, f"slot {slot}: {note}")
    _save(debug, f"slot_{slot}")
