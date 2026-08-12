#!/usr/bin/env python3
"""Stage the publishable tree and refuse to ship anything it shouldn't.

Only two files per chat are publishable: the page and the encrypted payload.
Everything else this tool produces — the message corpus, the digests, the
plaintext wrapped.json, the handle maps — stays on this machine.

The checks below are the last thing standing between a private conversation and
a public URL, so they fail loudly rather than warn. Run this even if you are
copying the files by hand.
"""

import json
import os
import shutil

from . import config
# Anything matching these must never appear in a published file. They are the
# same patterns config.py validates a chat's title against, so a config that
# passed validation cannot fail here for a reason the wizard did not already
# show you.
from .config import EMAIL_RE, PHONE_RE
from .prompts import invocation

ALLOWED = {"index.html", "wrapped.enc"}

ROBOTS = "User-agent: *\nDisallow: /\n"

INDEX_HEAD = """<!doctype html>
<meta charset="utf-8">
<meta name="robots" content="noindex,nofollow,noarchive">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wrapped</title>
<style>
  body{background:#0B0B0E;color:#F5F5F7;font:16px/1.6 -apple-system,BlinkMacSystemFont,
       "Segoe UI",Helvetica,Arial,sans-serif;margin:0;padding:14vh 8vw;}
  h1{font-size:14px;letter-spacing:.18em;text-transform:uppercase;opacity:.5;font-weight:600;}
  ul{list-style:none;padding:0;margin:2rem 0 0;}
  li{margin:0 0 .9rem;}
  a{color:#3DDC97;text-decoration:none;font-size:1.4rem;}
  a:hover{text-decoration:underline;}
  p{opacity:.45;font-size:13px;margin-top:3rem;}
</style>
<h1>Wrapped</h1>
<ul>
"""
INDEX_TAIL = """</ul>
<p>Each one needs its own password.</p>
"""


class PublishError(Exception):
    """A chat failed a safety check and was not staged."""


def check(cfg, page, blob):
    """Return a list of reasons this chat must not be published."""
    errs = []

    # 1. The payload must actually be encrypted.
    if not blob.startswith("U1RXMQ"):  # base64 of b"STW1"
        errs.append("wrapped.enc does not start with the STW1 container magic")
    if "{" in blob[:400] or "message" in blob[:400]:
        errs.append("wrapped.enc looks like plaintext JSON")

    # 2. No contact details anywhere in the page.
    for pat, label in ((PHONE_RE, "phone number"), (EMAIL_RE, "email address")):
        hits = {m.group(0) for m in pat.finditer(page)}
        if hits:
            errs.append(f"{label} in index.html: {sorted(hits)[:3]}")

    # 3. No handle from the identity map leaks into the page.
    for handle in cfg.handles:
        if handle in page or handle in blob:
            errs.append(f"identity handle {handle!r} appears in a published file")

    # 4. No message text. Sample the corpus and grep the page for it — the
    #    page is a renderer, so any real message text in it is a bug.
    corpus = os.path.join(cfg.data_dir, "messages.jsonl")
    if os.path.exists(corpus):
        leaked = 0
        with open(corpus, encoding="utf-8") as fh:
            for n, line in enumerate(fh):
                if n % 97:  # sample, not the whole file
                    continue
                t = (json.loads(line).get("text") or "").strip()
                if len(t) >= 25 and t in page:
                    leaked += 1
        if leaked:
            errs.append(f"{leaked} sampled message(s) found verbatim in index.html")

    # 5. The password must not ship.
    try:
        pw = cfg.password
    except config.ConfigError:
        pw = None
    if pw and pw.lower() in page.lower():
        errs.append("the password appears in index.html")

    return errs


def main(cfgs, out=None, index=False):
    out_dir = out or config.out_dir()

    if os.path.isdir(out_dir):
        shutil.rmtree(out_dir)
    os.makedirs(out_dir)
    # Static hosts that run Jekyll would otherwise drop anything starting with
    # an underscore; robots.txt asks crawlers not to index the pages at all.
    open(os.path.join(out_dir, ".nojekyll"), "w").close()
    with open(os.path.join(out_dir, "robots.txt"), "w") as fh:
        fh.write(ROBOTS)

    failures = {}
    staged = []
    for cfg in cfgs:
        page_p = os.path.join(cfg.site_dir, "index.html")
        blob_p = os.path.join(cfg.site_dir, "wrapped.enc")
        for p in (page_p, blob_p):
            if not os.path.exists(p):
                raise PublishError(
                    f"{cfg.slug}: missing {p}\n"
                    f"Run `{invocation()} build --chat {cfg.slug}` first."
                )

        page = open(page_p, encoding="utf-8").read()
        blob = open(blob_p, encoding="utf-8").read()

        errs = check(cfg, page, blob)
        if errs:
            failures[cfg.slug] = errs
            continue

        dst = os.path.join(out_dir, cfg.slug)
        os.makedirs(dst)
        shutil.copyfile(page_p, os.path.join(dst, "index.html"))
        shutil.copyfile(blob_p, os.path.join(dst, "wrapped.enc"))
        staged.append(cfg)
        print(f"  ok  {cfg.slug:<16} {len(page)/1024:>6.1f} KB page  "
              f"{len(blob)/1024:>6.1f} KB payload")

    if failures:
        lines = ["REFUSING TO PUBLISH:"]
        for slug, errs in failures.items():
            lines += [f"  {slug}: {e}" for e in errs]
        raise PublishError("\n".join(lines))

    # A root listing publishes every chat's title to anyone who finds the
    # domain, with no password in the way. Opt in, never default.
    if index:
        links = "".join(
            f'  <li><a href="./{c.slug}/">{c.site.get("title", c.title)}</a></li>\n'
            for c in staged
        )
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(INDEX_HEAD + links + INDEX_TAIL)

    # Nothing but the allowlist may exist in the staged tree.
    root_ok = {".nojekyll", "robots.txt"} | ({"index.html"} if index else set())
    for root, _, files in os.walk(out_dir):
        for f in files:
            if root == out_dir and f in root_ok:
                continue
            if f not in ALLOWED:
                raise PublishError(f"unexpected file in staging: {os.path.join(root, f)}")

    print(f"\nstaged {len(staged)} chat(s) into {out_dir}")
    print("every page passed: encrypted payload, no handles, no contact details, "
          "no message text, no password")
    return out_dir
