import math
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageGrab, ImageTk

import app_theme as theme
import amulets
import honey_history
import swap_cost
from advice import COLUMNS, HIVE_COLOURS, ROWS, Advice, advise, fit_count, leaning, stage_of, summary
from advisor_icon import make_icon
from app_paths import APP_DIR
from app_layout import ScrollArea, auto_wrap, clear_grid, flow, watch_size, width_mode, wrap_row
from app_theme import FONT, FONT_BOLD
from bee_data import BEES, MAX_LEVEL
from sources import load_sources

APP_TITLE = "Hivemind"
PAGE_TITLE = "Advisor"
ROBLOX_TITLE = "Roblox"
SCREENSHOT_DIR = APP_DIR / "screenshots" / "amulets"
GRAB_DELAY_MS = 1200
MAX_HEX_RADIUS = 34
MIN_HEX_RADIUS = 4
HEX_MARGIN = 4
PANEL_MIN_HEIGHT = 300
BODY_MIN_HEIGHT = 380
HUGE_WIDTH = 10 ** 6
SHORT_HEIGHT = 640
SUBTITLE_WIDTH = 640
HEADER_ONE_ROW_WIDTH = 1180
RARITY_FILLS = {
    True: {"Common": "#6b5a45", "Rare": "#5c6370", "Epic": "#8a6d1a", "Legendary": "#1f6f7a", "Mythic": "#5e3a8f",
           "Event": "#2f7a3a", None: "#4a4f5c"},
    False: {"Common": "#e0cfb5", "Rare": "#dde1e6", "Epic": "#f7dc8a", "Legendary": "#b5ecf2", "Mythic": "#dcc6f5",
            "Event": "#bfe8c3", None: "#e3e3e3"},
}
VERDICT_BANNERS = {
    "Take the new amulet": ("REPLACE  –  take the new amulet", "GREEN"),
    "Keep your old amulet": ("KEEP OLD  –  keep your old amulet", "RED"),
    "It's a close call": ("CLOSE CALL  –  either is fine", "HONEY"),
}
PRIORITY_TAGS = {"High": "high", "Medium": "medium", "Low": "low"}


class AdvisorPage(tk.Frame):
    def __init__(self, master, shell):
        super().__init__(master, background=theme.BG)
        self.shell = shell
        self.settings = theme.Section("advisor")
        self.sources = self.load()
        self.hive_colour = self.starting_colour()
        self.advice = []
        self.highlight = set()
        self.owned = amulets.load_owned()
        self.last_read = []
        self.build()
        self.refresh()
        self.resize_pending = watch_size(self, self.relayout)

    # ---------- layout ----------

    def build(self):
        self.build_status_bar()
        self.one_row = False
        self.scroll_area = ScrollArea(self, theme.BG)
        self.outer = ttk.Frame(self.scroll_area.inner, style="App.TFrame")
        self.outer.pack(fill="both", expand=True)
        self.outer.columnconfigure(0, weight=1)
        self.outer.rowconfigure(3, weight=1)
        self.build_header(self.outer).grid(row=0, column=0, sticky="ew")
        self.stats_row = self.build_stats(self.outer)
        self.swap_card = self.build_swap(self.outer)
        self.body = ttk.Frame(self.outer, style="App.TFrame")
        self.body.grid(row=3, column=0, sticky="nsew")
        self.panels = [self.build_hive(self.body), self.build_advice(self.body)]
        self.layout_key = None
        self.after_idle(self.relayout)

    def relayout(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1:
            width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        mode = width_mode(width)
        per_row = 5 if width >= 900 else 3 if width >= 520 else 2
        key = (mode, per_row, height >= SHORT_HEIGHT, width >= SUBTITLE_WIDTH, width >= HEADER_ONE_ROW_WIDTH)
        if key == self.layout_key:
            return
        self.layout_key = key
        _, _, show_stats, show_subtitle, one_row = key
        self.one_row = one_row
        gap = 12 if mode == "narrow" else 16
        self.outer.configure(padding=(10, 8, 10, 8) if mode == "narrow" else (20, 16, 20, 12))

        self.header_actions.grid_forget()
        if one_row:
            self.header_actions.grid(row=0, column=1, sticky="e")
        else:
            self.header_actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        if show_subtitle:
            self.subtitle.pack(anchor="w")
        else:
            self.subtitle.pack_forget()

        if show_stats:
            self.stats_row.grid(row=1, column=0, sticky="ew", pady=(gap, 0))
            flow(self.stats_row, self.stat_cards, per_row, 10)
        else:
            self.stats_row.grid_remove()
        self.body.grid_configure(pady=(gap, 0))
        self.swap_gap = gap
        if self.swap_card.winfo_manager():
            self.swap_card.grid_configure(pady=(gap, 0))

        hive, advice = self.panels
        clear_grid(self.body)
        if mode == "narrow":
            hive.grid(row=0, column=0, sticky="nsew")
            advice.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
            self.body.rowconfigure(0, weight=2, uniform="rows")
            self.body.rowconfigure(1, weight=3, uniform="rows")
            self.body.columnconfigure(0, weight=1)
        else:
            hive.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
            advice.grid(row=0, column=1, sticky="nsew")
            self.body.columnconfigure(0, weight=2, uniform="panels")
            self.body.columnconfigure(1, weight=5 if mode == "wide" else 4, uniform="panels")
            self.body.rowconfigure(0, weight=1)
        rows = self.body.grid_size()[1]
        for row in range(rows):
            self.body.rowconfigure(row, minsize=PANEL_MIN_HEIGHT if rows > 1 else BODY_MIN_HEIGHT)
        self.after_idle(self.wrap_header)
        self.after_idle(self.scroll_area.fit)

    def header_room(self):
        return HUGE_WIDTH if self.one_row else self.header_actions.master.winfo_width()

    def card(self, parent, padding=16):
        return ttk.Frame(parent, style="Card.TFrame", padding=padding)

    def build_header(self, parent):
        header = ttk.Frame(parent, style="App.TFrame")
        header.columnconfigure(0, weight=1)
        left = ttk.Frame(header, style="App.TFrame")
        left.grid(row=0, column=0, sticky="w")
        self.header_icon = ImageTk.PhotoImage(make_icon(48))
        tk.Label(left, image=self.header_icon, background=theme.BG, bd=0).pack(side="left", padx=(0, 12))
        titles = ttk.Frame(left, style="App.TFrame")
        titles.pack(side="left")
        ttk.Label(titles, text=PAGE_TITLE, style="Title.TLabel").pack(anchor="w")
        self.subtitle = ttk.Label(titles, text="Advice on building a blue, red or white hive, from your scans",
                                  style="Subtitle.TLabel")
        self.header_actions = ttk.Frame(header, style="App.TFrame")
        colours = ttk.Frame(self.header_actions, style="App.TFrame")
        colours.pack(side="left", padx=(0, 16))
        hive_label = ttk.Label(colours, text="Hive", style="Subtitle.TLabel")
        self.colour_buttons = {}
        for name in HIVE_COLOURS:
            self.colour_buttons[name] = ttk.Button(colours, text=name, command=lambda n=name: self.switch_colour(n))
        wrap_row(colours, [hive_label, *self.colour_buttons.values()], "App.TFrame", gap=4,
                 limit=lambda: min(self.header_room(), self.header_actions.master.winfo_width()))
        ttk.Button(self.header_actions, text="⟳  Refresh", style="Accent.TButton", command=self.reload).pack(side="left")
        self.wrap_header = wrap_row(self.header_actions, self.header_actions.winfo_children(), "App.TFrame",
                                    limit=self.header_room)
        return header

    def build_stats(self, parent):
        row = ttk.Frame(parent, style="App.TFrame")
        self.stats, self.stat_cards = {}, []
        for key, name in (("bees", "Bees"), ("average", "Average level"), ("honey", "Honey per hour"),
                          ("fit", "Fit the build"), ("stage", "Stage")):
            card = self.card(row, padding=(16, 12))
            self.stat_cards.append(card)
            value = ttk.Label(card, text="—", style="StatValue.TLabel")
            value.pack(anchor="w")
            label = ttk.Label(card, text=name, style="StatName.TLabel")
            label.pack(anchor="w")
            self.stats[key] = value
            if key == "fit":
                self.fit_label = label
            if key == "average":
                self.level_bar = ttk.Progressbar(card, style="Honey.Horizontal.TProgressbar", maximum=MAX_LEVEL)
                self.level_bar.pack(fill="x", pady=(6, 0))
        return row

    def build_swap(self, parent):
        card = self.card(parent, padding=(16, 12))
        card.columnconfigure(0, weight=1)
        self.swap_title = ttk.Label(card, text="", style="CardTitle.TLabel", foreground=theme.HONEY)
        self.swap_title.grid(row=0, column=0, sticky="w")
        ttk.Button(card, text="Details", style="Small.TButton", command=self.show_swap).grid(row=0, column=1, rowspan=2,
                                                                                              sticky="e", padx=(12, 0))
        self.swap_parts = ttk.Label(card, text="", style="Card.TLabel", justify="left")
        self.swap_parts.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        auto_wrap(self.swap_parts)
        self.swap_note = ttk.Label(card, text="", style="Hint.TLabel", justify="left")
        self.swap_note.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        auto_wrap(self.swap_note)
        self.swap_gap = 16
        return card

    def show_swap(self):
        if self.advice and self.advice[0].title.startswith("Switching"):
            self.tabs.select(0)
            self.tree.selection_set("0")
            self.tree.see("0")

    def show_swap_cost(self, estimate):
        if estimate is None:
            self.swap_card.grid_remove()
            return []
        current, target = estimate.current.lower(), estimate.target.lower()
        self.swap_title.configure(text=f"Switching your {current} hive to {target}: about "
                                       f"{swap_cost.short(estimate.total)} honey")
        self.swap_parts.configure(text="   ·   ".join(f"{part.label}: {swap_cost.short(part.honey)}"
                                                      for part in estimate.parts) or "Nothing here costs honey.")
        self.swap_note.configure(text="A rough guide at full shop prices (Royal Jelly 1M, two-passive Supreme Star Amulet "
                                      "rolls 500B), "
                                      "with average Royal Jelly luck. Not counted: " + "; ".join(estimate.left_out) + ".")
        self.swap_card.grid(row=2, column=0, sticky="ew", pady=(self.swap_gap, 0))
        lines = [f"{part.label}: {swap_cost.short(part.honey)}" for part in estimate.parts]
        for part in estimate.parts:
            lines += ["    " + line for line in part.lines]
        lines += ["Not counted: " + item for item in estimate.left_out]
        detail = (f"Roughly what it costs in honey to turn your {current} hive into the {target} build: rolling the "
                  "bees it wants into the slots holding bees it doesn't, the Supreme Star Amulet passive for the new "
                  "colour and its key gear (tools aren't counted). A jellied bee takes the slot's level, so levelling "
                  "isn't counted. Royal "
                  "Jelly rolls are averages, so real luck can land well either side. Prices are the shops' top prices "
                  "from the Bee Swarm Simulator wiki.")
        return [Advice("High", f"Switching to {target}: about {swap_cost.short(estimate.total)} honey", detail, lines, [])]

    def build_hive(self, parent):
        card = self.card(parent)
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Your hive", style="CardTitle.TLabel").pack(side="left")
        self.hive_badge = ttk.Label(top, text="", style="Badge.TLabel")
        self.hive_badge.pack(side="right")
        hint = ttk.Label(card, text="Coloured by rarity: Common brown, Rare silver, Epic gold, Legendary cyan, "
                                    "Mythic purple, Event green. Pick a piece of advice to outline the bees it's about.",
                         style="Hint.TLabel", justify="center", anchor="center")
        hint.pack(side="bottom", fill="x", pady=(6, 0))
        auto_wrap(hint)
        self.canvas = tk.Canvas(card, width=1, height=1, background=theme.CARD, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, pady=(12, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw_hive())
        return card

    def build_advice(self, parent):
        outer = self.card(parent, padding=(8, 8, 8, 8))
        self.tabs = ttk.Notebook(outer, takefocus=False)
        self.tabs.pack(fill="both", expand=True)
        card = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(card, text="Advice")
        self.tabs.add(self.build_amulets(self.tabs), text="Amulets")
        saved_tab = self.settings.load().get("tab", 0)
        if isinstance(saved_tab, int) and 0 <= saved_tab < len(self.tabs.tabs()):
            self.tabs.select(saved_tab)
        self.tabs.bind("<<NotebookTabChanged>>",
                       lambda e: self.settings.save("tab", self.tabs.index(self.tabs.select())))
        card.rowconfigure(0, weight=2)
        card.rowconfigure(2, weight=3)
        card.columnconfigure(0, weight=1)
        holder = ttk.Frame(card, style="Card.TFrame")
        holder.grid(row=0, column=0, sticky="nsew")
        self.tree = ttk.Treeview(holder, columns=("Priority", "Advice"), show="headings", selectmode="browse", height=5)
        self.tree.heading("Priority", text="Priority", anchor="w")
        self.tree.heading("Advice", text="Advice", anchor="w")
        self.tree.column("Priority", width=90, minwidth=70, stretch=False)
        self.tree.column("Advice", width=400, minwidth=120, stretch=True)
        self.tree.tag_configure("high", foreground=theme.ORANGE)
        self.tree.tag_configure("medium", foreground=theme.HONEY)
        self.tree.tag_configure("low", foreground=theme.MUTED)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_selected())
        ttk.Separator(card).grid(row=1, column=0, sticky="ew", pady=10)
        reading = ttk.Frame(card, style="Card.TFrame")
        reading.grid(row=2, column=0, sticky="nsew")
        reading.rowconfigure(0, weight=1)
        reading.columnconfigure(0, weight=1)
        self.detail = tk.Text(reading, wrap="word", font=FONT, state="disabled", background=theme.CARD_ALT, height=6,
                              foreground=theme.TEXT, bd=0, highlightthickness=0, padx=14, pady=12, cursor="arrow")
        self.detail.grid(row=0, column=0, sticky="nsew")
        detail_scroll = ttk.Scrollbar(reading, orient="vertical", command=self.detail.yview)
        detail_scroll.grid(row=0, column=1, sticky="ns")
        self.detail.configure(yscrollcommand=detail_scroll.set)
        self.detail.tag_configure("title", font=("Segoe UI Semibold", 12), foreground=theme.HONEY, spacing3=8)
        self.detail.tag_configure("line", font=FONT_BOLD, lmargin1=12, lmargin2=12, spacing1=2)
        self.detail.tag_configure("body", spacing3=10)
        return outer

    def build_amulets(self, parent):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        intro = ttk.Label(frame, style="Hint.TLabel", justify="left",
                          text="Generate an amulet in game and leave its Keep / Replace screen open (or open an amulet's "
                               "stats), then press Read from game. Or take a screenshot with Win+Shift+S and press Paste "
                               "screenshot. It rates the stats for the hive colour picked at the top.")
        intro.grid(row=0, column=0, sticky="ew")
        auto_wrap(intro)
        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.grid(row=1, column=0, sticky="ew", pady=(10, 10))
        ttk.Button(buttons, text="Read from game", style="Accent.TButton", command=self.read_from_game).pack(side="left")
        ttk.Button(buttons, text="Paste screenshot", style="Small.TButton", command=self.paste_screenshot).pack(
            side="left", padx=(10, 0))
        self.save_buttons = ttk.Frame(buttons, style="Card.TFrame")
        self.save_buttons.pack(side="right")
        self.verdict = tk.Label(frame, text="", font=("Segoe UI Semibold", 18), anchor="w", justify="left",
                                padx=16, pady=10, bd=0, background=theme.CARD_ALT, foreground=theme.TEXT)
        self.verdict.grid(row=2, column=0, sticky="ew")
        auto_wrap(self.verdict, margin=32)
        self.reasons = ttk.Label(frame, text="", style="Card.TLabel", justify="left")
        self.reasons.grid(row=3, column=0, sticky="ew", pady=(4, 8))
        auto_wrap(self.reasons)
        holder = ttk.Frame(frame, style="Card.TFrame")
        holder.grid(row=4, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.amulet_tree = ttk.Treeview(holder, columns=("Stat", "Old", "New", "Matters"), show="headings",
                                        selectmode="none", height=4)
        self.amulet_tree.tag_configure("key", foreground=theme.GREEN)
        self.amulet_tree.tag_configure("none", foreground=theme.MUTED)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.amulet_tree.yview)
        self.amulet_tree.configure(yscrollcommand=scroll.set)
        self.amulet_tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.aims = tk.Text(frame, wrap="word", font=theme.FONT_SMALL, height=4, state="disabled", bd=0,
                            highlightthickness=0, background=theme.CARD, foreground=theme.MUTED, cursor="arrow")
        self.aims.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        return frame

    def build_status_bar(self):
        bar = tk.Frame(self, background=theme.CARD, bd=0)
        bar.pack(fill="x", side="bottom")
        self.status = ttk.Label(bar, text="", style="Status.TLabel")
        self.status.pack(side="left")

    # ---------- amulets ----------

    def read_from_game(self):
        import pygetwindow

        windows = [w for w in pygetwindow.getWindowsWithTitle(ROBLOX_TITLE) if w.title == ROBLOX_TITLE]
        if not windows:
            messagebox.showinfo(APP_TITLE, "Couldn't find the Roblox window. Open Bee Swarm Simulator with the amulet "
                                           "on screen, or use Paste screenshot.")
            return
        self.set_status("Reading the amulet screen...")
        self.winfo_toplevel().iconify()
        try:
            if windows[0].isMinimized:
                windows[0].restore()
            windows[0].activate()
        except pygetwindow.PyGetWindowException:
            pass
        self.after(GRAB_DELAY_MS, self.grab_game)

    def grab_game(self):
        image = ImageGrab.grab()
        self.winfo_toplevel().deiconify()
        self.winfo_toplevel().lift()
        self.read_image(image)

    def paste_screenshot(self):
        image = ImageGrab.grabclipboard()
        if isinstance(image, list):
            image = next((Image.open(path) for path in image if str(path).lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))),
                         None)
        if not isinstance(image, Image.Image):
            messagebox.showinfo(APP_TITLE, "There's no screenshot on the clipboard. Take one with Win+Shift+S first.")
            return
        self.set_status("Reading the screenshot...")
        self.update_idletasks()
        self.read_image(image.convert("RGB"))

    def read_image(self, image):
        try:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            image.save(SCREENSHOT_DIR / amulets.LAST_READ_NAME)
        except OSError:
            pass
        try:
            found = amulets.read_amulets(image)
        except Exception as problem:
            messagebox.showwarning(APP_TITLE, f"Couldn't read the amulet: {problem}")
            self.set_status("Couldn't read the amulet.")
            return
        self.tabs.select(1)
        if not found:
            self.last_read = []
            self.show_amulets()
            self.show_verdict("No amulet stats found")
            self.reasons.configure(text="Make sure the amulet's stats are on screen and not covered, then try again.")
            self.set_status("No amulet stats found.")
            return
        self.last_read = found[-2:]
        self.show_amulets()
        self.set_status(f"Read {len(self.last_read)} amulet{'s' if len(self.last_read) > 1 else ''}.")

    def save_amulet(self, amulet):
        kind = amulet.kind or "Amulet"
        self.owned[kind] = amulet
        amulets.save_owned(self.owned)
        honey_history.note_amulet(kind)
        self.set_status(f"Saved as your {kind}.")
        self.refresh()

    def show_amulets(self):
        colour = self.hive_colour
        tree = self.amulet_tree
        tree.delete(*tree.get_children())
        for child in self.save_buttons.winfo_children():
            child.destroy()
        read = self.last_read
        if len(read) == 2:
            headings = ("Stat", "Old", "New", f"For a {colour.lower()} hive")
            verdict, reasons = amulets.compare(read[0], read[1], colour)
            kind = read[0].kind or read[1].kind or "amulet"
            self.show_verdict(f"{VERDICT_BANNERS[verdict][0]}  ·  {kind}", VERDICT_BANNERS[verdict][1])
            self.reasons.configure(text=" ".join(reasons))
            for label, amulet in (("Save old as mine", read[0]), ("Save new as mine", read[1])):
                ttk.Button(self.save_buttons, text=label, style="Small.TButton",
                           command=lambda a=amulet: self.save_amulet(a)).pack(side="left", padx=(8, 0))
        elif len(read) == 1:
            amulet = read[0]
            headings = ("Stat", "This amulet", "", f"For a {colour.lower()} hive")
            count = amulets.good_lines(amulet, colour)
            self.show_verdict(f"{amulet.kind or 'Amulet'}: scores {amulets.score(amulet, colour):.1f} "
                              f"for a {colour.lower()} hive")
            self.reasons.configure(text=f"{count} of its lines matter a lot for {colour.lower()}."
                                   + (" The guides say that's worth keeping." if count >= amulets.GOOD_LINES else ""))
            ttk.Button(self.save_buttons, text="Save as mine", style="Small.TButton",
                       command=lambda: self.save_amulet(amulet)).pack(side="left")
        else:
            headings = ("Stat", "Old", "New", f"For a {colour.lower()} hive")
            self.show_verdict("No amulet read yet")
            self.reasons.configure(text="")
        for column, heading in zip(("Stat", "Old", "New", "Matters"), headings):
            tree.heading(column, text=heading, anchor="w")
        tree.column("Stat", width=190, minwidth=100, stretch=True)
        tree.column("Old", width=170, minwidth=60, stretch=True)
        tree.column("New", width=170 if len(read) == 2 else 0, minwidth=0, stretch=len(read) == 2)
        tree.column("Matters", width=120, minwidth=80, stretch=False)
        for row in amulets.rows(read, colour) if read else []:
            values = (row[0], row[1], row[2] if len(read) == 2 else "", row[-1])
            tags = ("key",) if row[-1] in ("Key", "High") else ("none",) if row[-1] in ("None", amulets.NOT_RATED) else ()
            tree.insert("", "end", values=values, tags=tags)
        aims = amulets.COLOURS[colour]["aim"] + amulets.GENERAL
        neck = honey_history.bottleneck(self.sources["runs"])
        if neck:
            aims = [f"Your honey runs say your bottleneck is {neck['title'].lower()}: {neck['detail']}"] + aims
        self.aims.configure(state="normal")
        self.aims.delete("1.0", "end")
        self.aims.insert("end", f"What to aim for with a {colour.lower()} hive:\n" + "\n".join("•  " + a for a in aims))
        self.aims.configure(state="disabled")

    def show_verdict(self, text, colour_name=None):
        background = getattr(theme, colour_name) if colour_name else theme.CARD_ALT
        self.verdict.configure(text=text, background=background,
                               foreground=theme.INK if colour_name else theme.TEXT)

    def starting_colour(self):
        saved = self.settings.load().get("hive_colour")
        if saved in HIVE_COLOURS:
            return saved
        return leaning((self.sources["hive"] or {}).get("bees") or []) or "Mixed"

    def switch_colour(self, name):
        self.hive_colour = name
        self.settings.save("hive_colour", name)
        self.refresh()

    def rebuild(self):
        for child in self.winfo_children():
            child.destroy()
        self.configure(background=theme.BG)
        self.build()
        self.refresh()

    def destroy(self):
        if self.resize_pending["id"] is not None:
            self.after_cancel(self.resize_pending["id"])
        super().destroy()

    # ---------- hive map ----------

    def bee_at(self, column, row):
        bees = (self.sources["hive"] or {}).get("bees") or []
        return next((b for b in bees if b["slot"] == [column, row]), None)

    def hive_geometry(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        span_x, span_y = 1.5 * (COLUMNS - 1) + 2, math.sqrt(3) * (ROWS + 0.5)
        radius = min((width - 2 * HEX_MARGIN) / span_x, (height - 2 * HEX_MARGIN) / span_y, MAX_HEX_RADIUS)
        radius = max(radius, MIN_HEX_RADIUS)
        left = (width - radius * span_x) / 2 + radius
        top = (height - radius * span_y) / 2
        return radius, left, top

    def hex_centre(self, column, row, geometry):
        radius, left, top = geometry
        x = left + column * radius * 1.5
        y = top + radius * math.sqrt(3) * (row + 0.5 + (0 if column % 2 else 0.5))
        return x, y

    def draw_hive(self):
        canvas = self.canvas
        canvas.delete("all")
        fills = RARITY_FILLS[theme.IS_DARK]
        geometry = self.hive_geometry()
        radius = geometry[0]
        font_size = max(6, round(radius * 0.48))
        for column in range(COLUMNS):
            for row in range(ROWS):
                x, y = self.hex_centre(column, row, geometry)
                bee = self.bee_at(column, row)
                marked = (column, row) in self.highlight
                points = [coord for i in range(6) for coord in
                          (x + radius * 0.94 * math.cos(math.radians(60 * i)), y + radius * 0.94 * math.sin(math.radians(60 * i)))]
                fill = fills[BEES.get(bee["bee"], {}).get("rarity")] if bee else theme.CARD_ALT
                canvas.create_polygon(points, fill=fill, outline=theme.HONEY if marked else theme.BORDER,
                                      width=3 if marked else 1)
                if bee is not None:
                    canvas.create_text(x, y, text=str(bee["level"]), fill=theme.TEXT,
                                       font=("Segoe UI Semibold", font_size))
                elif marked:
                    canvas.create_text(x, y, text="?", fill=theme.HONEY, font=("Segoe UI Semibold", font_size))

    # ---------- advice ----------

    def load(self):
        sources = load_sources()
        honey_history.note_hive(sources["hive"])
        return sources

    def reload(self):
        self.sources = self.load()
        self.refresh()
        self.set_status("Refreshed. " + self.status.cget("text"))

    def on_show(self):
        # The other pages may have scanned or tracked something since this page last looked
        self.sources = self.load()
        self.refresh()

    def refresh(self):
        sources = self.sources
        bees = (sources["hive"] or {}).get("bees") or []
        facts = summary(bees)
        self.stats["bees"].configure(text=f"{facts['count']} / {COLUMNS * ROWS}" if bees else "—")
        self.stats["average"].configure(text=f"{facts['average']:.1f}" if bees else "—")
        self.level_bar.configure(value=facts["average"] or 0)
        rate, _ = honey_history.recent_rate(sources["runs"])
        self.stats["honey"].configure(text=honey_history.short(rate) if rate else "—")
        for name, button in self.colour_buttons.items():
            button.configure(style="ChipOn.TButton" if name == self.hive_colour else "Chip.TButton")
        self.fit_label.configure(text=f"Fit the {self.hive_colour.lower()} build")
        self.stats["fit"].configure(text=f"{fit_count(bees, self.hive_colour)} / {COLUMNS * ROWS}" if bees else "—")
        self.stats["stage"].configure(text=stage_of(bees, self.owned).name if bees else "—")
        self.hive_badge.configure(text=f"{len(bees)} bees" if bees else "")
        swap = self.show_swap_cost(swap_cost.estimate(sources["hive"], self.hive_colour, self.owned, sources["inventory"]))
        self.advice = swap + advise(sources["hive"], sources["inventory"], sources["treats"], self.hive_colour,
                                    self.owned, sources["runs"], honey_history.load_changes())
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.advice):
            self.tree.insert("", "end", iid=str(index), values=(item.priority, item.title),
                             tags=(PRIORITY_TAGS[item.priority],))
        if self.advice:
            self.tree.selection_set("0")
            self.tree.focus("0")
        self.set_status(self.source_note())
        self.show_selected()
        self.show_amulets()

    def source_note(self):
        sources = self.sources
        parts = []
        parts.append(f"Hive from your Bees scan ({sources['hive_when']:%d %b, %H:%M})" if sources["hive"]
                     else "No hive scan yet (Bees page)")
        parts.append(f"inventory from your Crafting scan ({sources['inventory_when']:%d %b, %H:%M})" if sources["inventory"]
                     else "no inventory scan yet (Crafting page)")
        if sources["treats_from"] and not sources["inventory"]:
            parts.append(f"treats from {sources['treats_from']}")
        return ", ".join(parts) + "."

    def show_selected(self):
        chosen = self.tree.selection()
        item = self.advice[int(chosen[0])] if chosen else None
        self.highlight = set(item.slots) if item else set()
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if item:
            self.detail.insert("end", item.title + "\n", "title")
            self.detail.insert("end", item.detail + "\n", "body")
            for line in item.lines:
                self.detail.insert("end", "•  " + line + "\n", "line")
        self.detail.configure(state="disabled")
        self.draw_hive()

    def set_status(self, text):
        self.status.configure(text=text)


