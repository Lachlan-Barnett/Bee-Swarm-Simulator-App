import json
from collections import Counter
from difflib import get_close_matches
from pathlib import Path

from bss_data import DATA_DIR, FINAL_ITEMS, ITEM_INFO
from bss_prompt import Cancelled, read_line
from bss_tables import fmt_honey, scan_items, write_note
from app_paths import APP_DIR

HERE = APP_DIR
SELECTION_PATH = DATA_DIR / "bss_selection.json"
INVENTORY_PATH = DATA_DIR / "bss_inventory.json"
LAST_SCAN_PATH = DATA_DIR / "bss_last_scan.json"
NOTE_PATH = HERE / "Crafting Plan.md"
FIXTURES_DIR = HERE / "tests" / "fixtures"
AUTO_FIXTURE_PREFIX = "auto_scan_"
AUTO_FIXTURES_KEPT = 3
TYPO_MATCH_CUTOFF = 0.8
RUN_COMMAND = "BSS Crafting Console"


def ask_yes_no(question):
    while True:
        answer = read_line(f"{question} (Y/N) ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please type Y or N.")


def item_matches(text):
    text = text.strip().lower()
    if not text:
        return []
    names = sorted(FINAL_ITEMS, key=stage_key)
    exact = [n for n in names if n.lower() == text]
    if exact:
        return exact
    words = [n for n in names
             if n.lower().startswith(text) or any(w.startswith(text) for w in n.lower().replace("-", " ").split())]
    if words:
        return words
    inside = [n for n in names if text in n.lower()]
    if inside:
        return inside
    lowered = {n.lower(): n for n in names}
    return [lowered[m] for m in get_close_matches(text, lowered, n=5, cutoff=TYPO_MATCH_CUTOFF)]


def find_item(text):
    matches = item_matches(text)
    return matches[0] if len(matches) == 1 else None


def stage_key(name):
    return ITEM_INFO[name]["cost"].get("Honey", 0), name


def matches_search(name, search):
    search = search.lower().rstrip("s")
    return search in name.lower() or search in ITEM_INFO[name]["category"].lower()


ITEMS_BY_STAGE = sorted(ITEM_INFO, key=stage_key)
ITEM_NUMBERS = {name: i for i, name in enumerate(ITEMS_BY_STAGE, 1)}


def print_items(search, saved):
    matches = [n for n in ITEMS_BY_STAGE if n not in saved and matches_search(n, search)]
    if not matches:
        print(f"  No unsaved item names or types contain '{search}'.")
        return
    rows = [(ITEM_NUMBERS[n], n, ITEM_INFO[n]["category"], ITEM_INFO[n]["cost"].get("Honey", 0)) for n in matches]
    num_w = max(len("#"), *(len(str(i)) for i, _, _, _ in rows))
    name_w = max(len("Item"), *(len(n) for _, n, _, _ in rows))
    type_w = max(len("Type"), *(len(c) for _, _, c, _ in rows))
    print(f"  {'#':>{num_w}}  {'Item':<{name_w}}  {'Type':<{type_w}}  Honey Cost")
    print(f"  {'-' * num_w}  {'-' * name_w}  {'-' * type_w}  {'-' * 10}")
    for number, name, category, honey in rows:
        print(f"  {number:>{num_w}}  {name:<{name_w}}  {category:<{type_w}}  {fmt_honey(honey) if honey else 'none'}")
    hidden = len([n for n in saved if matches_search(n, search)])
    print(f"  ({len(rows)} item{'s' if len(rows) != 1 else ''}, cheapest first"
          + (f"; {hidden} already saved not shown" if hidden else "") + ")")


def ask_item(saved):
    while True:
        text = read_line("Enter the item's number or name "
                         "(? lists every item, text then ? searches names and types e.g. guard?, Esc cancels): ").strip()
        if text.endswith("?"):
            print_items(text[:-1].strip(), saved)
            continue
        if text.isdigit():
            number = int(text)
            item = ITEMS_BY_STAGE[number - 1] if 1 <= number <= len(ITEMS_BY_STAGE) else None
            if item is None:
                print(f"  There's no item {number}. Type ? to list them.")
                continue
        else:
            matches = item_matches(text)
            choices = [m for m in matches if m not in saved]
            if len(matches) > 1 and len(choices) > 1:
                print(f"  Several items match '{text}' -- type the number of the one you want:")
                for name in choices:
                    print(f"  {ITEM_NUMBERS[name]:>4}  {name}")
                continue
            item = choices[0] if len(choices) == 1 else (matches[0] if matches else None)
        if item in saved:
            print(f"  {item} is already saved.")
            continue
        if item:
            print(f"  Added {item}.")
            return item
        suggestions = get_close_matches(text.title(), [n for n in FINAL_ITEMS if n not in saved], n=5, cutoff=0.4)
        print("  Don't know that one." + (f" Did you mean: {', '.join(suggestions)}?" if suggestions else "")
              + " Type ? to list every item.")


def add_items(selection):
    while True:
        selection.append(ask_item(set(selection)))
        if not ask_yes_no("Add another item?"):
            return


def remove_items(selection):
    while selection:
        counts = Counter(selection)
        names = list(counts)
        for i, name in enumerate(names, 1):
            print(f"  {i}. {name}" + (f" x{counts[name]}" if counts[name] > 1 else ""))
        choice = read_line("Which item should be removed? (number or name, Esc cancels) ").strip()
        item = names[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(names) else find_item(choice)
        if item in selection:
            selection.remove(item)
            print(f"  Removed {item}.")
        else:
            print("  That isn't in the list.")
            continue
        if not selection or not ask_yes_no("Remove another item?"):
            return


def describe(selection):
    return ", ".join(f"{n} x{c}" if c > 1 else n for n, c in Counter(selection).items()) or "none"


def choose_items():
    selection = json.loads(SELECTION_PATH.read_text(encoding="utf-8")) if SELECTION_PATH.exists() else []
    if not selection:
        try:
            add_items(selection)
        except Cancelled:
            pass
        if not selection:
            return None
    while True:
        choice = read_line(f"Items saved: {describe(selection)}\n"
                           "Would you like to add or remove an item, or continue? (A/R/C) ").strip().lower()
        try:
            if choice in ("a", "add"):
                add_items(selection)
            elif choice in ("r", "remove"):
                remove_items(selection)
            elif choice in ("c", "continue"):
                if selection:
                    break
                print("Add at least one item first.")
            else:
                print("Please type A, R or C.")
                continue
        except Cancelled:
            pass
        if not selection:
            print("No items left -- add at least one.")
    SELECTION_PATH.write_text(json.dumps(selection, indent=2), encoding="utf-8")
    return selection


def load_inventory():
    return json.loads(INVENTORY_PATH.read_text(encoding="utf-8")) if INVENTORY_PATH.exists() else {}


def ask_honey():
    from PIL import Image

    from bss_honey import HONEY_SHOT_PATH, learn_honey_digits

    print("===== Honey Couldn't Be Read On This Screen =====")
    while True:
        try:
            text = read_line("Type your current honey exactly as the game shows it (e.g. 12,635,714,530,116), "
                             "or press Enter or Esc to skip: ").strip().replace(",", "").replace(" ", "")
        except Cancelled:
            return None
        if not text:
            return None
        if text.isdigit():
            break
        print("  Digits and commas only, please.")
    value = int(text)
    if HONEY_SHOT_PATH.exists() and learn_honey_digits(Image.open(HONEY_SHOT_PATH).convert("RGB"), value):
        print("  Learned your screen's honey digits -- next scan should read it automatically.")
    else:
        print("  Saved, but couldn't learn the digits from the photo this time.")
    print()
    return value


def record_typed_in_last_scan(typed):
    rows = json.loads(LAST_SCAN_PATH.read_text(encoding="utf-8")) if LAST_SCAN_PATH.exists() else []
    rows = [[name, amount] for name, amount in rows if name not in typed]
    from bss_honey import honey_with_short_form

    rows += [[name, (honey_with_short_form(value) if name == "Honey" else f"{value:,}") + " (typed)"]
             for name, value in typed.items()]
    LAST_SCAN_PATH.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def save_test_fixture(inventory, tracked):
    import shutil
    from datetime import datetime

    from bss_scan import SCREENSHOT_DIR

    shots = sorted(p for p in SCREENSHOT_DIR.glob("shot_*.png") if not p.stem.endswith("_debug"))
    rows = json.loads(LAST_SCAN_PATH.read_text(encoding="utf-8")) if LAST_SCAN_PATH.exists() else []
    read = {name for name, amount in rows if name != "Honey" and "read '" not in amount and "(typed)" not in amount
            and "(none in" not in amount}
    if not shots or not read:
        return
    folder = FIXTURES_DIR / f"{AUTO_FIXTURE_PREFIX}{datetime.now():%Y-%m-%d_%H%M%S}"
    folder.mkdir(parents=True)
    for shot in shots:
        shutil.copy(shot, folder / shot.name)
    expected = {"kind": "scan", "amounts": {name: inventory[name] for name in sorted(read) if name in tracked}}
    (folder / "expected.json").write_text(json.dumps(expected, indent=2), encoding="utf-8")
    for old in sorted(FIXTURES_DIR.glob(f"{AUTO_FIXTURE_PREFIX}*"))[:-AUTO_FIXTURES_KEPT]:
        shutil.rmtree(old)
    print(f"Saved this scan as test case '{folder.name}'.\n")


def main():
    print()
    selection = choose_items()
    if not selection:
        print(f"Nothing to calculate. Open {RUN_COMMAND} again to start again.")
        return
    write_note(NOTE_PATH, selection, load_inventory(), LAST_SCAN_PATH)
    print(f"\nTables written to {NOTE_PATH.name}.")

    if not ask_yes_no("Are you currently in bee swarm simulator?"):
        read_line("Please load Bee Swarm Simulator, then press Enter when you're in (Esc to stop). ")
    if not ask_yes_no("Would you like your inventory to be analysed automatically?"):
        print(f"End of script -- open {RUN_COMMAND} again to continue")
        return

    from bss_abort import ScanStopped
    from bss_scan import reread_saved_photos, run_scan

    print()
    print("The scan takes over your mouse -- press Esc at any time to stop it.\n")
    tracked = scan_items(selection)
    try:
        inventory, unknown, unread_amounts, honey = run_scan(tracked, INVENTORY_PATH, LAST_SCAN_PATH)
    except ScanStopped:
        print("\n===== Scan Stopped (Esc) =====")
        print(f"Nothing from this scan was saved. Open {RUN_COMMAND} again to try again.")
        return

    if unknown.ask_names():
        print("===== Re-reading Photos With The Newly Learned Items =====")
        inventory, found = reread_saved_photos(honey, tracked, INVENTORY_PATH, LAST_SCAN_PATH)
        unread_amounts.forget(found)

    typed = unread_amounts.ask_amounts()
    if honey is None:
        honey = ask_honey()
        if honey is not None:
            typed["Honey"] = honey
    if typed:
        inventory.update(typed)
        INVENTORY_PATH.write_text(json.dumps(inventory, indent=2), encoding="utf-8")
        record_typed_in_last_scan(typed)
    write_note(NOTE_PATH, selection, inventory, LAST_SCAN_PATH)
    print(f"Scan results added to {NOTE_PATH.name}.\n")
    save_test_fixture(inventory, tracked)
    print("===== Process Completed =====")


if __name__ == "__main__":
    try:
        main()
    except Cancelled:
        print(f"Stopped. Open {RUN_COMMAND} again to start again.")
