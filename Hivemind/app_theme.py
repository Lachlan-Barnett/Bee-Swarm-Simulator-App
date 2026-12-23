import json
from tkinter import ttk

from app_paths import APP_DIR

THEMES = {
    "Honey": dict(BASE="clam", IS_DARK=True, BG="#14161b", CARD="#1d2028", CARD_ALT="#252933", ROW_ALT="#21252e",
                  BORDER="#2f3542", TEXT="#ece9e3", MUTED="#8f98a8", HONEY="#f5b82e", HONEY_HOVER="#ffc94d",
                  HONEY_PRESSED="#d99a12", INK="#1a1405", GREEN="#62d394", ORANGE="#ff9f43", RED="#ff6b6b"),
    "Dark": dict(BASE="clam", IS_DARK=True, BG="#1f1f1f", CARD="#2b2b2b", CARD_ALT="#333333", ROW_ALT="#303030",
                 BORDER="#454545", TEXT="#ffffff", MUTED="#a8a8a8", HONEY="#4cc2ff", HONEY_HOVER="#79d3ff",
                 HONEY_PRESSED="#2fa8e6", INK="#000000", GREEN="#6ccb5f", ORANGE="#fcb14b", RED="#ff99a4"),
    "Light": dict(BASE="vista", IS_DARK=False, BG="#f0f0f0", CARD="#f0f0f0", CARD_ALT="#ffffff", ROW_ALT="#f5f5f5",
                  BORDER="#d0d0d0", TEXT="#000000", MUTED="#6d6d6d", HONEY="#0067c0", HONEY_HOVER="#1975c5",
                  HONEY_PRESSED="#005ba1", INK="#ffffff", GREEN="#107c10", ORANGE="#c24e00", RED="#c42b1c"),
}
DEFAULT_THEME = "Honey"
SETTINGS_PATH = APP_DIR / "data" / "hivemind_settings.json"
DARK_TITLE_BAR_ATTRIBUTES = (20, 19)


def use_theme(name):
    globals().update(THEMES[name])


def load_settings():
    return json.loads(SETTINGS_PATH.read_text(encoding="utf-8")) if SETTINGS_PATH.exists() else {}


def save_setting(key, value):
    settings = load_settings()
    settings[key] = value
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(settings, indent=2), encoding="utf-8")


class Section:
    """One page's own settings, kept under its name in the shared settings file."""

    def __init__(self, name):
        self.name = name

    def load(self):
        section = load_settings().get(self.name)
        return section if isinstance(section, dict) else {}

    def save(self, key, value):
        section = self.load()
        section[key] = value
        save_setting(self.name, section)


def load_theme_name():
    name = load_settings().get("theme", DEFAULT_THEME)
    return name if name in THEMES else DEFAULT_THEME


use_theme(DEFAULT_THEME)

FONT = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_BOLD = ("Segoe UI Semibold", 10)
FONT_TITLE = ("Segoe UI Semibold", 20)
FONT_STAT = ("Segoe UI Semibold", 16)
FONT_MONO = ("Cascadia Mono", 9)


def match_title_bar(window):
    import ctypes

    window.update_idletasks()
    try:
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if IS_DARK else 0)
        for attribute in DARK_TITLE_BAR_ATTRIBUTES:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def apply_light_theme(root, style):
    style.theme_use("vista")
    root.configure(background=BG)
    style.configure("TLabel", foreground=TEXT)
    style.configure("Title.TLabel", font=FONT_TITLE, foreground=HONEY)
    style.configure("Subtitle.TLabel", foreground=MUTED)
    style.configure("CardTitle.TLabel", font=("Segoe UI Semibold", 12))
    style.configure("Hint.TLabel", foreground=MUTED, font=FONT_SMALL)
    style.configure("Badge.TLabel", foreground=HONEY, font=FONT_BOLD)
    style.configure("StatValue.TLabel", font=FONT_STAT)
    style.configure("StatName.TLabel", foreground=MUTED, font=FONT_SMALL)
    style.configure("Status.TLabel", foreground=MUTED, font=FONT_SMALL, padding=(12, 6))
    style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), padding=(14, 6))
    style.configure("ChipOn.TButton", font=("Segoe UI Semibold", 9))
    style.configure("Chip.TButton", font=FONT_SMALL)
    style.configure("Treeview", rowheight=26, font=FONT)
    style.configure("Treeview.Heading", font=FONT_BOLD)
    return style


def apply_theme(root):
    style = ttk.Style(root)
    if BASE == "vista":
        return apply_light_theme(root, style)
    style.theme_use("clam")
    root.configure(background=BG)
    root.option_add("*TCombobox*Listbox.background", CARD_ALT)
    style.configure(".", background=BG, foreground=TEXT, font=FONT, bordercolor=BORDER, lightcolor=BORDER,
                    darkcolor=BORDER, troughcolor=CARD_ALT, focuscolor=HONEY, fieldbackground=CARD_ALT,
                    insertcolor=TEXT, selectbackground=HONEY, selectforeground=INK)

    style.configure("App.TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Stat.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Title.TLabel", background=BG, foreground=HONEY, font=FONT_TITLE)
    style.configure("Subtitle.TLabel", background=BG, foreground=MUTED, font=FONT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("CardTitle.TLabel", background=CARD, foreground=TEXT, font=("Segoe UI Semibold", 12))
    style.configure("Hint.TLabel", background=CARD, foreground=MUTED, font=FONT_SMALL)
    style.configure("Badge.TLabel", background=CARD_ALT, foreground=HONEY, font=FONT_BOLD, padding=(8, 1))
    style.configure("StatValue.TLabel", background=CARD, foreground=TEXT, font=FONT_STAT)
    style.configure("StatName.TLabel", background=CARD, foreground=MUTED, font=FONT_SMALL)
    style.configure("Status.TLabel", background=CARD, foreground=MUTED, font=FONT_SMALL, padding=(12, 6))

    style.configure("Accent.TButton", background=HONEY, foreground=INK, font=("Segoe UI Semibold", 11),
                    borderwidth=0, padding=(18, 9))
    style.map("Accent.TButton", background=[("disabled", CARD_ALT), ("pressed", HONEY_PRESSED), ("active", HONEY_HOVER)],
              foreground=[("disabled", MUTED)])
    style.configure("Ghost.TButton", background=CARD_ALT, foreground=TEXT, borderwidth=0, padding=(14, 8))
    style.map("Ghost.TButton", background=[("pressed", BORDER), ("active", BORDER)])
    style.configure("Small.TButton", background=CARD_ALT, foreground=TEXT, borderwidth=0, padding=(10, 6))
    style.map("Small.TButton", background=[("pressed", BORDER), ("active", BORDER)])
    style.configure("Chip.TButton", background=CARD_ALT, foreground=MUTED, borderwidth=0, padding=(9, 3), font=FONT_SMALL)
    style.map("Chip.TButton", background=[("active", BORDER)], foreground=[("active", TEXT)])
    style.configure("ChipOn.TButton", background=HONEY, foreground=INK, borderwidth=0, padding=(9, 3),
                    font=("Segoe UI Semibold", 9))
    style.map("ChipOn.TButton", background=[("active", HONEY_HOVER)])

    style.configure("Search.TEntry", fieldbackground=CARD_ALT, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=CARD_ALT, darkcolor=CARD_ALT, padding=(10, 7))
    style.map("Search.TEntry", bordercolor=[("focus", HONEY)], lightcolor=[("focus", HONEY)])

    style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT, rowheight=28,
                    borderwidth=0, font=FONT)
    style.map("Treeview", background=[("selected", HONEY)], foreground=[("selected", INK)])
    style.configure("Treeview.Heading", background=CARD_ALT, foreground=MUTED, font=FONT_BOLD, borderwidth=0,
                    relief="flat", padding=(8, 6))
    style.map("Treeview.Heading", background=[("active", BORDER)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    style.configure("TNotebook", background=CARD, borderwidth=0, tabmargins=(8, 8, 8, 0),
                    bordercolor=CARD, lightcolor=CARD, darkcolor=CARD)
    style.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=(16, 8), borderwidth=0,
                    font=FONT_BOLD, bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, focuscolor=CARD)
    style.map("TNotebook.Tab", background=[("selected", CARD_ALT), ("active", CARD_ALT)],
              foreground=[("selected", HONEY), ("active", TEXT)],
              lightcolor=[("selected", CARD_ALT)], bordercolor=[("selected", CARD_ALT)])

    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=CARD_ALT, troughcolor=CARD, bordercolor=CARD,
                        arrowcolor=MUTED, lightcolor=CARD_ALT, darkcolor=CARD_ALT, gripcount=0)
        style.map(f"{orient}.TScrollbar", background=[("active", BORDER)])

    style.configure("Honey.Horizontal.TProgressbar", background=HONEY, troughcolor=CARD_ALT, bordercolor=CARD_ALT,
                    lightcolor=HONEY, darkcolor=HONEY, thickness=8)
    return style
