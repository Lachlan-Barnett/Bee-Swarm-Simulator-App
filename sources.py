from datetime import datetime

from bee_data import DATA_DIR, TREAT_NAMES, load_json

HIVE_PATH = DATA_DIR / "bee_hive.json"
TREATS_PATH = DATA_DIR / "bee_treats_owned.json"
INVENTORY_PATH = DATA_DIR / "bss_inventory.json"
RUNS_PATH = DATA_DIR / "honey_sessions.json"


def when(path):
    return datetime.fromtimestamp(path.stat().st_mtime) if path.exists() else None


def load_sources():
    hive = load_json(HIVE_PATH, None)
    inventory = load_json(INVENTORY_PATH, None)
    if inventory is not None:
        treats = {name: inventory.get(name, 0) for name in TREAT_NAMES}
        treats_from = "your Crafting scan"
    else:
        treats = load_json(TREATS_PATH, {})
        treats_from = "the Bees page" if treats else None
    return {
        "runs": load_json(RUNS_PATH, []),
        "hive": hive,
        "hive_when": datetime.fromisoformat(hive["scanned"]) if hive and hive.get("scanned") else when(HIVE_PATH),
        "inventory": inventory,
        "inventory_when": when(INVENTORY_PATH),
        "treats": treats,
        "treats_from": treats_from,
    }
