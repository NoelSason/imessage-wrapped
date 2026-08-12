#!/usr/bin/env python3
"""Build a synthetic chat.db so the pipeline can be tested with no real data.

It reproduces the parts of the Messages schema the tool actually reads, and the
awkward shapes that broke things in practice: text that only exists inside an
attributedBody blob, tapbacks that arrived over SMS as ordinary sentences, group
renames interleaved with messages, replies pointing at earlier messages.

    python3 tests/make_fixture.py /tmp/fixture/chat.db
"""

import os
import random
import sqlite3
import struct
import sys

APPLE_EPOCH = 978_307_200

SCHEMA = """
CREATE TABLE handle (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT,
                     service TEXT DEFAULT 'iMessage');
CREATE TABLE chat (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT, style INTEGER,
                   chat_identifier TEXT, room_name TEXT, display_name TEXT,
                   account_login TEXT, service_name TEXT DEFAULT 'iMessage');
CREATE TABLE message (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, guid TEXT,
                      text TEXT, attributedBody BLOB, handle_id INTEGER,
                      is_from_me INTEGER DEFAULT 0, date INTEGER,
                      date_edited INTEGER DEFAULT 0,
                      associated_message_type INTEGER DEFAULT 0,
                      associated_message_guid TEXT,
                      thread_originator_guid TEXT,
                      expressive_send_style_id TEXT,
                      is_audio_message INTEGER DEFAULT 0,
                      item_type INTEGER DEFAULT 0, group_title TEXT);
CREATE TABLE chat_message_join (chat_id INTEGER, message_id INTEGER);
CREATE TABLE chat_handle_join (chat_id INTEGER, handle_id INTEGER);
CREATE TABLE attachment (ROWID INTEGER PRIMARY KEY AUTOINCREMENT, mime_type TEXT,
                         transfer_name TEXT, total_bytes INTEGER);
CREATE TABLE message_attachment_join (message_id INTEGER, attachment_id INTEGER);
"""

# Deliberately bland. A fixture nobody minds reading in a CI log.
LINES = [
    "are we still on for saturday", "yeah", "no chance", "i just got here",
    "did you see that", "ok but hear me out", "that is the funniest thing ive read",
    "im walking over now", "give me ten minutes", "who is bringing the speaker",
    "this is why we cant have nice things", "lmao", "genuinely incredible",
    "wait what happened", "call me when you can", "i cannot believe that worked",
    "someone please explain", "on my way", "already done", "not it",
    "STOP", "that is so real", "we are so back", "it is over",
    "found a place that does breakfast all day", "sending the link now",
    "you were right and i was wrong", "i will never live this down",
]
LONG = (
    "ok so the full story is that i left twenty minutes early specifically so "
    "this would not happen and then the bus simply did not come, which is the "
    "part i want everyone to focus on"
)

# The typedstream shape extract.decode_attributed_body() looks for.
_PREFIX = b"\x04\x0bstreamtyped\x81\xe8\x03\x84\x01@\x84\x84\x84NSString\x01\x94\x84\x01+"


def attributed(text):
    """Wrap text the way Messages stores it when `message.text` is empty."""
    raw = text.encode("utf-8")
    if len(raw) < 0x81:
        length = bytes([len(raw)])
    else:
        length = b"\x81" + struct.pack("<H", len(raw))
    return _PREFIX + length + raw + b"\x86"


def build(path, seed=7):
    rnd = random.Random(seed)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)

    con = sqlite3.connect(path)
    con.executescript(SCHEMA)

    me = "+15550000001"
    others = {"+15550000002": "Robin", "+15550000003": "Sam"}
    handle_ids = {}
    for addr in others:
        cur = con.execute("INSERT INTO handle (id) VALUES (?)", (addr,))
        handle_ids[addr] = cur.lastrowid

    group = con.execute(
        "INSERT INTO chat (guid, style, chat_identifier, display_name, account_login) "
        "VALUES ('g;+;test', 43, 'chat-test', 'Test Group', ?)",
        (f"P:{me}",),
    ).lastrowid
    dm = con.execute(
        "INSERT INTO chat (guid, style, chat_identifier, display_name, account_login) "
        "VALUES ('i;-;robin', 45, '+15550000002', '', ?)",
        (f"P:{me}",),
    ).lastrowid
    for addr, hid in handle_ids.items():
        con.execute("INSERT INTO chat_handle_join VALUES (?,?)", (group, hid))
    con.execute("INSERT INTO chat_handle_join VALUES (?,?)",
                (dm, handle_ids["+15550000002"]))

    t = 1_600_000_000 - APPLE_EPOCH  # Sep 2020, in Apple epoch seconds
    n = 0
    recent = []          # (guid, text) for tapbacks and replies to point at
    counts = {"group": 0, "dm": 0, "blob": 0, "tapback": 0,
              "sms_tapback": 0, "reply": 0, "event": 0, "attachment": 0}

    def add(chat, *, text=None, blob=None, from_me=False, addr=None, when=None,
            item_type=0, group_title=None, amt=0, amg=None, reply_to=None):
        nonlocal n, t
        n += 1
        t = (when if when is not None else t + rnd.randint(20, 5400))
        guid = f"MSG-{n:06d}"
        rid = con.execute(
            "INSERT INTO message (guid, text, attributedBody, handle_id, is_from_me, "
            "date, associated_message_type, associated_message_guid, "
            "thread_originator_guid, item_type, group_title) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (guid, text, blob, 0 if from_me else handle_ids[addr], int(from_me),
             t * 1_000_000_000, amt, amg, reply_to, item_type, group_title),
        ).lastrowid
        con.execute("INSERT INTO chat_message_join VALUES (?,?)", (chat, rid))
        return guid, rid

    # --- the group chat -----------------------------------------------------
    add(group, item_type=2, group_title="Test Group", addr="+15550000002")
    counts["event"] += 1

    for i in range(700):
        speaker = rnd.choice([None, "+15550000002", "+15550000003"])
        from_me = speaker is None
        text = LONG if i % 90 == 0 else rnd.choice(LINES)
        if i % 15 == 0:
            text = text.upper()

        # Every twelfth message keeps its text only in the blob, which is what
        # the typedstream decoder exists for.
        if i % 12 == 0:
            guid, _ = add(group, text=None, blob=attributed(text),
                          from_me=from_me, addr=speaker)
            counts["blob"] += 1
        else:
            guid, _ = add(group, text=text, from_me=from_me, addr=speaker)
        counts["group"] += 1
        recent.append((guid, text))
        recent = recent[-40:]

        if i % 9 == 0 and recent:
            target, target_text = rnd.choice(recent)
            add(group, text="", from_me=False, addr="+15550000003",
                amt=rnd.choice([2000, 2001, 2003]), amg=f"p:0/{target}")
            counts["tapback"] += 1

        if i % 40 == 0 and recent:
            _, target_text = recent[-1]
            add(group, text=f'Laughed at "{target_text}"', from_me=False,
                addr="+15550000002")
            counts["sms_tapback"] += 1

        if i % 25 == 0 and recent:
            parent, _ = recent[-1]
            add(group, text="replying to this one", from_me=True, reply_to=parent)
            counts["reply"] += 1
            counts["group"] += 1

        if i % 120 == 0:
            add(group, item_type=2, group_title=f"Test Group v{i // 120 + 2}",
                addr="+15550000002")
            counts["event"] += 1

        if i % 55 == 0:
            _, rid = add(group, text="", from_me=True)
            aid = con.execute(
                "INSERT INTO attachment (mime_type, transfer_name, total_bytes) "
                "VALUES ('image/jpeg','IMG_0001.JPG', 204800)"
            ).lastrowid
            con.execute("INSERT INTO message_attachment_join VALUES (?,?)", (rid, aid))
            counts["attachment"] += 1
            counts["group"] += 1

    # --- the one-to-one conversation ---------------------------------------
    t = 1_610_000_000 - APPLE_EPOCH
    for i in range(400):
        from_me = i % 2 == 0
        text = rnd.choice(LINES)
        if i % 11 == 0:
            add(dm, text=None, blob=attributed(text), from_me=from_me,
                addr="+15550000002")
            counts["blob"] += 1
        else:
            add(dm, text=text, from_me=from_me, addr="+15550000002")
        counts["dm"] += 1

    con.commit()
    con.close()
    return {"path": path, "group_chat_id": group, "dm_chat_id": dm,
            "me": me, "others": others, "counts": counts}


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/wrapped-fixture/chat.db"
    info = build(out)
    print(f"wrote {info['path']}")
    for k, v in info["counts"].items():
        print(f"  {k:<12} {v:>6,}")
