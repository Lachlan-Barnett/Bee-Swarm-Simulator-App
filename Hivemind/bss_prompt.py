import sys

ENTER_KEYS = ("\r", "\n")
ESC_KEY = "\x1b"
BACKSPACE_KEY = "\x08"
CTRL_C_KEY = "\x03"
SPECIAL_KEY_PREFIXES = ("\x00", "\xe0")
DIVIDER = "-" * 40

_last_prompt = None


class Cancelled(Exception):
    pass


def _space_before(prompt):
    global _last_prompt
    if _last_prompt is not None:
        print() if prompt == _last_prompt else print("\n" + DIVIDER + "\n")
    _last_prompt = prompt


def read_line(prompt):
    _space_before(prompt)
    if not sys.stdin.isatty():
        return input(prompt)
    import msvcrt

    print(prompt, end="", flush=True)
    typed = []
    while True:
        key = msvcrt.getwch()
        if key in ENTER_KEYS:
            print()
            return "".join(typed)
        if key == ESC_KEY:
            print("  (cancelled)")
            raise Cancelled
        if key == CTRL_C_KEY:
            raise KeyboardInterrupt
        if key in SPECIAL_KEY_PREFIXES:
            msvcrt.getwch()
            continue
        if key == BACKSPACE_KEY:
            if typed:
                typed.pop()
                print("\b \b", end="", flush=True)
            continue
        if key.isprintable():
            typed.append(key)
            print(key, end="", flush=True)
