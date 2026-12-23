import math
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

import app_theme as theme
import beequip_icons
import bees_reset as reset
from bee_extras import known_beequip
from bees_icon import make_icon
from scan_banner import ScanBanner
from scan_log import LOG
from app_layout import ScrollArea, auto_wrap, clear_grid, flow, watch_size, width_mode, wrap_row
from app_theme import FONT, FONT_BOLD, FONT_MONO, FONT_SMALL, match_title_bar
from bee_data import (
    BEES, DATA_DIR, HIVE_PATH, MAX_LEVEL, TREAT_NAMES, TREATS_OWNED_PATH, bond_for, bond_to_level, expected_denominator, favourite,
    feeding_plan, known_bee, load_json, save_json, treats_alone,
)
from bee_hive import COLUMNS, ROWS

APP_TITLE = "Hivemind"
PAGE_TITLE = "Bees"
POLL_MS = 100
MAX_HEX_RADIUS = 34
MIN_HEX_RADIUS = 4
HEX_MARGIN = 4
PANEL_MIN_HEIGHT = 300
BODY_MIN_HEIGHT = 380
HUGE_WIDTH = 10 ** 6
SHORT_HEIGHT = 640
SUBTITLE_WIDTH = 640
HEADER_ONE_ROW_WIDTH = 1000
TREAT_CELL_WIDTH = 300
PREVIEW_SHRINK = 1
BEEQUIP_PREVIEW = 160
CRAFTING_INVENTORY = DATA_DIR / "bss_inventory.json"
RARITY_FILLS = {
    True: {"Common": "#6b5a45", "Rare": "#5c6370", "Epic": "#8a6d1a", "Legendary": "#1f6f7a", "Mythic": "#5e3a8f",
           "Event": "#2f7a3a", None: "#4a4f5c"},
    False: {"Common": "#e0cfb5", "Rare": "#dde1e6", "Epic": "#f7dc8a", "Legendary": "#b5ecf2", "Mythic": "#dcc6f5",
            "Event": "#bfe8c3", None: "#e3e3e3"},
}


def short_number(value):
    if value is None:
        return "—"
    for size, suffix in ((1e15, "Q"), (1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= size:
            return f"{value / size:.3g}{suffix}"
    return f"{value:,}"


def bee_needs(bee, target=None):
    level = bee["level"]
    target = min(target or level + 1, MAX_LEVEL)
    if level >= MAX_LEVEL:
        return 0
    if bee["bond"] is None:
        return None
    return bond_to_level(level, bee["bond"], target)


def progress_share(bee):
    if bee["level"] >= MAX_LEVEL:
        return 1.0
    if bee["bond"] is None:
        return None
    return bee["bond"] / expected_denominator(bee["level"])


def crafting_inventory():
    return CRAFTING_INVENTORY if CRAFTING_INVENTORY.exists() else None


class AskWithPicture(tk.Toplevel):
    def __init__(self, parent, title, image, question, initial=""):
        parent = parent.winfo_toplevel()
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(background=theme.CARD)
        self.answer = None
        body = ttk.Frame(self, style="Card.TFrame", padding=20)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=title, style="CardTitle.TLabel").pack(anchor="w")
        self.photo = ImageTk.PhotoImage(image)
        tk.Label(body, image=self.photo, background=theme.CARD_ALT, bd=0, padx=6, pady=6).pack(pady=12)
        ttk.Label(body, text=question, style="Card.TLabel", wraplength=520, justify="left").pack(anchor="w")
        self.entry = ttk.Entry(body, width=40, style="Search.TEntry", font=FONT)
        self.entry.insert(0, initial)
        self.entry.pack(fill="x", pady=(8, 14))
        self.entry.focus_set()
        buttons = ttk.Frame(body, style="Card.TFrame")
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=self.ok).pack(side="right")
        ttk.Button(buttons, text="Skip", style="Ghost.TButton", command=self.skip).pack(side="right", padx=8)
        ttk.Button(buttons, text="Skip the rest", style="Ghost.TButton", command=self.skip_rest).pack(side="left")
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.skip_rest())
        match_title_bar(self)
        self.grab_set()

    def ok(self):
        self.answer = self.entry.get().strip()
        self.destroy()

    def skip(self):
        self.answer = ""
        self.destroy()

    def skip_rest(self):
        self.answer = None
        self.destroy()

    @classmethod
    def ask(cls, parent, title, image, question, initial=""):
        dialog = cls(parent, title, image, question, initial)
        dialog.wait_window()
        return dialog.answer


class BeesPage(tk.Frame):
    def __init__(self, master, shell):
        super().__init__(master, background=theme.BG)
        self.shell = shell
        self.settings = theme.Section("bees")
        self.hive = load_json(HIVE_PATH, {"scanned": None, "bees": []})
        self.owned = load_json(TREATS_OWNED_PATH, {})
        self.targets = {}
        self.selected = None
        self.log_queue = queue.Queue()
        self.scan_result = None
        self.scanning = False
        self.photos_ready = False
        self.build()
        self.refresh()
        self.resize_pending = watch_size(self, self.relayout)
        self.banner = ScanBanner(self)
        self.poll_id = self.after(POLL_MS, self.poll_log)

    # ---------- layout ----------

    def build(self):
        self.build_status_bar()
        self.one_row = False
        self.scroll_area = ScrollArea(self, theme.BG)
        self.outer = ttk.Frame(self.scroll_area.inner, style="App.TFrame")
        self.outer.pack(fill="both", expand=True)
        self.outer.columnconfigure(0, weight=1)
        self.outer.rowconfigure(2, weight=1)
        self.build_header(self.outer).grid(row=0, column=0, sticky="ew")
        self.stats_row = self.build_stats(self.outer)
        self.body = ttk.Frame(self.outer, style="App.TFrame")
        self.body.grid(row=2, column=0, sticky="nsew")
        self.panels = [self.build_hive(self.body), self.build_tabs(self.body)]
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

        hive, tabs = self.panels
        clear_grid(self.body)
        if mode == "narrow":
            hive.grid(row=0, column=0, sticky="nsew")
            tabs.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
            self.body.rowconfigure(0, weight=2, uniform="rows")
            self.body.rowconfigure(1, weight=3, uniform="rows")
            self.body.columnconfigure(0, weight=1)
        else:
            hive.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
            tabs.grid(row=0, column=1, sticky="nsew")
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
        self.subtitle = ttk.Label(titles, text="Bee levels, bond and the treats to level them up — read straight from your hive",
                                  style="Subtitle.TLabel")
        self.header_actions = ttk.Frame(header, style="App.TFrame")
        ttk.Button(self.header_actions, text="Reset", style="Ghost.TButton", command=self.reset).pack(side="left", padx=(0, 10))
        self.scan_button = ttk.Button(self.header_actions, text="⟳  Scan Hive", style="Accent.TButton", command=self.start_scan,
                                      state="disabled" if self.scanning else "normal")
        self.scan_button.pack(side="left")
        self.wrap_header = wrap_row(self.header_actions, self.header_actions.winfo_children(), "App.TFrame",
                                    limit=self.header_room)
        return header

    def build_stats(self, parent):
        row = ttk.Frame(parent, style="App.TFrame")
        self.stats, self.stat_cards = {}, []
        for key, name in (("bees", "Bees read"), ("average", "Average level"), ("lowest", "Lowest level"),
                          ("all_up", "Bond to level every bee once"), ("scan", "Last scan")):
            card = self.card(row, padding=(16, 12))
            self.stat_cards.append(card)
            value = ttk.Label(card, text="—", style="StatValue.TLabel")
            value.pack(anchor="w")
            ttk.Label(card, text=name, style="StatName.TLabel").pack(anchor="w")
            self.stats[key] = value
            if key == "average":
                self.level_bar = ttk.Progressbar(card, style="Honey.Horizontal.TProgressbar", maximum=MAX_LEVEL)
                self.level_bar.pack(fill="x", pady=(6, 0))
        return row

    def build_hive(self, parent):
        card = self.card(parent)
        top = ttk.Frame(card, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="Your hive", style="CardTitle.TLabel").pack(side="left")
        self.hive_count = ttk.Label(top, text="", style="Badge.TLabel")
        self.hive_count.pack(side="right")
        hint = ttk.Label(card, text="Click a bee to plan its next levels; double-click to mark it gifted (★) or not. "
                                    "The bar under each number is its bond progress.",
                         style="Hint.TLabel", justify="center", anchor="center")
        hint.pack(side="bottom", fill="x", pady=(6, 0))
        auto_wrap(hint)
        self.canvas = tk.Canvas(card, width=1, height=1, background=theme.CARD, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, pady=(12, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw_hive())
        return card

    def build_tabs(self, parent):
        card = self.card(parent, padding=(8, 8, 8, 8))
        self.tabs = ttk.Notebook(card, takefocus=False)
        self.tabs.pack(fill="both", expand=True)
        self.bees_tab = self.make_tab("Bees")
        self.level_tab = self.build_level_tab()
        self.treats_tab = self.build_treats_tab()
        log_frame = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(log_frame, text="Scan Log")
        self.after_idle(lambda: self.remember_tab(self.settings.load, self.settings.save))
        self.log = tk.Text(log_frame, wrap="word", font=FONT_MONO, state="disabled", background=theme.CARD_ALT, height=8,
                           foreground=theme.TEXT, insertbackground=theme.TEXT, bd=0, highlightthickness=0, padx=12, pady=10)
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("header", foreground=theme.HONEY, font=("Cascadia Mono", 9, "bold"))
        self.log_tab = log_frame
        return card

    def remember_tab(self, load, save):
        saved = load().get("tab")
        names = [self.tabs.tab(tab, "text") for tab in self.tabs.tabs()]
        if saved in names and saved != "Scan Log":
            self.tabs.select(names.index(saved))

        def changed(event):
            name = self.tabs.tab(self.tabs.select(), "text")
            if name != "Scan Log":
                save("tab", name)

        self.tabs.bind("<<NotebookTabChanged>>", changed, add="+")

    def make_tab(self, title):
        frame = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(frame, text=title)
        note = ttk.Label(frame, style="Hint.TLabel", justify="left")
        note.pack(fill="x", pady=(0, 8))
        auto_wrap(note)
        holder = ttk.Frame(frame, style="Card.TFrame")
        holder.pack(fill="both", expand=True)
        return {"frame": frame, "note": note, "holder": holder, "tree": None}

    def build_level_tab(self):
        frame = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(frame, text="Level Up")
        head = ttk.Frame(frame, style="Card.TFrame")
        head.pack(fill="x")
        target = ttk.Frame(head, style="Card.TFrame")
        target.pack(side="right", anchor="n")
        self.level_title = ttk.Label(head, text="", style="CardTitle.TLabel", justify="left")
        self.level_title.pack(side="left", fill="x", expand=True)
        auto_wrap(self.level_title)
        ttk.Label(target, text="Target level", style="Card.TLabel").pack(side="left", padx=(0, 6))
        self.target = tk.StringVar()
        self.target_box = ttk.Spinbox(target, from_=2, to=MAX_LEVEL, width=5, textvariable=self.target, font=FONT,
                                      command=self.target_changed)
        self.target_box.pack(side="left")
        self.target_box.bind("<Return>", lambda e: self.target_changed())
        self.target_box.bind("<FocusOut>", lambda e: self.target_changed())
        self.level_note = ttk.Label(frame, text="", style="Hint.TLabel", justify="left")
        self.level_note.pack(fill="x", pady=(8, 8))
        auto_wrap(self.level_note)
        self.level_holder = ttk.Frame(frame, style="Card.TFrame")
        self.level_holder.pack(fill="both", expand=True)
        self.level_tree = None
        return frame

    def build_treats_tab(self):
        frame = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(frame, text="Your Treats")
        intro = ttk.Label(frame, text="How many of each treat you have. The Level Up plan uses these. "
                                      "Type amounts in, or pull them from your latest Crafting scan.",
                          style="Hint.TLabel", justify="left")
        intro.pack(fill="x", pady=(0, 10))
        auto_wrap(intro)
        outro = ttk.Label(frame, text="Favourite fruit gives double bond. Star Treats are left out of plans — save those for gifting.",
                          style="Hint.TLabel", justify="left")
        outro.pack(side="bottom", fill="x", pady=(12, 0))
        auto_wrap(outro)
        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.pack(side="bottom", fill="x", pady=(14, 0))
        ttk.Button(buttons, text="Use Crafting scan", style="Small.TButton", command=self.import_treats).pack(side="left")
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=self.save_treats).pack(side="right")
        grid = ttk.Frame(frame, style="Card.TFrame")
        grid.pack(fill="x")
        self.treat_vars, cells = {}, []
        for name in TREAT_NAMES:
            cell = ttk.Frame(grid, style="Card.TFrame", padding=(0, 4, 18, 4))
            cells.append(cell)
            ttk.Label(cell, text=name, style="Card.TLabel", width=20).pack(side="left")
            var = tk.StringVar(value=str(self.owned.get(name, 0)))
            entry = ttk.Entry(cell, textvariable=var, width=10, style="Search.TEntry", font=FONT, justify="right")
            entry.pack(side="left")
            entry.bind("<FocusOut>", lambda e: self.save_treats())
            entry.bind("<Return>", lambda e: self.save_treats())
            ttk.Label(cell, text=f"{bond_for(None, name):,} bond", style="Hint.TLabel").pack(side="left", padx=8)
            self.treat_vars[name] = var
        treat_layout = {"per_row": None}

        def reflow_treats(event):
            per_row = max(1, min(3, event.width // TREAT_CELL_WIDTH))
            if per_row != treat_layout["per_row"]:
                treat_layout["per_row"] = per_row
                flow(grid, cells, per_row, 0)

        grid.bind("<Configure>", reflow_treats)
        flow(grid, cells, 3, 0)
        return frame

    def build_status_bar(self):
        bar = tk.Frame(self, background=theme.CARD, bd=0)
        bar.pack(fill="x", side="bottom")
        self.status = ttk.Label(bar, text="Open Bee Swarm Simulator, then press Scan Hive -- it resets you back to your hive. Esc stops a scan.",
                                style="Status.TLabel")
        self.status.pack(side="left")
        self.busy = ttk.Progressbar(bar, style="Honey.Horizontal.TProgressbar", mode="indeterminate", length=180)

    def make_tree(self, parent, columns, widths, anchors=None):
        frame = ttk.Frame(parent, style="Card.TFrame")
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse", height=5)
        anchors = anchors or ["w"] * len(columns)
        for col, width, anchor in zip(columns, widths, anchors):
            tree.heading(col, text=col, anchor=anchor)
            tree.column(col, width=width, minwidth=40, stretch=True, anchor=anchor)
        tree.tag_configure("odd", background=theme.ROW_ALT)
        tree.tag_configure("done", foreground=theme.GREEN)
        tree.tag_configure("warn", foreground=theme.ORANGE)
        tree.tag_configure("muted", foreground=theme.MUTED)
        tree.tag_configure("item", font=FONT_BOLD, foreground=theme.HONEY)
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return tree

    def destroy(self):
        self.after_cancel(self.poll_id)
        if self.resize_pending["id"] is not None:
            self.after_cancel(self.resize_pending["id"])
        super().destroy()

    def rebuild(self):
        for child in self.winfo_children():
            child.destroy()
        self.configure(background=theme.BG)
        self.build()
        self.refresh()

    # ---------- hive map ----------

    def bee_at(self, column, row):
        return next((b for b in self.hive["bees"] if b["slot"] == [column, row]), None)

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
        bar_top, bar_height = radius * 0.37, max(2, radius * 0.11)
        for column in range(COLUMNS):
            for row in range(ROWS):
                x, y = self.hex_centre(column, row, geometry)
                bee = self.bee_at(column, row)
                points = [coord for i in range(6) for coord in
                          (x + radius * 0.94 * math.cos(math.radians(60 * i)), y + radius * 0.94 * math.sin(math.radians(60 * i)))]
                selected = bee is not None and bee is self.selected
                fill = fills[BEES.get(bee["bee"], {}).get("rarity")] if bee else theme.CARD_ALT
                tag = f"slot_{column}_{row}"
                canvas.create_polygon(points, fill=fill, outline=theme.HONEY if selected else theme.BORDER,
                                      width=3 if selected else 1, tags=(tag,))
                if bee is None:
                    continue
                maxed = bee["level"] >= MAX_LEVEL
                canvas.create_text(x, y - radius * 0.15, text=str(bee["level"]), fill=theme.GREEN if maxed else theme.TEXT,
                                   font=("Segoe UI Semibold", font_size), tags=(tag,))
                if bee.get("gifted"):
                    canvas.create_text(x, y - radius * 0.62, text="★", fill=theme.HONEY,
                                       font=("Segoe UI Symbol", max(5, round(font_size * 0.7))), tags=(tag,))
                share = progress_share(bee)
                left, right = x - radius * 0.5, x + radius * 0.5
                canvas.create_rectangle(left, y + bar_top, right, y + bar_top + bar_height, fill=theme.CARD, outline="",
                                        tags=(tag,))
                if share is not None:
                    canvas.create_rectangle(left, y + bar_top, left + (right - left) * min(share, 1), y + bar_top + bar_height,
                                            fill=theme.HONEY, outline="", tags=(tag,))
                canvas.tag_bind(tag, "<Button-1>", lambda e, b=bee: self.select_bee(b))
                canvas.tag_bind(tag, "<Double-Button-1>", lambda e, b=bee: self.set_gifted(b, not b.get("gifted")))
                canvas.tag_bind(tag, "<Enter>", lambda e: self.canvas.configure(cursor="hand2"))
                canvas.tag_bind(tag, "<Leave>", lambda e: self.canvas.configure(cursor=""))

    def select_bee(self, bee):
        self.selected = bee
        self.draw_hive()
        self.show_level_up()
        self.tabs.select(self.level_tab)

    # ---------- tables ----------

    def show_bees(self):
        tab = self.bees_tab
        if tab["tree"] is not None:
            tab["tree"].master.destroy()
            tab["tree"] = None
        bees = self.hive["bees"]
        if not bees:
            tab["note"].configure(text="No scan yet. Open Bee Swarm Simulator and press Scan Hive.")
            return
        tab["note"].configure(text="Every bee the scan read, lowest level first. Double-click a bee to plan its level up. "
                                   "The scan can't see which bees are gifted, so pick a bee and press G (or the button) "
                                   "to mark it; it's remembered on your next scan. Slot = column-row from the top left.")
        if "gift_bar" not in tab:
            tab["gift_bar"] = ttk.Frame(tab["frame"], style="Card.TFrame")
            tab["gift_bar"].pack(fill="x", pady=(0, 8), before=tab["holder"])
            tab["gift_button"] = ttk.Button(tab["gift_bar"], text="★  Mark gifted / not gifted", style="Small.TButton")
            tab["gift_button"].pack(side="left")
            tab["gift_count"] = ttk.Label(tab["gift_bar"], style="Hint.TLabel")
            tab["gift_count"].pack(side="left", padx=12)
        tree = self.make_tree(tab["holder"], ("Slot", "Bee", "Gifted", "Level", "Bond", "Next level at", "Still needed",
                                              "Progress", "Mutation", "Beequip", "Favourite"),
                              (60, 150, 60, 60, 110, 110, 110, 80, 140, 130, 110),
                              anchors=("w", "w", "center", "e", "e", "e", "e", "e", "w", "w", "w"))
        tab["gift_button"].configure(command=lambda: self.toggle_gifted(tree))
        gifted = [b for b in bees if b.get("gifted")]
        tab["gift_count"].configure(text=f"{len(gifted)} gifted bees, {len({b['bee'] for b in gifted})} gifted types")
        tab["tree"] = tree
        order = sorted(bees, key=lambda b: (b["level"], -(progress_share(b) or 0)))
        for i, bee in enumerate(order):
            share = progress_share(bee)
            maxed = bee["level"] >= MAX_LEVEL
            tags = ["odd"] if i % 2 else []
            tags += ["done"] if maxed else (["warn"] if bee["bond"] is None else [])
            needed = bee_needs(bee)
            tree.insert("", "end", iid=str(bees.index(bee)), tags=tags, values=(
                f"{bee['slot'][0] + 1}-{bee['slot'][1] + 1}", bee["bee"], "★" if bee.get("gifted") else "", bee["level"],
                "max" if maxed else (f"{bee['bond']:,}" if bee["bond"] is not None else "unread"),
                "—" if maxed else f"{expected_denominator(bee['level']):,}",
                "—" if maxed else (f"{needed:,}" if needed is not None else "?"),
                "" if share is None else f"{share:.1%}", bee.get("mutation") or "", bee.get("beequip") or "",
                favourite(bee["bee"]) or "none"))
        tree.bind("<Double-1>", lambda e: self.pick_from_table(tree))
        tree.bind("<Return>", lambda e: self.pick_from_table(tree))
        tree.bind("<KeyPress-g>", lambda e: self.toggle_gifted(tree))

    def pick_from_table(self, tree):
        picked = tree.selection()
        if picked:
            self.select_bee(self.hive["bees"][int(picked[0])])

    def target_for(self, bee):
        return self.targets.get(tuple(bee["slot"]), min(bee["level"] + 1, MAX_LEVEL))

    def target_changed(self):
        if self.selected is None:
            return
        try:
            value = int(self.target.get())
        except ValueError:
            return
        value = max(self.selected["level"] + 1, min(value, MAX_LEVEL))
        self.targets[tuple(self.selected["slot"])] = value
        self.show_level_up()

    def show_level_up(self):
        if self.level_tree is not None:
            self.level_tree.master.destroy()
            self.level_tree = None
        bee = self.selected
        if bee is None:
            self.level_title.configure(text="No bee chosen")
            self.level_note.configure(text="Click a bee on the hive map (or double-click one in the Bees tab).")
            self.target.set("")
            return
        name, level = bee["bee"], bee["level"]
        slot = f"slot {bee['slot'][0] + 1}-{bee['slot'][1] + 1}"
        self.level_title.configure(text=f"{name}  ·  Level {level}  ·  {slot}")
        if level >= MAX_LEVEL:
            self.target.set("")
            self.level_note.configure(text="This bee is already level 25, the highest level there is.")
            return
        target = self.target_for(bee)
        self.target.set(str(target))
        needed = bee_needs(bee, target)
        if needed is None:
            self.level_note.configure(text="The scan couldn't read this bee's bond. Scan again, or check the bee in game.")
            return
        plan, short = feeding_plan(name, needed, self.owned)
        fav = favourite(name)
        lines = [f"Bond needed to reach level {target}: {needed:,}  ({short_number(needed)})."]
        lines.append(f"Favourite treat: {fav} (double bond)." if fav else "Event bees have no favourite treat.")
        lines.append("Your treats cover it." if short == 0 and plan else
                     f"Your treats leave {short:,} bond still to find." if plan else "You haven't entered any treats yet (Your Treats tab).")
        self.level_note.configure(text="  ".join(lines))

        tree = self.make_tree(self.level_holder, ("Treat", "Bond each", "Feed from yours", "Bond from these", "You have", "Needed alone"),
                              (170, 90, 130, 130, 110, 120), anchors=("w", "e", "e", "e", "e", "e"))
        self.level_tree = tree
        used = {treat: (count, bond) for treat, count, bond in plan}
        alone = treats_alone(name, needed)
        ordered = [t for t, _, _ in plan] + [t for t in TREAT_NAMES if t not in used]
        for i, treat in enumerate(ordered):
            count, bond = used.get(treat, (0, 0))
            tags = ["odd"] if i % 2 else []
            tags += ["item"] if count else (["muted"] if not self.owned.get(treat) else [])
            label = f"{treat}  ★" if treat == fav else treat
            tree.insert("", "end", tags=tags, values=(label, f"{bond_for(name, treat):,}", f"{count:,}" if count else "",
                                                       f"{bond:,}" if bond else "", f"{self.owned.get(treat, 0):,}",
                                                       f"{alone[treat]:,}"))

    def refresh(self):
        bees = self.hive["bees"]
        levels = [b["level"] for b in bees]
        self.stats["bees"].configure(text=f"{len(bees)} / {COLUMNS * ROWS}" if bees else "—")
        self.stats["average"].configure(text=f"{sum(levels) / len(levels):.1f}" if levels else "—")
        self.level_bar.configure(value=sum(levels) / len(levels) if levels else 0)
        self.stats["lowest"].configure(text=str(min(levels)) if levels else "—")
        needs = [bee_needs(b) for b in bees]
        total = sum(n for n in needs if n)
        self.stats["all_up"].configure(text=(short_number(total) + ("+" if None in needs else "")) if bees else "—")
        scanned = self.hive.get("scanned")
        self.stats["scan"].configure(text=datetime.fromisoformat(scanned).strftime("%d %b, %H:%M") if scanned else "Never")
        self.hive_count.configure(text=f"{len(bees)} bees")
        if self.selected is not None and self.selected not in bees:
            self.selected = None
        self.draw_hive()
        self.show_bees()
        self.show_level_up()

    # ---------- treats ----------

    def save_treats(self):
        owned = {}
        for name, var in self.treat_vars.items():
            text = var.get().replace(",", "").strip() or "0"
            if not text.isdigit():
                messagebox.showinfo(APP_TITLE, f"{name}: numbers only, please.")
                return
            owned[name] = int(text)
        self.owned = owned
        save_json(TREATS_OWNED_PATH, owned)
        self.show_level_up()
        self.set_status("Treats saved.")

    def import_treats(self):
        path = crafting_inventory()
        if path is None:
            messagebox.showinfo(APP_TITLE, "There's no inventory scan yet. Scan your inventory on the Crafting page "
                                           "first, or type the amounts in.")
            return
        inventory = load_json(path, {})
        found = {name: inventory[name] for name in TREAT_NAMES if name in inventory}
        for name, amount in found.items():
            self.treat_vars[name].set(str(amount))
        self.save_treats()
        when = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d %b, %H:%M")
        self.set_status(f"Pulled {len(found)} treat amounts from the Crafting scan of {when}.")

    # ---------- scanning ----------

    def set_status(self, text, busy=False):
        self.status.configure(text=text)
        if busy:
            self.busy.pack(side="right", padx=12)
            self.busy.start(12)
        else:
            self.busy.stop()
            self.busy.pack_forget()

    def poll_log(self):
        chunks = []
        while not self.log_queue.empty():
            chunks.append(self.log_queue.get())
        if chunks:
            self.log.configure(state="normal")
            for line in "".join(chunks).splitlines(keepends=True):
                self.log.insert("end", line, ("header",) if line.startswith("=====") else ())
            self.log.see("end")
            self.log.configure(state="disabled")
        if self.photos_ready:
            self.photos_ready = False
            self.photos_taken()
        if self.scan_result is not None:
            result, self.scan_result = self.scan_result, None
            self.finish_scan(result)
        self.poll_id = self.after(POLL_MS, self.poll_log)

    def start_scan(self):
        if not self.shell.begin_scan(self):
            return
        self.scanning = True
        self.scan_button.configure(state="disabled")
        self.set_status("Scanning — hands off the mouse and keyboard. Press Esc to stop.", busy=True)
        self.banner.show()
        self.tabs.select(self.log_tab)
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        threading.Thread(target=self.scan_worker, daemon=True).start()

    def scan_worker(self):
        from bss_abort import ScanStopped
        from bee_ocr import OcrUnavailable
        from bee_scan import run_scan

        LOG.route_to(self.log_queue)
        try:
            self.scan_result = ("ok", run_scan(self.mark_photos_ready))
        except ScanStopped:
            self.scan_result = ("stopped", None)
        except SystemExit as stop:
            self.scan_result = ("error", str(stop.code))
        except OcrUnavailable as problem:
            self.scan_result = ("error", str(problem))
        except Exception as problem:
            self.scan_result = ("error", f"{type(problem).__name__}: {problem}")
        finally:
            LOG.route_to(None)

    def mark_photos_ready(self):
        self.photos_ready = True

    def photos_taken(self):
        self.banner.hide()
        self.set_status("Photos taken — the game is yours again. Reading them in the background…", busy=True)
        self.shell.photos_taken(self)

    def finish_scan(self, result):
        kind, payload = result
        self.banner.hide()
        self.scanning = False
        self.scan_button.configure(state="normal")
        if kind == "stopped":
            self.shell.bring_to_front()
            self.set_status("Scan stopped (Esc). Nothing from it was saved.")
            self.shell.end_scan(self, False)
            return
        if kind == "error":
            self.shell.bring_to_front()
            self.set_status("The scan couldn't finish.")
            messagebox.showwarning(APP_TITLE, payload)
            self.shell.end_scan(self, False)
            return
        hive, unread, unknown_icons = payload
        if unread or unknown_icons:
            self.shell.bring_to_front()
        self.hive = hive
        if unread:
            self.fix_unread(unread)
        if unknown_icons:
            self.name_beequips(unknown_icons)
        if unread or unknown_icons:
            save_json(HIVE_PATH, self.hive)
        self.selected = None
        self.refresh()
        self.tabs.select(self.bees_tab["frame"])
        self.set_status(f"Scan finished — read {len(hive['bees'])} bees.")
        self.shell.end_scan(self, True)

    def name_beequips(self, unknown_icons):
        for info, icon in unknown_icons:
            name = beequip_icons.match(icon)
            if name is None:
                scale = max(1, BEEQUIP_PREVIEW // max(icon.width, 1))
                answer = AskWithPicture.ask(self, "Which beequip is this?", icon.resize((icon.width * scale, icon.height * scale)),
                                            f"The {info['bee']} in slot {info['slot'][0] + 1}-{info['slot'][1] + 1} has a "
                                            "beequip the app hasn't seen yet. Type its name once (e.g. Kazoo) and it'll "
                                            "recognise it from now on.")
                if answer is None:
                    return
                if not answer:
                    continue
                name = known_beequip(answer) or answer.strip().title()
                beequip_icons.learn(icon, name)
            info["beequip"] = name

    def set_gifted(self, bee, gifted):
        bee["gifted"] = gifted
        save_json(HIVE_PATH, self.hive)
        self.refresh()
        self.set_status(f"{bee['bee']} in slot {bee['slot'][0] + 1}-{bee['slot'][1] + 1} marked "
                        f"{'gifted' if gifted else 'not gifted'}.")

    def toggle_gifted(self, tree):
        picked = tree.selection()
        if not picked:
            self.set_status("Pick a bee in the list first, then mark it gifted.")
            return
        bee = self.hive["bees"][int(picked[0])]
        bee["gifted"] = not bee.get("gifted")
        save_json(HIVE_PATH, self.hive)
        self.refresh()
        tree = self.bees_tab["tree"]
        if tree is not None and tree.exists(picked[0]):
            tree.selection_set(picked[0])
            tree.see(picked[0])
        self.set_status(f"{bee['bee']} in slot {bee['slot'][0] + 1}-{bee['slot'][1] + 1} marked "
                        f"{'gifted' if bee['gifted'] else 'not gifted'}.")

    def fix_unread(self, unread):
        for info, picture in unread:
            picture = picture.resize((picture.width // PREVIEW_SHRINK, picture.height // PREVIEW_SHRINK))
            if not info["known"]:
                answer = AskWithPicture.ask(self, "Which bee is this?", picture,
                                            "The scan couldn't match this bee's name. Type its name (e.g. Buoyant).",
                                            info["bee"])
                if answer is None:
                    return
                match = known_bee(answer) if answer else None
                if match:
                    info["bee"], info["known"] = match, True
            if info["bond"] is None and info["level"] < MAX_LEVEL:
                while True:
                    answer = AskWithPicture.ask(self, "Bond couldn't be read", picture,
                                                f"{info['bee']} (Lvl {info['level']}): type the bond number before the slash "
                                                f"(the part out of {expected_denominator(info['level']):,}).")
                    if answer is None:
                        return
                    digits = answer.split("/")[0].replace(",", "").strip()
                    if not answer or digits.isdigit():
                        break
                    messagebox.showinfo(APP_TITLE, "Digits only, please.")
                if answer:
                    info["bond"] = int(digits)

    # ---------- reset ----------

    def reset(self):
        found = reset.player_data()
        if not found:
            messagebox.showinfo(APP_TITLE, "Nothing to reset — this is already brand new.")
            return
        listing = "\n".join(str(p.relative_to(reset.HERE)) for p in found)
        if messagebox.askyesno(APP_TITLE, "Delete your scanned hive, treat amounts, settings and scan screenshots?\n\n" + listing):
            for path in found:
                reset.remove(path)
            self.hive = {"scanned": None, "bees": []}
            self.owned = {}
            self.targets = {}
            for var in self.treat_vars.values():
                var.set("0")
            self.refresh()
            self.set_status("Reset done.")


