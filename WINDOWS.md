<div align="center">

# iMessage Wrapped on Windows

### No Mac. Just your iPhone, your PC, and a cable.

</div>

---

You need an iPhone, a Windows PC, the cable that came with the phone, and about
an hour — most of which is waiting while your phone copies itself across.

**You do not need to know anything.** Every step below is click this, or copy
this line and press Enter. If you have never opened a black window with text in
it before, that's fine. That happens in Part 3 and it is four lines total.

> **The short version, if you already know your way around:** make an
> *unencrypted* local backup of the iPhone with Apple Devices, then
> `.\setup` and `.\wrapped`. The backup is found on its own. Skip to
> [Part 5](#part-5--run-it).

<br>

| | |
|---|---|
| **Part 1** | [Copy your messages onto the PC](#part-1--copy-your-messages-onto-the-pc) · ~45 min, mostly waiting |
| **Part 2** | [Install Python](#part-2--install-python) · 5 min |
| **Part 3** | [Download this and open a terminal](#part-3--download-this-and-open-a-terminal) · 3 min |
| **Part 4** | [Set it up](#part-4--set-it-up) · 1 min |
| **Part 5** | [Run it](#part-5--run-it) · 10 min |
| **Part 6** | [Read it, then send it](#part-6--read-it-then-send-it) · 5 min |

---

# Part 1 — Copy your messages onto the PC

On a Mac, the Messages app keeps every conversation in a file on the computer,
and the tool reads it there. Windows has no Messages app, so there is nothing to
read yet — the conversations only exist on your phone.

An iPhone backup fixes that. It puts a copy of the phone on your PC, messages
included, in exactly the format this tool already knows how to read.

> [!IMPORTANT]
> **This puts a copy of your whole phone on your PC.** Not just messages —
> photos, notes, everything. It stays on your PC; nothing is uploaded anywhere
> by making a backup, and nothing is uploaded by this tool either. You can
> delete it when you're done ([how](#delete-the-backup-when-youre-done)), and
> you should if the PC isn't yours.
>
> You'll also need free disk space roughly equal to what your phone has used.
> Check on the phone: **Settings → General → iPhone Storage**.

### 1.1 — Install Apple Devices

Open the **Microsoft Store** (click Start, type `store`, press Enter), search
for **Apple Devices**, and click **Get**.

> On Windows 8 or an old Windows 10 that has no Microsoft Store, download
> **iTunes for Windows** from [apple.com/itunes](https://www.apple.com/itunes/)
> instead. Every step below is the same; the buttons are in slightly different
> places.

### 1.2 — Plug the phone in

Use a cable. Wi-Fi backups exist and are slower and flakier — not what you want
for this.

Your phone will show **Trust This Computer?** Tap **Trust** and type your
passcode. If nothing appears, unlock the phone first and unplug/replug the
cable.

### 1.3 — Start the backup

In Apple Devices, click your iPhone in the left sidebar, then **General**.

Now, in order:

1. Choose **Back up all of the data on your iPhone to this computer**
2. **Leave "Encrypt local backup" UNCHECKED**
3. Click **Back Up Now**

> [!WARNING]
> **Step 2 is the one that matters.** An encrypted backup is scrambled with a
> key only Apple's software has, and this tool cannot read a single word of it.
> If that box is already ticked, untick it — Apple will ask for the backup
> password you set at the time, and you need that password to turn it off.
>
> Forgotten it? Nobody can recover it, Apple included. On the phone go to
> **Settings → General → Transfer or Reset iPhone → Reset → Reset All
> Settings**. That clears the backup password without touching your messages,
> photos or apps. Then untick the box and back up again.

### 1.4 — Wait

The first backup of a full phone takes 30–60 minutes. Leave the phone plugged in
and let it finish — a backup that gets interrupted is missing the file this
needs.

When the progress bar disappears and it says the backup is complete, you're
done with this part. **You can unplug the phone.**

---

# Part 2 — Install Python

Python is the language this tool is written in. Your PC doesn't come with it.

1. Go to **[python.org/downloads](https://www.python.org/downloads/)**
2. Click the big yellow **Download Python** button
3. Open the file it downloads

> [!IMPORTANT]
> **In the installer, tick the box at the bottom: "Add python.exe to PATH".**
>
> It is a small checkbox and it is not ticked for you. Everything in Part 4
> fails without it, and the error you get won't mention it. If you miss it, run
> the installer again and choose **Modify**.

Then click **Install Now** and wait for it to finish.

---

# Part 3 — Download this and open a terminal

### 3.1 — Download

At the top of [the project page](../../), click the green **Code** button →
**Download ZIP**.

Find the file in your **Downloads** folder, right-click it, choose **Extract
All…**, then **Extract**. You now have a folder called
`imessage-wrapped-main`.

Drag that folder onto your **Desktop** so it's easy to find.

> If you open the folder and find *another* folder with the same name inside it,
> that's the one you want — Windows does this sometimes. Drag the inner one to
> the Desktop instead.

### 3.2 — Open a terminal inside that folder

This is the only slightly odd trick in the whole guide, and it saves a lot of
typing:

1. **Double-click the folder** so you're looking at the files inside it
   (`setup.bat`, `wrapped.bat`, `README.md`, and so on)
2. Click once in the **address bar** at the top — the strip showing
   `Desktop › imessage-wrapped-main`. It turns into editable text.
3. Type `cmd` over it and press **Enter**

A black window opens, already pointed at the right folder. That's the terminal.
You type a line, press Enter, it does something. That's the entire skill.

<details>
<summary>Other ways to open it, if that didn't work</summary>
<br>

- **Windows 11:** right-click empty space inside the folder → **Open in
  Terminal**
- **Windows 10:** hold **Shift**, right-click empty space inside the folder →
  **Open PowerShell window here**

Both work. Every command below is written so it runs in either.

</details>

---

# Part 4 — Set it up

Copy this line, paste it into the black window (**Ctrl + V**, or right-click),
press **Enter**:

```
.\setup
```

It takes about a minute and prints three ticks:

```
  [ok] Python 3.13
  [ok] private environment
  [ok] encryption library
```

Everything it installs goes inside that one folder. Nothing is added anywhere
else on your PC, and deleting the folder removes every trace of it.

<details>
<summary>If it says Python isn't installed</summary>
<br>

You either skipped Part 2, or missed the **Add python.exe to PATH** checkbox.

Close the terminal window, open a new one (the trick in 3.2), and try again —
a terminal that was already open won't have noticed a new Python install.

Still failing? Run the Python installer again, choose **Modify**, and make sure
that box is ticked.

</details>

<details>
<summary>If it says "cannot be loaded because running scripts is disabled"</summary>
<br>

That's PowerShell being cautious. Use the `cmd` trick in 3.2 instead — it
doesn't have that restriction — or run `cmd /c setup`.

</details>

---

# Part 5 — Run it

```
.\wrapped
```

It finds your backup on its own — you don't have to tell it where anything is:

```
database   C:\Users\you\Apple\MobileSync\Backup\00008030-...\3d\3d0d7e5f...
backup     Noel's iPhone  12 Aug 2026
workspace  C:\Users\you\Desktop\imessage-wrapped-main

reading conversations…
found 84 conversations, 512 contacts
```

Then it asks you questions. **Every question has a suggested answer in
`[brackets]` — pressing Enter takes it.** You only type when you want something
different.

```
  1.  What should the page call you [Noel]:

  2.  Pick the conversations you want:
          24,877  group  Sep 2022 – Aug 2026   the roommates
         143,065  dm     Jul 2020 – Aug 2026   Jordan
         109,693  group  Jun 2022 – Aug 2026   NO ___ ALLOWED

      select: 1,2

  3.  Who's who? (filled in from your phone's contacts — Enter to accept)
        ···4477    12,904 messages [Jordan]:

  4.  Password for this page  [MapleThicket71]:

  5.  Reading 143,065 messages…  done
```

Type `1,2` to pick the first two, `1-5` for a range, `find roommates` to search
by name, `q` to quit. A big conversation takes a few minutes to read.

<details>
<summary>Common things it might say</summary>
<br>

**"No iPhone backup found on this computer"** — Part 1 didn't finish, or the
backup went to a different drive. It prints the folders it looked in. If yours
is elsewhere, point at it directly:

```
.\wrapped --backup "D:\Backups\MobileSync\Backup"
```

**"That backup is encrypted"** — the checkbox in step 1.3. Untick it and back
up again; the message repeats the steps.

**"That backup is 40 days old"** — not an error, just a warning. A backup is a
snapshot, so nothing said since then is in it. Back the phone up again and rerun
if you want the last few weeks included.

**Several backups listed** — an old phone, or someone else's. It asks which one;
pick the number.

**Names show as `···4477` with nothing suggested** — that contact isn't saved on
your phone. Type the name yourself. Type `skip` to leave someone out of the page
entirely.

</details>

<details>
<summary>The optional AI step</summary>
<br>

When the numbers are done it points at a file called `PROMPT.md` and suggests
pasting it into an AI assistant. That part writes the *words* — era names, the
running jokes, the hall of fame. Everything numerical is already finished.

**Skipping it is completely fine.** Run `.\wrapped build` and you get the whole
statistical page without the written bits.

If you do use it, know that the prompt points at files containing your real
messages, so a cloud AI assistant will send them to that company. Nothing else
in this tool ever leaves your PC.

</details>

---

# Part 6 — Read it, then send it

When it finishes it opens the page in your browser so you can read it before
anyone else does. Nothing is public yet — it's being served from your own PC,
and the password is printed next to the link:

```
Have a look   this is only on your computer — nothing is public yet

  http://127.0.0.1:52413/the-roommates/   password: MapleThicket71

  Press Ctrl+C when you're done looking.
```

Press **Ctrl + C** in the black window when you're done reading. It then prints
how to publish. The easiest free way:

1. Go to **[app.netlify.com/drop](https://app.netlify.com/drop)**
2. Open the `out` folder inside `imessage-wrapped-main` and drag it onto that page
3. It gives you a link — send that link, and the password, to the group

<div align="center">

### A link plus its password is the entire conversation.

</div>

The link is public. The password is the only thing protecting what's behind it,
so send it to people you'd show the messages to — and assume it gets forwarded.

> Double-clicking `index.html` won't work. The page has to fetch its encrypted
> contents, and browsers block that for files opened directly. Run
> `.\wrapped preview` to look at it again properly.

---

# Afterwards

### Delete the backup when you're done

The backup stays on your PC until you remove it. In **Apple Devices**: click
your iPhone → **General** → **Manage Backups** → right-click yours → **Delete**.

In iTunes it's **Edit → Preferences → Devices**.

That leaves the pages this tool built — those are separate, and live in the
project folder.

### Coming back later

Open a terminal in the folder again (the `cmd` trick in 3.2) and use any of
these:

| | |
|---|---|
| `.\wrapped` | the walkthrough — add another conversation |
| `.\wrapped chats` | what's set up so far |
| `.\wrapped preview` | open the built pages again |
| `.\wrapped run --chat X` | re-read a conversation after a fresh backup |
| `.\wrapped build` | rebuild and stage into `out\` |
| `.\wrapped passwords` | print every password |
| `.\wrapped doctor` | check your PC is set up, and what backup it can see |
| `.\wrapped forget X` | delete a chat and everything read from it |

To include messages sent since your backup: back the phone up again in Apple
Devices, then `.\wrapped run --chat X` and `.\wrapped build`.

### Terminal words you'll see

| | |
|---|---|
| `.\setup` | "run the file named setup that's in this folder" |
| a line ending in `>` | the terminal waiting for you to type |
| nothing happening after Enter | usually means it worked |
| **Ctrl + C** | stops whatever is currently running |
| **Ctrl + V** | paste (right-click also works) |

---

## Troubleshooting

| What you see | What it means |
|---|---|
| `'.\setup' is not recognized` | You're not in the right folder. Redo step 3.2 — the `cmd` trick opens the terminal already pointed at it. |
| `Python isn't installed yet` | Part 2, or the **Add python.exe to PATH** checkbox. Open a *new* terminal after installing. |
| `No iPhone backup found` | Part 1 didn't finish. It prints where it looked; use `--backup "D:\path"` if yours is on another drive. |
| `That backup is encrypted` | Untick **Encrypt local backup** in Apple Devices and back up again. Step 1.3. |
| `has no messages database in it` | The backup was interrupted. Back up again and let it run to the end. |
| `running scripts is disabled` | PowerShell. Use the `cmd` trick in 3.2 instead. |
| Phone never shows **Trust** | Unlock it first, then unplug and replug the cable. |
| Backup fails partway | Usually disk space. Check **Settings → General → iPhone Storage** on the phone against free space on the PC. |
| Text like `←[1m` everywhere | An old console that can't do colour. Harmless — everything still works. |

Still stuck? Run this and include what it prints when you open an issue — it
gives away nothing about your conversations:

```
.\wrapped doctor
```

---

<div align="center">

**Everything is computed on your PC. Nothing is uploaded. Ever.**

[← Back to the main README](README.md)

</div>
