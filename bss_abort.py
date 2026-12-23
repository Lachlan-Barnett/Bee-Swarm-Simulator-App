import ctypes
import threading
import time
from contextlib import contextmanager

VK_ESCAPE = 0x1B
KEY_DOWN_OR_PRESSED = 0x8001
POLL_SECONDS = 0.05
_thread = threading.local()
_photographers = []
_lock = threading.Lock()
_no_photos = threading.Event()
_no_photos.set()


class ScanStopped(Exception):
    pass


def _esc_pressed():
    return bool(ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE) & KEY_DOWN_OR_PRESSED)


def arm():
    _esc_pressed()
    _thread.watching = True


def release():
    """The scan has handed the game back, so Esc belongs to the player again and no longer stops this thread."""
    _thread.watching = False


@contextmanager
def taking_photos():
    """Marks a scan as using the game, so scans reading earlier photos wait their turn and the clicks stay quick."""
    with _lock:
        _photographers.append(threading.get_ident())
        _no_photos.clear()
    try:
        yield
    finally:
        with _lock:
            _photographers.remove(threading.get_ident())
            if not _photographers:
                _no_photos.set()


def photos_first():
    """Called between photos while reading: pauses while another scan is taking its photos."""
    _no_photos.wait()


def check_stop():
    if getattr(_thread, "watching", True) and _esc_pressed():
        raise ScanStopped


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        check_stop()
        time.sleep(min(POLL_SECONDS, max(end - time.monotonic(), 0)))
    check_stop()
