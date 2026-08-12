#!/usr/bin/env python3
"""Per-chat configuration: the one place a chat's identity is declared.

Every stage takes a `Chat` and reads it from `chats/<slug>.json` in the
workspace. Nothing downstream hardcodes a roster, a colour, or a chat ROWID.

A chat config holds no secrets, so it is safe to share or paste into an issue:
the password lives in `.wrapped/secrets.json`, which is gitignored and never
read by anything but `passwords.py`.

The content-policy constants live here too, so build.py can enforce them without
importing the whole statistics engine.
"""

import json
import os
import re
import sys

# ---------------------------------------------------------------------------
# Workspace
# ---------------------------------------------------------------------------

# Everything the tool produces lives under one directory, defaulting to the
# current one. It is not the package directory: an installed `wrapped` writes
# into wherever you ran it, not into site-packages.


def home():
    return os.path.abspath(os.environ.get("WRAPPED_HOME") or os.getcwd())


def chats_dir():
    return os.path.join(home(), "chats")


def data_dir():
    return os.path.join(home(), "data")


def out_dir():
    return os.path.join(home(), "out")


def state_dir():
    return os.path.join(home(), ".wrapped")


# ---------------------------------------------------------------------------
# Content policy
# ---------------------------------------------------------------------------

# Slurs are kept in every count but withheld from the word lists the site
# renders. The chat is theirs; a published page is a different context.
# Set WRAPPED_UNCENSORED=1 to render them verbatim.
DISPLAY_BLOCKLIST = {
    "nigga", "niggas", "nigger", "niggers", "n1gga", "fag", "fags", "faggot",
    "faggots", "retard", "retards", "retarded", "chink", "chinks", "spic",
    "kike", "tranny", "trannies", "coon", "coons",
}
UNCENSORED = os.environ.get("WRAPPED_UNCENSORED") == "1"


def displayable(phrase):
    """True unless any token in the phrase is blocklisted for display."""
    if UNCENSORED:
        return True
    return not any(w in DISPLAY_BLOCKLIST for w in phrase.lower().split())


# Contact details must never appear in anything rendered outside the encrypted
# payload. The title in particular is read before anyone types a password: it is
# the browser tab, the link preview, and the words above the lock.
PHONE_RE = re.compile(r"\+?1?[-.\s(]*\d{3}[-.\s)]*\d{3}[-.\s]*\d{4}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def contact_detail(text):
    """Describe the contact detail in `text`, or None if it is clean."""
    if PHONE_RE.search(text or ""):
        return "That looks like a phone number"
    if EMAIL_RE.search(text or ""):
        return "That looks like an email address"
    return None


# ---------------------------------------------------------------------------
# Colour contrast
# ---------------------------------------------------------------------------

INK = "#0B0B0E"

# Person colours are used two ways: as full-bleed section backgrounds carrying
# ink-coloured text, and as foreground text on ink. Both directions need the
# same ratio, so one check covers both. 4.5:1 is the floor the shipped palette
# already clears (rose is the tightest at 6.1:1); 7:1 would reject it.
MIN_CONTRAST = 4.5


def _luminance(hex_color):
    h = hex_color.lstrip("#")
    chans = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# The config object
# ---------------------------------------------------------------------------


class ConfigError(Exception):
    """A chat config is unusable. Raised rather than exited so the wizard can
    show the problem and let the user fix it in place."""


class Chat:
    def __init__(self, raw, path):
        self.path = path
        self.raw = raw
        self.slug = raw["slug"]
        self.kind = raw["kind"]
        self.title = raw["title"]
        self.chat_ids = raw["chat_ids"]
        self.me = raw["me"]
        self.core = raw["core"]
        self.handles = raw["handles"]
        self.ignore = raw.get("ignore", [])
        self.colors = raw["colors"]
        self.expected_raw = raw.get("expected_raw")
        self.site = raw.get("site", {})

        self.data_dir = os.path.join(data_dir(), self.slug)
        self.digest_dir = os.path.join(self.data_dir, "digests")
        self.site_dir = os.path.join(self.data_dir, "site")

    @property
    def is_dm(self):
        return self.kind == "dm"

    @property
    def password(self):
        """Resolved at use time, never stored on the config object.

        $WRAPPED_PASSWORD wins so a build can run in CI or a shared shell
        without the secrets file existing at all.
        """
        from . import passwords
        from .prompts import invocation

        pw = os.environ.get("WRAPPED_PASSWORD") or passwords.get(self.slug)
        if not pw:
            raise ConfigError(
                f"no password for {self.slug!r}. Set one with:\n"
                f"    {invocation()} password {self.slug}\n"
                f"or pass it for this run with WRAPPED_PASSWORD=..."
            )
        return pw

    def errors(self):
        errs = []
        if self.kind not in ("group", "dm"):
            errs.append(f"kind must be group|dm, got {self.kind!r}")
        if not self.chat_ids:
            errs.append("chat_ids is empty")
        if self.me not in self.core:
            errs.append(f"me={self.me!r} is not in core")
        if self.kind == "dm" and len(self.core) != 2:
            errs.append(f"kind=dm requires exactly 2 people, got {len(self.core)}")
        if len(set(self.core)) != len(self.core):
            errs.append("core has duplicates")

        # Everything below reaches the page in the clear, before the password.
        for label, value in [("title", self.title)] + [
            (f"site.{k}", v) for k, v in self.site.items() if isinstance(v, str)
        ] + [(f"site.gate.{k}", v) for k, v in self.site.get("gate", {}).items()
             if isinstance(v, str)] + [(f"name {p!r}", p) for p in self.core]:
            leak = contact_detail(value)
            if leak:
                errs.append(f"{leak.lower()} in {label}: {value!r} — it would be public")

        known = set(self.core) | set(self.ignore)
        for handle, person in self.handles.items():
            if person not in known:
                errs.append(
                    f"handle {handle!r} maps to {person!r}, which is in neither core nor ignore"
                )

        if set(self.colors) != set(self.core):
            missing = set(self.core) - set(self.colors)
            extra = set(self.colors) - set(self.core)
            errs.append(
                f"colors must cover core exactly (missing={sorted(missing)}, extra={sorted(extra)})"
            )
        else:
            for person, hexval in self.colors.items():
                ratio = contrast(hexval, INK)
                if ratio < MIN_CONTRAST:
                    errs.append(
                        f"colour {hexval} for {person} is {ratio:.2f}:1 against {INK}, "
                        f"below the {MIN_CONTRAST}:1 floor"
                    )
        return errs

    def validate(self):
        errs = self.errors()
        if errs:
            raise ConfigError(
                f"invalid chat config {self.path}:\n"
                + "\n".join(f"  - {e}" for e in errs)
            )
        return self

    def save(self):
        os.makedirs(chats_dir(), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.raw, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        return self


def available():
    d = chats_dir()
    if not os.path.isdir(d):
        return []
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def path_for(slug):
    return os.path.join(chats_dir(), f"{slug}.json")


def load(slug):
    """Resolve a slug into a validated Chat.

    There is deliberately no default: a stage that silently ran against the
    wrong chat would overwrite another chat's data directory.
    """
    path = path_for(slug)
    if not os.path.exists(path):
        from .prompts import invocation

        raise ConfigError(
            f"no config at {path}. "
            f"configured: {', '.join(available()) or '(none)'} — "
            f"run `{invocation()}` to add one"
        )
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    if raw.get("slug") != slug:
        raise ConfigError(
            f"{path}: slug field {raw.get('slug')!r} does not match filename {slug!r}"
        )
    return Chat(raw, path).validate()


def load_all(slugs):
    return [load(s) for s in slugs]


if __name__ == "__main__":
    for s in sys.argv[1:] or available():
        cfg = load(s)
        print(f"{cfg.slug}  kind={cfg.kind}  chats={cfg.chat_ids}  people={cfg.core}")
        print(f"  data  {cfg.data_dir}")
        for p in cfg.core:
            print(f"  {p:<12} {cfg.colors[p]}  {contrast(cfg.colors[p], INK):.2f}:1")
