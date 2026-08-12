#!/usr/bin/env python3
"""Enumerate the conversations in a Messages database.

Everything the wizard needs to offer a chat — who is in it, how many messages,
over what span — comes from here, so nobody has to look up a chat ROWID by hand.

The one non-obvious job is merging. A single conversation routinely exists as
several rows in the `chat` table: an iMessage thread and its SMS fallback, a
group re-created after someone changed their number, the same DM reached at a
phone number and at an Apple ID. They share a participant set, so that is what
they are grouped by. Downstream every stage already accepts a list of chat ids.
"""

import os
import re
import shutil
from collections import defaultdict
from datetime import datetime

from .extract import APPLE_EPOCH, find_db, open_db  # noqa: F401  (find_db re-exported)

# chat.style: 43 is a group thread, 45 is one-to-one.
STYLE_GROUP = 43

# A conversation with almost nothing in it is noise in the picker — a delivery
# notification, a two-factor code, a wrong number.
MIN_MESSAGES = 25


def apple_ts(raw):
    if raw is None:
        return None
    if raw > 1_000_000_000_000:  # nanoseconds
        return raw / 1_000_000_000 + APPLE_EPOCH
    return raw + APPLE_EPOCH


def _account_handle(login):
    """`chat.account_login` looks like 'E:you@icloud.com' or 'P:+16135551234'."""
    if not login:
        return None
    return re.sub(r"^[EP]:", "", login).strip().lower() or None


class Conversation:
    """One merged conversation, ready to be offered in the picker."""

    def __init__(self, chat_ids, is_group, names, handles, counts, first, last,
                 my_handles=()):
        self.chat_ids = sorted(chat_ids)
        self.is_group = is_group
        self.names = names            # display names seen on the underlying rows
        self.handles = handles        # every participant handle except yours
        self.counts = counts          # handle -> messages they sent
        self.first = first
        self.last = last
        # The addresses you reached this conversation from. They have to end up
        # in the identity map: your own handle appears on rows the database did
        # not flag as from-you, and an unmapped handle is fatal at extract time.
        self.my_handles = sorted(my_handles)

    @property
    def kind(self):
        return "group" if self.is_group else "dm"

    @property
    def total(self):
        return sum(self.counts.values())

    @property
    def title(self):
        """The chat's own name if it has one, otherwise its participants."""
        for n in self.names:
            if n and n.strip():
                return n.strip()
        return ", ".join(self.handles[:4]) + ("…" if len(self.handles) > 4 else "")

    def display_title(self, book=None):
        """Same, but participants resolved through Contacts when unnamed."""
        for n in self.names:
            if n and n.strip():
                return n.strip()
        from . import contacts

        book = book if book is not None else {}
        people = [contacts.lookup(book, h) or h for h in self.handles]
        return ", ".join(people[:4]) + ("…" if len(people) > 4 else "")

    @property
    def span(self):
        if not (self.first and self.last):
            return "—"
        a = datetime.fromtimestamp(self.first).strftime("%b %Y")
        b = datetime.fromtimestamp(self.last).strftime("%b %Y")
        return a if a == b else f"{a} – {b}"


def scan(db_path=None, min_messages=MIN_MESSAGES):
    """Return (conversations, your own handles), busiest conversation first."""
    db_path = find_db(db_path)
    con, staged = open_db(db_path)
    try:
        return _scan(con, min_messages)
    finally:
        con.close()
        shutil.rmtree(staged, ignore_errors=True)


def _scan(con, min_messages):
    mine = set()
    rows = {}
    for r in con.execute(
        "SELECT ROWID, style, display_name, room_name, chat_identifier, account_login FROM chat"
    ):
        h = _account_handle(r["account_login"])
        rows[r["ROWID"]] = {
            "style": r["style"],
            "name": (r["display_name"] or "").strip(),
            "identifier": r["chat_identifier"],
            "mine": h,
        }
        if h:
            mine.add(h)

    participants = defaultdict(set)
    for chat_id, handle in con.execute(
        "SELECT chj.chat_id, h.id FROM chat_handle_join chj JOIN handle h ON h.ROWID = chj.handle_id"
    ):
        if handle:
            participants[chat_id].add(handle.strip().lower())

    # Per-chat volume and span, plus who sent what. `is_from_me` rows carry no
    # handle, so they are tallied separately and attributed to you later.
    stats = defaultdict(lambda: {"counts": defaultdict(int), "first": None, "last": None})
    for chat_id, handle, is_from_me, n, lo, hi in con.execute(
        """
        SELECT cmj.chat_id, h.id, m.is_from_me, COUNT(*), MIN(m.date), MAX(m.date)
        FROM chat_message_join cmj
        JOIN message m ON m.ROWID = cmj.message_id
        LEFT JOIN handle h ON h.ROWID = m.handle_id
        WHERE m.item_type = 0 AND COALESCE(m.associated_message_type, 0) = 0
        GROUP BY cmj.chat_id, h.id, m.is_from_me
        """
    ):
        s = stats[chat_id]
        key = "\x00me" if is_from_me == 1 else (handle or "").strip().lower()
        if not key:
            continue
        s["counts"][key] += n
        for value in (apple_ts(lo), apple_ts(hi)):
            if value is None:
                continue
            if s["first"] is None or value < s["first"]:
                s["first"] = value
            if s["last"] is None or value > s["last"]:
                s["last"] = value

    # Merge rows that describe the same conversation. Grouping on the sorted
    # participant set folds an iMessage thread together with its SMS twin;
    # style is part of the key so a group of two never merges with a DM.
    groups = defaultdict(list)
    for chat_id, meta in rows.items():
        people = participants.get(chat_id) or {(meta["identifier"] or "").strip().lower()}
        people.discard("")
        if not people:
            continue
        groups[(meta["style"] == STYLE_GROUP, tuple(sorted(people)))].append(chat_id)

    convos = []
    for (is_group, people), ids in groups.items():
        counts = defaultdict(int)
        first = last = None
        names = []
        my_handles = set()
        for chat_id in ids:
            if rows[chat_id]["mine"]:
                my_handles.add(rows[chat_id]["mine"])
            s = stats.get(chat_id)
            if not s:
                continue
            for k, v in s["counts"].items():
                counts[k] += v
            if s["first"] and (first is None or s["first"] < first):
                first = s["first"]
            if s["last"] and (last is None or s["last"] > last):
                last = s["last"]
            name = rows[chat_id]["name"]
            if name and name not in names:
                names.append(name)

        if sum(counts.values()) < min_messages:
            continue
        # Participants who never sent anything are dropped: they are usually a
        # number that left the group years ago, and every one of them would
        # otherwise demand a name in the wizard. Your own addresses are dropped
        # for the same reason — you are added to the roster by name, not asked
        # to identify your own phone number.
        handles = [h for h in people if counts.get(h) and h not in my_handles]
        if not handles:
            continue
        convos.append(
            Conversation(ids, is_group, names, sorted(handles, key=lambda h: -counts[h]),
                         dict(counts), first, last, my_handles)
        )

    convos.sort(key=lambda c: -c.total)
    return convos, sorted(mine)


def my_message_count(convo):
    """How many of this conversation's messages you sent."""
    return convo.counts.get("\x00me", 0)


if __name__ == "__main__":
    convos, mine = scan()
    print(f"{len(convos)} conversations; {len(mine)} address(es) of your own\n")
    for i, c in enumerate(convos[:40], 1):
        print(f"{i:>3}. {c.total:>8,}  {c.kind:<5} {c.span:<20} {c.title[:44]}")
