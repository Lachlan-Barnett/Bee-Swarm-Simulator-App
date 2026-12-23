import re

from bee_ocr import read_lines
from bss_honey import locate_honey_number

ZOOM = 2
BAND_WIDTH_SHARE = 0.35
BAND_PAD = 8
FULL_SHARE = 0.95
FULL_OFTEN = 0.25
RARELY_HALF = 0.5
MIN_READINGS = 8
BAG = re.compile(r"(\d[\d,]*)\s*/\s*(\d[\d,]*)")
VERDICTS = {
    "capacity": ("Capacity and converting",
                 "Your bag was full in {full:.0%} of readings, so you gather faster than you can hold and convert. "
                 "Capacity, Convert Rate and Instant Conversion will raise your honey most."),
    "gathering": ("Gathering",
                  "Your bag was rarely more than half full (it averaged {fill:.0%}), so gathering is what holds you back. "
                  "Pollen, your colour's pollen, Gather Amount, Bee Ability Rate and Critical stats will raise your honey "
                  "most."),
    "balanced": ("Balanced",
                 "Your bag filled to an average of {fill:.0%} and was full in {full:.0%} of readings, so gathering and "
                 "converting are fairly even. Stats that help both, like Pollen and Convert Rate, are the safest picks."),
}


def read_bag(shot):
    box = locate_honey_number(shot)
    if box is None:
        return None
    band = shot.crop((box[2], max(0, box[1] - BAND_PAD), min(shot.width, box[2] + round(shot.width * BAND_WIDTH_SHARE)),
                      min(shot.height, box[3] + BAND_PAD)))
    for line in read_lines(band, ZOOM):
        match = BAG.search(line.text.replace(" ", ""))
        if match:
            held, capacity = (int(v.replace(",", "")) for v in match.groups())
            if capacity > 0 and held <= capacity:
                return held, capacity
    return None


def judge(fills):
    if len(fills) < MIN_READINGS:
        return None
    full = sum(1 for f in fills if f >= FULL_SHARE) / len(fills)
    fill = sum(fills) / len(fills)
    if full >= FULL_OFTEN:
        kind = "capacity"
    elif max(fills) < RARELY_HALF or (fill < RARELY_HALF / 2 and full == 0):
        kind = "gathering"
    else:
        kind = "balanced"
    title, text = VERDICTS[kind]
    return {"kind": kind, "title": title, "detail": text.format(full=full, fill=fill), "full_share": full,
            "average_fill": fill}
