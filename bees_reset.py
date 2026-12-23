import shutil

from app_paths import APP_DIR

HERE = APP_DIR
DATA_DIR = HERE / "data"
PLAYER_FILES = [
    DATA_DIR / "bee_hive.json",
    DATA_DIR / "bee_treats_owned.json",
]
SCREENSHOT_DIR = HERE / "screenshots" / "hive"


def player_data():
    found = [p for p in PLAYER_FILES if p.exists()]
    return found + (sorted(SCREENSHOT_DIR.glob("*.png")) if SCREENSHOT_DIR.exists() else [])


def remove(path):
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def main():
    print()
    print("===== Reset To A Brand New Folder =====")
    found = player_data()
    if not found:
        print("Nothing to reset -- this folder is already brand new.")
        return
    print("This will delete your scanned hive, treat amounts, settings and scan screenshots:")
    for path in found:
        print(f"  {path.relative_to(HERE)}")
    while True:
        answer = input("Go ahead? (Y/N) ").strip().lower()
        if answer in ("y", "yes", "n", "no"):
            break
        print("Please type Y or N.")
    if answer.startswith("y"):
        for path in found:
            remove(path)
        print("  Done.")
    else:
        print("  Kept.")
    for cache in HERE.rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)
    print("\n===== Reset Complete =====")


if __name__ == "__main__":
    main()
