import ctypes
import ctypes.wintypes as wintypes
import time

from bss_abort import arm, wait

STOP_KEY = "esc"
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
TAP_SECONDS = 0.05
SCAN_CODES = {"esc": 0x01, "r": 0x13, "enter": 0x1C, "d": 0x20}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]


def _send(key, flags):
    event = INPUT(type=INPUT_KEYBOARD)
    event.union.ki = KEYBDINPUT(0, SCAN_CODES[key], KEYEVENTF_SCANCODE | flags, 0, 0)
    ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))


def hold(key, seconds):
    _send(key, 0)
    try:
        if key == STOP_KEY:
            time.sleep(seconds)
        else:
            wait(seconds)
    finally:
        _send(key, KEYEVENTF_KEYUP)
        if key == STOP_KEY:
            time.sleep(TAP_SECONDS)
            arm()


def press(key):
    hold(key, TAP_SECONDS)
