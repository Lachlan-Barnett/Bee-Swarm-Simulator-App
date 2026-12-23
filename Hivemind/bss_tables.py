import json
from collections import Counter

from bss_data import (
    CRAFT_MINUTES, DISPLAY_NAMES, FINAL_ITEMS, HOLD_LIMITS, HOW_TO_GET, ITEM_INFO, RECIPES, TREATS, game_list_key,
)

RECIPE_CARDS_PER_ROW = 5
HONEY_UNITS = [(1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")]


def fmt(n):
    if abs(n - round(n)) > 1e-9:
        return f"{n:,.2f}".rstrip("0").rstrip(".")
    return f"{int(round(n)):,}"


def fmt_honey(n):
    for size, unit in HONEY_UNITS:
        if n >= size:
            return f"{fmt(round(n / size, 2))} {unit}"
    return fmt(n)


def fmt_amount(name, n):
    return fmt_honey(n) if name == "Honey" else fmt(n)


def fmt_duration(minutes):
    days, rest = divmod(int(minutes), 24 * 60)
    hours, mins = divmod(rest, 60)
    parts = [f"{days}d" if days else "", f"{hours}h" if hours else "", f"{mins}m" if mins or not (days or hours) else ""]
    return " ".join(p for p in parts if p)


def totals_for(selection):
    totals = {}
    for item, count in Counter(selection).items():
        for ing, qty in FINAL_ITEMS[item]:
            totals[ing] = totals.get(ing, 0) + qty * count
    return totals


def tracked_items(totals):
    seen, stack = set(), list(totals)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        stack.extend(ing for ing, _ in RECIPES.get(name, []))
    return seen - {"Honey"}


def scan_items(selection):
    return tracked_items(totals_for(selection)) | set(TREATS)


def crafting_order(names):
    parents = {n: 0 for n in names}
    for n in names:
        for ing, _ in RECIPES.get(n, []):
            if ing in parents:
                parents[ing] += 1
    queue, order = [n for n in names if parents[n] == 0], []
    while queue:
        n = queue.pop()
        order.append(n)
        for ing, _ in RECIPES.get(n, []):
            if ing in parents:
                parents[ing] -= 1
                if parents[ing] == 0:
                    queue.append(ing)
    return order


def compute(totals, have):
    gross, net = dict(totals), {}
    for name in crafting_order(tracked_items(totals) | set(totals)):
        net[name] = max(gross.get(name, 0) - have.get(name, 0), 0)
        for ing, qty in RECIPES.get(name, []):
            gross[ing] = gross.get(ing, 0) + qty * net[name]
    return gross, net


def render_recipe_table(selection):
    cards = []
    for item, count in Counter(selection).items():
        title = f"**{item}**" + (f" ×{count}" if count > 1 else "")
        info = ITEM_INFO[item]
        header = f"{title}<br>*{info['category']}*"
        if "requirement" in info:
            header += f"<br>*{info['requirement']}*"
        lines = [
            f"{DISPLAY_NAMES.get(ing, ing)}: {fmt_amount(ing, qty * count)}"
            for ing, qty in sorted(FINAL_ITEMS[item], key=lambda r: game_list_key(r[0]))
        ]
        cards.append(header + "<br><br>" + ("<br>".join(lines) or "Free"))

    width = min(len(cards), RECIPE_CARDS_PER_ROW)
    rows = ["| " + " | ".join([""] * width) + " |", "|" + "---|" * width]
    for i in range(0, len(cards), width):
        chunk = cards[i:i + width] + [""] * (width - len(cards[i:i + width]))
        rows.append("| " + " | ".join(chunk) + " |")
    return "\n".join(rows)


def render_tally_table(have, gross, net, rows):
    lines = [
        "| Material | Total | Have | Still Needed | Hold Max | Made From | Raw Ingredients Needed | Craft Time | How To Get |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name in rows:
        total, need = gross.get(name, 0), net.get(name, 0)
        limit = HOLD_LIMITS.get(name)
        hold = "" if limit is None else fmt(limit) + (" ⚠" if total > limit else "")
        if name in RECIPES:
            made_from = ", ".join(f"{fmt(qty)} {ing}" for ing, qty in RECIPES[name])
            raw = ", ".join(f"{fmt(qty * need)} {ing}" for ing, qty in RECIPES[name])
            craft_time = fmt_duration(need * CRAFT_MINUTES[name])
        else:
            made_from = raw = craft_time = "—"
        lines.append(
            f"| {DISPLAY_NAMES.get(name, name)} | {fmt_amount(name, total)} | {fmt_amount(name, total - need)} "
            f"| {fmt_amount(name, need)} | {hold} | {made_from} | {raw} | {craft_time} | {HOW_TO_GET.get(name, '')} |"
        )
    return "\n".join(lines)


def read_in_latest_scan(last_scan_path):
    if not last_scan_path.exists():
        return None
    rows = json.loads(last_scan_path.read_text(encoding="utf-8"))
    return {name for name, amount in rows if not amount.startswith("read '")}


def render_ingredient_table(have, gross, net, rows, fresh):
    lines = [
        "| Ingredient | Current | Still Needed | Raw To Farm | Total Needed |",
        "|---|---|---|---|---|",
    ]
    for name in rows:
        if name not in have:
            current_s = "—"
        else:
            stale = fresh is not None and name not in fresh
            current_s = fmt_amount(name, have[name]) + (" *" if stale else "")
        need = net.get(name, 0)
        raw_s = "" if name in RECIPES else fmt_amount(name, need)
        lines.append(f"| {name} | {current_s} | {fmt_amount(name, need)} | {raw_s} | {fmt_amount(name, gross.get(name, 0))} |")
    return "\n".join(lines)


def render_craft_now(have, gross, net, rows):
    lines = ["| Craft | Can Make Now | Still Needed | Runs Out First |", "|---|---|---|---|"]
    for name in crafting_order(set(rows)):
        if name not in RECIPES or net.get(name, 0) <= 0:
            continue
        limits = {ing: int(have.get(ing, 0) // qty) for ing, qty in RECIPES[name]}
        limiting = min(limits, key=limits.get)
        can_make = min(limits[limiting], int(net[name]))
        lines.append(f"| {name} | {fmt(can_make)} | {fmt(net[name])} | {limiting} |")
    if len(lines) == 2:
        lines.append("| Nothing left to craft | | | |")

    raw_short = [(have.get(n, 0) / gross[n], n) for n in rows
                 if n not in RECIPES and net.get(n, 0) > 0 and gross.get(n, 0) > 0]
    furthest = [f"**{n}** ({fmt_amount(n, have.get(n, 0))} of {fmt_amount(n, gross[n])}, {share:.0%})"
                for share, n in sorted(raw_short)[:3]]
    note = ("Each row assumes the ingredients go to that craft alone -- crafting one item uses up stock another row counted on.")
    bottleneck = "Furthest from done: " + ", ".join(furthest) + "." if furthest else "Every raw material is covered."
    return "\n".join(lines) + "\n\n" + note + "\n\n" + bottleneck


def render_last_scan_table(last_scan_path):
    lines = ["| Item | Amount |", "|---|---|"]
    for name, amount in json.loads(last_scan_path.read_text(encoding="utf-8")):
        lines.append(f"| {DISPLAY_NAMES.get(name, name)} | {amount} |")
    return "\n".join(lines)


def write_note(note_path, selection, have, last_scan_path):
    totals = totals_for(selection)
    gross, net = compute(totals, have)
    rows = sorted(tracked_items(totals) | ({"Honey"} & set(totals)), key=game_list_key)

    sections = [
        "# Bee Swarm Simulator Crafting",
        "Generated by Hivemind's Crafting page -- open it to change the items or rescan.",
        "## Items & Recipes",
        render_recipe_table(selection),
        "## Tally Of Items",
        "Hold Max is the most of an item you can carry; ⚠ means you need more than that in total, so gather or craft it in batches.",
        render_tally_table(have, gross, net, rows),
        "## Raw & Total Ingredients",
        "Current comes from your scans. * means the latest scan didn't read it, so the amount is from an earlier scan; "
        "— means it has never been scanned (counted as 0).",
        render_ingredient_table(have, gross, net, rows, read_in_latest_scan(last_scan_path)),
        "## What You Can Craft Now",
        render_craft_now(have, gross, net, rows),
    ]
    if last_scan_path.exists():
        sections += [
            "## Last Scan",
            "Everything the most recent scan read, in the order it appears in the Items menu.",
            render_last_scan_table(last_scan_path),
        ]
    note_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
