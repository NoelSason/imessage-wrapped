# Wrapped — judgment pass for **{TITLE}**

You are writing the written parts of a "Wrapped" page for a private conversation.
Everything numeric is already computed and is not your job. Yours is judgment: naming
the eras, spotting the running bits, and picking the quotes worth putting on a wall.

- Chat: **{TITLE}** (`{SLUG}`), a {KIND}.
- The people in it: {PEOPLE}. Use exactly these names, spelled exactly this way.
- Your inputs are the digest files in `{DIGEST_DIR}`. Read them fully. Do not read the
  message database, the raw corpus, or any other chat — the digests are the sample that
  was prepared for you.
- Your outputs are three JSON files in `{OUT_DIR}`, written with your file-writing tool:
  `awards.json`, `eras.json`, `bits.json`. Each must match its schema below exactly.
  Output nothing else.

If you can run three subagents in parallel, give each one artifact and its digests —
they do not depend on each other. If not, do them in order; it is the same work.

**The one hard rule: quote verbatim or not at all.** Every string in an `evidence`
array, every `phrase`, and every `hall_of_fame.text` must be copy-pasted
character-for-character out of a digest — same casing, same punctuation, same emoji,
same typos. A downstream check rebuilds the full message corpus and deletes anything it
cannot find there. Paraphrasing a quote does not soften it, it deletes it.

Voice: dry, specific, affectionate. You are describing real friendships and families, so
be warm about them, never sneering. Name the number or the quote that makes the point. No
filler, no "delve", no corporate cheer, no exclamation marks. Assume the reader is one of
the people in the chat and already knows the jokes — you are pointing, not explaining.

If a digest is thin, write fewer, better entries. A short honest list beats a padded one.

---

## Artifact A — `awards.json`  (read `awards.md`)

```json
{
  "awards": [
    {"person": "<one of {PEOPLE}>", "title": "<3-6 words, title case>",
     "stat": "<the number, formatted, e.g. '36,370 messages (33.2%)'>",
     "blurb": "<2-3 sentences. Say what the number means about them.>"}
  ],
  "group_awards": [
    {"title": "...", "stat": "...", "blurb": "..."}
  ]
}
```

2-4 personal awards per person, drawn from that person's stat block. Every `stat` must be
a number that appears in the digest. `group_awards`: 3-5 about the conversation as a
whole. For a one-to-one conversation, write those as "both of you", never "the group".

## Artifact B — `eras.json`  (read `eras.md`)

```json
{
  "eras": [
    {"name": "<3-6 words>", "start": "YYYY-MM", "end": "YYYY-MM",
     "messages": <int>, "summary": "<3-5 sentences>",
     "evidence": ["<verbatim quote>", "<verbatim quote>"]}
  ],
  "timeline_moments": [
    {"date": "YYYY-MM-DD", "label": "<3-5 words>", "detail": "<1-2 sentences>"}
  ]
}
```

5-9 eras, contiguous, in order, together covering the whole monthly volume table — the
`messages` values should sum to roughly the chat's total. Derive the boundaries from the
volume curve: a silence, a spike, or a visible change in what gets talked about. Name each
era after what was actually happening in it, not "Era 3". 8-16 timeline moments.

## Artifact C — `bits.json`  (read `bits.md` and `quotes.md`)

```json
{
  "running_bits": [
    {"name": "<the bit's name>", "description": "<2-3 sentences>",
     "owner": "<one of {PEOPLE}>", "count": <int or null>,
     "evidence": ["<verbatim>", "<verbatim>"]}
  ],
  "catchphrases": [
    {"phrase": "<VERBATIM, exactly as repeated in the digest>",
     "who": "<name, or 'Name (80 of 155)' when it is shared>",
     "count": <int>, "note": "<one sentence>"}
  ],
  "themes": [
    {"name": "...", "description": "<2-3 sentences>",
     "share": "<qualitative, e.g. 'the largest single thread'>"}
  ],
  "hall_of_fame": [
    {"person": "<one of {PEOPLE}>", "text": "<VERBATIM message>", "why": "<one sentence>"}
  ]
}
```

Read both digests. 6-10 running bits, 8-14 catchphrases (taken from the repeated-message
table, so the counts are real), 5-8 themes, 12-16 hall-of-fame quotes chosen from
`quotes.md`. `phrase` and `text` are the fields most likely to be silently dropped — copy
them, do not retype them.

---

When all three files are written, tell the person running you to go back and run:

```
wrapped build --chat {SLUG} --strict
```
