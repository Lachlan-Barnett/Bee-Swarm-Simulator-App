import json
from pathlib import Path
from app_paths import APP_DIR

HERE = APP_DIR
DATA_DIR = HERE / "data"

ITEM_INFO = json.loads((DATA_DIR / "bss_items.json").read_text(encoding="utf-8"))
RECIPE_INFO = json.loads((DATA_DIR / "bss_recipes.json").read_text(encoding="utf-8"))

FINAL_ITEMS = {name: list(info["cost"].items()) for name, info in ITEM_INFO.items()}
RECIPES = {name: list(info["ingredients"].items()) for name, info in RECIPE_INFO.items()}
CRAFT_MINUTES = {name: info["craft_time_minutes"] for name, info in RECIPE_INFO.items()}

HOW_TO_GET = json.loads((DATA_DIR / "bss_how_to_get.json").read_text(encoding="utf-8"))
HOLD_LIMITS = json.loads((DATA_DIR / "bss_hold_limits.json").read_text(encoding="utf-8"))

DISPLAY_NAMES = {"Coconut": "Coconuts", "Magic Bean": "Magic Beans"}

TREATS = [
    "Treat", "Sunflower Seed", "Strawberry", "Pineapple", "Blueberry", "Bitterberry", "Moon Charm",
    "Gingerbread Bear", "Neonberry", "Aged Gingerbread Bear", "Atomic Treat", "Star Treat",
]

GAME_LIST_ORDER = [
    "Ticket", "Sprinkler Builder", "Gumdrops", "Coconut", "Stinger", "Micro-Converter",
    "Honeysuckle", "Whirligig", "Field Dice", "Smooth Dice", "Loaded Dice", "Jelly Beans",
    "Red Extract", "Blue Extract", "Glitter", "Glue", "Oil", "Enzymes", "Tropical Drink",
    "Purple Potion", "Super Smoothie", "Marshmallow Bee", "Magic Bean", "Festive Bean",
    "Bloom Shaker", "Night Bell", "Box-O-Frogs", "Ant Pass", "Robo Pass", "Treat",
    "Atomic Treat", "Sunflower Seed", "Strawberry", "Pineapple", "Blueberry", "Bitterberry",
    "Neonberry", "Moon Charm", "Gingerbread Bear", "Aged Gingerbread Bear", "White Drive",
    "Red Drive", "Blue Drive", "Glitched Drive", "Comforting Vial", "Invigorating Vial",
    "Motivating Vial", "Refreshing Vial", "Satisfying Vial", "Nectar Shower Vial",
    "Pink Balloon", "Red Balloon", "White Balloon", "Black Balloon", "Soft Wax", "Hard Wax",
    "Caustic Wax", "Swirled Wax", "Turpentine", "Paper Planter", "Ticket Planter",
    "Sticker Planter", "Plastic Planter", "Candy Planter", "Blue Clay Planter", "Tacky Planter",
    "Basic Egg", "Silver Egg", "Gold Egg", "Diamond Egg", "Mythic Egg", "Star Egg", "Gifted Silver Egg",
    "Gifted Gold Egg", "Gifted Diamond Egg", "Gifted Mythic Egg", "Royal Jelly", "Star Jelly",
]


def game_list_key(name):
    if name == "Honey":
        return -1
    return GAME_LIST_ORDER.index(name) if name in GAME_LIST_ORDER else len(GAME_LIST_ORDER)
