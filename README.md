<div align="center">

# iMessage Wrapped

### Your group chat has been running for six years. Here's what it says.

Turn any iMessage conversation into a private, password-locked page —
every stat worth knowing, sent to the only people who'd care.

![macOS](https://img.shields.io/badge/macOS-000?style=flat-square&logo=apple&logoColor=fff)
![Windows](https://img.shields.io/badge/Windows-0078D4?style=flat-square&logo=windows&logoColor=fff)
![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=fff)
![License MIT](https://img.shields.io/badge/License-MIT-3DDC97?style=flat-square)
![No API key](https://img.shields.io/badge/API%20key-not%20required-3DDC97?style=flat-square)
![Runs offline](https://img.shields.io/badge/your%20messages-never%20uploaded-FF4E6A?style=flat-square)

**No coding required.** If you've never opened Terminal in your life,
[start here](#never-used-terminal-start-here) — it's copy, paste, press Enter.

**No Mac?** An iPhone and a Windows PC is enough → **[WINDOWS.md](WINDOWS.md)**

</div>

---

> **532,781 messages across 8 conversations** is what the first run of this
> produced. Six years of a group chat, two DMs that never stopped, and a trip
> thread that got renamed 47 times. It took about twenty minutes.

## The idea

Spotify Wrapped works because someone else did the counting. Your group chat has
more history in it than your listening habits ever will — it's just sitting in a
file nobody ever opens.

This opens it. Then it locks the result behind a password so you can actually
send it to the four people who were there.

<br>

<table>
<tr><td width="50%" valign="top">

**Who talks the most**
Message share, word counts, the leaderboard nobody asked for and everybody checks first.

**The clock**
When each person is awake. Who owns 2am. Whose peak hour is 11pm on a Tuesday.

**Eras**
The conversation's whole volume curve, split into the phases it actually had — the year it exploded, the summer everyone went quiet.

</td><td width="50%" valign="top">

**Reply times**
Median response, who leaves who on read, longest silence anyone broke first.

**Double texts & monologues**
Longest run of messages sent with no reply. With receipts.

**The language**
Signature words, top emoji, the phrase that became a catchphrase in 2022 and never left.

</td></tr>
</table>

<br>

<div align="center">

**Everything is computed on your own computer. Nothing is uploaded. Ever.**

The page ships as one encrypted file. It decrypts in your friend's browser,
on their device, after they type the password. The host never sees a word of it.

</div>

---

# Never used Terminal? Start here.

You need a Mac, ten minutes, and no experience. Follow these in order.

> **On Windows?** Everything works there too — your iPhone's backup holds the
> same messages the Mac keeps. It's a different set of steps, written out just
> as carefully: **[WINDOWS.md](WINDOWS.md)**.

### Step 1 — Download this

Click the green **Code** button at the top of this page → **Download ZIP**.
Then find the file in your Downloads folder and double-click it to unzip it.

Drag the unzipped folder onto your **Desktop**. It should be called
`imessage-wrapped-main`.

### Step 2 — Open Terminal

Press **⌘ + Space**, type `terminal`, press **Enter**.

A small window with text in it opens. That's Terminal. You type commands into it
and press Enter. That's the whole skill.

### Step 3 — Go to the folder

Copy this line, paste it into Terminal (**⌘ + V**), press **Enter**:

```bash
cd ~/Desktop/imessage-wrapped-main
```

> Nothing appears to happen. That's correct — it means it worked.
> If you see `No such file or directory`, the folder isn't on your Desktop or is
> named something else. Type `cd ~/Desktop/` then drag the folder from Finder
> into the Terminal window and press Enter.

### Step 4 — Set it up

Copy, paste, press Enter:

```bash
./setup
```

Takes about a minute. It builds a small private workspace inside that folder —
nothing is installed anywhere else on your Mac, and deleting the folder removes
every trace of it.

> If macOS pops up a window about **Command Line Tools**, click **Install**,
> wait for it to finish, then run `./setup` again.
>
> If you get `permission denied`, type `bash setup` instead — same thing.

### Step 5 — Run it

```bash
./wrapped
```

The first time, macOS will block it — your messages are protected, and it hasn't
been told to let this through. **This is expected.** The tool will print exactly
what to click and offer to open the right settings page for you.

You'll turn on Full Disk Access for Terminal, **quit Terminal with ⌘ + Q** (this
is the step everyone misses), reopen it, and run steps 3 and 5 again.

After that it just asks you questions.

<details>
<summary><b>What it asks you</b></summary>
<br>

```
  1.  1,247 conversations found. Pick the ones you want.
        24,877  group  Sep 2022 – Aug 2026   the roommates
       143,065  dm     Jul 2020 – Aug 2026   Jordan
       109,693  group  Jun 2022 – Aug 2026   NO ___ ALLOWED

      select: 1,2

  2.  Who's who? (pre-filled from your Contacts — Enter to accept)
       ···4477    12,904 messages [Jordan]:

  3.  Password for this page  [MapleThicket71]:

  4.  Reading 143,065 messages…  done

  5.  Opening a preview…  Ctrl+C when you're done, then publish.
```

Every question has a suggested answer in `[brackets]`. Pressing **Enter** takes
it. You can type over it if you'd rather.

</details>

<details>
<summary><b>Terminal words you'll see</b></summary>
<br>

| | |
|---|---|
| `cd` | "go into this folder" |
| `./setup` | "run the file named setup that's in this folder" |
| a line ending in `$` or `%` | Terminal waiting for you to type |
| nothing happening after Enter | usually means it worked |
| **⌘ + C** | stops whatever is running |
| **⌘ + Q** | fully quits Terminal (different from closing the window) |

</details>

<details>
<summary><b>Already comfortable in a terminal?</b></summary>
<br>

```bash
git clone https://github.com/YOUR-USERNAME/imessage-wrapped
cd imessage-wrapped
./setup && ./wrapped
```

`./setup` makes a `.venv` and installs `cryptography`, nothing else. If you'd
rather manage that yourself, `pip install -e .` and use the `wrapped` entry
point, or `python3 -m imessage_wrapped` directly. On Windows the same two
scripts are `.\setup` and `.\wrapped`.

Off macOS, messages are read from an iPhone backup instead of `chat.db` — same
schema, written by the same code on the phone. The most recent unencrypted
backup on the machine is found automatically; `--backup PATH` picks a specific
one, and `--db PATH` still takes a database directly.

</details>

---

## The one manual step

Statistics are arithmetic. **Naming** the eras of a friendship, spotting the bit
that's been running since 2021, picking the twelve messages that deserve to be on
a wall — that takes judgment, and this tool doesn't have any.

So it doesn't call a model, and **there's no API key to configure.** It writes a
prompt with your chat's details already filled in, and you paste that into
whatever AI assistant you use — Claude Code, Codex, ChatGPT with file access.

```bash
./wrapped               # → writes data/<name>/PROMPT.md
                        # → paste it into your AI assistant
./wrapped build --strict
```

The build then re-reads your **entire** message history and deletes every quote
the AI used that it can't find in there, character for character. `--strict`
fails the build outright if too many were made up. Numbers are never taken from
the AI at all — it only gets to name things and pick quotes, and it gets
fact-checked on both.

> [!IMPORTANT]
> **This is the one step where your messages can leave your computer.** The
> prompt points at files containing real messages, so an AI assistant running in
> the cloud will send them to that company. One running locally on your Mac won't.
>
> **Skipping this step entirely is fine.** Just run `./wrapped build`. You get
> the whole statistical page; only the written sections are left out.

---

## Putting it online

When the build finishes it opens the page in your browser so you can read it
first. Nothing is public at this point — it's being served from your own Mac, and
the password is printed next to the link so you don't have to look it up.

```
Have a look   this is only on your Mac — nothing is public yet

  http://127.0.0.1:52413/the-roommates/   password: MapleThicket71

  Press Ctrl+C when you're done looking.
```

Press **Ctrl+C** and it prints how to publish. The easiest free way:

1. Go to **[app.netlify.com/drop](https://app.netlify.com/drop)**
2. Drag the `out` folder from Finder onto the page
3. It gives you a link. Send it, with the password, to the group.

Or from Terminal:

```bash
npx vercel deploy --prod out
```

`vercel.json` ships with the no-index headers already set. GitHub Pages and
Cloudflare Pages work the same way — it's just static files.

```
out/
├── robots.txt
├── the-roommates/
│   ├── index.html      the page
│   └── wrapped.enc     the conversation, encrypted
└── jordan/
    ├── index.html
    └── wrapped.enc
```

There's no page at the root, so the bare link gives away nothing. Add `--index`
if you'd rather have a directory of them.

Run `./wrapped preview` any time to look again, or `./wrapped build --no-preview`
to skip straight to the publish steps.

> Opening `index.html` by double-clicking it in Finder won't work — the page has
> to fetch its encrypted payload, and browsers block that for local files. That's
> what `preview` is for.

## About the password

<div align="center">

### A link plus its password is the entire conversation.

</div>

The link is public. The password is the only thing protecting what's behind it,
so send it to people you'd show the messages to — and assume it gets forwarded.

| | |
|---|---|
| **Encryption** | AES-256-GCM, key derived with PBKDF2-SHA256 at 600,000 iterations |
| **Where it decrypts** | The reader's browser. Never a server |
| **One password, many pages** | Anyone holding it opens all of them, if they find the links |
| **Search engines** | Asked off via `robots.txt`, `X-Robots-Tag`, and a meta tag — though there's nothing readable to index anyway |

**Before anything is staged, the publish step refuses to ship a page containing:**
a phone number · an email address · any handle from your contacts · any verbatim
message text · an unencrypted payload · the password itself.

Those checks run every time, whether or not you read the output. During
development they caught a real bug — an unnamed DM had defaulted its page title
to a phone number, which would have been public. That's what they're for.

<details>
<summary>Slurs</summary>
<br>

Counted in every statistic, withheld from the word lists the page renders. A
private chat and a published page are different rooms. Set `WRAPPED_UNCENSORED=1`
to render them as written.

</details>

---

## Commands

Everything after the first run. Type these the same way — in Terminal, in the
project folder.

| | |
|---|---|
| `./wrapped` | the walkthrough — start here |
| `./wrapped chats` | what's set up, what's missing |
| `./wrapped preview` | open the built pages in your browser |
| `./wrapped run --chat X` | re-read a conversation after new messages |
| `./wrapped prompt --chat X` | rewrite the AI prompt |
| `./wrapped build` | build, encrypt, stage into `out/`, and preview it |
| `./wrapped publish` | re-stage and re-run the safety checks |
| `./wrapped password X` | change a password (build again after) |
| `./wrapped passwords` | print them all |
| `./wrapped doctor` | check this machine is set up |
| `./wrapped rename X Y` | change a chat's short name (it's the public URL) |
| `./wrapped forget X` | delete a chat and everything read from it |

<details>
<summary><b>Where everything lives</b></summary>
<br>

All inside the project folder:

| | |
|---|---|
| `chats/<name>.json` | who's in the chat, colours, page text. No passwords — shareable |
| `.wrapped/secrets.json` | the passwords, readable only by you |
| `data/<name>/` | the extracted messages, statistics, and built page |
| `out/` | the only thing meant to be published |

`.gitignore` covers all of it except `out/`. Deleting the folder deletes
everything; nothing lives anywhere else on your computer.

</details>

---

## How it works

```
Messages ──▶ extract ──▶ metrics ──▶ digests ──▶ [ you + an AI ]
                            │                          │
                            └────── build ◀────────────┘  every quote verified
                                      │                    against your messages
                          encrypt ──▶ render ──▶ publish ──▶ out/
```

**`extract`** absorbs Apple's schema so nothing downstream has to. Tapbacks that
arrive as structured rows *and* tapbacks that arrive as SMS sentences
(`Laughed at "…"`). Text that exists only inside a binary blob — 12% of messages,
which vanish silently from every word count if you decode them wrong. Replies,
renames, threads that split when someone changed their number. It reconciles its
own output against the database's row count and **stops** if they disagree,
because the alternative is a page that's quietly missing a person.

**`metrics`** computes every number, deterministically. **`build`** merges in the
written sections and drops anything unverifiable. **`encrypt`** compresses and
seals the payload, confirming the right password opens it and a wrong one doesn't
before writing a byte. **`publish`** is the last gate.

One dependency: `cryptography`, for the encryption. Everything else is Python's
standard library.

## Tests

Builds a fake Messages database and runs the whole pipeline against it. No real
data, no permissions needed:

```bash
.venv/bin/python tests/test_e2e.py
.venv/bin/python tests/test_backup.py   # the iPhone-backup path, from any OS
```

`test_backup.py` assembles a synthetic backup — hashed file layout, `Info.plist`,
the phone's Contacts schema — so the Windows path is covered from a machine that
isn't Windows, including encrypted backups and older iOS databases missing
columns the extractor asks for.

---

<div align="center">

**MIT.** Built because a six-year group chat deserved better than scrolling up.

If you make one, the people in it will ask you to make theirs.

</div>
