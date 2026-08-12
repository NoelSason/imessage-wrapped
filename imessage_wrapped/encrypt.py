#!/usr/bin/env python3
"""Encrypt the Wrapped payload for publication.

Produces site/wrapped.enc, which is what actually ships. The plaintext
wrapped.json never leaves this machine.

Container layout (raw bytes, then base64 for transport):
    magic  "STW1"            4 bytes
    iters  uint32 big-endian 4 bytes
    salt                    16 bytes
    iv                      12 bytes
    ciphertext + GCM tag    rest

The payload is gzipped before encryption. Key derivation is PBKDF2-HMAC-SHA256,
matching what WebCrypto does in the browser, so the site can decrypt this with
nothing but the password.
"""

import base64
import gzip
import os
import secrets
import struct

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"STW1"
ITERATIONS = 600_000


def normalize(password: str) -> str:
    """Case- and whitespace-insensitive.

    The password is a word people type on phones; exact-case matching just
    means failed unlocks over an autocapitalized first letter. The site applies
    this same normalization before deriving the key.
    """
    return password.strip().upper()


def derive(password: str, salt: bytes, iterations: int) -> bytes:
    return PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations
    ).derive(normalize(password).encode("utf-8"))


def encrypt(plaintext: bytes, password: str) -> bytes:
    salt = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    key = derive(password, salt, ITERATIONS)
    blob = AESGCM(key).encrypt(iv, plaintext, None)
    return MAGIC + struct.pack(">I", ITERATIONS) + salt + iv + blob


def decrypt(container: bytes, password: str) -> bytes:
    assert container[:4] == MAGIC, "bad magic — not a Wrapped container"
    iterations = struct.unpack(">I", container[4:8])[0]
    salt, iv, blob = container[8:24], container[24:36], container[36:]
    key = derive(password, salt, iterations)
    return AESGCM(key).decrypt(iv, blob, None)


def main(cfg, password=None):
    password = password or cfg.password

    src = os.path.join(cfg.data_dir, "wrapped.json")
    raw = open(src, "rb").read()
    packed = gzip.compress(raw, 9)
    container = encrypt(packed, password)

    # Round-trip before writing anything, so a broken build never ships.
    assert gzip.decompress(decrypt(container, password)) == raw, "round-trip failed"
    for variant in (password.lower(), password.title(), f"  {password}  "):
        assert gzip.decompress(decrypt(container, variant)) == raw, f"case/space variant failed: {variant!r}"
    try:
        decrypt(container, password + "x")
    except Exception:
        pass  # expected: a wrong password must fail to decrypt
    else:
        raise AssertionError("SECURITY FAILURE: wrong password decrypted successfully")

    os.makedirs(cfg.site_dir, exist_ok=True)
    out = os.path.join(cfg.site_dir, "wrapped.enc")
    with open(out, "w") as fh:
        fh.write(base64.b64encode(container).decode("ascii"))

    print(f"plaintext   {len(raw)/1024:>8.1f} KB")
    print(f"gzipped     {len(packed)/1024:>8.1f} KB")
    print(f"encrypted   {os.path.getsize(out)/1024:>8.1f} KB  -> {out}")
    print(f"pbkdf2      {ITERATIONS:,} iterations, SHA-256")
    print("round-trip  OK (correct password decrypts, wrong password rejected)")
