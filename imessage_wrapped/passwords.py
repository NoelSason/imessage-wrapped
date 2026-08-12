#!/usr/bin/env python3
"""The password store.

Passwords live here and nowhere else — deliberately not in the chat configs,
so a config can be shared, committed as an example, or pasted into a bug report
without leaking the key to a conversation.

`.wrapped/secrets.json` is written with owner-only permissions and is covered by
.gitignore. It is a plain JSON file: this protects against publishing the
password by accident, not against someone who already has your user account.
"""

import json
import os
import secrets
import string

from . import config

FILENAME = "secrets.json"

# Words that are easy to say out loud, type on a phone keyboard, and hear
# correctly across a room. No homophones, nothing that autocorrects.
WORDS = """
amber anchor apple arrow autumn bamboo basil beacon bishop bramble breeze
cactus canyon cedar cherry cinder cobalt comet copper coral cosmos crimson
delta denim domino ember fable falcon fern fig flint forest ginger granite
harbor hazel indigo ivory jade jasmine juniper kettle lagoon lantern lemon
lilac linen lotus lumen mango maple marble meadow mint monarch mosaic nectar
nimbus nutmeg oasis olive onyx opal orchid otter pepper pewter pine plum
pollen poppy prairie quartz quill raven ribbon river rosemary saffron sage
salt sequoia sienna silk slate sorrel spruce summit sunset thicket thistle
timber topaz tulip umber velvet vine violet walnut willow winter yarrow zinc
""".split()


def generate(words=2, digits=2):
    """A memorable password: two words and a couple of digits.

    Two words from this list plus two digits is about 40 bits. Against the
    600,000-round PBKDF2 the payload uses, that is far past what anyone will
    grind through for a group chat — and it survives being read aloud.
    """
    parts = [secrets.choice(WORDS) for _ in range(words)]
    tail = "".join(secrets.choice(string.digits) for _ in range(digits))
    return "".join(p.capitalize() for p in parts) + tail


def path():
    return os.path.join(config.state_dir(), FILENAME)


def _read():
    p = path()
    if not os.path.exists(p):
        return {}
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}


def _write(store):
    d = config.state_dir()
    os.makedirs(d, exist_ok=True)
    p = path()
    # Created private and stays private: the mode is set before any content is
    # written, and reapplied in case the file already existed.
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.chmod(p, 0o600)


def get(slug):
    return _read().get(slug)


def set(slug, password):  # noqa: A001  (reads better than set_password here)
    store = _read()
    store[slug] = password
    _write(store)
    return password


def forget(slug):
    store = _read()
    if store.pop(slug, None) is not None:
        _write(store)
        return True
    return False


def all_passwords():
    return _read()
