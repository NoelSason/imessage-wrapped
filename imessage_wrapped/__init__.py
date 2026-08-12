"""iMessage Wrapped — turn a conversation into a password-gated static page.

Nothing in this package sends anything anywhere. It reads a local copy of your
Messages database, writes its intermediate files under `data/`, and produces a
single encrypted payload plus a page that decrypts it in the reader's browser.
"""

__version__ = "1.0.0"
