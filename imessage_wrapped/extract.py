#!/usr/bin/env python3
"""Extract and normalize one iMessage conversation into a canonical dataset.

Reads a staged read-only copy of chat.db and emits the dataset every downstream
stage consumes, so the messy Messages schema is dealt with exactly once.

Outputs (in data/<slug>/):
    messages.jsonl   - real messages only, one JSON object per line
    reactions.jsonl  - tapbacks (structured + SMS text form), resolved to targets
    replies.jsonl    - reply edges resolved to parent messages
    events.jsonl     - renames, joins, leaves
    extract_meta.json - reconciliation report
"""

import json
import os
import re
import shutil
import sqlite3
import struct
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict

from . import backup as backups


class ExtractError(Exception):
    """Extraction produced a dataset that must not be trusted downstream."""

# A decoder regression is silent — the message survives with empty text and just
# vanishes from every word count. Chats vary 40x in how much text lives only in
# attributedBody (0.7% to 30%), so this is asserted rather than eyeballed.
#
# The failure rate alone is not enough to act on. Some conversations put only a
# few dozen messages through attributedBody at all, and at that size two
# undecodable blobs — two messages out of a hundred thousand — is a 5% rate that
# means nothing. So the rate only counts once there are enough attempts to
# believe it, and a second check catches real damage at any sample size by asking
# the question that actually matters: how much of this conversation would ship
# with its text missing?
MAX_BLOB_FAILURE_RATE = 0.02
MIN_BLOB_SAMPLE = 200
MAX_LOST_TEXT_SHARE = 0.002

# ---------------------------------------------------------------------------
# attributedBody decoding
# ---------------------------------------------------------------------------

_MARK = b"\x84\x01+"
_NSSTRING = b"NSString"


def decode_attributed_body(blob):
    """Recover text from a typedstream NSAttributedString blob.

    12% of messages carry their text only here. Validated at 99.998% against
    96,587 messages where plaintext was also present.
    """
    if not blob:
        return None
    j = blob.find(_NSSTRING)
    if j < 0:
        return None
    k = blob.find(_MARK, j)
    if k < 0:
        return None
    i = k + 3
    if i >= len(blob):
        return None
    n = blob[i]
    if n == 0x81:
        if i + 3 > len(blob):
            return None
        n = struct.unpack("<H", blob[i + 1 : i + 3])[0]
        i += 3
    elif n == 0x82:
        if i + 5 > len(blob):
            return None
        n = struct.unpack("<I", blob[i + 1 : i + 5])[0]
        i += 5
    else:
        i += 1
    return blob[i : i + n].decode("utf-8", "replace")


OBJ_REPLACEMENT = "￼"


def clean(text):
    """Drop attachment placeholder glyphs and normalize whitespace. Emoji survive."""
    if not text:
        return ""
    text = text.replace(OBJ_REPLACEMENT, "").replace("�", "")
    text = "".join(c for c in text if c == "\n" or c == "\t" or unicodedata.category(c)[0] != "C")
    return text.strip()


# ---------------------------------------------------------------------------
# Tapbacks
# ---------------------------------------------------------------------------

# Structured tapbacks: 2000-2007 add, 3000-3007 remove.
TAPBACK_KIND = {
    2000: "heart",
    2001: "like",
    2002: "dislike",
    2003: "laugh",
    2004: "emphasis",
    2005: "question",
    2006: "emoji",
    2007: "sticker",
}

# SMS-relayed tapbacks arrive as ordinary text messages. They are not tapbacks
# in the schema, so they must be parsed out or they inflate message counts.
TEXT_TAPBACK_RE = re.compile(
    r"^(Laughed at|Liked|Loved|Emphasized|Disliked|Questioned)\s+"
    r"[“\"](.*)[”\"]\s*$",
    re.DOTALL,
)
TEXT_TAPBACK_KIND = {
    "Laughed at": "laugh",
    "Liked": "like",
    "Loved": "heart",
    "Emphasized": "emphasis",
    "Disliked": "dislike",
    "Questioned": "question",
}

# message.item_type: 0 is a real message, everything else is a group event.
ITEM_TYPE = {
    1: "member_change",
    2: "rename",
    3: "group_photo",
    6: "left",
}

APPLE_EPOCH = 978_307_200


def apple_ts(raw):
    if raw is None:
        return None
    if raw > 1_000_000_000_000:  # nanoseconds
        return raw / 1_000_000_000 + APPLE_EPOCH
    return raw + APPLE_EPOCH


MACOS = sys.platform == "darwin"

# On a Mac the live database is right there. Everywhere else the messages have
# to come out of an iPhone backup, which is the same file written by the same
# code on the phone.
DEFAULT_DB = os.path.expanduser("~/Library/Messages/chat.db")

FULL_DISK_ACCESS = """
macOS is protecting your messages, and it hasn't been told to let this through yet.

This is a one-time thing. Here is exactly what to do:

  1. Open System Settings (the grey gear icon in your Dock).
  2. Click "Privacy & Security" in the left sidebar.
  3. Scroll down and click "Full Disk Access".
  4. Find "Terminal" in the list and turn the switch ON.
     Not there? Click the + button, then Applications -> Utilities -> Terminal.
  5. Quit Terminal completely — Cmd+Q, not just closing the window.
  6. Open Terminal again and run this the same way you did a moment ago.

Step 5 is the one people miss. macOS only applies the change to newly opened
programs, so it will keep failing until Terminal has been quit and reopened.

Nothing is read until you do this, and the file is only ever opened read-only.
"""

SETTINGS_PANE = (
    "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"
)


def open_settings():
    """Open the Full Disk Access pane. Best effort — it is a convenience."""
    import subprocess

    try:
        subprocess.run(["open", SETTINGS_PANE], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


class DatabaseError(Exception):
    """chat.db is missing or unreadable."""


def find_db(path=None):
    """Locate a messages database and confirm it is actually readable.

    An explicit path wins, then $CHATDB. With neither, a Mac reads its own
    Messages database and everything else falls back to the most recent iPhone
    backup on the machine.
    """
    path = path or os.environ.get("CHATDB")
    if not path and not MACOS:
        return from_backup().messages()
    path = os.path.expanduser(path or DEFAULT_DB)
    if not os.path.exists(path):
        raise DatabaseError(
            f"no Messages database at {path}\n"
            "Pass --db /path/to/chat.db if yours lives somewhere else."
        )
    try:
        with open(path, "rb") as fh:
            fh.read(16)
    except PermissionError:
        raise DatabaseError(FULL_DISK_ACCESS.strip()) from None
    return path


def from_backup(spec=None):
    """Resolve one iPhone backup, or explain how to make one.

    Several backups on a machine is normal — an old phone, a spare, one per
    family member — so an ambiguous answer is returned as a list for the caller
    to put in front of the user rather than guessed at here.
    """
    if spec:
        return backups.at(spec)
    found = backups.find_all()
    if not found:
        raise backups.BackupError(
            backups.NO_BACKUP.strip() + "\n\n" + backups.describe_search()
        )
    return found[0] if len(found) == 1 else found


def open_db(db_path):
    """Open a WAL-consistent read-only connection.

    `immutable=1` makes SQLite ignore chat.db-wal entirely, which silently drops
    every message written since the last checkpoint. Messages keeps a live WAL,
    so that is always the most recent conversation. Copy the whole set to a temp
    dir and open it `mode=ro`, which replays the WAL instead of ignoring it.
    """
    staged = tempfile.mkdtemp(prefix="wrapped-db-")
    dst = os.path.join(staged, "chat.db")
    shutil.copyfile(db_path, dst)
    for ext in ("-wal", "-shm"):
        if os.path.exists(db_path + ext):
            shutil.copyfile(db_path + ext, dst + ext)
    con = sqlite3.connect(f"file:{dst}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con, staged


def main(cfg, db=None):
    db_path = find_db(db)
    print(f"chat: {cfg.slug}  ({cfg.kind}, chat_ids={cfg.chat_ids})")
    print(f"reading {db_path}")
    con, staged = open_db(db_path)
    # The staged copy is a full duplicate of chat.db, which is routinely
    # gigabytes. It goes away even if a reconciliation gate raises.
    try:
        return _extract(cfg, con, db_path)
    finally:
        con.close()
        shutil.rmtree(staged, ignore_errors=True)


def _columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _col(con, name, table="message", alias="m"):
    """`m.<name>` if the database has that column, `NULL` if it does not.

    Apple adds columns to this schema with iOS releases — edited messages
    arrived in 16, threaded replies in 14 — and a backup from an older phone is
    missing whichever came later. Every one of them is optional to what this
    reads, so the absent ones become NULL instead of a query that will not run.
    """
    return f"{alias}.{name}" if name in _columns(con, table) else "NULL"


def _extract(cfg, con, db_path):
    ids = ",".join(str(int(i)) for i in cfg.chat_ids)

    # Selecting via `m.ROWID IN (subquery)` instead of joining chat_message_join
    # deduplicates for free: a message present in two of the merged threads would
    # otherwise be emitted twice. The m.ROWID tiebreak matters because merged
    # threads produce identical m.date values, and an unstable order would make
    # monologue and double-text counts differ between runs.
    expected_rows = con.execute(
        f"SELECT COUNT(DISTINCT message_id) FROM chat_message_join WHERE chat_id IN ({ids})"
    ).fetchone()[0]

    cur = con.execute(
        f"""
        SELECT m.ROWID              AS rowid,
               m.guid               AS guid,
               m.text               AS text,
               {_col(con, "attributedBody")}          AS attributed_body,
               m.handle_id          AS handle_id,
               m.is_from_me         AS is_from_me,
               m.date               AS date,
               {_col(con, "date_edited")}             AS date_edited,
               {_col(con, "associated_message_type")} AS amt,
               {_col(con, "associated_message_guid")} AS amg,
               {_col(con, "thread_originator_guid")}  AS reply_to,
               {_col(con, "expressive_send_style_id")} AS effect,
               {_col(con, "is_audio_message")}        AS is_audio,
               m.item_type          AS item_type,
               {_col(con, "group_title")}             AS group_title,
               h.id                 AS handle,
               (SELECT chat_id FROM chat_message_join cmj2
                 WHERE cmj2.message_id = m.ROWID
                   AND cmj2.chat_id IN ({ids}) LIMIT 1) AS src
        FROM message m
        LEFT JOIN handle h ON h.ROWID = m.handle_id
        WHERE m.ROWID IN (SELECT message_id FROM chat_message_join WHERE chat_id IN ({ids}))
        ORDER BY m.date ASC, m.ROWID ASC
        """
    )

    # Attachment mime types per message.
    attach = defaultdict(list)
    for mid, mime, fname, total in con.execute(
        f"""
        SELECT maj.message_id, a.mime_type, a.transfer_name, a.total_bytes
        FROM message_attachment_join maj
        JOIN attachment a ON a.ROWID = maj.attachment_id
        WHERE maj.message_id IN
              (SELECT message_id FROM chat_message_join WHERE chat_id IN ({ids}))
        """
    ):
        attach[mid].append({"mime": mime or "", "name": fname or "", "bytes": total or 0})

    messages, reactions, replies, events = [], [], [], []
    raw_person_counts = Counter()
    buckets = Counter()
    unknown_handles = Counter()
    n_rows = 0
    from_me_rows = 0
    blob_attempts = blob_failures = blob_recovered = 0
    seen_rowids = set()

    # guid -> message index, for resolving tapback targets and reply parents.
    by_guid = {}
    # normalized text -> list of message indices, for SMS text-tapback matching.
    by_text = defaultdict(list)

    # Streamed rather than fetchall()'d: every row carries an attributedBody
    # BLOB, and holding 150k of them resident is gigabytes.
    for r in cur:
        if r["rowid"] in seen_rowids:
            continue
        seen_rowids.add(r["rowid"])
        n_rows += 1

        # is_from_me is checked FIRST and that ordering is load-bearing. In a
        # DM, thousands of rows are is_from_me=1 while still carrying the other
        # party's handle; resolving by handle first would reattribute half of
        # my own messages to them. Conversely my own handles appear on
        # is_from_me=0 rows, so they are mapped in every config as well.
        if r["is_from_me"] == 1:
            person = cfg.me
            from_me_rows += 1
        else:
            person = cfg.handles.get(r["handle"] or "")
        if person is None:
            # System events legitimately carry no sender handle; only an
            # unattributed real message indicates a broken identity map.
            if (r["item_type"] or 0) == 0:
                unknown_handles[r["handle"]] += 1
            person = "Unknown"
        raw_person_counts[person] += 1

        text = r["text"]
        if not text:
            # Counted here rather than in a second pass over the rows, which is
            # what forced every BLOB to stay resident and doubled decode cost.
            blob = r["attributed_body"]
            if blob:
                blob_attempts += 1
                text = decode_attributed_body(blob)
                if text:
                    blob_recovered += 1
                else:
                    blob_failures += 1
        text = clean(text)

        ts = apple_ts(r["date"])
        amt = r["amt"] or 0
        item_type = r["item_type"] or 0

        # --- system events (renames, joins/leaves, group photo) ------------
        # Not chat messages. Must be filtered before anything else or they
        # land in the leaderboard as blank messages.
        if item_type != 0:
            events.append(
                {
                    "kind": ITEM_TYPE.get(item_type, f"type_{item_type}"),
                    "person": person if person != "Unknown" else None,
                    "ts": ts,
                    "title": clean(r["group_title"]) or None,
                }
            )
            buckets[f"event_{ITEM_TYPE.get(item_type, item_type)}"] += 1
            continue

        # --- structured tapback -------------------------------------------
        if 2000 <= amt <= 2007 or 3000 <= amt <= 3007:
            removed = amt >= 3000
            kind = TAPBACK_KIND.get(amt if not removed else amt - 1000, "other")
            target = r["amg"] or ""
            if "/" in target:
                target = target.split("/", 1)[1]
            reactions.append(
                {
                    "from": person,
                    "kind": kind,
                    "removed": removed,
                    "target_guid": target,
                    "ts": ts,
                    "source": "tapback",
                    "text": text,
                }
            )
            buckets["tapback_removed" if removed else "tapback"] += 1
            continue

        # --- SMS text tapback ---------------------------------------------
        m = TEXT_TAPBACK_RE.match(text) if text else None
        if m:
            reactions.append(
                {
                    "from": person,
                    "kind": TEXT_TAPBACK_KIND[m.group(1)],
                    "removed": False,
                    "target_guid": None,
                    "target_text": m.group(2).strip(),
                    "ts": ts,
                    "source": "sms_text",
                    "text": text,
                }
            )
            buckets["text_tapback"] += 1
            continue

        # --- other non-message events (stickers, app payloads, etc.) -------
        if amt not in (0,):
            buckets[f"assoc_{amt}"] += 1
            # These are not chat messages; keep them out of leaderboards.
            continue

        atts = attach.get(r["rowid"], [])
        idx = len(messages)
        msg = {
            "i": idx,
            "guid": r["guid"],
            "person": person,
            "ts": ts,
            "text": text,
            "len": len(text),
            "n_attach": len(atts),
            "attach": atts,
            "reply_to": r["reply_to"],
            "edited": bool(r["date_edited"]),
            "effect": r["effect"],
            "audio": bool(r["is_audio"]),
        }
        # Only carried for merged conversations. Two threads running in parallel
        # interleave in time, and the conversation-gap logic downstream must not
        # treat a message in thread A as a reply to one in thread B.
        if len(cfg.chat_ids) > 1:
            msg["src"] = r["src"]
        messages.append(msg)
        if r["guid"]:
            by_guid[r["guid"]] = idx
        if text:
            by_text[text.strip()].append(idx)

        if text:
            buckets["message"] += 1
        elif atts:
            buckets["attachment_only"] += 1
        else:
            buckets["empty"] += 1

    # --- resolve tapback targets -------------------------------------------
    resolved_tap = resolved_txt = 0
    for rx in reactions:
        tgt = None
        if rx.get("target_guid"):
            tgt = by_guid.get(rx["target_guid"])
            if tgt is not None:
                resolved_tap += 1
        elif rx.get("target_text"):
            cands = by_text.get(rx["target_text"])
            if cands:
                # The reaction always follows its target; take the newest one before it.
                prior = [c for c in cands if messages[c]["ts"] and rx["ts"] and messages[c]["ts"] <= rx["ts"]]
                tgt = (prior or cands)[-1]
                resolved_txt += 1
        rx["target"] = tgt
        rx["to"] = messages[tgt]["person"] if tgt is not None else None

    # --- resolve replies ----------------------------------------------------
    resolved_rep = 0
    for msg in messages:
        if not msg["reply_to"]:
            continue
        parent = by_guid.get(msg["reply_to"])
        if parent is None:
            continue
        resolved_rep += 1
        replies.append(
            {
                "from": msg["person"],
                "to": messages[parent]["person"],
                "child": msg["i"],
                "parent": parent,
                "dt": (msg["ts"] - messages[parent]["ts"]) if msg["ts"] and messages[parent]["ts"] else None,
            }
        )

    os.makedirs(cfg.data_dir, exist_ok=True)
    for name, payload in (
        ("messages.jsonl", messages),
        ("reactions.jsonl", reactions),
        ("replies.jsonl", replies),
        ("events.jsonl", events),
    ):
        with open(os.path.join(cfg.data_dir, name), "w", encoding="utf-8") as fh:
            for obj in payload:
                fh.write(json.dumps(obj, ensure_ascii=False) + "\n")

    # --- reconciliation -----------------------------------------------------
    accounted = sum(buckets.values())
    blob_fail_rate = (blob_failures / blob_attempts) if blob_attempts else 0.0
    report = {
        "chat": cfg.slug,
        "chat_ids": cfg.chat_ids,
        "db": db_path,
        "rows_fetched": n_rows,
        "rows_expected": expected_rows,
        "accounted": accounted,
        "buckets": dict(buckets),
        "messages": len(messages),
        "reactions": len(reactions),
        "replies": len(replies),
        "events": len(events),
        "raw_person_counts": dict(raw_person_counts),
        "expected_raw": cfg.expected_raw,
        "tapback_resolved": resolved_tap,
        "text_tapback_resolved": resolved_txt,
        "reply_resolved": resolved_rep,
        "unknown_handles": dict(unknown_handles),
        "text_recovered_from_blob": blob_recovered,
        "blob_attempts": blob_attempts,
        "blob_failures": blob_failures,
        "blob_failure_rate": round(blob_fail_rate, 5),
    }
    with open(os.path.join(cfg.data_dir, "extract_meta.json"), "w") as fh:
        json.dump(report, fh, indent=2)

    print("\n=== RECONCILIATION ===")
    print(f"rows fetched      {n_rows:,}  (expected {expected_rows:,})")
    print(f"accounted for     {accounted:,}")
    for k, v in sorted(buckets.items(), key=lambda kv: -kv[1]):
        print(f"  {k:<22} {v:,}")
    print(f"\nreal messages     {len(messages):,}")
    print(f"reactions         {len(reactions):,}  (tapback {resolved_tap} + text {resolved_txt} resolved)")
    print(f"replies resolved  {resolved_rep:,}")
    print(f"blob text         {blob_recovered:,} recovered, {blob_failures:,} failed "
          f"of {blob_attempts:,} ({blob_fail_rate:.2%})")
    print("\nper-person raw counts:")
    for p, n in raw_person_counts.most_common():
        print(f"  {p:<12} {n:>8,}")

    # --- hard gates ---------------------------------------------------------
    # These are self-computing rather than pinned to literal totals, which go
    # stale the moment the chat gets another message.
    if accounted != n_rows:
        raise ExtractError(f"bucket total {accounted} != rows {n_rows}")
    if n_rows != expected_rows:
        raise ExtractError(f"fetched {n_rows} but the database reports {expected_rows} distinct")
    if unknown_handles:
        raise ExtractError(
            f"unattributed handles sent real messages: {dict(unknown_handles)}\n"
            f"Add them to \"handles\" in {cfg.path} (use \"ignore\" for one-off guests)."
        )
    missing = [p for p in cfg.core if raw_person_counts.get(p, 0) == 0]
    if missing:
        raise ExtractError(f"core members with zero rows: {missing}")
    if raw_person_counts.get(cfg.me, 0) < from_me_rows:
        raise ExtractError(
            f"{cfg.me} has {raw_person_counts.get(cfg.me, 0)} rows "
            f"but {from_me_rows} are marked is_from_me"
        )
    lost_share = (blob_failures / len(messages)) if messages else 0.0
    rate_is_meaningful = blob_attempts >= MIN_BLOB_SAMPLE
    if blob_failures and (
        (rate_is_meaningful and blob_fail_rate >= MAX_BLOB_FAILURE_RATE)
        or lost_share >= MAX_LOST_TEXT_SHARE
    ):
        raise ExtractError(
            f"could not read the text of {blob_failures:,} messages "
            f"({blob_fail_rate:.1%} of {blob_attempts:,} that store their text in "
            f"Apple's binary format, {lost_share:.2%} of the conversation).\n"
            "They would appear on the page as blank messages and be missing from "
            "every word count.\n"
            "This usually means the decoder needs updating for a newer version of "
            "Messages — please open an issue with these numbers."
        )
    if blob_failures:
        # Below the thresholds, so it ships — but say so rather than let a few
        # blank messages be discovered on the finished page.
        print(
            f"\nnote: {blob_failures:,} message(s) had unreadable text and will be "
            f"blank ({lost_share:.3%} of the conversation)"
        )

    # --- soft baseline ------------------------------------------------------
    # Warn-only: chats grow, and a changed total is normal. What it still
    # catches is a person's count moving when it should not have.
    if cfg.expected_raw:
        drift = {
            p: (raw_person_counts.get(p, 0), exp)
            for p, exp in cfg.expected_raw.items()
            if raw_person_counts.get(p, 0) != exp
        }
        if drift:
            print("\nbaseline drift (expected as the chat grows):")
            for p, (got, exp) in sorted(drift.items()):
                print(f"  {p:<12} {got:>8,}  baseline {exp:>8,}  ({got - exp:+,})")
        else:
            print("\nbaseline matches exactly")

    print("\nreconciliation clean")
    return report
