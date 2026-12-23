import itertools
import math
import re
import statistics

from PIL import Image, ImageFilter, ImageMath

COLUMNS, ROWS = 5, 10
WORK_HEIGHT = 1080
GOLD_MIN_RED = 130
GOLD_GREEN_OF_RED = (0.5, 0.93)
GOLD_MAX_BLUE_OF_RED = 0.35
CELL_WIDTH = (0.012, 0.2)
CELL_HEIGHT = (0.01, 0.17)
CELL_ASPECT = (1.0, 1.8)
CELL_MIN_FILL = 0.55
MIN_CELLS = 3
ROW_STEP_PER_HEIGHT = 1.1
NEIGHBOUR_PITCH = (0.5, 1.2)
SAME_COLUMN_DRIFT = 0.3
OUTLINE_SIDES_NEEDED = 4
OUTLINE_REACH = 2
SEARCH_ROWS = 14
MIN_CELLS_IN_HIVE = 4
HIVE_GAP = 2.5
CENTRE_REACH = 1.5
EDGE_SAMPLES = 7
EDGE_GOLD_SHARE = 0.7
GAP_SEAL_SIZE = 5
NEIGHBOUR_GAP = (0.8, 1.6)
REFERENCE_MARGIN_CELLS = 2
REFERENCE_MIN_ROWS = 13
MAX_TOP_ROW_COMBOS = 5000
TOP_ROW_TOLERANCE = 0.05
TOP_ROW_TILT_WEIGHT = 1.0
ZIGZAG_MIN_TENTHS = 2
ZIGZAG_MAX_TENTHS = 7


def gold_mask(im):
    r, g, b = im.convert("RGB").split()
    return ImageMath.lambda_eval(
        lambda a: ((a["r"] >= GOLD_MIN_RED) & (a["g"] * 100 > a["r"] * round(GOLD_GREEN_OF_RED[0] * 100))
                   & (a["g"] * 100 < a["r"] * round(GOLD_GREEN_OF_RED[1] * 100))
                   & (a["b"] * 100 < a["r"] * round(GOLD_MAX_BLUE_OF_RED * 100))) * 255,
        r=r, g=g, b=b).convert("L")


def regions(mask, value):
    """(x0, y0, x1, y1, pixel count) of each connected patch of `value` pixels (touching up, down, left or right).

    Worked out from runs of pixels along each row rather than pixel by pixel: a row has a few dozen runs where it has
    two thousand pixels, and runs are found with a byte search, so a whole screen takes a fraction of a second."""
    w, h = mask.size
    data = mask.tobytes()
    run_of = re.compile(re.escape(bytes([value])) + b"+")
    parent, boxes = [], []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    above = []
    for y in range(h):
        row = []
        for match in run_of.finditer(data, y * w, (y + 1) * w):
            x0, x1 = match.start() - y * w, match.end() - y * w
            label = len(parent)
            parent.append(label)
            boxes.append([x0, y, x1, y + 1, x1 - x0])
            row.append((x0, x1, label))
        k = 0
        for x0, x1, label in row:
            while k < len(above) and above[k][1] <= x0:
                k += 1
            j = k
            while j < len(above) and above[j][0] < x1:
                a, b = root(above[j][2]), root(label)
                if a != b:
                    parent[b] = a
                    box, other = boxes[a], boxes[b]
                    box[0], box[1] = min(box[0], other[0]), min(box[1], other[1])
                    box[2], box[3] = max(box[2], other[2]), max(box[3], other[3])
                    box[4] += other[4]
                j += 1
        above = row
    return [tuple(boxes[i]) for i in range(len(parent)) if parent[i] == i]


def find_cells(mask):
    w, h = mask.size
    cells = []
    for x0, y0, x1, y1, count in regions(mask, 0):
        bw, bh = x1 - x0, y1 - y0
        if x0 == 0 or y0 == 0 or x1 == w or y1 == h:
            continue
        if not (CELL_WIDTH[0] * h <= bw <= CELL_WIDTH[1] * h and CELL_HEIGHT[0] * h <= bh <= CELL_HEIGHT[1] * h):
            continue
        if not CELL_ASPECT[0] <= bw / bh <= CELL_ASPECT[1] or count / (bw * bh) < CELL_MIN_FILL:
            continue
        cells.append(((x0 + x1) / 2, (y0 + y1) / 2, bw, bh))
    return cells


def typical_cells(cells):
    # median_low is a real cell's width: with an even count, the plain median can fall between two very different
    # sizes and match no cell at all
    width = statistics.median_low(c[2] for c in cells)
    return [c for c in cells if 0.75 * width <= c[2] <= 1.3 * width]


class Lattice:
    def __init__(self, cells):
        self.width = statistics.median(c[2] for c in cells)
        self.height = statistics.median(c[3] for c in cells)
        same, beside = [], []
        for i, a in enumerate(cells):
            for b in cells[:i]:
                dx, dy = b[0] - a[0], b[1] - a[1]
                if abs(dx) <= self.width * SAME_COLUMN_DRIFT and abs(dy) > self.height * 0.6:
                    same.append((dx, dy))
                elif NEIGHBOUR_PITCH[0] * self.width <= abs(dx) <= NEIGHBOUR_PITCH[1] * self.width \
                        and abs(dy) < self.height * 0.8:
                    beside.append((abs(dx), abs(dy)))
        guess = self.height * ROW_STEP_PER_HEIGHT
        steps = [abs(dy) / round(abs(dy) / guess) for dx, dy in same]
        steps += [2 * dy for dx, dy in beside if dy > self.height * 0.3]
        self.step = statistics.median(steps) if steps else guess
        self.slope = statistics.median(dx / dy for dx, dy in same) if same else 0.0
        self.pitch = statistics.median(dx for dx, dy in beside) if beside else self.width * 0.82
        self.origin = max(cells, key=lambda c: c[1])[:2]

    def index(self, cell):
        x, y = cell[:2]
        column = round((x - self.slope * (y - self.origin[1]) - self.origin[0]) / self.pitch)
        row = round((y - self.origin[1]) / self.step - (column % 2) / 2)
        return column, row

    def centre(self, column, row):
        y = self.origin[1] + (row + (column % 2) / 2) * self.step
        return self.origin[0] + column * self.pitch + self.slope * (y - self.origin[1]), y


def outline_sides(mask, lattice, column, row):
    x, y = lattice.centre(column, row)
    return sides_at(mask, x, y, lattice.pitch / 1.5, lattice.step / 2)


def sides_at(mask, x, y, radius, half):
    corners = {"left": (x - radius, y), "right": (x + radius, y),
               "top_left": (x - radius / 2, y - half), "top_right": (x + radius / 2, y - half),
               "bottom_left": (x - radius / 2, y + half), "bottom_right": (x + radius / 2, y + half)}
    edges = [("top_left", "top_right"), ("bottom_left", "bottom_right"), ("left", "top_left"),
             ("top_right", "right"), ("left", "bottom_left"), ("bottom_right", "right")]
    sides = []
    for a, b in edges:
        (ax, ay), (bx, by) = corners[a], corners[b]
        hits = 0
        for i in range(EDGE_SAMPLES):
            t = 0.2 + 0.6 * i / (EDGE_SAMPLES - 1)
            px, py = round(ax + (bx - ax) * t), round(ay + (by - ay) * t)
            hits += any(0 <= nx < mask.width and 0 <= ny < mask.height and mask.getpixel((nx, ny))
                        for nx in range(px - OUTLINE_REACH, px + OUTLINE_REACH + 1)
                        for ny in range(py - OUTLINE_REACH, py + OUTLINE_REACH + 1))
        sides.append(hits >= EDGE_SAMPLES * EDGE_GOLD_SHARE)
    return sides


def outline_is_gold(mask, lattice, column, row):
    return sum(outline_sides(mask, lattice, column, row)) >= OUTLINE_SIDES_NEEDED


def hive_columns(mask, lattice, seen):
    columns = sorted({c for c, _ in seen})
    rows = range(min(r for _, r in seen) - SEARCH_ROWS // 2, max(r for _, r in seen) + SEARCH_ROWS // 2)

    def is_hive(column):
        return any(outline_is_gold(mask, lattice, column, row) for row in rows)

    left, right = columns[0], columns[-1]
    while right - left + 1 < COLUMNS:
        if is_hive(left - 1):
            left -= 1
        elif is_hive(right + 1):
            right += 1
        else:
            return None
    if right - left + 1 > COLUMNS:
        counts = {c: sum(1 for cc, _ in seen if cc == c) for c in columns}
        left = max(range(left, right - COLUMNS + 2), key=lambda s: sum(counts.get(c, 0) for c in range(s, s + COLUMNS)))
    return list(range(left, left + COLUMNS))


def neighbour_step(groups, lattice):
    gaps = []
    for cells in groups.values():
        ys = sorted(c[1] for c in cells)
        gaps += [b - a for a, b in zip(ys, ys[1:]) if NEIGHBOUR_GAP[0] * lattice.height <= b - a <= NEIGHBOUR_GAP[1] * lattice.height]
    return statistics.median(gaps) if gaps else lattice.step


def column_options(mask, lattice, column, cells, step):
    if not cells:
        cells = [lattice.centre(column, 0)]
    top = min(cells, key=lambda c: c[1])
    rows = [round((c[1] - top[1]) / step) for c in cells]
    if max(rows) + 1 > ROWS:
        return None, step
    top_y = statistics.median(c[1] - row * step for row, c in zip(rows, cells))
    mid_x = statistics.median(c[0] for c in cells)
    mid_y = statistics.median(c[1] for c in cells)

    def fit(row):
        y = top_y + row * step
        return mid_x + lattice.slope * (y - mid_y), y

    options = []
    for shift in range(ROWS - max(rows)):
        slots = [fit(row - shift) for row in range(ROWS)]
        gold = sum(sum(sides_at(mask, x, y, lattice.pitch / 1.5, step / 2)) for x, y in slots)
        options.append((slots, gold, shift))
    return options, step


def zigzag_misfit(tops, step):
    best = float("inf")
    for tenth in range(-ZIGZAG_MAX_TENTHS, ZIGZAG_MAX_TENTHS + 1):
        if abs(tenth) < ZIGZAG_MIN_TENTHS:
            continue
        zs = [y - tenth / 10 * step * (1 if i % 2 == 0 else -1) for i, y in enumerate(tops)]
        fit = _line([(i, 0, z) for i, z in enumerate(zs)])
        tilt = fit(1)[1] - fit(0)[1]
        best = min(best, sum((z - fit(i)[1]) ** 2 for i, z in enumerate(zs)) + TOP_ROW_TILT_WEIGHT * tilt ** 2)
    return best / step ** 2


def aligned_slots(mask, lattice, columns, chosen):
    groups = {column: [] for column in columns}
    for cell in chosen:
        column = lattice.index(cell)[0]
        if column in groups:
            groups[column].append(cell)
    guess = neighbour_step(groups, lattice)
    per_column, steps = [], []
    for column in columns:
        options, step = column_options(mask, lattice, column, groups[column], guess)
        if options is None:
            return None
        per_column.append(options)
        steps.append(step)
    if math.prod(len(o) for o in per_column) > MAX_TOP_ROW_COMBOS:
        return None
    step = statistics.median(steps)
    combos = [(zigzag_misfit([slots[0][1] for slots, _, _ in combo], step),
               (-sum(shift == 0 for _, _, shift in combo), -sum(gold for _, gold, _ in combo)), combo)
              for combo in itertools.product(*per_column)]
    least = min(misfit for misfit, _, _ in combos)
    _, _, best = min((c for c in combos if c[0] <= least + TOP_ROW_TOLERANCE), key=lambda c: c[1])
    return {(index, row): point for index, (slots, _, _) in enumerate(best) for row, point in enumerate(slots)}


def hive_bands(cells):
    width = statistics.median(c[2] for c in cells)
    ordered = sorted(cells, key=lambda c: c[0])
    bands = [[ordered[0]]]
    for cell in ordered[1:]:
        if cell[0] - bands[-1][-1][0] > width * HIVE_GAP:
            bands.append([cell])
        else:
            bands[-1].append(cell)
    return bands, width


def nearest_hive_cells(cells, target_x):
    bands, width = hive_bands(cells)
    covering = [b for b in bands if b[0][0] - width * CENTRE_REACH <= target_x <= b[-1][0] + width * CENTRE_REACH]
    return min(covering, key=lambda b: abs(statistics.mean(c[0] for c in b) - target_x)) if covering else None


def screen_cells(screen):
    scale = WORK_HEIGHT / screen.height
    work = screen.convert("RGB")
    if abs(scale - 1) > 1e-3:
        work = work.resize((round(screen.width * scale), WORK_HEIGHT), Image.BILINEAR)
    mask = gold_mask(work)
    cells = find_cells(mask.filter(ImageFilter.MaxFilter(GAP_SEAL_SIZE)))
    cells = typical_cells(cells) if len(cells) >= MIN_CELLS else []
    return scale, mask, cells if len(cells) >= MIN_CELLS else None


def hive_xs(screen):
    scale, _, cells = screen_cells(screen)
    if cells is None:
        return []
    bands, _ = hive_bands(cells)
    return [statistics.mean(c[0] for c in b) / scale for b in bands if len(b) >= MIN_CELLS_IN_HIVE]


def reference_box(hive, size):
    width = statistics.median(c[2] for c in hive)
    height = statistics.median(c[3] for c in hive)
    xs, ys = [c[0] for c in hive], [c[1] for c in hive]
    x0, x1 = min(xs) - REFERENCE_MARGIN_CELLS * width, max(xs) + REFERENCE_MARGIN_CELLS * width
    y0, y1 = min(ys) - REFERENCE_MARGIN_CELLS * height, max(ys) + REFERENCE_MARGIN_CELLS * height
    extra = max(0, REFERENCE_MIN_ROWS * height - (y1 - y0)) / 2
    return (round(max(0, x0)), round(max(0, y0 - extra)),
            round(min(size[0], x1)), round(min(size[1], y1 + extra)))


def hive_with_reference(screen, near_x=None, seen_out=None):
    seen = {} if seen_out is None else seen_out
    positions = hive_positions(screen, near_x, seen)
    if not seen.get("hive"):
        return positions
    box = reference_box(seen["hive"], screen.size)
    reference = screen.crop(box)
    reference_seen = {}
    reference_positions = hive_positions(reference, seen["hive_x"] - box[0], reference_seen)
    seen["reference"] = (reference, reference_seen, reference_positions)
    if reference_positions:
        positions = {place: (x + box[0], y + box[1]) for place, (x, y) in reference_positions.items()}
    return positions


def hive_positions(screen, near_x=None, seen_out=None):
    scale, mask, cells = screen_cells(screen)
    if cells is None:
        return None
    if seen_out is not None:
        seen_out["cells"] = [tuple(v / scale for v in c) for c in cells]
    chosen = nearest_hive_cells(cells, near_x * scale if near_x is not None else mask.width / 2)
    if chosen is None:
        return None
    lattice = Lattice(chosen)
    if seen_out is not None:
        seen_out["hive"] = [tuple(v / scale for v in c) for c in chosen]
        seen_out["hive_x"] = statistics.mean(c[0] for c in chosen) / scale
        seen_out["squash"] = lattice.pitch / lattice.step
    seen = {lattice.index(c) for c in chosen}
    columns = hive_columns(mask, lattice, seen)
    if columns is None:
        return None
    rough = aligned_slots(mask, lattice, columns, chosen)
    if rough is None:
        return None
    positions = {}
    for place, (x, y) in rough.items():
        if not (lattice.width / 2 <= x <= mask.width - lattice.width / 2 and lattice.height / 2 <= y <= mask.height - lattice.height / 2):
            return None
        positions[place] = (round(x / scale), round(y / scale))
    return positions


def _line(points):
    rows = [p[0] for p in points]
    mean_row = statistics.mean(rows)
    spread = sum((r - mean_row) ** 2 for r in rows)
    fits = []
    for axis in (1, 2):
        values = [p[axis] for p in points]
        mean_value = statistics.mean(values)
        slope = sum((r - mean_row) * (v - mean_value) for r, v in zip(rows, values)) / spread
        fits.append((mean_value - slope * mean_row, slope))
    return lambda row: tuple(base + slope * row for base, slope in fits)
