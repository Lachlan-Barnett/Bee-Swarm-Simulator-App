import ctypes
import statistics
import sys
from datetime import datetime

try:
    import pyautogui
    import pygetwindow
except ImportError:
    sys.exit("Missing dependency: pip install pyautogui")

from PIL import ImageChops, ImageStat

from bss_abort import arm, check_stop, photos_first, release, taking_photos, wait
from bee_data import HIVE_PATH, MAX_LEVEL, load_json, save_json
import read_debug
from bee_debug import SCREENSHOT_DIR, clear_screenshots, save_hive_shot, save_slot_shot
from bee_hive import COLUMNS, ROWS, hive_with_reference, hive_xs
from bee_info import read_info_window, read_window_picture
from bee_window import find_close_button
import beequip_icons
from bee_extras import read_extras, side_box
from bee_keys import hold, press
from window_place import put_back, remember

ROBLOX_TITLE = "Roblox"
pyautogui.PAUSE = 0.02
FOCUS_SETTLE_SECONDS = 1.0
FOCUS_CLICK_HEIGHT = 0.72
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_WHEEL = 0x0800
WHEEL_NOTCH = 120
NUDGE_PIXELS = 3
ZOOM_OUT_NOTCHES = 3
ZOOM_SETTLE_SECONDS = 0.4
ZOOM_BURST_SECONDS = 0.03
WINDOW_OPEN_SECONDS = 0.35
WINDOW_RETRY_SECONDS = 0.5
WINDOW_CLOSE_SECONDS = 0.2
CLOSE_ATTEMPTS = 3
MENU_KEY_SECONDS = 0.4
RESPAWN_SECONDS = 6.0
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
SIDESTEP_SETTLE_SECONDS = 0.25
FULL_ZOOM_OUT_STEPS = 10
PITCH_TO_TOP_PIXELS = 600
TILT_UP_PIXELS = 250
SIDESTEP_KEY = "d"
STEP_BURST_SECONDS = 0.1
MAX_STEP_BURSTS = 15
HIVE_TARGET_X = 0.35
TRACK_MAX_JUMP = 0.09
RETRY_NUDGES = ((0, 0), (0, -0.3), (-0.25, -0.15), (0.25, -0.15))
TURN_CHUNK_PIXELS = 12
TURN_SETTLE_SECONDS = 0.4
QUICK_OPEN_SECONDS = 0.18
QUICK_RECHECK_SECONDS = 0.12
QUICK_CLOSE_SECONDS = 0.1
CLOSE_PATCH = 7
CLOSE_RED_SHARE = 0.35
SAME_PICTURE_DIFF = 1.0
DEBUG_SHRINK = 2


def nudge_mouse():
    for dx in (NUDGE_PIXELS, -NUDGE_PIXELS):
        ctypes.windll.user32.mouse_event(MOUSEEVENTF_MOVE, dx, 0, 0, 0)
        wait(0.01)


def click(point):
    check_stop()
    pyautogui.moveTo(*point)
    nudge_mouse()
    pyautogui.click()


def screenshot():
    check_stop()
    return pyautogui.screenshot().convert("RGB")


def focus_roblox():
    print("===== Switching To Roblox =====")
    windows = [w for w in pygetwindow.getWindowsWithTitle(ROBLOX_TITLE) if w.title == ROBLOX_TITLE]
    if not windows:
        sys.exit("Couldn't find the Roblox window -- open Bee Swarm Simulator first.")
    window = windows[0]
    placement = remember(window._hWnd)
    if window.isMinimized:
        window.restore()
    if not window.isMaximized:
        window.maximize()
    pyautogui.press("alt")
    try:
        window.activate()
    except pygetwindow.PyGetWindowException:
        pass
    wait(FOCUS_SETTLE_SECONDS)
    active = pygetwindow.getActiveWindow()
    if active is None or active.title != ROBLOX_TITLE:
        sys.exit("Found Roblox but couldn't bring it to the front -- click into the game and try again.")
    width, height = pyautogui.size()
    click((width // 2, round(height * FOCUS_CLICK_HEIGHT)))
    wait(FOCUS_SETTLE_SECONDS)
    print(f"switched (screen {width}x{height})\n")
    return window, placement


def close_info_window(close_point):
    for _ in range(CLOSE_ATTEMPTS):
        click(close_point)
        wait(WINDOW_CLOSE_SECONDS)
        close_point = find_close_button(screenshot())
        if close_point is None:
            return True
    return False


def close_any_bee_window():
    """A bee's info window left open covers the hive, so it's closed with its red X before anything else."""
    close_point = find_close_button(screenshot())
    if close_point is None:
        return
    print("closing the bee window that was open")
    if not close_info_window(close_point):
        sys.exit("A bee's info window is open and wouldn't close -- close it in the game (the red X) and scan again.")


def zoom_out():
    """All the way out: the wheel notches go in quick bursts, then the camera gets one moment to settle."""
    width, height = pyautogui.size()
    pyautogui.moveTo(width // 2, height // 3)
    nudge_mouse()
    for _ in range(FULL_ZOOM_OUT_STEPS):
        check_stop()
        ctypes.windll.user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, -ZOOM_OUT_NOTCHES * WHEEL_NOTCH, 0)
        wait(ZOOM_BURST_SECONDS)
    wait(ZOOM_SETTLE_SECONDS)


class HiveShots:
    def __init__(self):
        self.count = 0

    def take(self, label, near_x=None):
        close_any_bee_window()
        shot = screenshot()
        seen = {}
        positions = hive_with_reference(shot, near_x, seen)
        self.count += 1
        found = f"all {COLUMNS * ROWS} slots found" if positions else "hive not fully found"
        squash = f", squash {seen['squash']:.2f}" if "squash" in seen else ""
        name = f"hive_{self.count:02d}_{label}"
        save_hive_shot(name, shot, seen, positions, f"{label}: {found}{squash}")
        if "reference" in seen:
            reference, reference_seen, reference_positions = seen["reference"]
            save_hive_shot(f"{name}_reference", reference, reference_seen, reference_positions, label)
        return positions, seen.get("hive_x"), seen.get("squash")


def reset_character():
    print("===== Resetting Your Character =====")
    for key in ("esc", "r", "enter"):
        press(key)
        wait(MENU_KEY_SECONDS)
    print(f"waiting {RESPAWN_SECONDS:g}s to respawn at your hive\n")
    wait(RESPAWN_SECONDS)


def turn_camera(dx, dy=0):
    width, height = pyautogui.size()
    pyautogui.moveTo(width // 2, round(height * FOCUS_CLICK_HEIGHT))
    nudge_mouse()
    check_stop()
    ctypes.windll.user32.mouse_event(MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
    try:
        steps = max(1, -(-max(abs(dx), abs(dy)) // TURN_CHUNK_PIXELS))
        moved_x = moved_y = 0
        for step in range(1, steps + 1):
            x, y = round(dx * step / steps), round(dy * step / steps)
            ctypes.windll.user32.mouse_event(MOUSEEVENTF_MOVE, x - moved_x, y - moved_y, 0, 0)
            moved_x, moved_y = x, y
            wait(0.01)
    finally:
        ctypes.windll.user32.mouse_event(MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
    wait(TURN_SETTLE_SECONDS)


def follow_hive(own_x, before, after):
    reach = TRACK_MAX_JUMP * pyautogui.size()[0]
    pairs = [(min(before, key=lambda b: abs(b - x)), x) for x in after if before]
    pairs = [(b, x) for b, x in pairs if abs(b - x) <= reach]
    if not pairs:
        return own_x
    if len(pairs) == 1 or max(b for b, _ in pairs) - min(b for b, _ in pairs) < reach:
        return own_x + statistics.median(x - b for b, x in pairs)
    mean_b = statistics.mean(b for b, _ in pairs)
    mean_x = statistics.mean(x for _, x in pairs)
    stretch = sum((b - mean_b) * (x - mean_x) for b, x in pairs) / sum((b - mean_b) ** 2 for b, _ in pairs)
    return mean_x + stretch * (own_x - mean_b)


def step_until_placed(walk):
    width = pyautogui.size()[0]
    shot = screenshot()
    own_x, xs = width / 2, hive_xs(shot)
    walk.append((shot.reduce(DEBUG_SHRINK), own_x, xs))
    for _ in range(MAX_STEP_BURSTS):
        if own_x <= HIVE_TARGET_X * width:
            break
        hold(SIDESTEP_KEY, STEP_BURST_SECONDS)
        wait(SIDESTEP_SETTLE_SECONDS)
        shot = screenshot()
        now = hive_xs(shot)
        own_x, xs = follow_hive(own_x, xs, now), now
        walk.append((shot.reduce(DEBUG_SHRINK), own_x, xs))
    return own_x


def save_walk(walk):
    """Each photo from walking into place: your hive's tracked spot in lime, every hive seen in cyan."""
    for number, (small, own_x, xs) in enumerate(walk, 1):
        marks = [((x / DEBUG_SHRINK, 0, x / DEBUG_SHRINK, small.height), "cyan", "") for x in xs]
        marks.append(((own_x / DEBUG_SHRINK, 0, own_x / DEBUG_SHRINK, small.height), "lime", "your hive"))
        read_debug.save_marked(SCREENSHOT_DIR / f"walk_{number:02d}.png", small, marks)


def find_hive(shots, walk):
    reset_character()
    print("===== Lining Up The Camera =====")
    zoom_out()
    turn_camera(0, PITCH_TO_TOP_PIXELS)
    turn_camera(0, -TILT_UP_PIXELS)
    near_x = step_until_placed(walk)
    positions, _, _ = shots.take("hive", near_x)
    if not positions:
        sys.exit("Couldn't see your hive. Make sure you're in Bee Swarm Simulator and nothing is covering the game, "
                 "then scan again. The screenshots folder shows what the scan saw.")
    print(f"found all {COLUMNS * ROWS} hive slots\n")
    return positions


def row_step(positions):
    return statistics.median(abs(positions[(c, r + 1)][1] - positions[(c, r)][1])
                             for c in range(COLUMNS) for r in range(ROWS - 1))


def capture_slot(slot, point, window, step, previous):
    x, y = point
    capture = None
    for dx, dy in RETRY_NUDGES:
        spot = (round(x + dx * step), round(y + dy * step))
        capture = careful_capture(slot, spot) if window is None else quick_capture(slot, spot, window, previous)
        if capture.box:
            break
    return capture


class Capture:
    def __init__(self, slot, point, shot, box=None, close_point=None):
        self.slot, self.point = slot, point
        self.picture = shot.crop(box) if box else None
        self.side = shot.crop(side_box(box, shot.size)) if box else None
        self.small = shot.reduce(DEBUG_SHRINK)
        self.box, self.close_point = box, close_point
        self.info = None
        self.icon = None


def close_button_showing(shot, close_point):
    x, y = close_point
    patch = [shot.getpixel((px, py)) for px in range(x - CLOSE_PATCH, x + CLOSE_PATCH + 1)
             for py in range(y - CLOSE_PATCH, y + CLOSE_PATCH + 1) if 0 <= px < shot.width and 0 <= py < shot.height]
    red = sum(1 for r, g, b in patch if r > 150 and g < 90 and b < 90)
    return bool(patch) and red / len(patch) >= CLOSE_RED_SHARE


def careful_capture(slot, point):
    click(point)
    wait(WINDOW_OPEN_SECONDS)
    shot = screenshot()
    info, close_point, box = read_info_window(shot)
    if info is None:
        wait(WINDOW_RETRY_SECONDS)
        shot = screenshot()
        info, close_point, box = read_info_window(shot)
    if info is None:
        return Capture(slot, point, shot)
    capture = Capture(slot, point, shot, box, close_point)
    if not close_info_window(close_point):
        sys.exit("A bee's info window wouldn't close -- close it in the game and scan again.")
    return capture


def same_picture(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3 <= SAME_PICTURE_DIFF


def quick_capture(slot, point, window, previous):
    click(point)
    wait(QUICK_OPEN_SECONDS)
    shot = screenshot()
    box, close_point = window
    if not close_button_showing(shot, close_point):
        # A slow frame: one more look before this click spot is given up on
        wait(QUICK_RECHECK_SECONDS)
        shot = screenshot()
        if not close_button_showing(shot, close_point):
            return Capture(slot, point, shot)
    if previous is not None and previous.picture is not None and same_picture(shot.crop(box), previous.picture):
        wait(WINDOW_RETRY_SECONDS)
        shot = screenshot()
    click(close_point)
    wait(QUICK_CLOSE_SECONDS)
    return Capture(slot, point, shot, box, close_point)


def describe(info):
    if info["level"] >= MAX_LEVEL:
        return f"{info['bee']} (Lvl {info['level']}, max)"
    bond = f"{info['bond']:,}" if info["bond"] is not None else "bond unread"
    extras = "".join(f", {label} {info[key]}" for key, label in (("mutation", "mutation"), ("beequip", "beequip"))
                     if info.get(key))
    return f"{info['bee']} (Lvl {info['level']}, {bond}{extras})"


def analyse(capture):
    capture.info = read_window_picture(capture.picture) if capture.picture is not None else None
    if capture.info is None:
        return
    mutation, icon = read_extras(capture.side)
    capture.info["mutation"] = mutation
    capture.info["beequip"] = beequip_icons.match(icon) if icon is not None else None
    capture.icon = icon if icon is not None and capture.info["beequip"] is None else None


def save_capture(capture, note):
    small_box = tuple(v // DEBUG_SHRINK for v in capture.box) if capture.box else None
    small_close = tuple(v // DEBUG_SHRINK for v in capture.close_point) if capture.close_point else None
    save_slot_shot(capture.slot, capture.small, tuple(v // DEBUG_SHRINK for v in capture.point), small_box, small_close, note)
    if capture.picture is not None:
        read_debug.save(SCREENSHOT_DIR / f"slot_{capture.slot}_window.png", capture.picture)


def run_scan(on_photos=None):
    with taking_photos():
        arm()
        window, placement = focus_roblox()
        try:
            captures, walk = photograph_hive()
        finally:
            put_back(window._hWnd, placement)
            release()
    if on_photos is not None:
        on_photos()
    return read_hive(captures, walk)


def photograph_hive():
    clear_screenshots()
    close_any_bee_window()
    shots, walk = HiveShots(), []
    positions = find_hive(shots, walk)

    print("===== Photographing Bees =====")
    step = row_step(positions)
    captures, window = [], None
    for row in range(ROWS):
        for column in range(COLUMNS):
            capture = capture_slot(f"{column + 1}-{row + 1}", positions[(column, row)], window, step,
                                   captures[-1] if captures else None)
            if capture.box and window is None:
                window = (capture.box, capture.close_point)
            captures.append(capture)
    print(f"took {len(captures)} photos -- the game is yours again\n")
    return captures, walk


def read_hive(captures, walk):
    save_walk(walk)
    print("===== Reading Photos =====")
    for capture in captures:
        photos_first()
        analyse(capture)

    print("===== Results =====")
    bees, unread, unknown_icons = [], [], []
    before = {tuple(b["slot"]): b for b in load_hive()["bees"]}
    for capture in captures:
        info = capture.info
        note = describe(info) if info else "no bee window (empty slot, or something in front of it)"
        print(f"slot {capture.slot:>5}: {note}")
        save_capture(capture, note)
        if info is None:
            continue
        column, row = (int(v) - 1 for v in capture.slot.split("-"))
        info["slot"] = [column, row]
        previous = before.get((column, row))
        info["gifted"] = bool(previous and previous["bee"] == info["bee"] and previous.get("gifted"))
        bees.append(info)
        if capture.icon is not None:
            unknown_icons.append((info, capture.icon))
        if (info["bond"] is None and info["level"] < MAX_LEVEL) or not info["known"]:
            unread.append((info, capture.picture))
    print(f"\n===== Read {len(bees)} Bees =====")
    print("screenshots of every step are in the screenshots folder")
    hive = {"scanned": datetime.now().isoformat(timespec="seconds"), "bees": bees}
    save_json(HIVE_PATH, hive)
    return hive, unread, unknown_icons


def load_hive():
    return load_json(HIVE_PATH, {"scanned": None, "bees": []})
