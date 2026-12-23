"""Brings saved scans, runs and learned pictures over from the four separate BSS apps, once."""
import json
import shutil

from app_paths import APP_DIR
from app_theme import THEMES, load_settings, save_setting

SEARCH_UP = 4
DATA_DIR = APP_DIR / "data"
OLD_APPS = {
    "crafting": {"files": ["bss_selection.json", "bss_inventory.json", "bss_last_scan.json"],
                 "settings": "bss_settings.json", "keys": ["tab"]},
    "bee levels": {"files": ["bee_hive.json", "bee_treats_owned.json"], "folders": ["beequip_icons"],
                   "settings": "bee_settings.json", "keys": ["tab"], "section": "bees"},
    "hive advisor": {"files": ["amulets_owned.json", "hive_snapshot.json", "hive_changes.json"],
                     "settings": "advisor_settings.json", "keys": ["tab", "hive_colour"], "section": "advisor"},
    "farming": {"files": ["honey_sessions.json"], "folders": ["buff_icons"],
                "settings": "farming_settings.json", "keys": ["tab", "mode"]},
}
TEMPLATE_APPS = ["crafting", "farming"]


def app_folders(name):
    found = []
    for base in (APP_DIR, *list(APP_DIR.parents)[:SEARCH_UP]):
        folder = base / name
        if folder.is_dir() and folder.resolve() != APP_DIR.resolve():
            found.append(folder)
    return found


def newest(name, relative):
    found = []
    for folder in app_folders(name):
        found += [p for p in folder.rglob(relative) if "build" not in p.parts and APP_DIR not in p.parents]
    return max(found, key=lambda p: p.stat().st_mtime) if found else None


def copy_missing_tree(source, target):
    copied = 0
    for path in source.rglob("*"):
        destination = target / path.relative_to(source)
        if path.is_file() and not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            copied += 1
    return copied


def migrate():
    if load_settings().get("migrated"):
        return []
    brought = []
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    theme = None
    for app, plan in OLD_APPS.items():
        for name in plan["files"]:
            source = newest(app, name)
            if source is not None and not (DATA_DIR / name).exists():
                shutil.copy2(source, DATA_DIR / name)
                brought.append(name)
        for name in plan.get("folders", []):
            for folder in app_folders(app):
                for source in folder.rglob(name):
                    if source.is_dir() and "build" not in source.parts:
                        if copy_missing_tree(source, DATA_DIR / name):
                            brought.append(name)
        settings_path = newest(app, plan["settings"])
        if settings_path is not None:
            try:
                old = json.loads(settings_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                old = {}
            kept = {key: old[key] for key in plan["keys"] if key in old}
            if kept:
                save_setting(plan.get("section", app), kept)
            if old.get("theme") in THEMES:
                theme = theme or old["theme"]
    for app in TEMPLATE_APPS:
        for folder in app_folders(app):
            for templates in folder.rglob("templates"):
                if templates.is_dir() and "build" not in templates.parts and "_internal" not in templates.parts:
                    if copy_missing_tree(templates, APP_DIR / "templates"):
                        brought.append("learned digits")
    if theme and "theme" not in load_settings():
        save_setting("theme", theme)
    save_setting("migrated", True)
    return sorted(set(brought))
