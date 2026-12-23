import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from PIL import Image, ImageGrab, ImageTk

import app_theme as theme
import buff_hover
import buffs
import honey_tracker as tracker
import quests
from farming_icon import make_icon
from app_layout import ScrollArea, auto_wrap, clear_grid, flow, watch_size, width_mode, wrap_row
from app_theme import FONT
from bss_honey import learn_honey_digits, locate_honey_number
from scan_banner import ScanBanner

APP_TITLE = "Hivemind"
PAGE_TITLE = "Farming"
ROBLOX_TITLE = "Roblox"
BUFF_ICON_SIZE = 38
BUFF_BANNER = "READING BUFFS  —  HANDS OFF THE MOUSE  ·  Esc stops"
FOCUS_SECONDS = 0.5
PANEL_MIN_HEIGHT = 300
BODY_MIN_HEIGHT = 380
HUGE_WIDTH = 10 ** 6
SHORT_HEIGHT = 560
SUBTITLE_WIDTH = 640
HEADER_ONE_ROW_WIDTH = 900
TICK_MS = 1000
CHART_PAD = 36
TEACH_SHRINK_WIDTH = 360


class FarmingPage(tk.Frame):
    def __init__(self, master, shell):
        super().__init__(master, background=theme.BG)
        self.shell = shell
        self.settings = theme.Section("farming")
        saved_mode = self.settings.load().get("mode")
        self.mode = saved_mode if saved_mode in tracker.MODES else "quarter"
        self.session = None
        self.reading = False
        self.last_sample = 0
        self.last_result = None
        self.failed_shot = None
        self.buff_list = []
        self.buff_read_at = None
        self.buff_result = None
        self.quest_result = None
        self.quest_log = None
        self.buff_reading = False
        self.photos_ready = False
        self.banner = ScanBanner(self)
        self.status_text = "Pick how long to track, then press Start. Keep the game on screen; you can keep playing."
        self.build()
        self.refresh()
        self.resize_pending = watch_size(self, self.relayout)
        self.tick_id = self.after(TICK_MS, self.tick)

    # ---------- layout ----------

    def build(self):
        bar = tk.Frame(self, background=theme.CARD, bd=0)
        bar.pack(fill="x", side="bottom")
        self.status = ttk.Label(bar, text=self.status_text, style="Status.TLabel")
        self.status.pack(side="left", fill="x", expand=True)
        auto_wrap(self.status, margin=24)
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
        self.panels = [self.build_controls(self.body), self.build_results(self.body)]
        self.layout_key = None
        self.after_idle(self.relayout)

    def relayout(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width <= 1:
            width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        mode = width_mode(width)
        per_row = 5 if width >= 900 else 3 if width >= 600 else 2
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
        controls, results = self.panels
        clear_grid(self.body)
        if mode == "narrow":
            controls.grid(row=0, column=0, sticky="nsew")
            results.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
            self.body.rowconfigure(1, weight=1)
            self.body.columnconfigure(0, weight=1)
        else:
            controls.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
            results.grid(row=0, column=1, sticky="nsew")
            self.body.columnconfigure(0, weight=2, uniform="panels")
            self.body.columnconfigure(1, weight=5, uniform="panels")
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
        self.subtitle = ttk.Label(titles, text="How much honey you make, read from the game while you play",
                                  style="Subtitle.TLabel")
        self.header_actions = ttk.Frame(header, style="App.TFrame")
        self.wrap_header = wrap_row(self.header_actions, self.header_actions.winfo_children(), "App.TFrame",
                                    limit=self.header_room)
        return header

    def build_stats(self, parent):
        row = ttk.Frame(parent, style="App.TFrame")
        self.stats, self.stat_names, self.stat_cards = {}, {}, []
        for key, name in (("now", "Honey now"), ("made", "Made this run"), ("rate", "Honey per hour"),
                          ("clock", "Time"), ("bottleneck", "Bottleneck")):
            card = self.card(row, padding=(16, 12))
            self.stat_cards.append(card)
            value = ttk.Label(card, text="—", style="StatValue.TLabel")
            value.pack(anchor="w")
            label = ttk.Label(card, text=name, style="StatName.TLabel")
            label.pack(anchor="w")
            self.stats[key], self.stat_names[key] = value, label
        return row

    def build_controls(self, parent):
        card = self.card(parent)
        ttk.Label(card, text="Track your honey", style="CardTitle.TLabel").pack(anchor="w")
        intro = ttk.Label(card, style="Hint.TLabel", justify="left",
                          text="Reads the honey counter at the top of the game every "
                               f"{tracker.SAMPLE_SECONDS} seconds. It never touches your mouse or keyboard, so keep "
                               "playing as normal. Honey made is your honey now minus your honey at the start.")
        intro.pack(fill="x", pady=(6, 10))
        auto_wrap(intro)
        modes = ttk.Frame(card, style="Card.TFrame")
        modes.pack(fill="x")
        self.mode_buttons = {}
        for key, info in tracker.MODES.items():
            button = ttk.Button(modes, text=info["label"], command=lambda k=key: self.pick_mode(k))
            self.mode_buttons[key] = button
        wrap_row(modes, list(self.mode_buttons.values()), "Card.TFrame")
        self.mode_note = ttk.Label(card, style="Hint.TLabel", justify="left")
        self.mode_note.pack(fill="x", pady=(8, 10))
        auto_wrap(self.mode_note)
        self.start_button = ttk.Button(card, text="▶  Start", style="Accent.TButton", command=self.start_or_stop)
        self.start_button.pack(anchor="w")
        self.progress = ttk.Progressbar(card, style="Honey.Horizontal.TProgressbar", maximum=1)
        self.progress.pack(fill="x", pady=(12, 0))
        self.teach = ttk.Frame(card, style="Card.TFrame")
        return card

    def build_results(self, parent):
        outer = self.card(parent, padding=(8, 8, 8, 8))
        self.tabs = ttk.Notebook(outer, takefocus=False)
        self.tabs.pack(fill="both", expand=True)
        card = ttk.Frame(self.tabs, style="Card.TFrame", padding=10)
        self.tabs.add(card, text="Honey")
        self.tabs.add(self.build_quests(self.tabs), text="Quests")
        self.tabs.add(self.build_buffs(self.tabs), text="Buffs")
        saved_tab = self.settings.load().get("tab")
        names = [self.tabs.tab(t, "text") for t in self.tabs.tabs()]
        if saved_tab in names:
            self.tabs.select(names.index(saved_tab))
        self.tabs.bind("<<NotebookTabChanged>>",
                       lambda e: self.settings.save("tab", self.tabs.tab(self.tabs.select(), "text")))
        card.rowconfigure(1, weight=3)
        card.rowconfigure(3, weight=2)
        card.columnconfigure(0, weight=1)
        ttk.Label(card, text="This run", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.chart = tk.Canvas(card, height=160, background=theme.CARD_ALT, highlightthickness=0, bd=0)
        self.chart.grid(row=1, column=0, sticky="nsew", pady=(8, 12))
        self.chart.bind("<Configure>", lambda e: self.draw_chart())
        ttk.Label(card, text="Past runs", style="CardTitle.TLabel").grid(row=2, column=0, sticky="w")
        holder = ttk.Frame(card, style="Card.TFrame")
        holder.grid(row=3, column=0, sticky="nsew", pady=(8, 0))
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        columns = ("When", "Length", "Made", "Per hour", "Bottleneck")
        self.history = ttk.Treeview(holder, columns=columns, show="headings", selectmode="none", height=5)
        for column, width in zip(columns, (140, 100, 100, 100, 150)):
            self.history.heading(column, text=column, anchor="w")
            self.history.column(column, width=width, minwidth=60, stretch=True)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.history.yview)
        self.history.configure(yscrollcommand=scroll.set)
        self.history.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        return outer

    def build_quests(self, parent):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        intro = ttk.Label(frame, style="Hint.TLabel", justify="left",
                          text="Read from game opens your quest log and scrolls through it like the inventory scan "
                               "(hands off the mouse; Esc stops it). Every quest is listed in the game's order with its "
                               "goals under it, and the fields on the right finish the most open goals at once. You can "
                               "also take a screenshot with Win+Shift+S and press Paste screenshot.")
        intro.grid(row=0, column=0, sticky="ew")
        auto_wrap(intro)
        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.grid(row=1, column=0, sticky="ew", pady=10)
        read = ttk.Button(buttons, text="Read from game", style="Accent.TButton", command=self.start_quest_scan)
        paste = ttk.Button(buttons, text="Paste screenshot", style="Small.TButton",
                           command=lambda: self.paste(self.read_quests))
        wrap_row(buttons, [read, paste], "Card.TFrame")
        self.quest_pick = ttk.Label(frame, text="", style="CardTitle.TLabel", justify="left")
        self.quest_pick.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        auto_wrap(self.quest_pick)
        holder = ttk.Frame(frame, style="Card.TFrame")
        holder.grid(row=3, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=3, uniform="quests")
        holder.columnconfigure(2, weight=1, uniform="quests")
        self.quest_tree = ttk.Treeview(holder, show="tree headings", selectmode="none", height=5, columns=())
        self.quest_tree.heading("#0", text="Quests, in the order the game lists them", anchor="w")
        self.quest_tree.column("#0", width=320, minwidth=160, stretch=True)
        self.quest_tree.tag_configure("title", font=theme.FONT_BOLD, foreground=theme.HONEY)
        self.quest_tree.tag_configure("done", foreground=theme.MUTED)
        self.quest_tree.tag_configure("field", foreground=theme.GREEN)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.quest_tree.yview)
        self.quest_tree.configure(yscrollcommand=scroll.set)
        self.quest_tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.field_tree = ttk.Treeview(holder, columns=("Field", "Goals"), show="headings", selectmode="none", height=5)
        self.field_tree.heading("Field", text="Best fields", anchor="w")
        self.field_tree.heading("Goals", text="Goals", anchor="e")
        self.field_tree.column("Field", width=150, minwidth=100, stretch=True)
        self.field_tree.column("Goals", width=56, minwidth=48, stretch=False, anchor="e")
        self.field_tree.tag_configure("best", font=theme.FONT_BOLD, foreground=theme.GREEN)
        self.field_tree.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        if self.quest_log is not None:
            self.after_idle(lambda: self.show_log(self.quest_log))
        return frame

    def build_buffs(self, parent):
        frame = ttk.Frame(parent, style="Card.TFrame", padding=10)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        intro = ttk.Label(frame, style="Hint.TLabel", justify="left",
                          text="Read buffs hovers the mouse over each buff in the top left of the game and reads the box "
                               "the game shows: its name, what it does and how long it has left. It takes a few "
                               "seconds; keep your hands off the mouse (Esc stops it). It also learns each buff's "
                               "picture, so honey runs can tell which buffs were up without moving the mouse.")
        intro.grid(row=0, column=0, sticky="ew")
        auto_wrap(intro)
        buttons = ttk.Frame(frame, style="Card.TFrame")
        buttons.grid(row=1, column=0, sticky="ew", pady=10)
        self.buff_button = ttk.Button(buttons, text="Read buffs", style="Accent.TButton", command=self.start_buff_read,
                                      state="disabled" if self.buff_reading else "normal")
        self.buff_button.pack(side="left")
        self.buff_text = ttk.Label(frame, text="", style="Hint.TLabel", justify="left")
        self.buff_text.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        auto_wrap(self.buff_text)
        holder = ttk.Frame(frame, style="Card.TFrame")
        holder.grid(row=3, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        self.buff_canvas = tk.Canvas(holder, background=theme.CARD, highlightthickness=0, bd=0, height=200)
        self.buff_canvas.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.buff_canvas.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.buff_canvas.configure(yscrollcommand=scroll.set)
        self.buff_rows = ttk.Frame(self.buff_canvas, style="Card.TFrame")
        window = self.buff_canvas.create_window(0, 0, window=self.buff_rows, anchor="nw")
        self.buff_canvas.bind("<Configure>", lambda e: self.buff_canvas.itemconfigure(window, width=e.width))
        self.buff_rows.bind("<Configure>", lambda e: self.buff_canvas.configure(
            scrollregion=self.buff_canvas.bbox("all")))
        self.show_buffs()
        return frame

    def show_buffs(self):
        for child in self.buff_rows.winfo_children():
            child.destroy()
        self.buff_timers, self.buff_photos = [], []
        if not self.buff_list:
            self.buff_text.configure(text="No buffs read yet. Open Bee Swarm Simulator and press Read buffs.")
            return
        self.buff_rows.columnconfigure(1, weight=1)
        for row, buff in enumerate(self.buff_list):
            photo = ImageTk.PhotoImage(buff.image.resize((BUFF_ICON_SIZE, BUFF_ICON_SIZE), Image.LANCZOS))
            self.buff_photos.append(photo)
            top = row * 2
            tk.Label(self.buff_rows, image=photo, background=theme.CARD, bd=0).grid(
                row=top, column=0, rowspan=2, sticky="nw", padx=(0, 12), pady=(8, 0))
            title = buff.name + (f"  ×{buff.stacks}" if buff.stacks else "")
            ttk.Label(self.buff_rows, text=title, style="Card.TLabel", font=theme.FONT_BOLD).grid(
                row=top, column=1, sticky="w", pady=(8, 0))
            timer = ttk.Label(self.buff_rows, text="", style="Card.TLabel", font=theme.FONT_BOLD)
            timer.grid(row=top, column=2, sticky="e", padx=(12, 4), pady=(8, 0))
            self.buff_timers.append((timer, buff))
            effects = ttk.Label(self.buff_rows, text="   ·   ".join(buff.effects), style="Hint.TLabel", justify="left")
            effects.grid(row=top + 1, column=1, columnspan=2, sticky="new", pady=(0, 4))
            auto_wrap(effects)
        when = time.strftime("%H:%M", time.localtime(self.buff_read_at))
        self.buff_text.configure(text=f"{len(self.buff_list)} buffs read at {when}. The timers count down from what "
                                      "the game showed then.")
        self.update_buff_timers()

    def update_buff_timers(self):
        if not getattr(self, "buff_timers", None):
            return
        passed = time.time() - self.buff_read_at
        for label, buff in self.buff_timers:
            if buff.seconds_left is None:
                label.configure(text="no time limit", foreground=theme.MUTED)
                continue
            left = buff.seconds_left - passed
            label.configure(text=f"{buff_hover.format_time(left)} left" if left > 0 else "ended",
                            foreground=theme.TEXT if left > 60 else theme.ORANGE if left > 0 else theme.MUTED)

    def start_buff_read(self):
        window = tracker.roblox_window()
        if window is None:
            messagebox.showinfo(APP_TITLE, "Couldn't find the Roblox window. Open Bee Swarm Simulator first.")
            return
        if not self.shell.begin_scan(self):
            return
        self.buff_reading = True
        self.buff_button.configure(state="disabled")
        self.set_status("Reading buffs — hands off the mouse. Press Esc to stop.")
        self.banner.show(BUFF_BANNER)
        threading.Thread(target=self.buff_worker, args=(window,), daemon=True).start()

    def buff_worker(self, window):
        import pyautogui
        from bss_abort import ScanStopped, arm, check_stop, release, taking_photos, wait
        from bss_roblox_window import hover

        start = pyautogui.position()
        try:
            with taking_photos():
                arm()
                try:
                    if window.isMinimized:
                        window.restore()
                    pyautogui.press("alt")
                    try:
                        window.activate()
                    except Exception:
                        pass
                    wait(FOCUS_SECONDS)
                    shot, _ = tracker.grab_game_top()
                    row = buffs.find_row(shot) if shot is not None else None
                    if row is None:
                        self.buff_result = ("error", "Couldn't find the buff row. Keep Bee Swarm Simulator on screen "
                                                     "with the honey counter showing, then try again.")
                        return
                    origin = (max(window.left, 0), max(window.top, 0))
                    photos = buff_hover.hover_all(row, origin, hover, check_stop, cursor_at=pyautogui.position)
                finally:
                    pyautogui.moveTo(*start)
                    release()
            self.photos_ready = True
            found = buff_hover.read_all(photos, buffs.known_names(), shot, row)
            for buff in found:
                buffs.remember(buff.image, buff.name)
            self.buff_result = ("ok", found)
        except ScanStopped:
            self.buff_result = ("stopped", None)
        except buff_hover.MouseLocked as problem:
            self.buff_result = ("error", str(problem))
        except Exception as problem:
            self.buff_result = ("error", f"{type(problem).__name__}: {problem}")

    def finish_buff_read(self, result):
        kind, payload = result
        self.banner.hide()
        self.buff_reading = False
        self.buff_button.configure(state="normal")
        self.shell.end_scan(self, kind == "ok")
        if kind == "stopped":
            self.shell.bring_to_front()
            self.set_status("Stopped reading buffs (Esc).")
        elif kind == "error":
            self.shell.bring_to_front()
            self.set_status("Couldn't read the buffs.")
            messagebox.showwarning(APP_TITLE, payload)
        elif not payload:
            self.set_status("No buffs found. Make sure the game is on screen and you have some buffs running.")
        else:
            self.buff_list, self.buff_read_at = payload, time.time()
            self.show_buffs()
            self.set_status(f"Read {len(payload)} buffs.")

    # ---------- screenshots ----------

    def paste(self, then):
        image = ImageGrab.grabclipboard()
        if isinstance(image, list):
            image = next((Image.open(path) for path in image
                          if str(path).lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))), None)
        if not isinstance(image, Image.Image):
            messagebox.showinfo(APP_TITLE, "There's no screenshot on the clipboard. Take one with Win+Shift+S first.")
            return
        then(image.convert("RGB"))

    # ---------- quests ----------

    def start_quest_scan(self):
        if tracker.roblox_window() is None:
            messagebox.showinfo(APP_TITLE, "Couldn't find the Roblox window. Open Bee Swarm Simulator first.")
            return
        if not self.shell.begin_scan(self):
            return
        self.set_status("Reading your quests — hands off the mouse and keyboard. Press Esc to stop.")
        self.banner.show()
        threading.Thread(target=self.quest_worker, daemon=True).start()

    def quest_worker(self):
        from bss_abort import ScanStopped
        from quest_scan import scan_quests

        try:
            self.quest_result = ("ok", scan_quests(self.mark_photos_ready))
        except ScanStopped:
            self.quest_result = ("stopped", None)
        except SystemExit as stop:
            self.quest_result = ("error", str(stop.code))
        except Exception as problem:
            self.quest_result = ("error", f"{type(problem).__name__}: {problem}")

    def mark_photos_ready(self):
        self.photos_ready = True

    def photos_taken(self):
        self.banner.hide()
        self.set_status("Photos taken — the game is yours again. Reading them in the background…")
        self.shell.photos_taken(self)

    def finish_quest_scan(self, result):
        kind, payload = result
        self.banner.hide()
        self.shell.end_scan(self, kind == "ok")
        if kind == "stopped":
            self.shell.bring_to_front()
            self.set_status("Stopped reading quests (Esc).")
        elif kind == "error":
            self.shell.bring_to_front()
            self.set_status("Couldn't read the quests.")
            messagebox.showwarning(APP_TITLE, payload)
        else:
            self.show_log(payload)

    def read_quests(self, image):
        import quest_scan

        self.set_status("Reading your quests...")
        self.update_idletasks()
        try:
            log = quest_scan.read_photos([image], "pasted", from_game=False)
        except Exception as problem:
            messagebox.showwarning(APP_TITLE, f"Couldn't read the quests: {problem}")
            return
        self.show_log(log)

    def show_log(self, log):
        self.quest_log = log
        tree = self.quest_tree
        tree.delete(*tree.get_children())
        parent = ""
        for entry in log:
            if entry.kind == "title":
                parent = tree.insert("", "end", text=entry.text, open=True, tags=("title",))
                continue
            where = entry.field or (f"any {entry.colour.lower()} field" if entry.colour else "")
            hint = f"   ({where})" if where and not entry.field and not entry.done else ""
            text = ("✓  " if entry.done else "•  ") + entry.text + hint
            tags = ("done",) if entry.done else ("field",) if where else ()
            tree.insert(parent, "end", text=text, tags=tags)
        goals = quests.open_goals(log)
        ranked = quests.best_fields(goals)
        self.field_tree.delete(*self.field_tree.get_children())
        top = ranked[0][1] if ranked else None
        for name, score in ranked:
            self.field_tree.insert("", "end", values=(name, quests.helped(goals, name)),
                                   tags=("best",) if score == top else ())
        if not ranked:
            self.quest_pick.configure(text="No unfinished field or pollen goals found." if log else
                                      "Nothing read. Make sure the quest log is open and not covered.")
        else:
            ties = [name for name, s in ranked if s == top]
            self.quest_pick.configure(text="Best field right now: " + " or ".join(ties))
        titles = sum(e.kind == "title" for e in log)
        self.set_status(f"Read {titles} quest{'s' if titles != 1 else ''} with {len(goals)} open field "
                        f"goal{'s' if len(goals) != 1 else ''}.")

    def rebuild(self):
        for child in self.winfo_children():
            child.destroy()
        self.configure(background=theme.BG)
        self.build()
        self.refresh()

    def destroy(self):
        self.after_cancel(self.tick_id)
        if self.resize_pending["id"] is not None:
            self.after_cancel(self.resize_pending["id"])
        if self.session is not None:
            self.stop()
        super().destroy()

    # ---------- tracking ----------

    def pick_mode(self, key):
        if self.session is not None:
            return
        self.mode = key
        self.settings.save("mode", key)
        self.refresh()

    def start_or_stop(self):
        if self.session is None:
            self.session = tracker.Session(self.mode)
            self.last_sample = 0
            self.set_status("Tracking. Leave the game on screen, and play as normal.")
        else:
            self.stop()
        self.refresh()

    def stop(self):
        session, self.session = self.session, None
        session.stopped = time.time()
        summary = tracker.save_session(session)
        if summary is None:
            self.set_status("Stopped. That run was too short to work out a rate, so it wasn't saved.")
        else:
            self.set_status(f"Saved: {tracker.short(summary['made'])} honey in {summary['minutes']:g} minutes, "
                            f"{tracker.short(summary['per_hour'])} per hour.")
        self.finished = session
        self.refresh()

    def tick(self):
        now = time.time()
        if self.session is not None and not self.reading and now - self.last_sample >= tracker.SAMPLE_SECONDS:
            self.last_sample = now
            self.reading = True
            threading.Thread(target=self.sample, daemon=True).start()
        if self.last_result is not None:
            self.take_result(*self.last_result)
            self.last_result = None
        if self.photos_ready:
            self.photos_ready = False
            self.photos_taken()
        if self.buff_result is not None:
            result, self.buff_result = self.buff_result, None
            self.finish_buff_read(result)
        if self.quest_result is not None:
            result, self.quest_result = self.quest_result, None
            self.finish_quest_scan(result)
        self.update_buff_timers()
        if self.session is not None and self.session.finished(now):
            self.stop()
        self.refresh_live()
        self.tick_id = self.after(TICK_MS, self.tick)

    def sample(self):
        try:
            honey, detail = tracker.read_game_honey()
            shot = tracker.last_shot()
            bag = tracker.last_bag()
            running = buffs.read_buffs(shot)[0] if shot is not None and honey is not None else None
        except Exception as problem:
            honey, detail, shot, bag, running = None, str(problem), None, None, None
        self.last_result = (honey, detail, shot, bag, running)
        self.reading = False

    def take_result(self, honey, detail, shot, bag=None, running=None):
        if self.session is None:
            return
        self.session.add(honey)
        self.session.add_bag(bag)
        if running is not None:
            self.session.add_buffs(running)
            if not self.buff_list:
                self.buff_text.configure(text=("Seen in the last honey reading: " + ", ".join(running)) if running
                                         else "No buffs it knows yet. Press Read buffs to teach it yours.")
        if honey is None:
            self.set_status(f"Couldn't read your honey ({detail}). Keep the game on screen and not minimised.")
            if shot is not None and "?" in detail and locate_honey_number(shot) is not None:
                self.ask_to_teach(shot)
        else:
            self.hide_teach()
            self.set_status("Tracking. Leave the game on screen, and play as normal.")
        self.draw_chart()

    # ---------- teaching digits ----------

    def ask_to_teach(self, shot):
        if self.failed_shot is not None:
            return
        self.failed_shot = shot
        box = locate_honey_number(shot)
        crop = shot.crop((box[0] - 6, box[1] - 4, box[2] + 6, box[3] + 4))
        scale = max(1, min(4, TEACH_SHRINK_WIDTH // max(crop.width, 1)))
        self.teach_image = ImageTk.PhotoImage(crop.resize((crop.width * scale, crop.height * scale)))
        for child in self.teach.winfo_children():
            child.destroy()
        note = ttk.Label(self.teach, style="Card.TLabel", justify="left",
                         text="Some digits in your honey counter don't match the ones the app knows. Type the number "
                              "shown here once and it'll learn them.")
        note.pack(fill="x")
        auto_wrap(note)
        tk.Label(self.teach, image=self.teach_image, background=theme.CARD, bd=0).pack(anchor="w", pady=6)
        row = ttk.Frame(self.teach, style="Card.TFrame")
        row.pack(fill="x")
        self.teach_value = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.teach_value, style="Search.TEntry", font=FONT, width=22)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self.learn())
        ttk.Button(row, text="Learn", style="Small.TButton", command=self.learn).pack(side="left", padx=(8, 0))
        self.teach.pack(fill="x", pady=(14, 0))

    def learn(self):
        digits = self.teach_value.get().replace(",", "").strip()
        if not digits.isdigit() or self.failed_shot is None:
            self.set_status("Type the honey number shown, digits only.")
            return
        if learn_honey_digits(self.failed_shot, int(digits)):
            self.set_status("Learned. The next readings will use those digits.")
            self.hide_teach()
        else:
            self.set_status("That number doesn't have the same count of digits as the picture. Check it and try again.")

    def hide_teach(self):
        self.failed_shot = None
        self.teach.pack_forget()

    # ---------- display ----------

    def set_status(self, text):
        self.status_text = text
        self.status.configure(text=text)

    def refresh(self):
        for key, button in self.mode_buttons.items():
            button.configure(style="ChipOn.TButton" if key == self.mode else "Chip.TButton",
                             state="disabled" if self.session is not None and key != self.mode else "normal")
        notes = {
            "hour": "Tracks a full hour, then saves the honey you made.",
            "quarter": "Tracks 15 minutes and estimates what a full hour would make at that rate.",
            "open": "Keeps tracking until you press Stop. Longer runs give the advisor steadier numbers.",
        }
        self.mode_note.configure(text=notes[self.mode])
        self.start_button.configure(text="■  Stop" if self.session is not None else "▶  Start")
        self.history.delete(*self.history.get_children())
        for run in reversed(tracker.load_sessions()):
            when = datetime.fromisoformat(run["started"]).strftime("%d %b, %H:%M")
            length = f"{run['minutes']:g} min" + ("" if run["complete"] else " (stopped)")
            verdict = (run.get("bottleneck") or {}).get("title", "—")
            self.history.insert("", "end", values=(when, length, tracker.short(run["made"]),
                                                   tracker.short(run["per_hour"]), verdict))
        self.refresh_live()
        self.draw_chart()

    def refresh_live(self):
        session = self.session
        if session is None:
            runs = tracker.load_sessions()
            last = runs[-1] if runs else None
            self.stats["now"].configure(text="—")
            self.stats["made"].configure(text=tracker.short(last["made"]) if last else "—")
            self.stats["rate"].configure(text=tracker.short(last["per_hour"]) if last else "—")
            self.stat_names["made"].configure(text="Made last run")
            self.stat_names["rate"].configure(text="Per hour last run")
            self.stats["clock"].configure(text=tracker.MODES[self.mode]["label"])
            self.stat_names["clock"].configure(text="Run length")
            verdict = (last or {}).get("bottleneck") or {}
            self.stats["bottleneck"].configure(text=verdict.get("title", "—"))
            self.stat_names["bottleneck"].configure(text="Bottleneck last run")
            self.progress.configure(value=0)
            return
        elapsed = session.elapsed()
        verdict = session.bottleneck()
        self.stats["bottleneck"].configure(text=verdict["title"] if verdict else "Watching...")
        self.stat_names["bottleneck"].configure(text="Bottleneck so far")
        self.stats["now"].configure(text=tracker.short(session.honey_now()))
        self.stats["made"].configure(text=tracker.short(session.made))
        self.stat_names["made"].configure(text="Made this run")
        self.stats["rate"].configure(text=tracker.short(session.per_hour()))
        self.stat_names["rate"].configure(text="Hour estimate" if self.mode != "hour" else "Honey per hour so far")
        if session.limit:
            left = max(0, session.limit - elapsed)
            self.stats["clock"].configure(text=f"{int(left // 60)}:{int(left % 60):02d}")
            self.stat_names["clock"].configure(text="Time left")
            self.progress.configure(value=min(1, elapsed / session.limit))
        else:
            self.stats["clock"].configure(text=f"{int(elapsed // 3600)}:{int(elapsed % 3600 // 60):02d}:{int(elapsed % 60):02d}")
            self.stat_names["clock"].configure(text="Tracked for")
            self.progress.configure(value=0)

    def draw_chart(self):
        canvas = self.chart
        canvas.delete("all")
        session = self.session or getattr(self, "finished", None)
        width, height = canvas.winfo_width(), canvas.winfo_height()
        if session is None or len(session.readings) < 2 or width < 80 or height < 60:
            canvas.create_text(width / 2, height / 2, fill=theme.MUTED, font=FONT,
                               text="The honey you make shows here as the run goes.")
            return
        points = session.made_points()
        made = points[-1][1]
        horizon = max(points[-1][0], (session.limit or 0) / 60, 1)
        if self.mode == "quarter" or session.limit is None:
            horizon = max(horizon, 60) if self.mode == "quarter" else horizon
        rate = session.per_hour() or 0
        top = max(max(v for _, v in points), rate * horizon / 60 if self.mode == "quarter" else 0, 1)
        floor = min(min(v for _, v in points), 0)
        left_x, right_x = CHART_PAD, width - 12
        top_y, bottom_y = 12, height - 24

        def xy(minute, value):
            return (left_x + (right_x - left_x) * minute / horizon,
                    bottom_y - (bottom_y - top_y) * (value - floor) / (top - floor))

        canvas.create_line(left_x, bottom_y, right_x, bottom_y, fill=theme.BORDER)
        if floor < 0:
            canvas.create_line(*xy(0, 0), *xy(horizon, 0), fill=theme.BORDER, dash=(2, 4))
            canvas.create_text(left_x - 4, bottom_y, text=tracker.short(floor), fill=theme.MUTED,
                               font=theme.FONT_SMALL, anchor="se")
        canvas.create_text(left_x, bottom_y + 12, text="0 min", fill=theme.MUTED, font=theme.FONT_SMALL, anchor="w")
        canvas.create_text(right_x, bottom_y + 12, text=f"{horizon:.0f} min", fill=theme.MUTED, font=theme.FONT_SMALL,
                           anchor="e")
        canvas.create_text(left_x - 4, top_y, text=tracker.short(top), fill=theme.MUTED, font=theme.FONT_SMALL, anchor="ne")
        if self.mode == "quarter" and rate:
            canvas.create_line(*xy(points[-1][0], made), *xy(60, rate), fill=theme.MUTED, dash=(4, 4), width=2)
        canvas.create_line(*[c for p in points for c in xy(*p)], fill=theme.HONEY, width=3)


    def is_tracking(self):
        return self.session is not None
