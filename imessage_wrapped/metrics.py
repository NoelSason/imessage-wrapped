#!/usr/bin/env python3
"""Compute the full statistic set for one chat's Wrapped.

Reads the canonical dataset produced by extract.py and writes wrapped.json,
the single payload the site renders. All numbers are deterministic.
"""

import json
import math
import os
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from .config import DISPLAY_BLOCKLIST, UNCENSORED, displayable  # noqa: F401  (re-exported)

# Set by main() from the chat config; module-level so the helpers below can see
# them without threading an argument through every call site.
CFG = None
DATA = None
CORE = []
COLORS = {}

# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

STOPWORDS = set(
    """
a an and are as at be been but by for from had has have he her his i if in is it its
me my no not of on or our so than that the their them then there these they this to
was we were what when where which who will with you your im ist dont cant its u ur
do does did done just get got go going gonna would could should about all also am any
be being can come came day even every from give had here how into like ll make many
more most much need never now only other out over own re s said same see she some t
take tell than them think time too two up us use very want way well what why yes yet
ve d m o y
""".split()
)

WORD_RE = re.compile(r"[a-z']+")
URL_RE = re.compile(r"https?://\S+")

# Emoji + pictographic ranges.
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U00002600-\U000026FF"
    "\U00002700-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "]"
)

# Skin-tone modifiers and variation selectors are not standalone emoji; counting
# them as such puts "🏿" on the leaderboard next to real emoji.
EMOJI_SKIP = set("\U0001F3FB\U0001F3FC\U0001F3FD\U0001F3FE\U0001F3FF️︎‍")

PROFANITY = {
    "fuck", "fucking", "fucked", "fuckin", "shit", "bitch", "ass", "damn",
    "hell", "crap", "dick", "bastard", "piss", "wtf", "stfu", "fk", "af",
}

LAUGH_RE = re.compile(r"\b(lol|lmao|lmfao|haha+|hehe+|rofl|lmaoo+|ahaha+)\b", re.I)
LAUGH_EMOJI = {"😂", "🤣", "💀", "😭"}

FILLER_TERMS = {
    "bro": re.compile(r"\bbro+\b", re.I),
    "bruh": re.compile(r"\bbruh+\b", re.I),
    "lol": re.compile(r"\blol+\b", re.I),
    "lmao": re.compile(r"\blmao+\b", re.I),
    "fr": re.compile(r"\bfr+\b", re.I),
    "ngl": re.compile(r"\bngl\b", re.I),
    "yeah": re.compile(r"\byea+h*\b", re.I),
    "nah": re.compile(r"\bnah+\b", re.I),
    "ok": re.compile(r"\bo+k+(ay)?\b", re.I),
    "wait": re.compile(r"\bwait\b", re.I),
    "guys": re.compile(r"\bguys\b", re.I),
    "sorry": re.compile(r"\bsorry\b", re.I),
    "dude": re.compile(r"\bdude\b", re.I),
    "wtf": re.compile(r"\bwtf\b", re.I),
}

# A new conversation is considered to start after this much silence.
CONVO_GAP = 3 * 3600


def load(name):
    path = os.path.join(DATA, name)
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def dt(ts):
    return datetime.fromtimestamp(ts)


def top(counter, n=15, filtered=False):
    items = counter.most_common(n * 3 if filtered else n)
    if filtered:
        items = [(k, v) for k, v in items if displayable(k)][:n]
    return [{"k": k, "v": v} for k, v in items]


def pct(a, b):
    return round(100 * a / b, 1) if b else 0.0


def main(cfg):
    global CFG, DATA, CORE, COLORS
    CFG = cfg
    DATA = CFG.data_dir
    CORE = CFG.core
    COLORS = CFG.colors

    msgs = [m for m in load("messages.jsonl") if m["person"] in CORE and m["ts"]]
    msgs.sort(key=lambda m: m["ts"])
    rxs = load("reactions.jsonl")
    reps = load("replies.jsonl")
    events = load("events.jsonl")

    by_i = {m["i"]: m for m in msgs}
    total = len(msgs)
    out = {"meta": {}, "people": {}, "colors": COLORS}

    first, last = msgs[0], msgs[-1]
    span_days = (dt(last["ts"]) - dt(first["ts"])).days + 1

    # -----------------------------------------------------------------
    # Volume
    # -----------------------------------------------------------------
    per_person = Counter(m["person"] for m in msgs)
    chars = Counter()
    words_total = Counter()
    for m in msgs:
        chars[m["person"]] += m["len"]
        words_total[m["person"]] += len(m["text"].split())

    by_day = Counter()
    by_month = Counter()
    by_hour = Counter()
    by_weekday = Counter()
    by_year = Counter()
    person_hour = defaultdict(Counter)
    person_weekday = defaultdict(Counter)
    person_month = defaultdict(Counter)
    person_day = defaultdict(Counter)

    for m in msgs:
        d = dt(m["ts"])
        day = d.strftime("%Y-%m-%d")
        month = d.strftime("%Y-%m")
        by_day[day] += 1
        by_month[month] += 1
        by_hour[d.hour] += 1
        by_weekday[d.weekday()] += 1
        by_year[d.year] += 1
        person_hour[m["person"]][d.hour] += 1
        person_weekday[m["person"]][d.weekday()] += 1
        person_month[m["person"]][month] += 1
        person_day[m["person"]][day] += 1

    # Longest silence and longest active streak.
    gaps = []
    for a, b in zip(msgs, msgs[1:]):
        gaps.append((b["ts"] - a["ts"], a, b))
    gaps.sort(key=lambda g: -g[0])
    longest_gap = gaps[0] if gaps else None

    days_sorted = sorted(by_day)
    streak = best_streak = 1
    best_end = days_sorted[0] if days_sorted else None
    for prev, cur in zip(days_sorted, days_sorted[1:]):
        if datetime.strptime(cur, "%Y-%m-%d") - datetime.strptime(prev, "%Y-%m-%d") == timedelta(days=1):
            streak += 1
            if streak > best_streak:
                best_streak, best_end = streak, cur
        else:
            streak = 1

    # Cumulative race, monthly.
    months = sorted(by_month)
    cum = {p: 0 for p in CORE}
    race = []
    for mo in months:
        for p in CORE:
            cum[p] += person_month[p].get(mo, 0)
        race.append({"m": mo, **{p: cum[p] for p in CORE}})

    out["volume"] = {
        "total": total,
        "span_days": span_days,
        "active_days": len(by_day),
        "avg_per_active_day": round(total / len(by_day), 1),
        "first": {"ts": first["ts"], "person": first["person"], "text": first["text"]},
        "last": {"ts": last["ts"], "person": last["person"], "text": last["text"]},
        "per_person": {p: per_person[p] for p in CORE},
        "share": {p: pct(per_person[p], total) for p in CORE},
        "chars": {p: chars[p] for p in CORE},
        "words": {p: words_total[p] for p in CORE},
        "by_year": {str(k): v for k, v in sorted(by_year.items())},
        "by_month": [{"m": k, "v": by_month[k]} for k in months],
        "by_hour": [by_hour.get(h, 0) for h in range(24)],
        "by_weekday": [by_weekday.get(w, 0) for w in range(7)],
        "person_hour": {p: [person_hour[p].get(h, 0) for h in range(24)] for p in CORE},
        "person_weekday": {p: [person_weekday[p].get(w, 0) for w in range(7)] for p in CORE},
        "busiest_days": [
            {"d": d, "v": v, "breakdown": {p: person_day[p].get(d, 0) for p in CORE}}
            for d, v in by_day.most_common(10)
        ],
        "race": race,
        "longest_silence": {
            "seconds": longest_gap[0],
            "days": round(longest_gap[0] / 86400, 1),
            "from_ts": longest_gap[1]["ts"],
            "to_ts": longest_gap[2]["ts"],
            "before": {"person": longest_gap[1]["person"], "text": longest_gap[1]["text"]},
            "breaker": {"person": longest_gap[2]["person"], "text": longest_gap[2]["text"]},
        } if longest_gap else None,
        "longest_streak": {"days": best_streak, "ended": best_end},
    }

    # -----------------------------------------------------------------
    # Reactions
    # -----------------------------------------------------------------
    live = [r for r in rxs if not r["removed"]]
    given = Counter(r["from"] for r in live)
    received = Counter(r["to"] for r in live if r["to"])
    kind_recv = defaultdict(Counter)
    kind_given = defaultdict(Counter)
    matrix = defaultdict(Counter)
    per_msg_rx = Counter()

    for r in live:
        kind_given[r["from"]][r["kind"]] += 1
        if r["to"]:
            kind_recv[r["to"]][r["kind"]] += 1
            matrix[r["from"]][r["to"]] += 1
        if r.get("target") is not None:
            per_msg_rx[r["target"]] += 1

    most_reacted = []
    for idx, n in per_msg_rx.most_common(20):
        m = by_i.get(idx)
        if not m or not m["text"]:
            continue
        kinds = Counter(r["kind"] for r in live if r.get("target") == idx)
        most_reacted.append(
            {"person": m["person"], "text": m["text"], "ts": m["ts"], "n": n, "kinds": dict(kinds)}
        )
        if len(most_reacted) >= 12:
            break

    out["reactions"] = {
        "total": len(live),
        "given": {p: given.get(p, 0) for p in CORE},
        "received": {p: received.get(p, 0) for p in CORE},
        "kind_received": {p: dict(kind_recv[p]) for p in CORE},
        "kind_given": {p: dict(kind_given[p]) for p in CORE},
        "laugh_received": {p: kind_recv[p].get("laugh", 0) for p in CORE},
        "per_1k_msgs": {p: round(1000 * received.get(p, 0) / per_person[p], 2) for p in CORE},
        "matrix": {a: {b: matrix[a].get(b, 0) for b in CORE} for a in CORE},
        "most_reacted": most_reacted,
    }

    # -----------------------------------------------------------------
    # Replies
    # -----------------------------------------------------------------
    rep_from = Counter(r["from"] for r in reps)
    rep_to = Counter(r["to"] for r in reps)
    rep_matrix = defaultdict(Counter)
    rep_times = defaultdict(list)
    replied_count = Counter()

    for r in reps:
        rep_matrix[r["from"]][r["to"]] += 1
        if r["dt"] is not None and 0 <= r["dt"] < 86400:
            rep_times[r["from"]].append(r["dt"])
        replied_count[r["parent"]] += 1

    most_replied = []
    for idx, n in replied_count.most_common(20):
        m = by_i.get(idx)
        if not m or not m["text"]:
            continue
        most_replied.append({"person": m["person"], "text": m["text"], "ts": m["ts"], "n": n})
        if len(most_replied) >= 12:
            break

    out["replies"] = {
        "total": len(reps),
        "sent": {p: rep_from.get(p, 0) for p in CORE},
        "received": {p: rep_to.get(p, 0) for p in CORE},
        "matrix": {a: {b: rep_matrix[a].get(b, 0) for b in CORE} for a in CORE},
        "median_response_sec": {
            p: round(statistics.median(rep_times[p])) if rep_times[p] else None for p in CORE
        },
        "most_replied": most_replied,
    }

    # -----------------------------------------------------------------
    # Conversation dynamics
    # -----------------------------------------------------------------
    starters = Counter()
    enders = Counter()
    double_text = Counter()
    monologue_best = {p: 0 for p in CORE}
    monologue_run = {"person": None, "n": 0, "start": 0}
    monologue_example = {p: None for p in CORE}

    prev = None
    for i, m in enumerate(msgs):
        # Two merged threads run in parallel and interleave in time, so
        # adjacency in this list is not adjacency in a conversation. Without
        # this, a message in thread A followed ten minutes later by one in
        # thread B counts as a double-text and extends a monologue.
        same_thread = prev is not None and prev.get("src") == m.get("src")
        broke = prev is None or not same_thread or m["ts"] - prev["ts"] > CONVO_GAP
        if broke:
            starters[m["person"]] += 1
            if prev is not None:
                enders[prev["person"]] += 1
        if same_thread and prev["person"] == m["person"]:
            double_text[m["person"]] += 1

        if same_thread and monologue_run["person"] == m["person"]:
            monologue_run["n"] += 1
        else:
            monologue_run = {"person": m["person"], "n": 1, "start": i}
        if monologue_run["n"] > monologue_best[m["person"]]:
            monologue_best[m["person"]] = monologue_run["n"]
            monologue_example[m["person"]] = {
                "ts": msgs[monologue_run["start"]]["ts"],
                "n": monologue_run["n"],
                "texts": [
                    x["text"] for x in msgs[monologue_run["start"] : i + 1][:12] if x["text"]
                ],
            }
        prev = m
    if prev is not None:
        enders[prev["person"]] += 1

    out["dynamics"] = {
        "conversation_starters": {p: starters.get(p, 0) for p in CORE},
        "conversation_enders": {p: enders.get(p, 0) for p in CORE},
        "double_texts": {p: double_text.get(p, 0) for p in CORE},
        "double_text_rate": {p: pct(double_text.get(p, 0), per_person[p]) for p in CORE},
        "longest_monologue": {p: monologue_best[p] for p in CORE},
        "monologue_example": monologue_example,
    }

    # -----------------------------------------------------------------
    # Language
    # -----------------------------------------------------------------
    person_words = defaultdict(Counter)
    person_bigrams = defaultdict(Counter)
    person_emoji = defaultdict(Counter)
    all_emoji = Counter()
    profanity = Counter()
    caps = Counter()
    questions = Counter()
    laughs = Counter()
    links = Counter()
    lengths = defaultdict(list)
    filler = {t: Counter() for t in FILLER_TERMS}

    for m in msgs:
        p, t = m["person"], m["text"]
        if not t:
            continue
        lengths[p].append(m["len"])
        low = URL_RE.sub(" ", t.lower())
        ws = [w.strip("'") for w in WORD_RE.findall(low)]
        ws = [w for w in ws if len(w) > 1]
        for w in ws:
            if w not in STOPWORDS:
                person_words[p][w] += 1
            if w in PROFANITY:
                profanity[p] += 1
        for a, b in zip(ws, ws[1:]):
            if a not in STOPWORDS or b not in STOPWORDS:
                person_bigrams[p][f"{a} {b}"] += 1
        for e in EMOJI_RE.findall(t):
            if e in EMOJI_SKIP:
                continue
            person_emoji[p][e] += 1
            all_emoji[e] += 1
        if URL_RE.search(t):
            links[p] += 1
        if "?" in t:
            questions[p] += 1
        if len(t) > 6 and t.upper() == t and re.search(r"[A-Z]", t):
            caps[p] += 1
        if LAUGH_RE.search(t) or any(e in t for e in LAUGH_EMOJI):
            laughs[p] += 1
        for term, rx in FILLER_TERMS.items():
            n = len(rx.findall(t))
            if n:
                filler[term][p] += n

    # Signature words: log-odds of a person's usage against everyone else's.
    total_words = Counter()
    for p in CORE:
        total_words.update(person_words[p])
    grand = sum(total_words.values())
    signature = {}
    for p in CORE:
        mine = person_words[p]
        n_mine = sum(mine.values()) or 1
        scored = []
        for w, c in mine.items():
            if c < 12 or not displayable(w):
                continue
            others = total_words[w] - c
            n_others = grand - n_mine or 1
            r_mine = c / n_mine
            r_others = (others + 0.5) / n_others
            scored.append((math.log(r_mine / r_others), w, c))
        scored.sort(reverse=True)
        signature[p] = [{"k": w, "v": c, "score": round(s, 2)} for s, w, c in scored[:12]]

    out["language"] = {
        "top_words": {p: top(person_words[p], 20, filtered=True) for p in CORE},
        "top_bigrams": {p: top(person_bigrams[p], 12, filtered=True) for p in CORE},
        "signature_words": signature,
        "top_emoji": {p: top(person_emoji[p], 10) for p in CORE},
        "emoji_total": {p: sum(person_emoji[p].values()) for p in CORE},
        "emoji_overall": top(all_emoji, 20),
        "profanity": {p: profanity.get(p, 0) for p in CORE},
        "profanity_per_1k": {p: round(1000 * profanity.get(p, 0) / per_person[p], 1) for p in CORE},
        "caps": {p: caps.get(p, 0) for p in CORE},
        "caps_rate": {p: pct(caps.get(p, 0), per_person[p]) for p in CORE},
        "questions": {p: questions.get(p, 0) for p in CORE},
        "question_rate": {p: pct(questions.get(p, 0), per_person[p]) for p in CORE},
        "laughs": {p: laughs.get(p, 0) for p in CORE},
        "laugh_rate": {p: pct(laughs.get(p, 0), per_person[p]) for p in CORE},
        "links": {p: links.get(p, 0) for p in CORE},
        "avg_len": {p: round(statistics.mean(lengths[p]), 1) if lengths[p] else 0 for p in CORE},
        "median_len": {p: round(statistics.median(lengths[p])) if lengths[p] else 0 for p in CORE},
        "filler": {t: {p: filler[t].get(p, 0) for p in CORE} for t in FILLER_TERMS},
    }

    # -----------------------------------------------------------------
    # Media & behavior
    # -----------------------------------------------------------------
    media = defaultdict(Counter)
    for m in msgs:
        for a in m["attach"]:
            mime = a["mime"] or ""
            if mime.startswith("image/gif"):
                media[m["person"]]["gif"] += 1
            elif mime.startswith("image/"):
                media[m["person"]]["photo"] += 1
            elif mime.startswith("video/"):
                media[m["person"]]["video"] += 1
            elif mime.startswith("audio/"):
                media[m["person"]]["audio"] += 1
            else:
                media[m["person"]]["other"] += 1

    night = {p: sum(person_hour[p].get(h, 0) for h in (0, 1, 2, 3, 4)) for p in CORE}
    early = {p: sum(person_hour[p].get(h, 0) for h in (5, 6, 7, 8)) for p in CORE}

    out["media"] = {
        "per_person": {p: dict(media[p]) for p in CORE},
        "total_attachments": sum(sum(media[p].values()) for p in CORE),
        "edited": {p: sum(1 for m in msgs if m["person"] == p and m["edited"]) for p in CORE},
        "effects": {p: sum(1 for m in msgs if m["person"] == p and m["effect"]) for p in CORE},
    }
    out["behavior"] = {
        "night_owl": night,
        "night_rate": {p: pct(night[p], per_person[p]) for p in CORE},
        "early_bird": early,
        "peak_hour": {p: max(range(24), key=lambda h: person_hour[p].get(h, 0)) for p in CORE},
        "peak_day": {
            p: (person_day[p].most_common(1)[0] if person_day[p] else (None, 0)) for p in CORE
        },
    }

    # -----------------------------------------------------------------
    # Superlatives
    # -----------------------------------------------------------------
    texted = [m for m in msgs if m["text"]]
    longest = max(texted, key=lambda m: m["len"])
    hour_counter = Counter(dt(m["ts"]).strftime("%Y-%m-%d %H:00") for m in msgs)
    busiest_hour, busiest_hour_n = hour_counter.most_common(1)[0]

    out["superlatives"] = {
        "longest_message": {
            "person": longest["person"], "text": longest["text"],
            "len": longest["len"], "ts": longest["ts"],
        },
        "longest_per_person": {
            p: max(
                (m for m in texted if m["person"] == p), key=lambda m: m["len"], default=None
            ) and {
                "text": max((m for m in texted if m["person"] == p), key=lambda m: m["len"])["text"],
                "len": max((m for m in texted if m["person"] == p), key=lambda m: m["len"])["len"],
                "ts": max((m for m in texted if m["person"] == p), key=lambda m: m["len"])["ts"],
            }
            for p in CORE
        },
        "busiest_hour": {"hour": busiest_hour, "n": busiest_hour_n},
        "fastest_replier": min(
            (p for p in CORE if out["replies"]["median_response_sec"][p] is not None),
            key=lambda p: out["replies"]["median_response_sec"][p],
            default=None,
        ),
    }

    # -----------------------------------------------------------------
    # Group renames
    # -----------------------------------------------------------------
    seen = set()
    renames = []
    hidden = 0
    for e in sorted((e for e in events if e["kind"] == "rename" and e["title"]), key=lambda e: e["ts"]):
        if e["title"] in seen:
            continue
        seen.add(e["title"])
        # The rename list is the site's centerpiece; a handful of the names are
        # slurs. Withheld from display, still counted.
        if not displayable(re.sub(r"[^a-z ]", " ", e["title"].lower())):
            hidden += 1
            continue
        renames.append({"ts": e["ts"], "person": e["person"], "title": e["title"]})
    out["renames"] = renames
    out["renames_hidden"] = hidden
    out["events_summary"] = dict(Counter(e["kind"] for e in events))

    # -----------------------------------------------------------------
    # Per-person roll-up
    # -----------------------------------------------------------------
    for p in CORE:
        out["people"][p] = {
            "name": p,
            "color": COLORS[p],
            "messages": per_person[p],
            "share": pct(per_person[p], total),
            "words": words_total[p],
            "chars": chars[p],
            "avg_len": out["language"]["avg_len"][p],
            "reactions_received": received.get(p, 0),
            "reactions_given": given.get(p, 0),
            "laughs_received": kind_recv[p].get("laugh", 0),
            "replies_received": rep_to.get(p, 0),
            "replies_sent": rep_from.get(p, 0),
            "median_response_sec": out["replies"]["median_response_sec"][p],
            "peak_hour": out["behavior"]["peak_hour"][p],
            "night_msgs": night[p],
            "top_emoji": out["language"]["top_emoji"][p][:5],
            "signature_words": signature[p][:8],
            "photos": media[p].get("photo", 0),
            "double_texts": double_text.get(p, 0),
            "longest_monologue": monologue_best[p],
            "caps": caps.get(p, 0),
            "profanity": profanity.get(p, 0),
            "questions": questions.get(p, 0),
            "links": links.get(p, 0),
        }

    # -----------------------------------------------------------------
    # Duo: the two-person statistics a group chat has no use for.
    #
    # A DM is not a small group chat. There is no leaderboard worth ranking
    # and no group name to cycle, but turn-taking, silence, and who reaches
    # out first carry the whole story — and none of them are computed above.
    # -----------------------------------------------------------------
    if len(CORE) == 2:
        a, b = CORE
        other = {a: b, b: a}

        # Turn latency. replies.median_response_sec only sees threaded
        # replies, which in these chats is 1-15% of messages. In a DM the
        # real number is how long the next turn took, threaded or not.
        REPLY_WINDOW = 6 * 3600
        turn_dts = defaultdict(list)
        turn_by_hour = {p: defaultdict(list) for p in CORE}
        for prev_m, m in zip(msgs, msgs[1:]):
            if prev_m["person"] == m["person"] or prev_m.get("src") != m.get("src"):
                continue
            gap = m["ts"] - prev_m["ts"]
            if 0 <= gap < REPLY_WINDOW:
                turn_dts[m["person"]].append(gap)
                turn_by_hour[m["person"]][dt(m["ts"]).hour].append(gap)

        def quantiles(vals):
            if not vals:
                return None
            s = sorted(vals)
            def q(f):
                return round(s[min(len(s) - 1, int(f * len(s)))])
            return {"median": q(0.5), "p25": q(0.25), "p75": q(0.75), "n": len(s)}

        turn_latency = {p: quantiles(turn_dts[p]) for p in CORE}
        latency_by_hour = {
            p: [
                round(statistics.median(turn_by_hour[p][h])) if turn_by_hour[p][h] else None
                for h in range(24)
            ]
            for p in CORE
        }

        # Who reaches out first, and after how long a silence.
        opener_gaps = defaultdict(list)
        prev_m = None
        for m in msgs:
            if prev_m is None or m["ts"] - prev_m["ts"] > CONVO_GAP:
                if prev_m is not None:
                    opener_gaps[m["person"]].append(m["ts"] - prev_m["ts"])
            prev_m = m
        total_openers = sum(starters.get(p, 0) for p in CORE) or 1
        starter_share = {p: pct(starters.get(p, 0), total_openers) for p in CORE}
        opener_silence = {
            p: round(statistics.median(opener_gaps[p])) if opener_gaps[p] else None
            for p in CORE
        }

        # Runs of consecutive messages by one person that the other did not
        # answer for a long time — "left on read", with the receipt.
        # A run is one sitting, not one lifetime: bounded by the conversation
        # gap and by thread, or "sent 677 in a row" silently means "sent 677
        # across two years of not being answered", which is a different claim.
        runs = []
        i = 0
        while i < len(msgs):
            j = i
            while (
                j + 1 < len(msgs)
                and msgs[j + 1]["person"] == msgs[i]["person"]
                and msgs[j + 1].get("src") == msgs[j].get("src")
                and msgs[j + 1]["ts"] - msgs[j]["ts"] <= CONVO_GAP
            ):
                j += 1
            wait = (msgs[j + 1]["ts"] - msgs[j]["ts"]) if j + 1 < len(msgs) else None
            runs.append({
                "person": msgs[i]["person"],
                "n": j - i + 1,
                "ts": msgs[i]["ts"],
                "wait": wait,
                "texts": [x["text"] for x in msgs[i : j + 1][:6] if x["text"]],
            })
            i = j + 1

        unanswered = sorted(
            (r for r in runs if r["wait"] and r["wait"] > REPLY_WINDOW and r["n"] >= 2),
            key=lambda r: -(r["n"] * r["wait"]),
        )[:5]
        longest_runs = sorted(runs, key=lambda r: -r["n"])[:3]

        top_silences = [
            {
                "seconds": round(g[0]),
                "days": round(g[0] / 86400, 1),
                "before": {"person": g[1]["person"], "text": g[1]["text"], "ts": g[1]["ts"]},
                "breaker": {"person": g[2]["person"], "text": g[2]["text"], "ts": g[2]["ts"]},
            }
            for g in gaps[:5]
        ]

        # The off-diagonal of a 2x2 is the whole story; the matrix form is not.
        kind_matrix = defaultdict(lambda: defaultdict(Counter))
        for r in live:
            if r.get("to"):
                kind_matrix[r["from"]][r["to"]][r["kind"]] += 1
        head_to_head = {
            "reactions": {p: matrix[p].get(other[p], 0) for p in CORE},
            "reaction_kinds": {p: dict(kind_matrix[p][other[p]]) for p in CORE},
            "replies": {p: rep_matrix[p].get(other[p], 0) for p in CORE},
            "self_reactions": {p: matrix[p].get(p, 0) for p in CORE},
        }

        # First message of each year, and each person's very first.
        first_of_year, first_by_person = {}, {}
        for m in msgs:
            y = str(dt(m["ts"]).year)
            if y not in first_of_year:
                first_of_year[y] = {"person": m["person"], "text": m["text"], "ts": m["ts"]}
            if m["person"] not in first_by_person:
                first_by_person[m["person"]] = {"text": m["text"], "ts": m["ts"]}

        balance_by_month = [
            {
                "m": mo,
                "total": by_month[mo],
                **{p: pct(person_month[p].get(mo, 0), by_month[mo]) for p in CORE},
            }
            for mo in months
        ]

        # How much of each other's vocabulary they actually share, and who
        # introduced the words they both ended up using.
        top_a = {w for w, _ in person_words[a].most_common(200) if displayable(w)}
        top_b = {w for w, _ in person_words[b].most_common(200) if displayable(w)}
        shared = top_a & top_b
        first_use = defaultdict(dict)
        for m in msgs:
            for w in set(WORD_RE.findall(m["text"].lower())):
                if w in shared and m["person"] not in first_use[w]:
                    first_use[w][m["person"]] = m["ts"]
        # A curly apostrophe splits "don’t" into "don" + "t", so the stems show
        # up looking like words. Filtered here rather than in the tokenizer,
        # which every other statistic on the page already depends on.
        FRAGMENTS = {"don", "doesn", "didn", "isn", "wasn", "aren", "weren", "won",
                     "wouldn", "couldn", "shouldn", "ain", "hasn", "haven", "hadn",
                     "thats", "youre", "theyre", "ive", "ill", "youve", "wont"}
        said_first = []
        for w in shared:
            # Function words are shared by everyone who speaks English; only
            # the idiolect is interesting here.
            if w in STOPWORDS or w in FRAGMENTS or len(w) < 3:
                continue
            uses = first_use.get(w, {})
            if len(uses) == 2:
                owner = min(uses, key=uses.get)
                lead = abs(uses[a] - uses[b])
                if lead > 30 * 86400:
                    said_first.append({
                        "word": w,
                        "who": owner,
                        "lead_days": round(lead / 86400),
                        "n": person_words[a][w] + person_words[b][w],
                    })
        said_first.sort(key=lambda x: -x["n"])

        out["duo"] = {
            "people": CORE,
            "turn_latency": turn_latency,
            "latency_by_hour": latency_by_hour,
            "starter_share": starter_share,
            "opener_silence_sec": opener_silence,
            "unanswered_streaks": unanswered,
            "longest_runs": longest_runs,
            "top_silences": top_silences,
            "head_to_head": head_to_head,
            "firsts": {"by_year": first_of_year, "by_person": first_by_person},
            "balance_by_month": balance_by_month,
            "shared_vocabulary": {
                "overlap_pct": pct(len(shared), len(top_a | top_b)),
                "shared": len(shared),
                "said_first": said_first[:14],
            },
        }

    meta_path = os.path.join(DATA, "extract_meta.json")
    total_rows = None
    if os.path.exists(meta_path):
        with open(meta_path, encoding="utf-8") as fh:
            total_rows = json.load(fh).get("rows_fetched")

    out["meta"] = {
        "chat_name": CFG.title,
        "kind": CFG.kind,
        "total_rows": total_rows,
        "analyzed_messages": total,
        "first_ts": first["ts"],
        "last_ts": last["ts"],
        "span_days": span_days,
        "people": CORE,
    }

    path = os.path.join(DATA, "wrapped.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, separators=(",", ":"))
    size = os.path.getsize(path)
    print(f"wrote {path}  ({size/1024:.0f} KB)")

    print(f"\nmessages analyzed: {total:,} over {span_days} days ({len(by_day):,} active)")
    print("\nLEADERBOARD")
    for p, n in per_person.most_common():
        print(f"  {p:<9}{n:>7,}  {pct(n,total):>5}%   {words_total[p]:>8,} words")
    print(f"\nlongest silence: {out['volume']['longest_silence']['days']} days")
    print(f"longest streak:  {best_streak} days")
    print(f"busiest hour:    {busiest_hour} ({busiest_hour_n} msgs)")
    print(f"renames:         {len(renames)} unique")
    print(f"longest message: {longest['person']}, {longest['len']:,} chars")
