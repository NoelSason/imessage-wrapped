#!/usr/bin/env python3
"""Person colours.

Every colour here doubles as a full-bleed section background carrying ink text,
so all eight sit in the same high-luminance band. Anything outside that band
fails the contrast floor in config.py and the build refuses it.

Colours are resolved once and written into each chat config, so they are
auditable and hand-overridable. Nothing computes a colour at runtime.
"""

import sys

LADDER = {
    "rose": "#FF4E6A",
    "mint": "#3DDC97",
    "amber": "#FFB627",
    "cornflower": "#5B8DEF",
    "violet": "#C77DFF",
    "cyan": "#4ED8E6",
    "tangerine": "#FF8A3D",
    "chartreuse": "#A8E63D",
}

# You are the only person who appears on every site you build. Pinning one
# colour to yourself makes it a through-line across all of them.
ME = "mint"

# Explicit per-size spreads rather than "first N", so each roster gets maximum
# hue separation. Rose is held back from the 2- and 3-person sets: it sits ~5 dE
# from the gate accent #FF3B5C and reads as a UI colour rather than a person.
SPREAD = {
    1: ["mint"],
    2: ["mint", "amber"],
    3: ["mint", "amber", "cornflower"],
    4: ["mint", "amber", "cornflower", "violet"],
    5: ["mint", "amber", "cornflower", "violet", "rose"],
    6: ["mint", "amber", "cornflower", "violet", "rose", "cyan"],
    7: ["mint", "amber", "cornflower", "violet", "rose", "cyan", "tangerine"],
    8: ["mint", "amber", "cornflower", "violet", "rose", "cyan", "tangerine", "chartreuse"],
}

MAX_PEOPLE = max(SPREAD)


def assign(core, me):
    """Map a roster onto the ladder. `me` always gets mint."""
    n = len(core)
    if n not in SPREAD:
        raise ValueError(
            f"the palette covers 1-{MAX_PEOPLE} people; this chat has {n}. "
            "Move the extras into `ignore` in the chat config, or add colours "
            "to LADDER and SPREAD in palette.py."
        )
    names = list(SPREAD[n])
    names.remove(ME)

    out = {}
    rest = iter(names)
    for person in core:
        out[person] = LADDER[ME] if person == me else LADDER[next(rest)]
    return out


if __name__ == "__main__":
    core = sys.argv[1:]
    if not core:
        for name, hexval in LADDER.items():
            print(f"{name:<12} {hexval}")
        sys.exit(0)
    me = core[0]
    print(f"me = {me}")
    for person, hexval in assign(core, me).items():
        print(f"  {person:<12} {hexval}")
