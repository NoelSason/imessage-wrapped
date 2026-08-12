#!/usr/bin/env python3
"""Build scoped, human-readable digests for the judgment-layer subagents.

Each agent gets only the slice it needs, so none of them re-read the database
or load 110k messages into context.
"""

import json
import os
import random
from collections import Counter, defaultdict
from datetime import datetime


CFG = None
DATA = None
OUT = None
CORE = []

# The 400-message and 12-per-month samples were sized against a 110k-message
# chat. Much longer conversations push bits.md past what an agent can be asked
# to read closely, so the per-month figure scales down below.
MAX_SAMPLE_TOTAL = 400
MAX_SAMPLE_PER_MONTH = 12
MAX_MONTH_LINES = 480


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def ts(t):
    return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")


def main(cfg):
    global CFG, DATA, OUT, CORE
    CFG = cfg
    DATA = CFG.data_dir
    OUT = CFG.digest_dir
    CORE = CFG.core

    os.makedirs(OUT, exist_ok=True)
    msgs = [m for m in load("messages.jsonl") if m["person"] in CORE and m["ts"]]
    msgs.sort(key=lambda m: m["ts"])
    texted = [m for m in msgs if m["text"]]
    w = json.load(open(os.path.join(DATA, "wrapped.json"), encoding="utf-8"))
    rnd = random.Random(42)

    # ------------------------------------------------------------------
    # 1. Awards digest: the highest-signal individual messages.
    # ------------------------------------------------------------------
    lines = ["# AWARD CANDIDATES\n", "\n## Per-person stats\n"]
    for p in CORE:
        d = w["people"][p]
        lines.append(
            f"\n### {p}\n"
            f"- {d['messages']:,} messages ({d['share']}%), {d['words']:,} words, avg {d['avg_len']} chars\n"
            f"- reactions received {d['reactions_received']}, given {d['reactions_given']}, laughs {d['laughs_received']}\n"
            f"- replies received {d['replies_received']}, sent {d['replies_sent']}, median response {d['median_response_sec']}s\n"
            f"- peak hour {d['peak_hour']}:00, {d['night_msgs']} late-night msgs, {d['photos']} photos\n"
            f"- {d['double_texts']:,} double-texts, longest monologue {d['longest_monologue']} in a row\n"
            f"- {d['caps']} ALL-CAPS, {d['profanity']} swears, {d['questions']} questions, {d['links']} links\n"
            f"- signature words: {', '.join(x['k'] for x in d['signature_words'])}\n"
            f"- top emoji: {' '.join(x['k'] for x in d['top_emoji'])}\n"
        )

    lines.append("\n## Most-reacted messages\n")
    for m in w["reactions"]["most_reacted"]:
        lines.append(f"- [{ts(m['ts'])}] {m['person']} ({m['n']} reactions): {m['text'][:300]}\n")

    lines.append("\n## Most-replied-to messages\n")
    for m in w["replies"]["most_replied"]:
        lines.append(f"- [{ts(m['ts'])}] {m['person']} ({m['n']} replies): {m['text'][:300]}\n")

    lines.append("\n## Longest message per person\n")
    for p, m in w["superlatives"]["longest_per_person"].items():
        if m:
            lines.append(f"- {p} ({m['len']:,} chars) [{ts(m['ts'])}]: {m['text'][:500]}\n")

    lines.append("\n## Longest monologues\n")
    for p, ex in w["dynamics"]["monologue_example"].items():
        if ex:
            lines.append(f"- {p}, {ex['n']} in a row [{ts(ex['ts'])}]:\n")
            for t in ex["texts"][:10]:
                lines.append(f"    > {t[:160]}\n")

    write("awards.md", lines)

    # ------------------------------------------------------------------
    # 2. Eras digest: volume curve + a sample of messages per month.
    # ------------------------------------------------------------------
    by_month = defaultdict(list)
    for m in texted:
        by_month[datetime.fromtimestamp(m["ts"]).strftime("%Y-%m")].append(m)

    lines = ["# CHAT TIMELINE\n", "\n## Monthly volume\n"]
    for row in w["volume"]["by_month"]:
        bar = "#" * max(1, round(row["v"] / 120))
        lines.append(f"{row['m']}  {row['v']:>6,}  {bar}\n")

    if w["renames"]:
        lines.append("\n## Group name history (in order)\n")
        for r in w["renames"]:
            lines.append(f"- [{ts(r['ts'])}] {r['person'] or '?'}: \"{r['title']}\"\n")

    # Long-running chats have enough months that a fixed per-month sample runs
    # to thousands of lines; scale it down so the total stays readable.
    months = sorted(by_month)
    per_month = max(4, min(MAX_SAMPLE_PER_MONTH, MAX_MONTH_LINES // max(1, len(months))))
    lines.append(f"\n## Sampled messages per month ({per_month} random each)\n")
    for mo in months:
        pool = [m for m in by_month[mo] if 8 < len(m["text"]) < 220]
        if not pool:
            continue
        lines.append(f"\n### {mo}  ({len(by_month[mo]):,} msgs)\n")
        for m in rnd.sample(pool, min(per_month, len(pool))):
            lines.append(f"- {m['person']}: {m['text'][:180]}\n")

    lines.append("\n## Busiest days\n")
    for d in w["volume"]["busiest_days"]:
        lines.append(f"- {d['d']}: {d['v']:,} msgs  {d['breakdown']}\n")
    write("eras.md", lines)

    # ------------------------------------------------------------------
    # 3. Running-bits digest: recurring phrases + a broad random sample.
    # ------------------------------------------------------------------
    # Attribution is built in the same pass as the counts. Re-scanning every
    # message once per candidate phrase was 150 x len(texted) comparisons.
    phrases = Counter()
    phrase_who = defaultdict(Counter)
    for m in texted:
        t = m["text"].strip()
        if 6 <= len(t) <= 60:
            key = t.lower()
            phrases[key] += 1
            phrase_who[key][m["person"]] += 1

    lines = ["# RUNNING BITS AND INSIDE JOKES\n"]
    lines.append("\n## Most-repeated exact messages (said 8+ times)\n")
    for t, n in phrases.most_common(150):
        if n >= 8:
            lines.append(f"- x{n} \"{t}\"  {dict(phrase_who[t])}\n")

    pool = [m for m in texted if 12 < len(m["text"]) < 200]
    n_sample = min(MAX_SAMPLE_TOTAL, len(pool))
    lines.append(f"\n## Random sample across the whole chat ({n_sample} messages)\n")
    for m in sorted(rnd.sample(pool, min(MAX_SAMPLE_TOTAL, len(pool))), key=lambda m: m["ts"]):
        lines.append(f"- [{ts(m['ts'])}] {m['person']}: {m['text'][:180]}\n")

    lines.append("\n## Top bigrams per person\n")
    for p in CORE:
        bg = ", ".join(x["k"] for x in w["language"]["top_bigrams"][p])
        lines.append(f"- {p}: {bg}\n")
    write("bits.md", lines)

    # ------------------------------------------------------------------
    # 4. Quotes digest: dense sample of high-energy messages.
    # ------------------------------------------------------------------
    lines = ["# QUOTE CANDIDATES\n"]
    caps = [m for m in texted if len(m["text"]) > 10 and m["text"].upper() == m["text"]]
    lines.append(f"\n## ALL-CAPS outbursts (sample of {min(120, len(caps))})\n")
    for m in rnd.sample(caps, min(120, len(caps))):
        lines.append(f"- [{ts(m['ts'])}] {m['person']}: {m['text'][:200]}\n")

    qs = [m for m in texted if m["text"].endswith("?") and 15 < len(m["text"]) < 160]
    lines.append(f"\n## Questions (sample of {min(100, len(qs))})\n")
    for m in rnd.sample(qs, min(100, len(qs))):
        lines.append(f"- [{ts(m['ts'])}] {m['person']}: {m['text'][:200]}\n")

    mid = [m for m in texted if 60 < len(m["text"]) < 400]
    lines.append(f"\n## Longer takes (sample of {min(150, len(mid))})\n")
    for m in rnd.sample(mid, min(150, len(mid))):
        lines.append(f"- [{ts(m['ts'])}] {m['person']}: {m['text'][:350]}\n")
    write("quotes.md", lines)

    print("digests written to", OUT)
    for f in sorted(os.listdir(OUT)):
        print(f"  {f:<14}{os.path.getsize(os.path.join(OUT,f))/1024:>8.0f} KB")


def write(name, lines):
    with open(os.path.join(OUT, name), "w", encoding="utf-8") as fh:
        fh.writelines(lines)
