import json
from difflib import get_close_matches

from app_paths import APP_DIR

DATA_DIR = APP_DIR / "data"
HIVE_PATH = DATA_DIR / "bee_hive.json"
TREATS_OWNED_PATH = DATA_DIR / "bee_treats_owned.json"
MAX_LEVEL = 25
NAME_MATCH_CUTOFF = 0.7
FAVOURITE = "FAVOURITE"


def _load(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


BOND_TO_REACH = {int(level): bond for level, bond in _load("bee_bond.json")["levels"].items()}
BEES = _load("bees.json")
_TREATS = _load("bee_treats.json")
TREAT_BOND = _TREATS["bond"]
FAVOURITE_MULTIPLIER = _TREATS["favourite_multiplier"]
PLAN_ORDER = _TREATS["plan_order"]
TREAT_NAMES = list(TREAT_BOND)


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def known_bee(text):
    text = " ".join(text.replace("Bee", " ").split()).title()
    if not text:
        return None
    names = {name.replace(" Bee", ""): name for name in BEES}
    if text in names:
        return names[text]
    match = get_close_matches(text, names, n=1, cutoff=NAME_MATCH_CUTOFF)
    return names[match[0]] if match else None


def favourite(bee):
    return BEES.get(bee, {}).get("favourite")


def bond_for(bee, treat):
    return TREAT_BOND[treat] * (FAVOURITE_MULTIPLIER if treat == favourite(bee) else 1)


def bond_to_level(level, progress, target):
    if target <= level:
        return 0
    first = BOND_TO_REACH[level + 1] - progress if level < MAX_LEVEL else 0
    return max(first, 0) + sum(BOND_TO_REACH[step] for step in range(level + 2, target + 1))


def expected_denominator(level):
    return BOND_TO_REACH.get(level + 1)


def treats_alone(bee, bond):
    return {treat: -(-bond // bond_for(bee, treat)) for treat in TREAT_NAMES}


def plan_order(bee):
    fav = favourite(bee)
    order = []
    for treat in PLAN_ORDER:
        treat = fav if treat == FAVOURITE else treat
        if treat and treat not in order:
            order.append(treat)
    return order


def feeding_plan(bee, bond, owned):
    plan, left = [], bond
    for treat in plan_order(bee):
        if left <= 0:
            break
        have = owned.get(treat, 0)
        if have <= 0:
            continue
        each = bond_for(bee, treat)
        use = min(have, -(-left // each))
        plan.append((treat, use, use * each))
        left -= use * each
    return plan, max(left, 0)
