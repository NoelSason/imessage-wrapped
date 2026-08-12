#!/usr/bin/env python3
"""Merge the judgment-layer output into wrapped.json and validate it.

Agents write prose and pick quotes; they are not trusted for numbers or for
content policy. This step verifies every quote they used actually appears in
the corpus and strips anything blocklisted before it can reach the page.
"""

import json
import os
import re

from .config import DISPLAY_BLOCKLIST, UNCENSORED


class BuildError(Exception):
    """The judgment pass produced output that must not be shipped."""

# Fraction of submitted quotes that may fail corpus verification before the
# build is treated as a failure rather than a thin page. An agent that invents
# quotes otherwise degrades silently into empty sections.
MAX_DROP_RATE = 0.30


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def clean_ok(text):
    """False if the text contains a blocklisted term."""
    if UNCENSORED:
        return True
    toks = re.findall(r"[a-z']+", (text or "").lower())
    if any(t in DISPLAY_BLOCKLIST for t in toks):
        return False
    return not re.search(r"n[i1]gg|f[a4]gg|retard|ch[i1]nk|tr[a4]nny", (text or "").lower())


def main(cfg, strict=False):
    DATA = cfg.data_dir
    CORE = cfg.core

    wrapped = json.load(open(os.path.join(DATA, "wrapped.json"), encoding="utf-8"))

    corpus = set()
    with open(os.path.join(DATA, "messages.jsonl"), encoding="utf-8") as fh:
        for line in fh:
            t = norm(json.loads(line).get("text"))
            if t:
                corpus.add(t)

    tally = {"submitted": 0, "dropped": 0}

    def quote_real(q):
        """A quote counts as real if it matches a message, or is a clean prefix of one."""
        tally["submitted"] += 1
        n = norm(q)
        ok = False
        if n:
            if n in corpus:
                ok = True
            elif len(n) > 24:
                ok = any(c.startswith(n) for c in corpus if len(c) >= len(n))
        if not ok:
            tally["dropped"] += 1
        return ok

    report = {"loaded": [], "dropped": []}

    # ---- awards -------------------------------------------------------
    path = os.path.join(DATA, "awards.json")
    if os.path.exists(path):
        a = json.load(open(path, encoding="utf-8"))
        kept = []
        for aw in a.get("awards", []):
            if aw.get("person") not in CORE:
                report["dropped"].append(f"award (unknown person): {aw.get('title')}")
                continue
            if not all(clean_ok(aw.get(k)) for k in ("title", "stat", "blurb")):
                report["dropped"].append(f"award (blocklist): {aw.get('title')}")
                continue
            kept.append(aw)
        groups = [g for g in a.get("group_awards", [])
                  if all(clean_ok(g.get(k)) for k in ("title", "stat", "blurb"))]
        wrapped["awards"] = {"awards": kept, "group_awards": groups}
        report["loaded"].append(f"awards: {len(kept)} personal, {len(groups)} group")

    # ---- eras ---------------------------------------------------------
    path = os.path.join(DATA, "eras.json")
    if os.path.exists(path):
        e = json.load(open(path, encoding="utf-8"))
        eras = []
        for era in e.get("eras", []):
            if not all(clean_ok(era.get(k)) for k in ("name", "summary")):
                report["dropped"].append(f"era (blocklist): {era.get('name')}")
                continue
            era["evidence"] = [q for q in era.get("evidence", []) if clean_ok(q) and quote_real(q)]
            eras.append(era)
        wrapped["eras"] = eras
        wrapped["timeline_moments"] = [
            m for m in e.get("timeline_moments", [])
            if all(clean_ok(m.get(k)) for k in ("label", "detail"))
        ]
        total = sum(x.get("messages", 0) for x in eras)
        report["loaded"].append(
            f"eras: {len(eras)} covering {total:,} messages "
            f"({'matches' if total == wrapped['meta']['analyzed_messages'] else 'MISMATCH vs'} corpus)"
        )

    # ---- bits ---------------------------------------------------------
    path = os.path.join(DATA, "bits.json")
    if os.path.exists(path):
        b = json.load(open(path, encoding="utf-8"))
        out = {}

        bits = []
        for x in b.get("running_bits", []):
            if not all(clean_ok(x.get(k)) for k in ("name", "description")):
                report["dropped"].append(f"bit (blocklist): {x.get('name')}")
                continue
            x["evidence"] = [q for q in x.get("evidence", []) if clean_ok(q) and quote_real(q)]
            bits.append(x)
        out["running_bits"] = bits

        phrases = []
        for c in b.get("catchphrases", []):
            if not clean_ok(c.get("phrase")) or not clean_ok(c.get("note")):
                report["dropped"].append(f"catchphrase (blocklist): {c.get('phrase')}")
                continue
            if not quote_real(c.get("phrase")):
                report["dropped"].append(f"catchphrase (not in corpus): {c.get('phrase')}")
                continue
            phrases.append(c)
        out["catchphrases"] = phrases

        out["themes"] = [t for t in b.get("themes", [])
                         if all(clean_ok(t.get(k)) for k in ("name", "description"))]

        hof = []
        for q in b.get("hall_of_fame", []):
            if not clean_ok(q.get("text")) or not clean_ok(q.get("why")):
                report["dropped"].append(f"hof (blocklist): {str(q.get('text'))[:40]}")
                continue
            if not quote_real(q.get("text")):
                report["dropped"].append(f"hof (NOT IN CORPUS): {str(q.get('text'))[:60]}")
                continue
            hof.append(q)
        out["hall_of_fame"] = hof

        wrapped["bits"] = out
        report["loaded"].append(
            f"bits: {len(bits)} bits, {len(phrases)} catchphrases, "
            f"{len(out['themes'])} themes, {len(hof)} hall-of-fame"
        )

    with open(os.path.join(DATA, "wrapped.json"), "w", encoding="utf-8") as fh:
        json.dump(wrapped, fh, ensure_ascii=False, separators=(",", ":"))

    print(f"=== BUILD  {cfg.slug} ===")
    for line in report["loaded"]:
        print("  +", line)
    if report["dropped"]:
        print(f"\n  dropped {len(report['dropped'])}:")
        for line in report["dropped"]:
            print("    -", line)
    else:
        print("\n  nothing dropped")

    rate = tally["dropped"] / tally["submitted"] if tally["submitted"] else 0.0
    print(
        f"\nquote verification: {tally['submitted'] - tally['dropped']}/{tally['submitted']} "
        f"found in corpus ({rate:.0%} dropped)"
    )
    print(f"wrapped.json  {os.path.getsize(os.path.join(DATA,'wrapped.json'))/1024:.0f} KB")

    if strict and tally["submitted"] and rate > MAX_DROP_RATE:
        raise BuildError(
            f"{rate:.0%} of quotes were not found in the corpus, "
            f"over the {MAX_DROP_RATE:.0%} limit. The judgment pass is inventing quotes; "
            "re-run it rather than shipping half-empty sections."
        )
