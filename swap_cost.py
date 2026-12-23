"""Roughly how much honey it takes to move a hive from one colour build to another.

Prices are what an established player pays once the shops' rising prices have topped out (from the
Bee Swarm Simulator wiki): Royal Jelly 1M honey each, and 500B for a Supreme Star Amulet roll that's guaranteed two
passives (the roll players go for). Levelling isn't
counted, since a jellied bee takes the slot's level.
"""
import math
import re
from collections import Counter, namedtuple

import amulets
from advice import COMPS, SLOTS, compare, leaning, rarity
from bee_data import BEES
from bss_data import ITEM_INFO

ROYAL_JELLY_HONEY = 1_000_000
SUPREME_ROLL_HONEY = 500_000_000_000
SUPREME = "Supreme Star Amulet"
SUPREME_PASSIVES = 6
PASSIVES_PER_ROLL = 2
ROYAL_JELLY_ODDS = {"Rare": 0.70, "Epic": 0.27, "Legendary": 0.03, "Mythic": 1 / 25_000}
SKIPPED_GEAR_TYPES = {"Tools"}

Part = namedtuple("Part", "label honey lines")
Estimate = namedtuple("Estimate", "current target total parts left_out")


def jellies_per_bee(name):
    """Average Royal Jelly rolls to land one specific bee: its rarity's chance, shared evenly by that rarity's bees."""
    odds = ROYAL_JELLY_ODDS.get(rarity({"bee": name}))
    if odds is None:
        return None
    same = sum(1 for info in BEES.values() if info.get("rarity") == rarity({"bee": name}))
    return same / odds


def current_build(bees):
    return leaning(bees) or "Mixed"


def bees_to_get(bees, target):
    """Which bees the target build still needs, filling every slot that holds a bee it doesn't want."""
    comp = COMPS[target]
    have, _, extra, missing = compare(bees, comp)
    wanted = Counter({name: short for name, short, _, _ in missing})
    spare = len(extra) + (SLOTS - len(bees)) - sum(wanted.values())
    room = {name: high - have[name] - wanted[name] for name, (_, high) in comp["bees"].items()}
    while spare > 0:
        options = [name for name, left in room.items() if left > 0 and jellies_per_bee(name)]
        if not options:
            break
        cheapest = min(options, key=jellies_per_bee)
        wanted[cheapest] += 1
        room[cheapest] -= 1
        spare -= 1
    return wanted, extra


def bee_part(wanted, inventory):
    honey, lines, left_out = 0, [], []
    for name, count in sorted(wanted.items(), key=lambda item: -(jellies_per_bee(item[0]) or 0) * item[1]):
        jelly = min(count, (inventory or {}).get(f"{name} Jelly", 0))
        rolls_each = jellies_per_bee(name)
        to_roll = count - jelly
        if to_roll and rolls_each is None:
            left_out.append(f"{to_roll} {name} ({rarity({'bee': name})}) — Royal Jelly can't roll it")
            continue
        cost = round(to_roll * rolls_each) * ROYAL_JELLY_HONEY if to_roll else 0
        honey += cost
        note = f" (using {jelly} {name} Jelly you have)" if jelly else ""
        lines.append(f"{count} {name} ({rarity({'bee': name})}): about {round(to_roll * rolls_each) if to_roll else 0:,} "
                     f"Royal Jelly, {short(cost)}{note}")
    return Part("Bees (Royal Jelly rolls)", honey, lines), left_out


def best_pair(colour):
    """The colour's two best Supreme Star passives, if two clearly stand out from the rest."""
    rated = sorted(amulets.COLOURS[colour]["passives"].items(), key=lambda item: -item[1])
    if len(rated) < PASSIVES_PER_ROLL:
        return None
    rest = rated[PASSIVES_PER_ROLL:]
    if rest and rated[PASSIVES_PER_ROLL - 1][1] <= rest[0][1]:
        return None
    return [name for name, _ in rated[:PASSIVES_PER_ROLL]]


def amulet_part(target, owned):
    pair = best_pair(target)
    supreme = (owned or {}).get(SUPREME)
    if not pair or supreme is None or set(pair) <= set(supreme.passives):
        return None
    # A two-passive roll gives two different passives out of six, so one exact pair is 1 in 15 (6 choose 2)
    rolls = math.comb(SUPREME_PASSIVES, PASSIVES_PER_ROLL)
    both = " and ".join(pair)
    return Part(f"Supreme Star Amulet with {both}", rolls * SUPREME_ROLL_HONEY,
                [f"About {rolls} two-passive rolls at {short(SUPREME_ROLL_HONEY)} each: each roll has a 1 in {rolls} "
                 f"chance of landing both {both}"])


def gear_names(colour):
    text = " ".join(COMPS[colour]["gear"]).lower()
    return {name for name, info in ITEM_INFO.items()
            if info.get("category") not in SKIPPED_GEAR_TYPES
            and re.search(r"\b" + re.escape(name.lower()) + r"\b", text)}


def gear_part(current, target):
    new = sorted(gear_names(target) - gear_names(current))
    priced = [(name, ITEM_INFO[name]["cost"].get("Honey", 0)) for name in new]
    if not priced:
        return None
    lines = [f"{name}: {short(honey)} plus its materials" for name, honey in priced]
    return Part("Gear for the new colour (not tools)", sum(honey for _, honey in priced), lines)


def estimate(hive, target, owned=None, inventory=None):
    bees = (hive or {}).get("bees") or []
    if not bees:
        return None
    current = current_build(bees)
    if current == target:
        return None
    wanted, _ = bees_to_get(bees, target)
    bee, left_out = bee_part(wanted, inventory)
    parts = [part for part in (bee, amulet_part(target, owned), gear_part(current, target))
             if part is not None and part.honey]
    if not (owned or {}).get(SUPREME):
        left_out.append("a Supreme Star Amulet (you need 40 gifted bee types first)")
    if any(rarity({"bee": name}) == "Mythic" for name in wanted):
        left_out.append("Mythic Eggs, which skip most of the Mythic rolls")
    left_out.append("gifting the new bees (Star Treats aren't bought with honey)")
    return Estimate(current, target, sum(part.honey for part in parts), parts, left_out)


def short(value):
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= size:
            return f"{value / size:.3g}{suffix}"
    return f"{value:,.0f}"
