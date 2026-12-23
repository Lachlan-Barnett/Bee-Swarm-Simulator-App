import shutil
from pathlib import Path

import PyInstaller.__main__

from app_icon import save_ico

HERE = Path(__file__).parent
DIST = HERE / "dist"
WORK = HERE / "build"
NAME = "Hivemind"
PLAYER_FILES = {"hivemind_settings.json", "bss_selection.json", "bss_bought.json", "bss_inventory.json", "bss_last_scan.json",
                "bee_hive.json", "bee_treats_owned.json", "amulets_owned.json", "hive_snapshot.json", "hive_changes.json",
                "honey_sessions.json", "beesmas_shop.json"}
PLAYER_FOLDERS = {"beequip_icons", "buff_icons"}
WINRT_PACKAGES = ["winrt", "winrt.windows.media.ocr", "winrt.windows.graphics.imaging", "winrt.windows.storage.streams",
                  "winrt.windows.foundation", "winrt.windows.foundation.collections", "winrt.windows.globalization"]


def install_exe(source, destination):
    old = destination.with_name(f"{destination.stem} (old - delete me).exe")
    if old.exists():
        try:
            old.unlink()
        except PermissionError:
            pass
    try:
        shutil.copy2(source, destination)
    except PermissionError:
        destination.rename(old)
        shutil.copy2(source, destination)
        print(f"\n{destination.name} was open, so the running copy was renamed to '{old.name}'. "
              "Restart the app to use the new version.")


def copy_package_files(source, target):
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        if path.is_dir() or path.name in PLAYER_FILES or PLAYER_FOLDERS & set(relative.parts):
            continue
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)


def build():
    fresh = WORK / "out"
    icon = WORK / "icon.ico"
    icon.parent.mkdir(parents=True, exist_ok=True)
    save_ico(icon)
    hidden = [arg for package in WINRT_PACKAGES for arg in ("--hidden-import", package)]
    PyInstaller.__main__.run([
        str(HERE / "hivemind.py"), "--onefile", "--windowed", "--name", NAME, "--noconfirm", "--icon", str(icon),
        "--distpath", str(fresh), "--workpath", str(WORK / NAME), "--specpath", str(WORK), "--paths", str(HERE),
        "--collect-submodules", "winrt", "--collect-binaries", "winrt", *hidden,
    ])
    target = DIST / NAME
    target.mkdir(parents=True, exist_ok=True)
    install_exe(fresh / f"{NAME}.exe", target / f"{NAME}.exe")
    copy_package_files(HERE / "data", target / "data")
    copy_package_files(HERE / "templates", target / "templates")
    (target / "screenshots").mkdir(exist_ok=True)
    print(f"\nBuilt {target / (NAME + '.exe')} (your scans, runs, settings and learned pictures kept)\n")


if __name__ == "__main__":
    build()
