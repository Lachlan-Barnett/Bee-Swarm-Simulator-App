"""Opens the quest log in game and reads every quest, scrolling through it the way the inventory scan does."""
import pyautogui
from PIL import ImageChops, ImageStat

from bss_abort import arm, check_stop, photos_first, release, taking_photos, wait
from bss_roblox_window import (
    MENU_SETTLE_SECONDS, capture_strip, find_items_button, focus_roblox, hover, scroll_notches, usual_items_button_spot,
)
import read_debug
import quest_panel
from quests import merge, merge_photo, read_goals, read_photo
from window_place import put_back

# The quest button (the "?" scroll) sits just right of the Items egg: 56 px apart on a 1080-high screen
QUEST_BUTTON_OFFSET = 56
REFERENCE_SCREEN_HEIGHT = 1080
TOP_NOTCHES = 150
# Five notches scroll the log about 500 px of its 800 on a 1080-high screen; six leaves a couple of goals of overlap
# so the photos can be stitched, while taking fewer of them
STEP_NOTCHES = 6
SETTLE_SECONDS = 0.2
MAX_SCREENS = 25
LIST_CENTRE_X = 170
KIND_COLOURS = {"goal": "lime", "done": "yellow", "title": "cyan", "cut": "gray", "other": "orange", "wrap": "orange", "numbers": "gray",
                "edge": "gray", "outside": "red"}
# Only the log is compared to tell when scrolling has stopped: the game beside it never stops moving
LOG_TOP_SHARE = 0.2
LOG_BOTTOM_SHARE = 0.9
LOG_WIDTH = 300
PIXEL_CHANGE = 40
SAME_SCREEN_SHARE = 0.002


def quest_button():
    egg = find_items_button(pyautogui.screenshot().convert("RGB")) or usual_items_button_spot()
    scale = pyautogui.size()[1] / REFERENCE_SCREEN_HEIGHT
    return round(egg[0] + QUEST_BUTTON_OFFSET * scale), egg[1]


def same_screen(a, b):
    """Whether the log hasn't scrolled. The log is see-through, so the game moving behind it shifts every pixel a
    little; scrolling moves the text, which changes some pixels a lot."""
    log = (0, round(a.height * LOG_TOP_SHARE), round(LOG_WIDTH * a.height / REFERENCE_SCREEN_HEIGHT),
           round(a.height * LOG_BOTTOM_SHARE))
    changed = ImageChops.difference(a.crop(log), b.crop(log)).convert("L").point(lambda v: 255 if v > PIXEL_CHANGE else 0)
    return ImageStat.Stat(changed).mean[0] / 255 <= SAME_SCREEN_SHARE


def open_quests(button):
    """Click the quest button until the left of the screen shows quest goals (a click on an open log closes it)."""
    for _ in range(2):
        check_stop()
        hover(button)
        pyautogui.click()
        wait(MENU_SETTLE_SECONDS)
        strip = capture_strip()
        if quest_panel.log_showing(strip) or read_goals(strip, everything=True):
            return strip
    raise SystemExit("Couldn't open the quest log -- open it by hand (the ? button, top left) and press Read from game "
                     "again, or use Paste screenshot.")


def photos(first):
    scale = pyautogui.size()[1] / REFERENCE_SCREEN_HEIGHT
    hover((round(LIST_CENTRE_X * scale), pyautogui.size()[1] // 2))
    scroll_notches(TOP_NOTCHES)
    wait(SETTLE_SECONDS)
    shots, step = [capture_strip()], STEP_NOTCHES
    for _ in range(MAX_SCREENS):
        scroll_notches(-step)
        wait(SETTLE_SECONDS)
        shot = capture_strip()
        if same_screen(shot, shots[-1]):
            break
        if step > 1 and not shares_a_piece(shots[-1], shot):
            # Scrolled past part of the log (a smaller screen shows less of it): go back half and take smaller steps
            back = step - step // 2
            step = step // 2
            scroll_notches(back)
            wait(SETTLE_SECONDS)
            shot = capture_strip()
        shots.append(shot)
    return shots or [first]


def shares_a_piece(before, after):
    """Whether the new photo still shows the last whole title or goal of the one before, compared by the pattern of
    its dark text (the log's background is see-through, so its tint can't be compared). If it doesn't, the scroll
    went past part of the log. With no whole piece to go by, it's taken as fine."""
    old = [p for p in quest_panel.find_pieces(before) if p.whole]
    if not old:
        return True
    last = old[-1]
    pattern = quest_panel.text_pattern(before, last.box)
    return any(piece.whole and piece.kind == last.kind and abs((piece.box[3] - piece.box[1]) - (last.box[3] - last.box[1])) <= 2
               and quest_panel.same_pattern(pattern, quest_panel.text_pattern(after, piece.box))
               for piece in quest_panel.find_pieces(after))


def scan_quests(on_photos=None):
    with taking_photos():
        arm()
        window, placement = focus_roblox()
        try:
            print("===== Opening Quests =====")
            button = quest_button()
            first = open_quests(button)
            print("quest log open\n===== Taking Photos =====")
            shots = photos(first)
            hover(button)
            pyautogui.click()
            print(f"took {len(shots)} photos -- the game is yours again\n")
        finally:
            put_back(window._hWnd, placement)
            release()
    if on_photos is not None:
        on_photos()
    print("===== Reading Quests =====")
    return read_photos(shots)


def read_photos(shots, name="quest", from_game=True):
    out = read_debug.folder("quests")
    log, last_patterns = [], []
    for number, shot in enumerate(shots, 1):
        if from_game:
            photos_first()
        patterns = []
        entries, marks = read_photo(shot, from_game, patterns)
        before = len(log)
        log = merge_photo(log, last_patterns, entries, patterns) if len(patterns) == len(entries) else merge(log, entries)
        last_patterns = patterns
        print(f"photo {number}: {len(log) - before} new lines")
        read_debug.save(out / f"{name}_{number:02d}.png", shot)
        read_debug.save_marked(out / f"{name}_{number:02d}_read.png", shot,
                               [(box, KIND_COLOURS[kind], f"{kind}: {text}") for box, kind, text in marks])
    (out / "quests_read.txt").write_text(describe(log), encoding="utf-8")
    print(f"\n{sum(e.kind == 'title' for e in log)} quests, {sum(e.kind == 'goal' for e in log)} goals "
          f"across {len(shots)} photos (marked-up photos in screenshots/quests)")
    return log


def describe(log):
    lines = []
    for entry in log:
        if entry.kind == "title":
            lines.append(f"\n{entry.text}")
        else:
            notes = [n for n in ("done" if entry.done else "", entry.field or "", entry.colour or "") if n]
            lines.append(f"  - {entry.text}" + (f"  [{', '.join(notes)}]" if notes else ""))
    return "\n".join(lines).strip() + "\n"
