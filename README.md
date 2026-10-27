<p align="center">
  <img src="docs/media/hero.png" alt="iMessage Wrapped: your group chat, wrapped. Three phone screens from a sample page: a password lock titled The Roommates, a count of 37,945 messages over five years among four people, and a leaderboard that says Jordan won." width="100%">
</p>

<p align="center">
  <b>Turn any iMessage conversation into a private, password-locked "Wrapped" page for the people in it.</b><br>
  Every statistic is counted on your own computer, and your messages are never uploaded.
</p>

<p align="center">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-Messages-000000?logo=apple&logoColor=white">
  <img alt="Windows with an iPhone backup" src="https://img.shields.io/badge/Windows-iPhone_backup-0078D4">
  <img alt="One dependency: cryptography" src="https://img.shields.io/badge/dependency-cryptography-555555">
  <img alt="AES-256-GCM" src="https://img.shields.io/badge/encryption-AES--256--GCM-3DDC97">
  <img alt="No API key" src="https://img.shields.io/badge/API_key-not_required-3DDC97">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-blue">
  <img alt="Personal project" src="https://img.shields.io/badge/status-personal_project-orange">
</p>

<p align="center">
  <a href="#see-it-work">Demo</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#whats-on-the-page">What's on the page</a> ·
  <a href="#about-the-password">Password</a> ·
  <a href="#run-it">Run it</a> ·
  <a href="#commands">Commands</a>
</p>

> [!NOTE]
> Every screenshot and recording in this README comes from a synthetic sample chat: four invented people, invented phone numbers, and about 38,000 generated messages. No real conversation appears in them.

## Why

Spotify Wrapped works because someone else did the counting. A group chat that has run for years holds more history than any listening log, and it sits in a database file that nobody opens.

iMessage Wrapped opens that file, counts everything, and builds one scrolling page per conversation: who talks most, who is awake at 2am, who answers fastest, and what the chat's eras were. Then it locks the page behind a password, so you can send it to the four people who were there and nobody else.

**No coding required.** If you have never opened Terminal, [start here](#never-used-terminal-start-here). Each step is copy, paste, and press Enter. **No Mac?** An iPhone and a Windows PC are enough; see [WINDOWS.md](WINDOWS.md).

## See it work

<p align="center">
  <img src="docs/media/demo.gif" alt="Demo: the password is typed into a page titled The Roommates, the page unlocks and counts up to 37,945 messages, then scrolls through the leaderboard, a race chart of cumulative messages, an hour-of-day chart, eras, catchphrases, and Jordan's awards." width="880">
</p>

<sub>Recorded in headless Chromium from a page this tool built from the synthetic sample chat. The written sections (eras, catchphrases, awards) were filled in for the sample by an AI assistant following the prompt the tool generates, and `./wrapped build --strict` verified every quote in them.</sub>

## How it works

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/media/terminal-walkthrough.png" alt="Terminal: iMessage Wrapped finds 6 conversations, lists them busiest first with message counts and date ranges, the user selects 1 and 2, then confirms names for each member of the roommates chat, pre-filled from Contacts."></td>
    <td width="50%" valign="top"><img src="docs/media/terminal-checks.png" alt="Terminal: a reconciliation report where 41,382 rows fetched equals 41,382 accounted for, a build report where 47 of 47 quotes were found in the corpus, the encryption round trip passing, and staging reporting that every page passed its checks."></td>
  </tr>
  <tr>
    <td valign="top"><b>1. Pick the conversations.</b> <code>./wrapped</code> lists your chats, busiest first, and fills in names from Contacts. You confirm each name, choose a title, and accept or type a password. Pressing <kbd>Enter</kbd> takes every suggestion.</td>
    <td valign="top"><b>2. Count, then check.</b> The tool counts every message and stops if its total disagrees with the database. The build verifies every quote, encrypts the result, and refuses to stage a page that fails a safety check.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/gate.png" alt="The page's lock screen: THE ROOMMATES in large type above a password field with masked characters and an Open button."></td>
    <td width="50%"><img src="docs/media/opening.png" alt="The first section after unlocking: 37,945 messages. Five years. Four people. With counts of 1,826 days, 1,425 days with texts, and 26.6 messages per active day."></td>
  </tr>
  <tr>
    <td valign="top"><b>3. Send a link and a password.</b> Until someone types the password, the page shows only the title and a date line. It decrypts in the reader's browser, so the host only ever stores an encrypted file.</td>
    <td valign="top"><b>4. Scroll.</b> Each section fills the screen, and each person gets their own color. The layout also works on a phone, where most people will open it.</td>
  </tr>
</table>

### The optional writing step

Statistics are arithmetic. Naming the eras of a friendship, spotting a joke that has run since 2021, and picking the messages that deserve a wall take judgment, and this tool has none. So it doesn't call a model, and **there's no API key to configure.**

Instead, `./wrapped` writes a prompt with your chat's details filled in, at `data/<name>/PROMPT.md`. You paste that prompt into the AI assistant you already use, such as Claude Code, Codex, or ChatGPT with file access. The assistant writes three JSON files: awards, eras, and running bits.

```bash
./wrapped                  # writes data/<name>/PROMPT.md; paste it into your AI assistant
./wrapped build --strict   # verifies every quote, then builds the page
```

The build re-reads your whole message history and deletes every quote it can't find there, character for character. With `--strict`, the build fails if more than 30% of the quotes were invented. Numbers never come from the AI: it only names things and picks quotes, and both get checked.

> [!IMPORTANT]
> **This is the one step where your messages can leave your computer.** The prompt points at files that contain real messages. An AI assistant that runs in the cloud sends what it reads to that company; one that runs locally on your computer doesn't.
>
> **You can skip this step.** Run `./wrapped build` without it. You get every statistical section; only the written sections are left out.

## What's on the page

The sample group chat's page has 29 full-screen sections, and a one-to-one conversation gets its own two-person layout. The page leaves out any section it has no data for.

<table>
  <tr>
    <td width="50%"><img src="docs/media/leaderboard.png" alt="Leaderboard section on a yellow background: Jordan won. It wasn't close. Bars for Jordan 40.5%, Priya 21.6%, Alex 20.1%, and Sam 17.8%."></td>
    <td width="50%"><img src="docs/media/race.png" alt="The race: a line chart of cumulative messages per person from 2021 to 2026, with Jordan pulling far ahead."></td>
  </tr>
  <tr>
    <td valign="top"><b>Who talks the most.</b> Message share and word counts: the leaderboard nobody asked for and everybody checks first.</td>
    <td valign="top"><b>The race.</b> Cumulative messages per person, month by month, drawn as you scroll to it.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/clock.png" alt="This chat does not sleep: a bar chart of messages by hour of day, with night-owl cards showing Sam sends 63.8% of messages between midnight and 5am."></td>
    <td width="50%"><img src="docs/media/person.png" alt="Jordan's card: 15,363 messages, peak hour 12am, median reply 5 minutes, 10,119 double texts, a longest run of 25 in a row, signature words, and top emoji."></td>
  </tr>
  <tr>
    <td valign="top"><b>The clock.</b> When each person is awake, who owns 2am, and the busiest single hour in the chat's history.</td>
    <td valign="top"><b>One card per person.</b> Peak hour, median reply time, double texts, the longest run with no reply, signature words, and top emoji.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/eras.png" alt="Eras: The chore wheel year, 2021-09 to 2022-05, 7,319 messages, followed by Summer apart, each with a summary and verified quotes."></td>
    <td width="50%"><img src="docs/media/catchphrases.png" alt="Catchphrases: cards for ok but hear me out, WE ARE SO BACK, the lore keeps growing, please hydrate, and others, each with who said it and how often."></td>
  </tr>
  <tr>
    <td valign="top"><b>Eras.</b> The chat's volume curve split into the phases it actually had. Written in the optional step, with quotes the build verified.</td>
    <td valign="top"><b>Catchphrases and running bits.</b> Chosen in the optional step from the chat's most-repeated messages, so every count is real.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/media/dm-split.png" alt="One-to-one page: Jordan talks more, with a split block showing Alex 49.5% and Jordan 50.5%, plus words written and characters typed."></td>
    <td width="50%"><img src="docs/media/dm-months.png" alt="Who carried which month: a diverging bar chart of each month's message share between Alex and Jordan."></td>
  </tr>
  <tr>
    <td valign="top"><b>One-to-one chats.</b> A two-person split instead of a ranking, plus who texts first and who replies faster.</td>
    <td valign="top"><b>Who carried which month.</b> Each month split by who sent what, showing who carried the conversation when.</td>
  </tr>
</table>

Other sections cover the first message ever sent, every name the group chat used, the longest silence and who broke it, reactions given and received, the most-reacted messages, photos and videos, and a hall of fame of verified quotes.

## Design decisions

- **Every number is computed, never generated.** `metrics.py` counts deterministically. The AI step only names things and picks quotes, and the build checks both.
- **The extract step refuses to guess.** It handles tapbacks stored as rows and tapbacks that arrived as SMS sentences (`Laughed at "…"`), replies, renames, and text stored only inside a binary field. In the author's own history, about 12% of messages kept their text only there, and a wrong decoder drops them from every word count. Extraction reconciles its output against the database's row count and stops if they disagree, because the alternative is a page that quietly leaves someone out.
- **The page decrypts on the reader's device.** The host stores one encrypted file per chat and never sees a word of it.
- **Passwords ignore case and leading or trailing spaces.** People type them on phones, and an autocapitalized first letter shouldn't fail an unlock.
- **The last step is a gate.** `publish` re-checks every page before it stages anything into `out/`. During development, this caught a real bug: an unnamed DM had defaulted its page title to a phone number, which would have been visible before the password.
- **Slurs are counted but not displayed.** They stay in every statistic and are withheld from the word lists the page renders. A private chat and a published page are different rooms. Set `WRAPPED_UNCENSORED=1` to render them as written.
- **One dependency.** `cryptography` handles the encryption. Everything else is Python's standard library.

## About the password

<p align="center"><b>A link plus its password is the entire conversation.</b></p>

The link is public. The password is the only thing protecting what's behind it, so send it to people you would show the messages to, and assume it gets forwarded.

| | |
|---|---|
| **Encryption** | AES-256-GCM, with the key derived by PBKDF2-SHA256 at 600,000 iterations |
| **Where it decrypts** | The reader's browser, never a server |
| **One password, many pages** | Anyone who holds a shared password opens every page whose link they find |
| **Search engines** | Asked to stay away through `robots.txt`, an `X-Robots-Tag` header in `vercel.json`, and a meta tag. There's nothing readable to index anyway |

Before it stages anything, `publish` refuses to ship a page that contains any of the following:

- An unencrypted payload
- A phone number, an email address, or any chat member's handle
- Message text (it samples the extracted messages and searches the page for them)
- The password itself

These checks run on every build, whether or not you read the output.

## Architecture

```mermaid
flowchart LR
  subgraph computer["Your computer"]
    db[("Messages database<br>or iPhone backup")] --> extract["extract<br>reconcile every row"]
    extract --> metrics["metrics<br>every number"]
    metrics --> digests["digests<br>samples for the writing step"]
    digests -. optional .-> ai["your AI assistant<br>eras, awards, bits"]
    ai -.-> build
    metrics --> build["build<br>verify every quote"]
    build --> encrypt["encrypt<br>AES-256-GCM"]
    encrypt --> render["render<br>one page per chat"]
    render --> publish["publish<br>safety checks"]
  end
  publish --> out[("out/<br>index.html + wrapped.enc")]
  out --> host["any static host"]
  host --> reader["reader's browser<br>decrypts with the password"]
```

| Path | What it holds |
|---|---|
| [`imessage_wrapped/cli.py`](imessage_wrapped/cli.py) | The `wrapped` command: the walkthrough and every subcommand |
| `discover.py`, `extract.py`, `backup.py`, `contacts.py` | Find conversations, read the Messages database or an iPhone backup, and look up names in Contacts |
| `metrics.py`, `digest.py` | Compute every statistic, and write the samples the writing step reads |
| `judge_prompt.py`, [`assets/judge.md`](imessage_wrapped/assets/judge.md) | The prompt for the optional writing step |
| `build.py` | Merge the written sections and drop any quote not found in the messages |
| `encrypt.py`, `render_site.py`, [`assets/template.html`](imessage_wrapped/assets/template.html) | Encrypt the data, and render the page that decrypts and draws it |
| `publish.py` | Stage `out/` and refuse to ship a page that fails a check |
| [`tests/`](tests/) | End-to-end tests against a synthetic database and a synthetic iPhone backup |
| `setup`, `wrapped`, `setup.bat`, `wrapped.bat` | Launchers for macOS and Windows |
| [`WINDOWS.md`](WINDOWS.md) | The full Windows guide, using an iPhone backup |

<details>
<summary><b>Where your data lives</b></summary>
<br>

Everything stays inside the project folder:

| | |
|---|---|
| `chats/<name>.json` | Who's in the chat, colors, and page text. No passwords |
| `.wrapped/secrets.json` | The passwords, readable only by you |
| `data/<name>/` | The extracted messages, statistics, and built page |
| `out/` | The only thing meant to be published |

`.gitignore` covers all of it, including `out/`, which is a build artifact to deploy rather than commit. Deleting the folder deletes everything; nothing lives anywhere else on your computer.

</details>

## Tests

The tests build a fake Messages database and run the whole pipeline against it. They use no real data and need no permissions.

```bash
.venv/bin/python tests/test_e2e.py      # 59 checks: extract, build, encrypt, publish
.venv/bin/python tests/test_backup.py   # 24 checks: the iPhone-backup path, from any OS
```

`test_backup.py` assembles a synthetic backup, with the hashed file layout, `Info.plist`, and the phone's Contacts schema. It covers the Windows path from a machine that isn't Windows, including encrypted backups and older iOS databases that lack columns the extractor asks for. Both scripts passed on macOS on October 26, 2026.

## Run it

### Never used Terminal? Start here.

You need a Mac and about ten minutes. No experience required. Follow these steps in order.

> **On Windows?** Everything works there too, because your iPhone's backup holds the same messages the Mac keeps. The steps are different, and **[WINDOWS.md](WINDOWS.md)** walks through each one.

**Step 1: Download this.** Click the green **Code** button at the top of this page, then **Download ZIP**. In your Downloads folder, double-click the file to unzip it. Drag the unzipped folder, `imessage-wrapped-main`, onto your **Desktop**.

**Step 2: Open Terminal.** Press **⌘ + Space**, type `terminal`, and press **Enter**. A small window with text in it opens. You type commands into it and press **Enter**.

**Step 3: Go to the folder.** Copy this line, paste it into Terminal with **⌘ + V**, and press **Enter**:

```bash
cd ~/Desktop/imessage-wrapped-main
```

Nothing appears to happen, which means it worked. If you see `No such file or directory`, the folder isn't on your Desktop or has a different name. Type `cd ` with a space, drag the folder from Finder into the Terminal window, and press **Enter**.

**Step 4: Set it up.** Copy, paste, and press **Enter**:

```bash
./setup
```

Setup takes about a minute. It builds a small private workspace inside the folder. Nothing is installed anywhere else on your Mac, and deleting the folder removes every trace.

- If macOS asks about **Command Line Tools**, click **Install**, wait for it to finish, and run `./setup` again.
- If you get `permission denied`, type `bash setup` instead.

**Step 5: Run it.**

```bash
./wrapped
```

The first time, macOS blocks it, because your messages are protected. **This is expected.** The tool prints exactly what to click and offers to open the right settings page. Turn on **Full Disk Access** for Terminal, **quit Terminal with ⌘ + Q** (the step everyone misses), reopen it, and run steps 3 and 5 again.

After that, it asks you questions, as in the [walkthrough screenshot](#how-it-works). Every question has a suggested answer in `[brackets]`; pressing **Enter** takes it. Big chats take a few minutes to read. The author's first run covered 532,781 messages across 8 conversations and took about twenty minutes.

<details>
<summary><b>Terminal words you'll see</b></summary>
<br>

| | |
|---|---|
| `cd` | "go into this folder" |
| `./setup` | "run the file named setup in this folder" |
| a line ending in `$` or `%` | Terminal is waiting for you to type |
| nothing happening after Enter | usually means it worked |
| **Ctrl + C** | stops whatever is running |
| **⌘ + Q** | fully quits Terminal, which is different from closing the window |

</details>

### Already comfortable in a terminal?

```bash
git clone https://github.com/NoelSason/imessage-wrapped
cd imessage-wrapped
./setup && ./wrapped
```

`./setup` makes a `.venv` and installs `cryptography`, nothing else. To manage that yourself, run `pip install -e .` and use the `wrapped` entry point, or run `python3 -m imessage_wrapped`. On Windows, the same two scripts are `.\setup` and `.\wrapped`.

Off macOS, the tool reads messages from an iPhone backup instead of `chat.db`. The schema is the same, because the phone writes it with the same code. The tool finds the backup on its own and asks which phone if there's more than one. `--backup PATH` picks a specific backup, and `--db PATH` reads a database directly. The backup must be unencrypted.

### Putting it online

When the build finishes, it opens the page in your browser so you can read it first. Nothing is public at this point: your own computer serves it, and the password prints next to the link.

```
Have a look   this is only on your computer — nothing is public yet

  http://127.0.0.1:52413/the-roommates/   password: MapleThicket71

  Press Ctrl+C when you're done looking.
```

Press **Ctrl+C**, and the tool prints how to publish. The easiest free way:

1. Go to **[app.netlify.com/drop](https://app.netlify.com/drop)**.
2. Drag the `out` folder from Finder onto the page.
3. Send the link it gives you, with the password, to the group.

Or deploy from Terminal:

```bash
npx vercel deploy --prod out
```

`vercel.json` ships with the no-index headers already set. GitHub Pages and Cloudflare Pages work the same way, because `out/` holds only static files:

```
out/
├── robots.txt
├── the-roommates/
│   ├── index.html      the page
│   └── wrapped.enc     the conversation, encrypted
└── alex-jordan/
    ├── index.html
    └── wrapped.enc
```

There's no page at the root, so the bare link gives nothing away. Add `--index` if you want a directory of the pages. Run `./wrapped preview` to look again, or `./wrapped build --no-preview` to skip straight to the publish steps.

Opening `index.html` by double-clicking it in Finder doesn't work. The page has to fetch its encrypted payload, and browsers block that for local files. That's what `preview` is for.

## Commands

Everything after the first run. Type these in Terminal, in the project folder.

| Command | What it does |
|---|---|
| `./wrapped` | The walkthrough. Start here |
| `./wrapped chats` | Shows what's set up and what's missing |
| `./wrapped preview` | Opens the built pages in your browser |
| `./wrapped run --chat X` | Re-reads a conversation after new messages |
| `./wrapped prompt --chat X` | Rewrites the AI prompt |
| `./wrapped build` | Builds, encrypts, stages into `out/`, and previews |
| `./wrapped publish` | Re-stages `out/` and re-runs the safety checks |
| `./wrapped password X` | Changes a password; build again after |
| `./wrapped passwords` | Prints every saved password |
| `./wrapped doctor` | Checks that this machine is set up |
| `./wrapped rename X Y` | Changes a chat's short name, which is its public URL |
| `./wrapped forget X` | Deletes a chat and everything read from it |

## Known limitations

- **The password is the only protection.** Anyone with the link and the password sees the whole page, and a shared password opens every page whose link someone finds.
- **The writing step can send messages off your computer** if your AI assistant runs in the cloud. Skip it, or use a local model, to keep everything local.
- **A backup is a snapshot.** On Windows, messages sent after the last iPhone backup are missing until you back up again. The tool warns when a backup is more than 7 days old. Encrypted backups can't be read.
- **Up to 8 people per page.** The color palette covers 8 people; mark quieter members as `skip` in larger groups.
- **The message-text check samples.** `publish` searches the page for a sample of longer messages, not every message.
- **The page needs HTTPS and a current browser.** Browsers only offer the decryption API on secure pages, so host it over HTTPS or preview it on your own computer. A browser without `DecompressionStream` gets a message suggesting Safari or Chrome.

## License

MIT. Built by Noel Sason because a six-year group chat deserved better than scrolling up.
