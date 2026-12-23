import json
import statistics
from collections import Counter, namedtuple

import amulets
import honey_history
from bee_data import BEES, DATA_DIR, MAX_LEVEL, bond_to_level, feeding_plan

COLUMNS, ROWS = 5, 10
SLOTS = COLUMNS * ROWS
HIVE_COLOURS = ("Blue", "Red", "White", "Mixed")
PRIORITIES = ("High", "Medium", "Low")
RARITY_RANK = {"Common": 0, "Rare": 1, "Epic": 2, "Legendary": 3, "Event": 3, "Mythic": 4}
BEHIND_BY = 2
COLOUR_LEAN = 0.6
ITEM_ENDINGS = (" Bee Jelly", " Egg")
KEY_ITEMS = ("Royal Jelly", "Star Jelly", "Star Treat")
GIFTED_NOTE = "Mark your gifted bees on the Bees page (pick a bee and press G) so the advisor knows which are gifted."
SUPREME_GIFTED_TYPES = 40
WHERE_FROM = {
    "Mythic": "Mythic Eggs, or a lucky Royal Jelly roll",
    "Legendary": "Royal Jelly rolls or Diamond Eggs",
    "Epic": "Royal Jelly rolls",
    "Rare": "Royal Jelly rolls",
    "Common": "a Basic Egg or a Royal Jelly roll",
    "Event": "its own Jelly, event rewards or the shop (Royal Jelly can't roll Event bees)",
}

_COMP_FILE = json.loads((DATA_DIR / "hive_comps.json").read_text(encoding="utf-8"))
COMPS = _COMP_FILE["comps"]
SOURCES = _COMP_FILE["sources"]
STAGES = json.loads((DATA_DIR / "stages.json").read_text(encoding="utf-8"))["stages"]
END_GAME_AVERAGE = 17
SUPREME = "Supreme Star Amulet"
Stage = namedtuple("Stage", "rank name info reason")

Advice = namedtuple("Advice", "priority title detail lines slots")


def slot_name(slot):
    return f"{slot[0] + 1}-{slot[1] + 1}"


def rarity(bee):
    return BEES.get(bee["bee"], {}).get("rarity")


def colour(bee):
    return BEES.get(bee["bee"], {}).get("colour")


def short_number(value):
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= size:
            return f"{value / size:.1f}{suffix}"
    return f"{value:,}"


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def bee_line(bee, extra=""):
    star = " ★" if bee.get("gifted") else ""
    return f"{slot_name(bee['slot'])}  {bee['bee']}{star} (level {bee['level']}){extra}"


def any_gifted(bees):
    return any(b.get("gifted") for b in bees)


def any_scanned_extras(bees):
    return any("beequip" in b for b in bees)


def span(low, high):
    return str(low) if low == high else f"{low}–{high}"


def summary(bees):
    levels = [b["level"] for b in bees]
    return {
        "count": len(bees),
        "average": statistics.mean(levels) if levels else None,
        "colours": Counter(colour(b) for b in bees),
        "rarities": Counter(rarity(b) for b in bees),
    }


def leaning(bees):
    counts = Counter(colour(b) for b in bees)
    blue, red = counts.get("Blue", 0), counts.get("Red", 0)
    if not blue + red or max(blue, red) / (blue + red) < COLOUR_LEAN:
        return None
    return "Blue" if blue >= red else "Red"


def compare(bees, comp):
    have = Counter(b["bee"] for b in bees)
    fits = sum(min(have[name], high) for name, (_, high) in comp["bees"].items())
    extra = [b for b in bees if b["bee"] not in comp["bees"]]
    for name, (_, high) in comp["bees"].items():
        copies = sorted((b for b in bees if b["bee"] == name), key=lambda b: b["level"])
        extra += copies[:max(0, len(copies) - high)]
    missing = [(name, low - have[name], low, high) for name, (low, high) in comp["bees"].items() if have[name] < low]
    return have, fits, extra, missing


def build_overview(colour_name, comp, have, fits, bees):
    lines = []
    for name, (low, high) in comp["bees"].items():
        count = have[name]
        mark = "✓" if low <= count <= high else f"need {low - count} more" if count < low else f"{count - high} too many"
        lines.append(f"{name}:  {count} of {span(low, high)}  {'' if low else '(optional)  '}{mark}")
    fitting = [tuple(b["slot"]) for b in bees if b["bee"] in comp["bees"]]
    detail = (f"{comp['summary']} {fits} of your {SLOTS} slots already hold a bee this build wants. "
              "Here's each bee in the build, how many you have and how many it calls for. The build comes from "
              "community guides (" + ", ".join(sorted({url.split('/')[2] for url in SOURCES})) + ").")
    return Advice("High", f"Your hive against the {colour_name.lower()} build: {fits} of {SLOTS} fit", detail, lines,
                  fitting)


def swap_out(colour_name, comp, extra):
    if not extra:
        return []
    order = sorted(extra, key=lambda b: (b["bee"] in comp["bees"], RARITY_RANK.get(rarity(b), -1), b["level"]))
    lines = [bee_line(b, ", more than the build needs" if b["bee"] in comp["bees"] else f", {rarity(b)}, not in the build")
             for b in order]
    detail = (f"These bees aren't part of the {colour_name.lower()} build, or you have more of them than it calls for. "
              "Their slots are where the bees you're missing should go. Replace them with the bee's own Jelly if you "
              "have one, or roll them with Royal Jelly. Gifted bees are marked ★; a gifted bee you like can stay until "
              "you have its replacement.")
    return [Advice("High", f"Swap out {plural(len(extra), 'bee')} that don't fit", detail, lines,
                   [tuple(b["slot"]) for b in extra])]


def get_missing(colour_name, missing, inventory):
    if not missing:
        return []
    advice = []
    inventory = inventory or {}
    groups = (("High", "Get more of the main bees", [m for m in missing if m[2] >= 2]),
              ("Medium", "Add the one-of-each bees", [m for m in missing if m[2] < 2]))
    for priority, title, group in groups:
        if not group:
            continue
        lines = []
        for name, short, low, high in group:
            jelly = inventory.get(f"{name} Jelly")
            source = f"you have {jelly:,} {name} Jelly" if jelly else WHERE_FROM.get(BEES[name]["rarity"], "")
            lines.append(f"{name} ({BEES[name]['rarity']}): {short} more, from {source}")
        detail = (f"The {colour_name.lower()} build calls for more of these than you have. "
                  + ("These are the bees the build is built around, so they matter most."
                     if priority == "High" else
                     "Each is only needed once, mostly for its gifted hive bonus or its ability."))
        advice.append(Advice(priority, f"{title} ({sum(m[1] for m in group)} to go)", detail, lines, []))
    return advice


def gifting(colour_name, comp, have, inventory, bees):
    marked = any_gifted(bees)
    gifted_types = {b["bee"] for b in bees if b.get("gifted")}
    lines, todo = [], []
    for name in comp["gift_first"]:
        if not have[name]:
            lines.append(f"{name}  (not in your hive yet)")
        elif not marked:
            lines.append(name)
        elif name in gifted_types:
            lines.append(f"{name}  ✓ gifted")
        else:
            lines.append(f"{name}  not gifted yet")
            todo.append(name)
    extras = [f"{amount:,} {name}" for name in ("Star Treat", "Star Jelly") if (amount := (inventory or {}).get(name))]
    detail = ("Gifted bees are stronger and each gifted type adds a hive-wide bonus. The guides gift these first for a "
              f"{colour_name.lower()} hive, in this order. "
              + ("" if marked else GIFTED_NOTE + " ") +
              "A Star Treat gifts a bee you already have; Star Jelly rolls a random gifted bee.")
    if extras:
        detail += " You have " + " and ".join(extras) + "."
    if marked and not todo:
        return [Advice("Low", "Every bee in the gifting order is gifted", detail, lines, [])]
    slots = [tuple(b["slot"]) for b in bees if b["bee"] in todo]
    title = f"Gift these bees next ({len(todo)} to go)" if marked else "Gift these bees first"
    return [Advice("Medium", title, detail, lines, slots)]


def gifted_types(bees, owned):
    if not any_gifted(bees):
        return [Advice("Low", "Mark your gifted bees on the Bees page",
                       "The scan can't see whether a bee is gifted, so mark them yourself on the Bees page: pick a bee in "
                       "the Bees list and press G. The advisor then tracks your gifting order and your gifted types "
                       f"towards the {SUPREME_GIFTED_TYPES} the Supreme Star Amulet needs.", [], [])]
    types = sorted({b["bee"] for b in bees if b.get("gifted")})
    not_yet = sorted({b["bee"] for b in bees} - set(types))
    has_supreme = "Supreme Star Amulet" in (owned or {})
    detail = (f"{len(types)} of the bee types in your hive are gifted. The Supreme Star Amulet needs "
              f"{SUPREME_GIFTED_TYPES} different gifted types; ones you've gifted before count even if they're not in "
              "your hive now, so you may be further along than this shows.")
    lines = [f"Gifted: {', '.join(types)}"] + ([f"In your hive but not gifted: {', '.join(not_yet)}"] if not_yet else [])
    priority = "Low" if has_supreme else "Medium"
    return [Advice(priority, f"Gifted bee types: {len(types)} in your hive", detail, lines,
                   [tuple(b["slot"]) for b in bees if b["bee"] in not_yet])]


def beequip_advice(colour_name, comp, bees):
    picks = comp.get("beequips") or {}
    if not any_scanned_extras(bees):
        return [Advice("Low", "Rescan your hive to read beequips and mutations",
                       "The Bees scan now reads each bee's beequip and mutation during a scan. Your saved scan is from "
                       "before that, so scan again to have them checked here.", [], [])] if picks else []
    if not picks:
        return []
    off, lines = [], []
    for name, wanted in picks.items():
        copies = [b for b in bees if b["bee"] == name]
        if not copies or any(b.get("beequip") in wanted for b in copies):
            continue
        off += copies
        held = sorted({b["beequip"] for b in copies if b.get("beequip")})
        count = f"{len(copies)} {name}s" if len(copies) > 1 else name
        lines.append(f"{count}: {'has ' + ', '.join(held) if held else 'no beequip'}; the guides put "
                     f"{' or '.join(wanted)} on {'one of them' if len(copies) > 1 else 'it'}")
    if not off:
        return [Advice("Low", f"Your beequips match the {colour_name.lower()} guides", "Every bee type the guides name a "
                       "beequip for has it on at least one of its bees.",
                       [f"{name}: {' or '.join(items)}" for name, items in picks.items()], [])]
    return [Advice("Medium", f"{plural(len(lines), 'bee type')} without the guides' beequip",
                   f"The guides name a beequip for these bees in a {colour_name.lower()} hive. Beequips the app hasn't "
                   "seen before are named the first time you scan.", lines, [tuple(b["slot"]) for b in off])]


def mutation_advice(colour_name, comp, bees):
    if not any_scanned_extras(bees):
        return []
    mutated = [b for b in bees if b.get("mutation")]
    favoured = comp.get("mutations") or []
    if not mutated:
        return []
    counts = Counter(m.split("% ", 1)[-1] for m in (b["mutation"] for b in mutated))
    summary = ", ".join(f"{name} x{count}" for name, count in counts.most_common())
    if not favoured:
        return [Advice("Low", f"Mutations: {len(mutated)} bees", f"Your bees' mutations: {summary}.",
                       [bee_line(b, f": {b['mutation']}") for b in mutated], [tuple(b["slot"]) for b in mutated])]
    off = [b for b in mutated if not any(f in b["mutation"] for f in favoured)]
    detail = (f"Your bees' mutations: {summary}. For a {colour_name.lower()} hive the guides favour "
              f"{' and '.join(favoured)}, so these are the ones to reroll when you can.")
    if not off:
        return [Advice("Low", "Your mutations are the ones the guides favour", detail, [], [])]
    return [Advice("Low", f"{plural(len(off), 'mutation')} to reroll", detail,
                   [bee_line(b, f": {b['mutation']}") for b in off], [tuple(b["slot"]) for b in off])]


def gear(colour_name, comp, complete):
    detail = (f"Gear the guides treat as key for a {colour_name.lower()} hive. The bees only reach their best with it, "
              "so work towards these alongside the build.")
    return [Advice("Medium" if complete else "Low", f"Gear for a {colour_name.lower()} hive", detail, comp["gear"], [])]


def next_steps(colour_name, comp, complete):
    if complete:
        return [Advice("Medium", f"Your {colour_name.lower()} hive is complete: what to improve next",
                       "Every slot holds a bee the build wants. From here, gains come from levels, gifting, mutations and "
                       "gear.", comp["next"], [])]
    return [Advice("Low", "Once the build is done",
                   "What the guides suggest after the bees are all in place.", comp["next"], [])]


def stage_of(bees, owned):
    count = len(bees)
    average = statistics.mean(b["level"] for b in bees) if bees else 0
    facts = f"{plural(count, 'bee')} at an average level of {average:.1f}"
    if SUPREME in (owned or {}):
        return Stage(len(STAGES) - 1, STAGES[-1]["name"], STAGES[-1], f"You own a Supreme Star Amulet and have {facts}.")
    for rank, info in enumerate(STAGES[:-1]):
        if count < info["bees"] or average < info["average"]:
            short = []
            if count < info["bees"]:
                short.append(f"fewer than {info['bees']} bees")
            if average < info["average"]:
                short.append(f"an average level under {info['average']}")
            return Stage(rank, info["name"], info, f"You have {facts}: " + " and ".join(short) + ".")
    return Stage(len(STAGES) - 1, STAGES[-1]["name"], STAGES[-1],
                 f"You have a full hive at an average level of {average:.1f}, {END_GAME_AVERAGE} or more.")


def stage_advice(stage):
    detail = (f"{stage.reason} The advisor judges your stage from how many bees you have, their average level and "
              "whether you own a Supreme Star Amulet, then puts the advice that matters most for your stage first.")
    if stage.info.get("builds"):
        detail += " " + stage.info["builds"]
    return Advice("High", f"Your stage: {stage.name}. Focus on these", detail, stage.info["focus"], [])


def empty_slots(bees, inventory, early=False):
    taken = {tuple(b["slot"]) for b in bees}
    empty = [(c, r) for r in range(ROWS) for c in range(COLUMNS) if (c, r) not in taken]
    if not empty:
        return []
    eggs = [f"{name} x{count:,}" for name, count in (inventory or {}).items() if name.endswith(" Egg") and count]
    detail = ("The scan didn't find a bee in these slots. They're either empty or the scan couldn't read them. "
              "An empty slot adds nothing to your hive, so it's the cheapest upgrade there is. If there is a bee "
              "there, scan again or check it in game.")
    if early:
        detail += " Early on, empty slots are usually locked: buy the next one with honey."
    if eggs:
        detail += " You have eggs you could hatch into them: " + ", ".join(eggs) + "."
    return [Advice("High", f"Fill {plural(len(empty), 'empty slot')}", detail, [slot_name(s) for s in empty], empty)]


def levels_behind(bees, treats):
    average = statistics.mean(b["level"] for b in bees)
    target = min(MAX_LEVEL, round(average))
    behind = sorted((b for b in bees if b["level"] <= average - BEHIND_BY), key=lambda b: b["level"])
    if not behind:
        return []
    left = dict(treats)
    total, short, lines, guessed = 0, 0, [], False
    for bee in behind:
        guessed |= bee["bond"] is None
        need = bond_to_level(bee["level"], bee["bond"] or 0, target)
        total += need
        plan, missing = feeding_plan(bee["bee"], need, left)
        for treat, used, _ in plan:
            left[treat] -= used
        short += missing
        lines.append(bee_line(bee, f" → {target}, {short_number(need)} bond"))
    detail = (f"These bees are {BEHIND_BY} or more levels below your hive's average of {average:.1f}. "
              f"A bee's level raises its stats and lets it collect more, so the bees furthest behind give the most "
              f"back per treat. Bringing them all to level {target} takes about {short_number(total)} bond"
              f"{' (more for bees whose bond the scan couldn’t read)' if guessed else ''}. ")
    if not treats:
        detail += "Scan your inventory on the Crafting page to see whether your treats cover it."
    elif short:
        detail += f"Your treats cover all but about {short_number(short)} bond of that, not counting Star Treats."
    else:
        detail += "Your treats cover all of it, without touching your Star Treats."
    return [Advice("High", f"Level up {len(behind)} bee{'s that are' if len(behind) > 1 else ' that is'} falling behind",
                   detail, lines, [tuple(b["slot"]) for b in behind])]


def items_to_use(inventory):
    if inventory is None:
        return [Advice("Low", "Scan your inventory on the Crafting page",
                       "The advisor hasn't found an inventory scan, so it can't see your jellies, eggs or treats. "
                       "Scan your inventory there and press Refresh here.", [], [])]
    lines = [f"{name} x{inventory[name]:,}" for name in KEY_ITEMS if inventory.get(name)]
    lines += [f"{name} x{count:,}" for name, count in sorted(inventory.items())
              if name.endswith(ITEM_ENDINGS) and count]
    if not lines:
        return []
    detail = ("Things in your inventory that change your hive. Royal Jelly rolls a random bee into a slot. Star Jelly "
              "rolls a random gifted bee. A bee's own Jelly turns a slot into that bee. Eggs hatch into empty slots. "
              "A Star Treat makes a bee gifted, so save those for bees you plan to keep.")
    return [Advice("Low", "Hive items you can use", detail, lines, [])]


def amulet_advice(colour_name, owned):
    aims = amulets.COLOURS[colour_name]["aim"]
    main = amulets.key_passive(colour_name)
    if not owned:
        return [Advice("Low", f"Amulets for a {colour_name.lower()} hive",
                       "Read the amulets you wear in the Amulets tab and save them, and they'll be rated here. What the "
                       f"guides aim for with a {colour_name.lower()} hive:", aims, [])]
    lines = []
    for kind, amulet in sorted(owned.items()):
        passives = f", {' and '.join(amulet.passives)}" if amulet.passives else ""
        lines.append(f"{kind}: scores {amulets.score(amulet, colour_name):.1f}, "
                     f"{amulets.good_lines(amulet, colour_name)} strong lines{passives}")
    supreme = owned.get("Supreme Star Amulet")
    advice = []
    if supreme and main and main not in supreme.passives:
        advice.append(Advice("Medium", f"Your Supreme Star Amulet doesn't have {main}",
                             f"{main} is the passive the guides treat as essential for a {colour_name.lower()} hive. "
                             "Keep rolling your Supreme Star Amulet until you get it.",
                             [f"Current passives: {', '.join(supreme.passives) or 'none read'}"], []))
    advice.append(Advice("Low", f"Your amulets for a {colour_name.lower()} hive",
                         "How the amulets you saved in the Amulets tab score for this colour, then what the guides aim "
                         "for. Scores only compare amulets of the same kind.", lines + aims, []))
    return advice


def honey_advice(runs, changes):
    if not runs:
        return [Advice("Low", "Track your honey on the Farming page",
                       "Run the honey tracker on the Farming page now and then, especially before and after you change bees "
                       "or amulets. The advisor then shows your honey per hour here and which changes actually helped.",
                       [], [])]
    advice = []
    found = honey_history.impacts(runs, changes)
    shifts = [(impact, honey_history.shift_of(impact)) for impact in found]
    hurt = [impact for impact, shift in shifts if shift is not None and shift <= -honey_history.WORTH_NOTING]
    if hurt:
        advice.append(Advice(
            "High", f"{plural(len(hurt), 'recent change')} may have cost you honey",
            "Your honey per hour dropped after these. If nothing else changed (same field, similar boosts), think "
            "about undoing them. " + honey_history.NOISE_NOTE, [honey_history.change_line(i) for i in hurt], []))
    measured = [impact for impact in found if impact.before is not None and impact.after is not None]
    if measured:
        advice.append(Advice(
            "Medium", "What your changes did to your honey",
            "Honey per hour from your Farming runs before and after each change the advisor has seen (new bees "
            "in a hive scan, or a new amulet saved). " + honey_history.NOISE_NOTE,
            [honey_history.change_line(i) for i in measured], []))
    waiting = [impact for impact in found if impact.after is None]
    if waiting:
        advice.append(Advice(
            "Medium", "Track a run to see if your latest change helped",
            "There are no honey runs since these changes yet. Track one on the Farming page, ideally the same way as your "
            "runs before, and this will show whether they helped.", [honey_history.change_line(i) for i in waiting], []))
    neck = honey_history.bottleneck(runs)
    if neck:
        focus = {"capacity": "Capacity, Convert Rate and Instant Conversion",
                 "gathering": "Pollen, your colour's pollen, Gather Amount, Bee Ability Rate and Critical stats",
                 "balanced": "Pollen and Convert Rate"}[neck["kind"]]
        advice.append(Advice(
            "Medium", f"Your bottleneck: {neck['title'].lower()}",
            neck["detail"] + f" This comes from how full your pollen bag was during {neck['minutes']:g} of the last "
            f"{neck['total_minutes']:g} minutes of Farming runs. Favour {focus} when picking amulets and gear.",
            [f"Stats to favour: {focus}"], []))
    rate, minutes = honey_history.recent_rate(runs)
    recent = [honey_history.run_line(run) for run in reversed(runs[-honey_history.RUNS_SHOWN:])]
    if rate is None:
        title = "Your honey: no runs in the last two weeks"
        detail = "Your last runs are listed here. Track a new one on the Farming page to keep the advice current."
    else:
        title = f"Your honey: about {honey_history.short(rate)} per hour"
        detail = (f"Averaged over {minutes:g} minutes of Farming runs in the last two weeks, with longer runs "
                  "counting for more. Longer runs (the until-stopped option) give steadier numbers.")
    advice.append(Advice("Low", title, detail, recent, []))
    return advice


def lower(items, floor):
    return [item._replace(priority=max(item.priority, floor, key=PRIORITIES.index)) for item in items]


def advise(hive, inventory, treats, colour_name, owned=None, runs=None, changes=None):
    bees = (hive or {}).get("bees") or []
    if not bees:
        return [Advice("High", "Scan your hive on the Bees page",
                       "The advisor hasn't found a hive scan yet. Scan your hive on the Bees page, then come back "
                       "here.", [], [])]
    stage = stage_of(bees, owned)
    comp = COMPS[colour_name]
    have, fits, extra, missing = compare(bees, comp)
    complete = not extra and not missing and len(bees) == SLOTS
    build = ([build_overview(colour_name, comp, have, fits, bees)] + swap_out(colour_name, comp, extra) +
             get_missing(colour_name, missing, inventory) + gifting(colour_name, comp, have, inventory, bees) +
             beequip_advice(colour_name, comp, bees) + mutation_advice(colour_name, comp, bees))
    build = lower(build, stage.info["build_priority"])
    later = (next_steps(colour_name, comp, complete) + gear(colour_name, comp, complete) +
             amulet_advice(colour_name, owned or {}) + gifted_types(bees, owned))
    later = lower(later, stage.info["gear_priority"])
    advice = ([stage_advice(stage)] + empty_slots(bees, inventory, stage.info["build_priority"] == "Low") +
              levels_behind(bees, treats) + build + later + honey_advice(runs or [], changes or []) +
              items_to_use(inventory))
    return sorted(advice, key=lambda a: PRIORITIES.index(a.priority))


def fit_count(bees, colour_name):
    return compare(bees, COMPS[colour_name])[1] if bees else 0
