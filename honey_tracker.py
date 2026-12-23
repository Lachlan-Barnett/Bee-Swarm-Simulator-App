import json
import time
from datetime import datetime

from PIL import ImageGrab

from app_paths import APP_DIR
from bottleneck import judge, read_bag
from bss_honey import read_honey

ROBLOX_TITLE = "Roblox"
SESSIONS_PATH = APP_DIR / "data" / "honey_sessions.json"
SAMPLE_SECONDS = 15
TOP_SHARE = 0.19
BIG_JUMP_SHARE = 0.5
BIG_JUMP_FLOOR = 1_000_000
SAME_READING_SHARE = 0.01
MIN_RATE_SECONDS = 60
KEEP_SESSIONS = 300
HOUR = 3600
_LAST = {"shot": None}
MODES = {
    "hour": {"label": "1 hour", "seconds": HOUR},
    "quarter": {"label": "15 minutes", "seconds": 15 * 60},
    "open": {"label": "Until stopped", "seconds": None},
}


def roblox_window():
    import pygetwindow

    windows = [w for w in pygetwindow.getWindowsWithTitle(ROBLOX_TITLE) if w.title == ROBLOX_TITLE]
    return windows[0] if windows else None


def grab_game_top():
    """(a photo of the top of the game, None) or (None, why it couldn't be taken)."""
    window = roblox_window()
    if window is None:
        return None, "Roblox isn't open"
    if window.isMinimized:
        return None, "Roblox is minimised"
    left, top = max(window.left, 0), max(window.top, 0)
    right, bottom = window.left + window.width, window.top + window.height
    if right - left < 100 or bottom - top < 100:
        return None, "the Roblox window is too small"
    return ImageGrab.grab(bbox=(left, top, right, top + round((bottom - top) * TOP_SHARE))).convert("RGB"), None


def read_game_honey():
    shot, problem = grab_game_top()
    if shot is None:
        return None, problem
    _LAST["shot"] = shot
    honey, detail = read_honey(shot)
    _LAST["bag"] = read_bag(shot) if honey is not None else None
    return honey, detail if honey is None else ""


def last_bag():
    return _LAST.get("bag")


def last_shot():
    return _LAST["shot"]


def short(value):
    if value is None:
        return "—"
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= size:
            return f"{value / size:.2f}{suffix}"
    return f"{value:,.0f}"


class Session:
    def __init__(self, mode):
        self.mode = mode
        self.started = time.time()
        self.readings = []
        self.candidate = None
        self.missed = 0
        self.pending = None
        self.stopped = None
        self.fills = []
        self.buff_counts = {}
        self.buff_readings = 0

    def add_buffs(self, names):
        self.buff_readings += 1
        for name in set(names):
            self.buff_counts[name] = self.buff_counts.get(name, 0) + 1

    def buff_uptime(self):
        if not self.buff_readings:
            return {}
        return {name: round(count / self.buff_readings, 2) for name, count in sorted(self.buff_counts.items())}

    def add_bag(self, bag):
        if bag is not None:
            self.fills.append(bag[0] / bag[1])

    def bottleneck(self):
        return judge(self.fills)

    @property
    def limit(self):
        return MODES[self.mode]["seconds"]

    def elapsed(self, now=None):
        return (self.stopped or now or time.time()) - self.started

    def finished(self, now=None):
        return self.limit is not None and self.elapsed(now) >= self.limit

    def plausible(self, last, honey):
        return 0 <= honey - last <= max(last * BIG_JUMP_SHARE, BIG_JUMP_FLOOR)

    def add(self, honey, now=None):
        now = now or time.time()
        if honey is None:
            self.missed += 1
            return
        if not self.readings:
            # The starting honey only counts once the next reading agrees with it, so one misread can't skew the run
            if self.candidate is not None and self.plausible(self.candidate[1], honey):
                self.readings += [self.candidate, (now, honey)]
            else:
                self.candidate = (now, honey)
            return
        if not self.plausible(self.readings[-1][1], honey):
            confirmed = self.pending is not None and abs(honey - self.pending) <= self.pending * SAME_READING_SHARE
            if not confirmed:
                self.pending = honey
                return
        self.pending = None
        self.readings.append((now, honey))

    def initial(self):
        return self.readings[0][1] if self.readings else None

    @property
    def made(self):
        return self.readings[-1][1] - self.readings[0][1] if self.readings else 0

    def made_points(self):
        start, base = self.readings[0]
        return [((t - start) / 60, honey - base) for t, honey in self.readings]

    def span(self):
        return self.readings[-1][0] - self.readings[0][0] if len(self.readings) > 1 else 0

    def per_hour(self):
        span = self.span()
        return self.made * HOUR / span if span >= MIN_RATE_SECONDS else None

    def honey_now(self):
        if self.readings:
            return self.readings[-1][1]
        return self.candidate[1] if self.candidate else None

    def summary(self):
        return {
            "started": datetime.fromtimestamp(self.started).isoformat(timespec="seconds"),
            "mode": self.mode,
            "minutes": round(self.span() / 60, 1),
            "start_honey": self.initial(),
            "end_honey": self.honey_now(),
            "made": self.made,
            "per_hour": self.per_hour(),
            "readings": len(self.readings),
            "missed": self.missed,
            "complete": self.limit is None or self.span() >= self.limit - SAMPLE_SECONDS * 2,
            "bottleneck": self.bottleneck(),
            "buffs": self.buff_uptime(),
        }


def load_sessions():
    return json.loads(SESSIONS_PATH.read_text(encoding="utf-8")) if SESSIONS_PATH.exists() else []


def save_session(session):
    summary = session.summary()
    if summary["per_hour"] is None:
        return None
    sessions = (load_sessions() + [summary])[-KEEP_SESSIONS:]
    SESSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SESSIONS_PATH.write_text(json.dumps(sessions, indent=2), encoding="utf-8")
    return summary
