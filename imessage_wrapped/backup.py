#!/usr/bin/env python3
"""Read an iPhone backup instead of a Mac's Messages database.

A local backup made by Finder, iTunes or the Apple Devices app contains
`sms.db` — the same schema as the `chat.db` on a Mac, written by the same code
on the phone. So the whole pipeline works off a Windows or Linux machine with
no Mac anywhere in the picture, provided a backup exists.

Backups do not store files under their real names. Every file is named for the
SHA-1 of `<domain>-<path within domain>` and filed under the first two
characters of that hash, so `sms.db` is always at the same place in every
backup ever made. The hashes are computed here rather than pasted in, because a
constant nobody can verify is a constant nobody can fix.

Encrypted backups are recognised and refused. Their contents are AES-encrypted
per-file with keys wrapped in the keybag, and decrypting them needs the
backup password plus a pile of crypto this tool has no business doing.
"""

import hashlib
import os
import plistlib
import sys
from datetime import datetime

# Where the backup tools put things, per platform. The Microsoft Store build of
# Apple Devices and the older iTunes installer disagree, so both are checked.
WINDOWS_ROOTS = (
    r"%USERPROFILE%\Apple\MobileSync\Backup",
    r"%APPDATA%\Apple Computer\MobileSync\Backup",
    r"%USERPROFILE%\AppData\Roaming\Apple Computer\MobileSync\Backup",
)
MAC_ROOTS = ("~/Library/Application Support/MobileSync/Backup",)


def domain_hash(domain, relative):
    """The name a backup files `<domain>/<relative>` under."""
    return hashlib.sha1(f"{domain}-{relative}".encode()).hexdigest()


SMS_DB = domain_hash("HomeDomain", "Library/SMS/sms.db")
ADDRESS_BOOK = domain_hash("HomeDomain", "Library/AddressBook/AddressBook.sqlitedb")


class BackupError(Exception):
    """A backup is missing, unreadable, or encrypted."""


def roots():
    """Every directory that might hold backups on this machine."""
    raw = WINDOWS_ROOTS if os.name == "nt" else MAC_ROOTS
    out = []
    for r in raw:
        path = os.path.expanduser(os.path.expandvars(r))
        # expandvars leaves an unset %VAR% in place, which would be a
        # nonsense path rather than a missing one.
        if "%" in path or not os.path.isdir(path):
            continue
        if path not in out:
            out.append(path)
    return out


class Backup:
    """One backup directory, with the bits needed to describe it to a human."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.info = _plist(os.path.join(self.path, "Info.plist"))
        self.manifest = _plist(os.path.join(self.path, "Manifest.plist"))

    @property
    def device(self):
        return (self.info.get("Device Name")
                or self.info.get("Product Name")
                or os.path.basename(self.path)[:8])

    @property
    def encrypted(self):
        return bool(self.manifest.get("IsEncrypted"))

    @property
    def date(self):
        """When the backup was last written, as a datetime or None.

        The Info.plist date is what the backup itself claims. It is missing
        often enough — a backup interrupted partway, an older format — that the
        directory's own mtime is worth falling back to.
        """
        for value in (self.info.get("Last Backup Date"), self.manifest.get("Date")):
            if isinstance(value, datetime):
                return value
        try:
            return datetime.fromtimestamp(os.path.getmtime(self.path))
        except OSError:
            return None

    @property
    def age_days(self):
        when = self.date
        return None if when is None else (datetime.now() - when).days

    def describe(self):
        when = self.date
        stamp = when.strftime("%d %b %Y") if when else "date unknown"
        bits = [self.device, stamp]
        if self.encrypted:
            bits.append("ENCRYPTED")
        return "  ".join(bits)

    def file(self, sha1):
        """Locate one hashed file. Backups nest by hash prefix; very old ones
        were flat, and both layouts still turn up on people's drives."""
        for candidate in (os.path.join(self.path, sha1[:2], sha1),
                          os.path.join(self.path, sha1)):
            if os.path.isfile(candidate):
                return candidate
        return None

    def messages(self):
        """Path to this backup's `sms.db`. Raises if it is not usable."""
        if self.encrypted:
            raise BackupError(ENCRYPTED.strip())
        path = self.file(SMS_DB)
        if not path:
            raise BackupError(
                f"{self.path}\nis a backup, but has no messages database in it.\n"
                "That usually means the backup did not finish. Back the phone up "
                "again and let it run to the end."
            )
        return path

    def address_book(self):
        """Path to this backup's Contacts database, or None. Never raises —
        names are a convenience and typing them by hand costs nothing but time."""
        return None if self.encrypted else self.file(ADDRESS_BOOK)


ENCRYPTED = """
That backup is encrypted, so nothing in it can be read without Apple's key.

To make a readable one:

  1. Open Apple Devices (or iTunes) and select your iPhone.
  2. Find "Encrypt local backup" and turn it OFF.
     It will ask for the backup password you set — you need that password.
  3. Click "Back Up Now" and wait for it to finish.
  4. Run this again.

If you don't remember the backup password, nobody can recover it — not Apple,
not this tool. Reset it on the phone: Settings -> General -> Transfer or Reset
iPhone -> Reset -> Reset All Settings. That clears the backup password without
touching your messages, photos or apps, then back up again with encryption off.
"""


def _plist(path):
    try:
        with open(path, "rb") as fh:
            return plistlib.load(fh)
    except Exception:
        # A backup with no readable Info.plist is still a backup; it just has
        # to be described by its folder name.
        return {}


def _looks_like_backup(path):
    if not os.path.isdir(path):
        return False
    return any(os.path.exists(os.path.join(path, f))
               for f in ("Manifest.plist", "Manifest.db", "Info.plist", "Status.plist"))


def find_all():
    """Every backup on this machine, most recent first."""
    found = []
    for root in roots():
        try:
            entries = sorted(os.listdir(root))
        except OSError:
            continue
        for name in entries:
            path = os.path.join(root, name)
            if _looks_like_backup(path):
                found.append(Backup(path))
    found.sort(key=lambda b: b.date or datetime.min, reverse=True)
    return found


def at(path):
    """Treat an explicit path as a backup, whether it is the backup folder or
    the folder full of backup folders."""
    path = os.path.abspath(os.path.expanduser(os.path.expandvars(path)))
    if not os.path.isdir(path):
        raise BackupError(f"no folder at {path}")
    if _looks_like_backup(path):
        return Backup(path)
    inner = [Backup(os.path.join(path, n)) for n in sorted(os.listdir(path))
             if _looks_like_backup(os.path.join(path, n))]
    if not inner:
        raise BackupError(
            f"{path}\ndoes not look like an iPhone backup — there is no "
            "Manifest.plist in it.\nPick the folder your backup tool wrote, or "
            "the folder that contains it."
        )
    inner.sort(key=lambda b: b.date or datetime.min, reverse=True)
    return inner[0] if len(inner) == 1 else inner


NO_BACKUP = """
No iPhone backup found on this computer, so there are no messages to read yet.

Making one takes one pass with a cable:

  1. Install "Apple Devices" from the Microsoft Store (on Windows), open it,
     and plug the iPhone in with a cable.
  2. Tap "Trust" on the phone when it asks.
  3. Click the iPhone in the sidebar, then "General".
  4. Choose "Back up all of the data on your iPhone to this computer".
  5. Leave "Encrypt local backup" UNCHECKED — this tool cannot read an
     encrypted backup.
  6. Click "Back Up Now" and wait. An hour is normal the first time.
  7. Run this again.

Step by step, in more detail, in WINDOWS.md next to this file.
"""


def describe_search():
    """Where we looked, for an error message worth reading."""
    where = roots()
    if not where:
        candidates = WINDOWS_ROOTS if os.name == "nt" else MAC_ROOTS
        return "Looked for backups in:\n" + "\n".join(f"    {c}" for c in candidates)
    return "Looked in:\n" + "\n".join(f"    {w}" for w in where)


if __name__ == "__main__":
    backups = find_all()
    if not backups:
        print(NO_BACKUP.strip(), file=sys.stderr)
        print("\n" + describe_search(), file=sys.stderr)
        raise SystemExit(1)
    for b in backups:
        print(f"{b.describe():<52} {b.path}")
