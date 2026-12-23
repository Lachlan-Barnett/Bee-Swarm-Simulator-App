import json
from collections import Counter, namedtuple
from datetime import datetime, timedelta

from bee_data import DATA_DIR, load_json, save_json

CHANGES_PATH = DATA_DIR / "hive_changes.json"
SNAPSHOT_PATH = DATA_DIR / "hive_snapshot.json"
RECENT_DAYS = 14
MIN_MINUTES = 10
WORTH_NOTING = 0.1
CHANGES_SHOWN = 5
RUNS_SHOWN = 6
NOISE_NOTE = ("Honey rates swing with boosts, fields and events, so compare runs done the same way (same field, "
              "similar boosts) and give each side at least a few runs.")

Change = namedtuple("Change", "when what")
Impact = namedtuple("Impact", "change before after before_minutes after_minutes")


def short(value):
    if value is None:
        return "—"
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= size:
            return f"{value / size:.2f}{suffix}"
    return f"{value:,.0f}"


def load_changes():
    return [Change(datetime.fromisoformat(c["when"]), c["what"]) for c in load_json(CHANGES_PATH, [])]


def add_change(when, what):
    changes = load_json(CHANGES_PATH, [])
    changes.append({"when": when.isoformat(timespec="seconds"), "what": what})
    save_json(CHANGES_PATH, changes)


def describe_bee_change(before, after):
    gained = after - before
    lost = before - after
    parts = [f"+{count} {name}" for name, count in sorted(gained.items())]
    parts += [f"-{count} {name}" for name, count in sorted(lost.items())]
    return "Hive changed: " + ", ".join(parts)


def note_hive(hive):
    if not hive or not hive.get("bees") or not hive.get("scanned"):
        return
    current = Counter(b["bee"] for b in hive["bees"])
    snapshot = load_json(SNAPSHOT_PATH, None)
    save_json(SNAPSHOT_PATH, {"scanned": hive["scanned"], "bees": dict(current)})
    if snapshot is None or snapshot.get("scanned") == hive["scanned"]:
        return
    before = Counter(snapshot.get("bees") or {})
    if before != current:
        add_change(datetime.fromisoformat(hive["scanned"]), describe_bee_change(before, current))


def note_amulet(kind):
    add_change(datetime.now(), f"New {kind} saved")


def runs_between(runs, start, end):
    chosen = []
    for run in runs:
        when = datetime.fromisoformat(run["started"])
        if start <= when < end and run.get("per_hour") is not None:
            chosen.append(run)
    return chosen


def weighted_rate(runs):
    minutes = sum(r["minutes"] for r in runs)
    if minutes <= 0:
        return None, 0
    return sum(r["per_hour"] * r["minutes"] for r in runs) / minutes, minutes


def impacts(runs, changes):
    found = []
    ordered = sorted(changes, key=lambda c: c.when)
    for index, change in enumerate(ordered):
        previous = ordered[index - 1].when if index else change.when - timedelta(days=RECENT_DAYS)
        following = ordered[index + 1].when if index + 1 < len(ordered) else datetime.max
        before, before_minutes = weighted_rate(runs_between(runs, max(previous, change.when - timedelta(days=RECENT_DAYS)),
                                                            change.when))
        after, after_minutes = weighted_rate(runs_between(runs, change.when, following))
        found.append(Impact(change, before, after, before_minutes, after_minutes))
    return found[-CHANGES_SHOWN:]


def recent_rate(runs, now=None):
    now = now or datetime.now()
    return weighted_rate(runs_between(runs, now - timedelta(days=RECENT_DAYS), now + timedelta(minutes=1)))


def run_line(run):
    when = datetime.fromisoformat(run["started"]).strftime("%d %b %H:%M")
    return f"{when}: {short(run['per_hour'])} per hour over {run['minutes']:g} min"


def change_line(impact):
    when = impact.change.when.strftime("%d %b")
    if impact.before is None or impact.after is None:
        side = "before" if impact.before is None else "after"
        return f"{when}, {impact.change.what}: no honey runs {side} it yet"
    shift = (impact.after - impact.before) / impact.before if impact.before else 0
    return (f"{when}, {impact.change.what}: {short(impact.before)} → {short(impact.after)} per hour "
            f"({shift:+.0%}, from {impact.before_minutes:g} and {impact.after_minutes:g} min of runs)")


def shift_of(impact):
    if impact.before is None or impact.after is None or not impact.before:
        return None
    if impact.before_minutes < MIN_MINUTES or impact.after_minutes < MIN_MINUTES:
        return None
    return (impact.after - impact.before) / impact.before


def bottleneck(runs, now=None):
    now = now or datetime.now()
    recent = [r for r in runs_between(runs, now - timedelta(days=RECENT_DAYS), now + timedelta(minutes=1))
              if r.get("bottleneck")]
    if not recent:
        return None
    minutes = {}
    for run in recent:
        kind = run["bottleneck"]["kind"]
        minutes[kind] = minutes.get(kind, 0) + run["minutes"]
    kind = max(minutes, key=minutes.get)
    latest = next(r["bottleneck"] for r in reversed(recent) if r["bottleneck"]["kind"] == kind)
    return {**latest, "minutes": minutes[kind], "total_minutes": sum(minutes.values())}
