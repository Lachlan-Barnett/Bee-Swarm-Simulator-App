import json
import shutil
from pathlib import Path
from app_paths import APP_DIR

HERE = APP_DIR
DATA_DIR = HERE / "data"
PLAYER_FILES = [
    DATA_DIR / "bss_selection.json",
    DATA_DIR / "bss_inventory.json",
    DATA_DIR / "bss_last_scan.json",
    DATA_DIR / "bss_bought.json",
    HERE / "Crafting Plan.md",
]
SCREENSHOT_DIR = HERE / "screenshots" / "inventory"
AUTO_TEST_CASES = HERE / "tests" / "fixtures"
AUTO_TEST_PREFIX = "auto_scan_"
TEMPLATE_DIR = HERE / "templates"
BASE_TEMPLATES = DATA_DIR / "base_templates.json"
BASE_NOTES = DATA_DIR / "base_notes"


def ask_yes_no(question):
    while True:
        answer = input(f"{question} (Y/N) ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please type Y or N.")


def player_data():
    found = [p for p in PLAYER_FILES if p.exists()]
    found += [p for p in SCREENSHOT_DIR.iterdir()] if SCREENSHOT_DIR.exists() else []
    found += sorted(AUTO_TEST_CASES.glob(f"{AUTO_TEST_PREFIX}*")) if AUTO_TEST_CASES.exists() else []
    return found


def _text(path):
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip()


def changed_notes():
    changed = []
    for original in sorted(BASE_NOTES.glob("*.md")):
        note = HERE / original.name
        if not note.exists() or _text(note) != _text(original):
            changed.append((note, original))
    return changed


def learned_templates():
    base = set(json.loads(BASE_TEMPLATES.read_text(encoding="utf-8")))
    return [p for p in sorted(TEMPLATE_DIR.rglob("*.png")) if p.relative_to(HERE).as_posix() not in base]


def remove(path):
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def main():
    print()
    print("===== Reset To A Brand New Folder =====")
    data = player_data()
    notes = changed_notes()
    learned = learned_templates()
    if not data and not notes and not learned:
        print("Nothing to reset -- this folder is already brand new.")
        return

    if data or notes:
        print("This will delete your saved items, inventory, scan results and screenshots, and undo note edits:")
        for path in data:
            print(f"  {path.relative_to(HERE)}")
        for note, _ in notes:
            print(f"  {note.relative_to(HERE)} (restored to the original)")
        if ask_yes_no("Go ahead?"):
            for path in data:
                remove(path)
            for note, original in notes:
                shutil.copyfile(original, note)
            print("  Done.")
        else:
            print("  Kept.")

    if learned:
        print(f"\nThe scanner has learned {len(learned)} item name(s)/digit(s) since the base package. "
              "Keeping them helps future scans.")
        if ask_yes_no("Forget them too?"):
            for path in learned:
                remove(path)
            print("  Forgotten.")
        else:
            print("  Kept.")

    for cache in HERE.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    print("\n===== Reset Complete =====")


if __name__ == "__main__":
    main()
