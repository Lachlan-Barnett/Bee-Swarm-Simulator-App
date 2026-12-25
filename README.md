# Hivemind: Bee Swarm Simulator tools

(Need to update this program since a new bee swarm update is out)

An all-in-one Windows app for the Roblox game Bee Swarm Simulator. A sidebar switches between five pages:

| Page | What it does |
|---|---|
| Crafting | Crafting planner and inventory scanner |
| Bees | Reads your hive's levels and bond, and plans treats |
| Advisor | Advice on improving your hive from your scans and honey runs |
| Farming | Honey per hour, quests and buffs |
| Beesmas | Reads the Beesmas shop and adds up what the items you pick cost |

Ctrl+1 to Ctrl+5 switch pages. All pages share one `data` folder, so each sees the others' results straight away.

Scanning photographs the Roblox window and reads it with the built-in Windows text reader (Windows.Media.Ocr).

## Run from source

Download the repo (Code → Download ZIP) and everything is in the `Hivemind` folder. Needs Windows and Python 3. All the `winrt` packages must be the same version, so use 3.2.1 for each (the version it's tested with).

```
pip install pillow pyautogui pyinstaller winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Globalization
cd Hivemind
python hivemind.py
```

## Build the exe

```
cd Hivemind
python build.py
```

This makes `Hivemind.exe` in the main folder. Its saves (settings, inventory, hive, honey sessions) stay in `Hivemind/dist/Hivemind` and are kept when you rebuild.
