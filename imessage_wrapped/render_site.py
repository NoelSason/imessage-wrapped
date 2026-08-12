#!/usr/bin/env python3
"""Generate the page for one chat from assets/template.html.

The template is a working page in its own right: its SITE block holds real
values, so it can be opened and iterated on directly. This step swaps that
block for one chat's configuration and fills the handful of above-the-fold
strings that cannot wait for JavaScript to run.

Nothing about the conversation is written into the page. Every number, quote
and name arrives later, from the encrypted payload, after the reader types the
password.
"""

import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "assets", "template.html")

START = "/*SITE:START*/"
END = "/*SITE:END*/"

WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven",
         "eight", "nine", "ten"]


class RenderError(Exception):
    """The template is missing something this step must substitute."""


def js_literal(obj):
    """JSON safe to paste inside a <script> block.

    A chat name containing "</script>" would otherwise end the script element
    early; U+2028/2029 are literal line terminators to a JS parser.
    """
    return (
        json.dumps(obj, ensure_ascii=False, indent=2)
        .replace("<", "\\u003c")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )


def year(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y")


def gate_sub(cfg, wrapped):
    """The line under the gate. Derived, because a chat's span and headcount
    both move and a config string would quietly go stale."""
    if cfg.site.get("gate", {}).get("sub"):
        return cfg.site["gate"]["sub"]
    v = wrapped["volume"]
    y0, y1 = year(v["first"]["ts"]), year(v["last"]["ts"])
    span = f"{y0} &mdash; {y1}" if y0 != y1 else y0
    if cfg.kind == "dm":
        return f"{span} &middot; {v['total']:,} messages"
    n = len(wrapped["meta"]["people"])
    people = WORDS[n] if n < len(WORDS) else str(n)
    return f"{span} &middot; {people} people &middot; one group chat"


def main(cfg):
    wrapped_path = os.path.join(cfg.data_dir, "wrapped.json")
    if not os.path.exists(wrapped_path):
        raise RenderError(f"no {wrapped_path} — run the analysis first")
    with open(wrapped_path, encoding="utf-8") as fh:
        wrapped = json.load(fh)

    with open(TEMPLATE, encoding="utf-8") as fh:
        html = fh.read()
    if START not in html or END not in html:
        raise RenderError(f"{TEMPLATE} is missing the {START}/{END} markers")

    site = cfg.site
    gate = site.get("gate", {})
    mode = gate.get("mode", "stack")

    # The SITE object the page reads at runtime.
    payload = {
        "kind": cfg.kind,
        "title": site.get("title", cfg.title),
        "eyebrow": site.get("eyebrow", cfg.title),
        "clockHeadline": site.get(
            "clock_headline",
            "This chat<br>does not sleep" if cfg.kind == "group"
            else "Neither of you<br>sleeps",
        ),
        "blank": site.get("blank"),
    }
    if cfg.kind == "dm":
        payload["people"] = cfg.core

    block = f"{START}\nconst SITE = {js_literal(payload)};\n{END}"
    head, rest = html.split(START, 1)
    _, tail = rest.split(END, 1)
    html = head + block + tail

    # `blank` mode wraps the input in the chat's own name, with the password
    # field standing in for the missing word. `stack` mode drops the trailing
    # half, so the input's underline reads as a signature line beneath the name.
    post = f"\n    <span>{gate['post']}</span>" if mode == "blank" and gate.get("post") else ""

    for token, value in (
        ("__TITLE__", site.get("title", cfg.title)),
        ("__GATE_PRE__", gate.get("pre", cfg.title.upper())),
        ("__GATE_POST__", post),
        ("__GATE_SUB__", gate_sub(cfg, wrapped)),
    ):
        if token not in html and token != "__GATE_POST__":
            raise RenderError(f"{TEMPLATE} is missing token {token}")
        html = html.replace(token, value)

    os.makedirs(cfg.site_dir, exist_ok=True)
    out = os.path.join(cfg.site_dir, "index.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)

    print(f"wrote {out}  ({os.path.getsize(out)/1024:.1f} KB)")
    print(f"  kind      {cfg.kind}")
    print(f"  title     {payload['title']}")
    print(f"  gate      {mode}: {gate.get('pre','')} "
          f"{'[input] ' + gate.get('post','') if mode == 'blank' else '[input]'}")
    print(f"  sub       {gate_sub(cfg, wrapped)}")
    return out
