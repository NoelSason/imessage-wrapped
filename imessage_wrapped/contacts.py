#!/usr/bin/env python3
"""Look up display names for phone numbers and email addresses in Contacts.

This is a convenience only. Every name it produces is shown for confirmation
before it reaches a config, and a total failure here costs nothing but typing —
so every error path returns an empty map rather than raising.

Contacts stores one database per account (iCloud, On My Mac, Exchange, ...)
under ~/Library/Application Support/AddressBook/Sources/*/. They are merged,
earliest source first, so a name found in more than one place keeps the first.
"""

import glob
import os
import re
import shutil
import sqlite3
import tempfile

SOURCES = os.path.expanduser(
    "~/Library/Application Support/AddressBook/Sources/*/AddressBook-v22.abcddb"
)
LOCAL = os.path.expanduser("~/Library/Application Support/AddressBook/AddressBook-v22.abcddb")

# Phone numbers are stored however they were typed: "(555) 010-4477",
# "+1 555-010-4477", "5550104477". Messages hands us E.164. Comparing the last
# ten digits is what makes those the same key.
KEY_DIGITS = 10


def normalize(handle):
    """Reduce a handle to a comparable key. Emails lowercase, phones to digits."""
    h = (handle or "").strip().lower()
    if not h:
        return ""
    if "@" in h:
        return h
    digits = re.sub(r"\D", "", h)
    return digits[-KEY_DIGITS:] if len(digits) >= KEY_DIGITS else digits


def _name(first, last, nick, org):
    """Nickname wins — it is what you actually call them, which is what belongs
    on the page. Organization is the fallback for contacts with no human name."""
    for candidate in (nick, " ".join(p for p in (first, last) if p), org):
        if candidate and candidate.strip():
            return candidate.strip()
    return None


def _read(path):
    """Open one AddressBook database on a staged copy.

    The copy takes the -wal and -shm files with it. Without them the snapshot
    can miss every contact added since the last checkpoint, which in practice
    means it comes back empty.
    """
    staged = tempfile.mkdtemp(prefix="wrapped-ab-")
    try:
        dst = os.path.join(staged, "ab.db")
        shutil.copyfile(path, dst)
        for ext in ("-wal", "-shm"):
            if os.path.exists(path + ext):
                shutil.copyfile(path + ext, dst + ext)
        con = sqlite3.connect(f"file:{dst}?mode=ro", uri=True)
        try:
            out = {}
            for table, column in (
                ("ZABCDPHONENUMBER", "ZFULLNUMBER"),
                ("ZABCDEMAILADDRESS", "ZADDRESS"),
            ):
                rows = con.execute(
                    f"""
                    SELECT v.{column}, r.ZFIRSTNAME, r.ZLASTNAME, r.ZNICKNAME, r.ZORGANIZATION
                    FROM {table} v
                    JOIN ZABCDRECORD r ON r.Z_PK = v.ZOWNER
                    WHERE v.{column} IS NOT NULL
                    """
                )
                for value, first, last, nick, org in rows:
                    key = normalize(value)
                    name = _name(first, last, nick, org)
                    if key and name:
                        out.setdefault(key, name)
            return out
        finally:
            con.close()
    except Exception:
        # A locked, encrypted, schema-changed or permission-denied database is
        # not worth failing a run over.
        return {}
    finally:
        shutil.rmtree(staged, ignore_errors=True)


def _read_backup(path):
    """Open the Contacts database out of an iPhone backup.

    The phone's schema predates the Mac's and looks nothing like it: names live
    in ABPerson, and every phone number and email address is a row in one
    generic ABMultiValue table. Which `property` number means "phone" has moved
    between iOS versions, so rows are sorted by what the value looks like
    instead — an address with an @ in it is an email, and ten or more digits is
    a phone number. Anything else (a URL, a street address) normalizes to a key
    no iMessage handle can ever match, so it costs nothing to keep.
    """
    staged = tempfile.mkdtemp(prefix="wrapped-abk-")
    try:
        dst = os.path.join(staged, "ab.db")
        shutil.copyfile(path, dst)
        con = sqlite3.connect(f"file:{dst}?mode=ro", uri=True)
        try:
            out = {}
            rows = con.execute(
                """
                SELECT v.value, p.First, p.Last, p.Nickname, p.Organization
                FROM ABMultiValue v
                JOIN ABPerson p ON p.ROWID = v.record_id
                WHERE v.value IS NOT NULL
                """
            )
            for value, first, last, nick, org in rows:
                value = str(value)
                if "@" not in value and len(re.sub(r"\D", "", value)) < KEY_DIGITS:
                    continue
                key = normalize(value)
                name = _name(first, last, nick, org)
                if key and name:
                    out.setdefault(key, name)
            return out
        finally:
            con.close()
    except Exception:
        return {}
    finally:
        shutil.rmtree(staged, ignore_errors=True)


def load(backup=None):
    """Merged {normalized handle: display name} across every Contacts source.

    With a `backup.Backup`, the names come off the phone. Without one, they come
    from the Mac's own Contacts — and on a machine that has neither, an empty
    map means every name gets typed by hand, which works fine.
    """
    if backup is not None:
        path = backup.address_book()
        return _read_backup(path) if path else {}

    paths = sorted(glob.glob(SOURCES))
    if os.path.exists(LOCAL):
        paths.append(LOCAL)
    merged = {}
    for p in paths:
        for key, name in _read(p).items():
            merged.setdefault(key, name)
    return merged


def lookup(book, handle):
    return book.get(normalize(handle))


if __name__ == "__main__":
    book = load()
    print(f"{len(book)} contact handles across {len(sorted(glob.glob(SOURCES)))} source(s)")
