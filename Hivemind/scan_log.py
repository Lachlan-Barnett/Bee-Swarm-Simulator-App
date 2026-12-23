import io
import threading


class ScanLog(io.TextIOBase):
    """Sends what each scan prints to the Scan Log of the page that started it.

    Routing is per thread, so one page can read its photos in the background while another takes its own."""

    def __init__(self):
        self.targets = {}

    def route_to(self, target):
        if target is None:
            self.targets.pop(threading.get_ident(), None)
        else:
            self.targets[threading.get_ident()] = target

    def write(self, text):
        target = self.targets.get(threading.get_ident())
        if target is not None:
            target.put(text)
        return len(text)


LOG = ScanLog()
