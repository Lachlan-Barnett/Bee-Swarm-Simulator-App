import ctypes
import ctypes.wintypes as wintypes


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                ("rcNormalPosition", wintypes.RECT)]


def remember(hwnd):
    placement = WINDOWPLACEMENT()
    placement.length = ctypes.sizeof(WINDOWPLACEMENT)
    if not ctypes.windll.user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
        return None
    return placement


def put_back(hwnd, placement):
    if placement is not None:
        ctypes.windll.user32.SetWindowPlacement(hwnd, ctypes.byref(placement))
