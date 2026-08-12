#!/usr/bin/env python3
"""The no-Mac path: reading messages out of an iPhone backup.

Run it with:  python3 tests/test_backup.py

This is the whole Windows story, so it is tested from a machine that is not
Windows: a backup is just a directory of hash-named files, and building a
synthetic one exercises every part of the path that could break — discovery,
the hashed layout, encrypted backups, Contacts off the phone, and a database
from an older iOS that is missing columns the extractor asks for.
"""

import os
import plistlib
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import make_fixture  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark}  {label}" + (f"  ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def make_backup(root, chat_db, *, name="Test iPhone", encrypted=False, days_old=0,
                address_book=True, flat=False):
    """Assemble a directory shaped exactly like one Apple's tools write."""
    from imessage_wrapped import backup

    path = os.path.join(root, "00008030-000A1B2C3D4E5F60")
    os.makedirs(path, exist_ok=True)

    def place(sha1, src):
        dst = os.path.join(path, sha1) if flat else os.path.join(path, sha1[:2], sha1)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        return dst

    place(backup.SMS_DB, chat_db)
    if address_book:
        place(backup.ADDRESS_BOOK, make_address_book(root))

    when = datetime.now() - timedelta(days=days_old)
    with open(os.path.join(path, "Info.plist"), "wb") as fh:
        plistlib.dump({"Device Name": name, "Product Name": "iPhone",
                       "Last Backup Date": when}, fh)
    with open(os.path.join(path, "Manifest.plist"), "wb") as fh:
        plistlib.dump({"IsEncrypted": encrypted, "Date": when}, fh)
    return path


def make_address_book(root):
    """The phone's Contacts schema, which looks nothing like the Mac's."""
    path = os.path.join(root, "AddressBook.sqlitedb")
    if os.path.exists(path):
        return path
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE ABPerson (ROWID INTEGER PRIMARY KEY, First TEXT, Last TEXT,
                               Middle TEXT, Nickname TEXT, Organization TEXT);
        CREATE TABLE ABMultiValue (UID INTEGER PRIMARY KEY, record_id INTEGER,
                                   property INTEGER, label INTEGER, value TEXT);
        """
    )
    con.execute("INSERT INTO ABPerson VALUES (1,'Robin','Vale',NULL,NULL,NULL)")
    con.execute("INSERT INTO ABPerson VALUES (2,NULL,NULL,NULL,NULL,'Dentist')")
    con.execute("INSERT INTO ABMultiValue VALUES (1,1,3,0,'+1 (555) 000-0002')")
    con.execute("INSERT INTO ABMultiValue VALUES (2,1,4,0,'Robin@Example.com')")
    con.execute("INSERT INTO ABMultiValue VALUES (3,2,3,0,'+1 (555) 000-0009')")
    # A street address: it must not become a name for some unrelated handle.
    con.execute("INSERT INTO ABMultiValue VALUES (4,1,5,0,'12 Fleet St')")
    con.commit()
    con.close()
    return path


def strip_column(src, dst, column):
    """A copy of the database with one column gone, as an older iOS would have."""
    shutil.copyfile(src, dst)
    con = sqlite3.connect(dst)
    con.execute(f"ALTER TABLE message DROP COLUMN {column}")
    con.commit()
    con.close()


def run():
    work = tempfile.mkdtemp(prefix="wrapped-backup-")
    os.environ["WRAPPED_HOME"] = work

    from imessage_wrapped import backup, config, contacts, discover, extract, palette

    try:
        chat_db = os.path.join(work, "fixture", "chat.db")
        info = make_fixture.build(chat_db)
        root = os.path.join(work, "MobileSync", "Backup")

        print("\nhashed layout")
        check("sms.db hash matches Apple's",
              backup.SMS_DB == "3d0d7e5fb2ce288813306e4d4636395e047a3d28", backup.SMS_DB)
        check("AddressBook hash matches Apple's",
              backup.ADDRESS_BOOK == "31bb7ba8914766d4ba40d6dfb6113c8b614be442",
              backup.ADDRESS_BOOK)

        print("\ndiscovery")
        path = make_backup(root, chat_db, days_old=2)
        bk = backup.at(root)
        check("found from the folder above it", getattr(bk, "path", None) == path)
        check("device name read", bk.device == "Test iPhone", bk.device)
        check("recognised as unencrypted", not bk.encrypted)
        check("age reported", bk.age_days == 2, str(bk.age_days))
        check("described for a human", "Test iPhone" in bk.describe(), bk.describe())
        check("found from its own folder", backup.at(path).path == path)
        check("messages located", os.path.isfile(bk.messages()))

        print("\nthe pipeline runs off it")
        convos, mine = discover.scan(bk.messages(), min_messages=10)
        check("both conversations found", len(convos) == 2, f"got {len(convos)}")
        check("own address detected", info["me"] in mine, str(mine))

        print("\ncontacts off the phone")
        book = contacts.load(bk)
        check("phone number resolves", contacts.lookup(book, "+15550000002") == "Robin Vale",
              str(book))
        check("email resolves", contacts.lookup(book, "robin@example.com") == "Robin Vale")
        check("organization used when there is no name",
              "Dentist" in book.values())
        check("a street address is not treated as a handle",
              all(len(k) >= 10 or "@" in k for k in book))

        print("\nolder iOS, missing columns")
        old = os.path.join(work, "fixture", "old.db")
        strip_column(chat_db, old, "date_edited")
        group = next(c for c in convos if c.is_group)
        handles = {h: n for h, n in
                   {"+15550000002": "Robin", "+15550000003": "Sam"}.items()
                   if h in group.handles}
        handles[info["me"]] = "Alex"
        core = ["Alex"] + sorted(set(handles.values()) - {"Alex"})
        cfg = config.Chat({
            "slug": "old-phone", "kind": "group", "title": "Test Group",
            "chat_ids": group.chat_ids, "me": "Alex", "core": core,
            "handles": handles, "colors": palette.assign(core, "Alex"),
        }, config.path_for("old-phone"))
        check("config validates", not cfg.errors(), str(cfg.errors()))
        cfg.save()
        report = extract.main(cfg, old)
        check("extract survives a database with no date_edited",
              report["accounted"] == report["rows_fetched"],
              f"{report['accounted']}/{report['rows_fetched']}")

        print("\nencrypted backups are refused, not crashed on")
        enc_root = os.path.join(work, "Encrypted")
        make_backup(enc_root, chat_db, name="Locked iPhone", encrypted=True)
        locked = backup.at(enc_root)
        check("recognised as encrypted", locked.encrypted)
        check("shown as encrypted", "ENCRYPTED" in locked.describe(), locked.describe())
        try:
            locked.messages()
            check("refused with instructions", False, "no error raised")
        except backup.BackupError as exc:
            check("refused with instructions", "Encrypt local backup" in str(exc))
        check("no contacts read from an encrypted backup",
              contacts.load(locked) == {})

        print("\nolder flat backups")
        flat_root = os.path.join(work, "Flat")
        make_backup(flat_root, chat_db, flat=True)
        check("un-nested layout still found",
              os.path.isfile(backup.at(flat_root).messages()))

        print("\nnothing there at all")
        empty = os.path.join(work, "Empty")
        os.makedirs(empty, exist_ok=True)
        try:
            backup.at(empty)
            check("a folder that is not a backup says so", False, "no error raised")
        except backup.BackupError as exc:
            check("a folder that is not a backup says so", "Manifest.plist" in str(exc))
        check("the how-to-make-one text names the app",
              "Apple Devices" in backup.NO_BACKUP)

    finally:
        shutil.rmtree(work, ignore_errors=True)

    print()
    if FAILURES:
        print(f"{len(FAILURES)} failed: {', '.join(FAILURES)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
