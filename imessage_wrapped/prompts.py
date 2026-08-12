#!/usr/bin/env python3
"""Terminal input helpers.

Small on purpose. The wizard asks a lot of questions and every one of them
should be answerable by pressing Enter.
"""

import getpass
import os
import shutil
import sys

BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[32m"
RED = "\033[31m"
YELLOW = "\033[33m"
OFF = "\033[0m"


def _enable_ansi():
    """Windows consoles understand these escape codes but do not act on them
    until asked. Without this, every styled line in cmd.exe arrives as `←[1m`
    wrapped around the words."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        # -11 is STD_OUTPUT_HANDLE, 0x0004 is ENABLE_VIRTUAL_TERMINAL_PROCESSING
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass


_enable_ansi()


def invocation():
    """How to type this program, from where it is actually being run.

    There are four ways in and they are not interchangeable at the shell:
    `.\\wrapped` from the project folder on Windows, `./wrapped` from it on a
    Mac, a `wrapped` on PATH after a pip install, or `python3 -m
    imessage_wrapped`. Printing the wrong one sends people straight into
    `command not found`, which is exactly the moment a first-timer concludes it
    is broken.

    The Windows form keeps its `.\\` even though cmd.exe does not need it:
    PowerShell refuses to run anything from the current directory without it,
    and one line that works in both shells beats two that each work in one.
    """
    if os.name == "nt" and os.path.isfile(os.path.join(os.getcwd(), "wrapped.bat")):
        return r".\wrapped"
    if shutil.which("wrapped"):
        return "wrapped"
    launcher = os.path.join(os.getcwd(), "wrapped")
    if os.path.isfile(launcher) and os.access(launcher, os.X_OK):
        return "./wrapped"
    return f"{os.path.basename(sys.executable) or 'python3'} -m imessage_wrapped"


def _plain():
    return not sys.stdout.isatty()


def style(text, code):
    return text if _plain() else f"{code}{text}{OFF}"


def bold(t):
    return style(t, BOLD)


def dim(t):
    return style(t, DIM)


def ok(t):
    return style(t, GREEN)


def warn(t):
    return style(t, YELLOW)


def bad(t):
    return style(t, RED)


def rule(title=""):
    width = 72
    if not title:
        print(dim("─" * width))
        return
    print("\n" + bold(title))
    print(dim("─" * width))


def ask(question, default=None):
    """Free text, with a default shown in brackets."""
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        answer = input(f"{question}{suffix}: ").strip()
        if answer:
            return answer
        if default is not None:
            return default


def confirm(question, default=True):
    hint = "Y/n" if default else "y/N"
    while True:
        answer = input(f"{question} [{hint}]: ").strip().lower()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False


def choose(question, options, default=None):
    """Pick one of a short list of options by number."""
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    while True:
        answer = ask(question, default)
        try:
            n = int(answer)
        except ValueError:
            if answer in options:
                return answer
            print(bad("  enter a number from the list"))
            continue
        if 1 <= n <= len(options):
            return options[n - 1]
        print(bad(f"  enter a number between 1 and {len(options)}"))


def parse_selection(text, limit):
    """'1,3,7' and '2-5' and '1, 4-6' -> a sorted list of 1-based indexes."""
    picked = set()
    for chunk in text.replace(" ", "").split(","):
        if not chunk:
            continue
        if "-" in chunk[1:]:
            lo, _, hi = chunk.partition("-")
            try:
                lo, hi = int(lo), int(hi)
            except ValueError:
                raise ValueError(f"{chunk!r} is not a range like 2-5")
            if lo > hi:
                lo, hi = hi, lo
            picked.update(range(lo, hi + 1))
        else:
            try:
                picked.add(int(chunk))
            except ValueError:
                raise ValueError(f"{chunk!r} is not a number")
    bad_ones = [n for n in picked if not 1 <= n <= limit]
    if bad_ones:
        raise ValueError(f"out of range: {sorted(bad_ones)} (1-{limit})")
    return sorted(picked)


def password(question, generated):
    """Hidden entry, typed twice. Enter accepts the generated one.

    Falls back to visible input when there is no terminal to hide it from,
    which is what happens in a pipe or a test.
    """
    if _plain():
        answer = input(f"{question} [{generated}]: ").strip()
        return answer or generated

    print(dim(f"  suggested: {generated}   (press Enter to take it)"))
    while True:
        first = getpass.getpass(f"{question}: ").strip()
        if not first:
            return generated
        if len(first) < 4:
            print(bad("  too short — at least 4 characters"))
            continue
        again = getpass.getpass("  again: ").strip()
        if first != again:
            print(bad("  they do not match"))
            continue
        return first
