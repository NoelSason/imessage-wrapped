#!/usr/bin/env python3
"""Render the judgment-layer prompt for one chat.

The statistics are finished before this step runs. What is missing is judgment:
naming the eras, spotting the running bits, picking the quotes that are worth
putting on a wall. That is the one part of the pipeline a program cannot do.

So this tool does not call a model. It writes a prompt with your chat's real
paths substituted in, and you paste that into whatever agent CLI you already
use. The agent writes three JSON files; `wrapped build` verifies every quote in
them against the corpus and drops anything it invented.

Skipping this entirely is fine. The page renders every section it has data for
and silently omits the rest.
"""

import os

from . import config

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "assets", "judge.md")

# One agent per artifact, each reading one digest and writing one file. Keeping
# them separate is what stops a single agent from having to hold the whole
# conversation in context at once.
ARTIFACTS = [
    ("awards", "awards.md", "awards.json", "A"),
    ("eras", "eras.md", "eras.json", "B"),
    ("bits", "bits.md and quotes.md", "bits.json", "C"),
]

PRIVACY = """\
> **Before you paste this anywhere:** the digest files it points at contain real
> messages, quoted verbatim. An agent running on your own machine reads them
> locally, but one backed by a hosted model will send whatever it reads to that
> provider. Nothing else in this tool leaves your computer — this step is the
> exception, and it is your call.
"""


def render(cfg):
    """The full prompt for one chat, with every placeholder resolved."""
    with open(TEMPLATE, encoding="utf-8") as fh:
        body = fh.read()

    people = ", ".join(cfg.core)
    return (
        body.replace("{SLUG}", cfg.slug)
        .replace("{TITLE}", cfg.title)
        .replace("{KIND}", "one-to-one conversation" if cfg.is_dm else "group chat")
        .replace("{PEOPLE}", people)
        .replace("{ROOT}", config.home())
        .replace("{DIGEST_DIR}", cfg.digest_dir)
        .replace("{OUT_DIR}", cfg.data_dir)
    )


def write(cfg):
    """Write data/<slug>/PROMPT.md and return its path."""
    os.makedirs(cfg.data_dir, exist_ok=True)
    path = os.path.join(cfg.data_dir, "PROMPT.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"<!-- {cfg.slug}: paste this into your agent CLI -->\n\n")
        fh.write(PRIVACY)
        fh.write("\n")
        fh.write(render(cfg))
    return path


def pending(cfg):
    """Which judgment artifacts have not been produced yet."""
    return [
        name
        for name, _, out, _ in ARTIFACTS
        if not os.path.exists(os.path.join(cfg.data_dir, out))
    ]


def status(cfg):
    """(done, missing) artifact names."""
    missing = set(pending(cfg))
    return [n for n, *_ in ARTIFACTS if n not in missing], sorted(missing)
