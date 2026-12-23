import ctypes
import tkinter as tk

HIDE_FROM_SCREENSHOTS = 0x11
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20
PULSE_MS = 450
PULSE_COLOURS = ("#d62828", "#7a0f0f")
TEXT_COLOUR = "#ffffff"
HEIGHT = 46
OPACITY = 0.95
WIDTH_SHARE = 0.5
MESSAGE = "SCANNING  —  HANDS OFF THE MOUSE AND KEYBOARD  ·  Esc stops the scan"


class ScanBanner:
    def __init__(self, root):
        self.root = root
        self.window = None
        self.pulse_id = None
        self.step = 0

    def show(self, text=MESSAGE):
        self.hide()
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.attributes("-alpha", OPACITY)
        width = round(window.winfo_screenwidth() * WIDTH_SHARE)
        left = (window.winfo_screenwidth() - width) // 2
        top = (window.winfo_screenheight() - HEIGHT) // 2
        window.geometry(f"{width}x{HEIGHT}+{left}+{top}")
        self.label = tk.Label(window, text=text, font=("Segoe UI Semibold", 14), foreground=TEXT_COLOUR,
                              background=PULSE_COLOURS[0])
        self.label.pack(fill="both", expand=True)
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, HIDE_FROM_SCREENSHOTS)
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)
        self.window = window
        self.pulse()

    def pulse(self):
        if self.window is None:
            return
        self.step += 1
        self.label.configure(background=PULSE_COLOURS[self.step % 2])
        self.window.attributes("-topmost", True)
        self.pulse_id = self.root.after(PULSE_MS, self.pulse)

    def hide(self):
        if self.pulse_id is not None:
            self.root.after_cancel(self.pulse_id)
            self.pulse_id = None
        if self.window is not None:
            self.window.destroy()
            self.window = None
