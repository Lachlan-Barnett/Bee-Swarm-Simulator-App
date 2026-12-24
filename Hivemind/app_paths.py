import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).parent
    SAVES = APP_DIR / "hivemind" / "dist" / "Hivemind"   # the exe sits in the main folder, its data stays here
    if SAVES.is_dir():
        APP_DIR = SAVES
else:
    APP_DIR = Path(__file__).parent
