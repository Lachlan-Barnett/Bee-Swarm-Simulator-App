import ctypes

from PIL import Image

PREVIEW_ZOOM = 2
WINDOW_TITLE = "Bee Swarm Simulator -- which item is this?"


class PreviewWindow:
    def __init__(self):
        self.root = None
        self.label = None
        self.photo = None

    def show(self, image, caption=""):
        try:
            import tkinter as tk
            from PIL import ImageTk
        except ImportError:
            return
        if self.root is None:
            console = ctypes.windll.kernel32.GetConsoleWindow()
            self.root = tk.Tk()
            self.root.title(WINDOW_TITLE)
            self.root.attributes("-topmost", True)
            self.root.protocol("WM_DELETE_WINDOW", lambda: None)
            self.caption = tk.Label(self.root, font=("Segoe UI", 11))
            self.caption.pack(padx=8, pady=(8, 0))
            self.label = tk.Label(self.root)
            self.label.pack(padx=8, pady=8)
            self._console = console
        big = image.resize((image.width * PREVIEW_ZOOM, image.height * PREVIEW_ZOOM), Image.NEAREST)
        self.photo = ImageTk.PhotoImage(big)
        self.label.configure(image=self.photo)
        self.caption.configure(text=caption)
        self.root.update()
        if self._console:
            ctypes.windll.user32.SetForegroundWindow(self._console)

    def close(self):
        if self.root is not None:
            self.root.destroy()
            self.root = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
