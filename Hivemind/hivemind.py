import sys
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import ImageTk

import app_theme as theme
from advisor_icon import make_icon as advisor_icon
from advisor_page import AdvisorPage
from app_icon import make_icon
from app_layout import remember_window, watch_size
from app_theme import FONT_BOLD, FONT_SMALL, THEMES, apply_theme, match_title_bar
from beesmas_icon import make_icon as beesmas_icon
from beesmas_page import BeesmasPage
from bees_icon import make_icon as bees_icon
from bees_page import BeesPage
from crafting_icon import make_icon as crafting_icon
from crafting_page import CraftingPage
from farming_icon import make_icon as farming_icon
from farming_page import FarmingPage
from migrate import migrate
from scan_log import LOG

APP_TITLE = "Hivemind"
TAGLINE = "Your BSS toolkit"
START_SIZE = "1440x880"
MIN_WINDOW = (440, 360)
NARROW_WIDTH = 900
SIDEBAR_WIDE = 212
SIDEBAR_NARROW = 64
NAV_ICON = 26
LOGO_SIZE = 40
BADGE_MS = 1000
FRONT_MS = 300
CHAIN_GAP_MS = 800
PAGES = [
    ("crafting", "Crafting", "Items and inventory", CraftingPage, crafting_icon),
    ("bees", "Bees", "Levels, bond, treats", BeesPage, bees_icon),
    ("advisor", "Advisor", "What to improve next", AdvisorPage, advisor_icon),
    ("farming", "Farming", "Honey, quests, buffs", FarmingPage, farming_icon),
    ("beesmas", "Beesmas", "Shop shopping list", BeesmasPage, beesmas_icon),
]
EVERYTHING = ["crafting", "bees"]


class NavItem(tk.Frame):
    def __init__(self, master, icon, label, hint, command):
        super().__init__(master, background=theme.CARD, cursor="hand2")
        self.command = command
        self.selected = False
        self.accent = tk.Frame(self, width=4, background=theme.CARD)
        self.accent.pack(side="left", fill="y")
        self.icon = tk.Label(self, image=icon, background=theme.CARD, bd=0)
        self.icon.pack(side="left", padx=(12, 10), pady=9)
        self.texts = tk.Frame(self, background=theme.CARD)
        self.texts.pack(side="left", fill="x", expand=True)
        self.label = tk.Label(self.texts, text=label, font=FONT_BOLD, anchor="w", background=theme.CARD,
                              foreground=theme.TEXT)
        self.label.pack(fill="x")
        self.badge = tk.Label(self.texts, text=hint, font=FONT_SMALL, anchor="w", background=theme.CARD,
                              foreground=theme.MUTED)
        self.badge.pack(fill="x")
        self.hint = hint
        for widget in (self, self.icon, self.texts, self.label, self.badge):
            widget.bind("<Button-1>", lambda e: self.command())
            widget.bind("<Enter>", lambda e: self.paint(hover=True))
            widget.bind("<Leave>", lambda e: self.paint())

    def compact(self, narrow):
        if narrow:
            self.texts.pack_forget()
            self.icon.pack_configure(padx=(13, 13))
        else:
            self.texts.pack(side="left", fill="x", expand=True)
            self.icon.pack_configure(padx=(12, 10))

    def set_badge(self, text, colour=None):
        self.badge.configure(text=text or self.hint, foreground=colour or theme.MUTED)

    def paint(self, hover=False):
        background = theme.CARD_ALT if self.selected or hover else theme.CARD
        for widget in (self, self.icon, self.texts, self.label, self.badge):
            widget.configure(background=background)
        self.accent.configure(background=theme.HONEY if self.selected else background)
        self.label.configure(foreground=theme.HONEY if self.selected else theme.TEXT)


class Hivemind(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry(START_SIZE)
        self.minsize(*MIN_WINDOW)
        brought = migrate()
        remember_window(self, theme.load_settings, theme.save_setting)
        self.icon = ImageTk.PhotoImage(make_icon(64))
        self.iconphoto(True, self.icon)
        self.theme_name = theme.load_theme_name()
        theme.use_theme(self.theme_name)
        apply_theme(self)
        match_title_bar(self)
        sys.stdout = LOG
        self.scanning = None
        self.reading = []
        self.chain = []
        self.running_everything = False
        self.narrow = None
        self.content = tk.Frame(self, background=theme.BG)
        self.pages = {key: page(self.content, self) for key, _, _, page, _ in PAGES}
        saved = theme.load_settings().get("page")
        self.current = saved if saved in self.pages else PAGES[0][0]
        self.build_sidebar()
        self.content.pack(side="left", fill="both", expand=True)
        self.show(self.current)
        self.resize_pending = watch_size(self, self.relayout)
        self.after_idle(self.relayout)
        for number, (key, *_) in enumerate(PAGES, 1):
            self.bind_all(f"<Control-Key-{number}>", lambda e, k=key: self.show(k))
        self.badge_id = self.after(BADGE_MS, self.update_badges)
        if brought:
            self.after(600, lambda: messagebox.showinfo(
                APP_TITLE, "Welcome to Hivemind. Your saved data from the separate BSS apps was brought over:\n\n"
                           + "\n".join("•  " + name for name in brought)))

    # ---------- sidebar ----------

    def build_sidebar(self):
        self.sidebar = tk.Frame(self, background=theme.CARD, width=SIDEBAR_WIDE)
        if self.content.winfo_manager():
            self.sidebar.pack(side="left", fill="y", before=self.content)
        else:
            self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = tk.Frame(self.sidebar, background=theme.CARD)
        brand.pack(fill="x", padx=12, pady=(16, 18))
        self.logo = ImageTk.PhotoImage(make_icon(LOGO_SIZE))
        tk.Label(brand, image=self.logo, background=theme.CARD, bd=0).pack(side="left")
        self.brand_text = tk.Frame(brand, background=theme.CARD)
        self.brand_text.pack(side="left", padx=(10, 0))
        tk.Label(self.brand_text, text=APP_TITLE, font=("Segoe UI Semibold", 16), background=theme.CARD,
                 foreground=theme.HONEY, anchor="w").pack(fill="x")
        tk.Label(self.brand_text, text=TAGLINE, font=FONT_SMALL, background=theme.CARD, foreground=theme.MUTED,
                 anchor="w").pack(fill="x")
        self.nav_icons, self.nav = [], {}
        for key, label, hint, _, icon in PAGES:
            image = ImageTk.PhotoImage(icon(NAV_ICON))
            self.nav_icons.append(image)
            item = NavItem(self.sidebar, image, label, hint, lambda k=key: self.show(k))
            item.pack(fill="x")
            self.nav[key] = item

        self.footer = tk.Frame(self.sidebar, background=theme.CARD)
        self.footer.pack(side="bottom", fill="x", padx=12, pady=(0, 14))
        self.everything = ttk.Button(self.footer, text="⟳  Scan everything", style="Accent.TButton",
                                     command=self.scan_everything)
        self.everything.pack(fill="x")
        self.everything_note = tk.Label(self.footer, text="Your inventory, then your hive, then fresh advice",
                                        font=FONT_SMALL, background=theme.CARD, foreground=theme.MUTED, justify="left",
                                        anchor="w", wraplength=SIDEBAR_WIDE - 30)
        self.everything_note.pack(fill="x", pady=(6, 14))
        self.theme_row = tk.Frame(self.footer, background=theme.CARD)
        self.theme_row.pack(fill="x")
        tk.Label(self.theme_row, text="Theme", font=FONT_SMALL, background=theme.CARD,
                 foreground=theme.MUTED).pack(anchor="w", pady=(0, 4))
        chips = tk.Frame(self.theme_row, background=theme.CARD)
        chips.pack(fill="x")
        for column, name in enumerate(THEMES):
            ttk.Button(chips, text=name, width=1, command=lambda n=name: self.switch_theme(n),
                       style="ChipOn.TButton" if name == self.theme_name else "Chip.TButton").grid(
                row=0, column=column, sticky="ew", padx=(0 if column == 0 else 4, 0))
            chips.columnconfigure(column, weight=1, uniform="themes")
        self.theme_cycle = ttk.Button(self.footer, text="◐", style="Chip.TButton", command=self.next_theme)
        self.narrow = None
        for key, item in self.nav.items():
            item.selected = key == self.current
            item.paint()

    def relayout(self):
        narrow = self.winfo_width() < NARROW_WIDTH
        if narrow == self.narrow:
            return
        self.narrow = narrow
        self.sidebar.configure(width=SIDEBAR_NARROW if narrow else SIDEBAR_WIDE)
        for item in self.nav.values():
            item.compact(narrow)
        self.footer.pack_configure(padx=8 if narrow else 12)
        if narrow:
            self.brand_text.pack_forget()
            self.everything.configure(text="⟳", style="Small.TButton")
            self.everything_note.pack_forget()
            self.theme_row.pack_forget()
            self.theme_cycle.pack(pady=(10, 0))
        else:
            self.brand_text.pack(side="left", padx=(10, 0))
            self.everything.configure(text="⟳  Scan everything", style="Accent.TButton")
            self.everything_note.pack(fill="x", pady=(6, 14))
            self.theme_cycle.pack_forget()
            self.theme_row.pack(fill="x")

    def update_badges(self):
        for key, item in self.nav.items():
            page = self.pages[key]
            if self.scanning is page:
                item.set_badge("●  Scanning…", theme.ORANGE)
            elif page in self.reading:
                item.set_badge("●  Reading photos…", theme.ORANGE)
            elif key == "farming" and page.is_tracking():
                item.set_badge("●  Tracking honey", theme.GREEN)
            elif key == "beesmas" and page.is_watching():
                item.set_badge("●  Watching the shop", theme.GREEN)
            else:
                item.set_badge(None)
        self.badge_id = self.after(BADGE_MS, self.update_badges)

    # ---------- pages ----------

    def show(self, key):
        if key not in self.pages:
            return
        self.pages[self.current].pack_forget()
        self.current = key
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        for name, item in self.nav.items():
            item.selected = name == key
            item.paint()
        theme.save_setting("page", key)
        if hasattr(page, "on_show"):
            page.on_show()

    def bring_to_front(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(FRONT_MS, lambda: self.attributes("-topmost", False))

    # ---------- scans ----------

    def begin_scan(self, page):
        if self.scanning is not None and self.scanning is not page:
            messagebox.showinfo(APP_TITLE, "Another scan is still taking its photos. Wait for it to hand the game back "
                                           "(or press Esc to stop it), then try again.")
            return False
        self.scanning = page
        self.update_badges_now()
        return True

    def photos_taken(self, page):
        """The page has every photo it needs and handed the game back; it reads them in the background now."""
        if self.scanning is page:
            self.scanning = None
        self.reading.append(page)
        if self.chain:
            self.start_next()
        self.update_badges_now()

    def end_scan(self, page, finished):
        if self.scanning is page:
            self.scanning = None
        if page in self.reading:
            self.reading.remove(page)
        if not finished:
            self.chain = []
            self.running_everything = False
        elif self.chain and self.scanning is None:
            self.start_next()
        if self.running_everything and not self.chain and self.scanning is None and not self.reading:
            self.running_everything = False
            self.show("advisor")
        self.update_badges_now()

    def start_next(self):
        following = self.chain.pop(0)
        self.show(following)
        self.after(CHAIN_GAP_MS, self.pages[following].start_scan)

    def busy(self):
        return self.scanning is not None or bool(self.reading) or self.running_everything

    def update_badges_now(self):
        self.after_cancel(self.badge_id)
        self.everything.configure(state="disabled" if self.busy() else "normal")
        self.update_badges()

    def scan_everything(self):
        if self.busy():
            return
        first, *rest = EVERYTHING
        self.chain = rest
        self.running_everything = True
        self.show(first)
        self.pages[first].start_scan()

    # ---------- theme ----------

    def next_theme(self):
        names = list(THEMES)
        self.switch_theme(names[(names.index(self.theme_name) + 1) % len(names)])

    def switch_theme(self, name):
        if name == self.theme_name:
            return
        if self.scanning is not None or self.reading:
            messagebox.showinfo(APP_TITLE, "Change the theme after the scan finishes.")
            return
        self.theme_name = name
        theme.save_setting("theme", name)
        theme.use_theme(name)
        apply_theme(self)
        match_title_bar(self)
        self.sidebar.destroy()
        self.content.configure(background=theme.BG)
        self.build_sidebar()
        self.relayout()
        for page in self.pages.values():
            page.rebuild()
        self.update_badges_now()

    def destroy(self):
        self.after_cancel(self.badge_id)
        if self.resize_pending["id"] is not None:
            self.after_cancel(self.resize_pending["id"])
        super().destroy()


if __name__ == "__main__":
    Hivemind().mainloop()
