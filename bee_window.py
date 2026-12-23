"""Spots an open bee info window by its look: a red close button (the X) with the yellow title bar right beside it.

Only colours are checked, no text reading, so it takes a few hundredths of a second."""
from PIL import Image, ImageChops

from bee_hive import regions

CLOSE_RED = (224, 62, 52)
TITLE_YELLOW = (255, 232, 93)
COLOUR_SLACK = 14
SHRINK = 2
# Measured on a 1053-high screen: the X button is 40 x 34 px
BUTTON_HEIGHT = (0.02, 0.05)
BUTTON_ASPECT = (0.7, 1.6)
BUTTON_FILL = 0.6
# The title bar runs on to the right of the button for at least a few button widths
TITLE_REACH = 3
TITLE_YELLOW_SHARE = 0.6


def _matches(image, colour):
    diff = ImageChops.difference(image, Image.new("RGB", image.size, colour))
    r, g, b = diff.split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v <= COLOUR_SLACK else 0)


def find_close_button(screen):
    """The centre of an open bee window's X button on the screen, or None if no bee window is open."""
    small = screen.convert("RGB").reduce(SHRINK)
    red = _matches(small, CLOSE_RED)
    yellow = None
    for x0, y0, x1, y1, count in regions(red, 255):
        width, height = x1 - x0, y1 - y0
        if not BUTTON_HEIGHT[0] * small.height <= height <= BUTTON_HEIGHT[1] * small.height:
            continue
        if not BUTTON_ASPECT[0] <= width / height <= BUTTON_ASPECT[1] or count < BUTTON_FILL * width * height:
            continue
        yellow = yellow or _matches(small, TITLE_YELLOW)
        # The bar's top edge, above the bee's name, so the letters don't count against it
        bar = yellow.crop((x1 + 1, y0, min(small.width, x1 + 1 + TITLE_REACH * width), y0 + max(2, height // 4)))
        if bar.width and sum(bar.histogram()[255:]) >= TITLE_YELLOW_SHARE * bar.width * bar.height:
            return (x0 + x1) * SHRINK // 2, (y0 + y1) * SHRINK // 2
    return None
