#!/usr/bin/env python3
"""The `wrapped` command.

Run it with no arguments and it walks you through everything: pick the
conversations, name the people, set the passwords, analyse, build. The
subcommands exist for coming back later and redoing one step.
"""

import argparse
import os
import re
import shutil
import sys

from . import (
    backup,
    build,
    config,
    contacts,
    digest,
    discover,
    encrypt,
    extract,
    judge_prompt,
    metrics,
    palette,
    passwords,
    prompts,
    publish,
    render_site,
)
from .prompts import bad, bold, dim, invocation, ok, rule, warn

# How many conversations the picker shows before you have to ask for more.
PAGE = 25

# A backup is a snapshot. Past this many days it is worth saying so out loud,
# because "my last month is missing" reads as a bug in the tool otherwise.
STALE_DAYS = 7


class Abort(Exception):
    """Something the user needs to fix. Printed without a traceback."""


# ---------------------------------------------------------------------------
# Where the messages come from
# ---------------------------------------------------------------------------


def _source(args):
    """Resolve the messages database. Returns (path, Backup or None).

    Three ways in, in order: an explicit `--db`, an iPhone backup, or the Mac's
    own Messages database. The backup is not a fallback for a broken Mac — it
    is the whole story on Windows and Linux, where there is no Messages app and
    a backup is the only copy of the conversation that exists locally.
    """
    spec = getattr(args, "backup", None)
    if getattr(args, "db", None) and not spec:
        return extract.find_db(args.db), None
    if not spec and extract.MACOS:
        return extract.find_db(getattr(args, "db", None)), None

    found = extract.from_backup(spec)
    if isinstance(found, list):
        found = _pick_backup(found)
    return found.messages(), found


def _pick_backup(found):
    """More than one backup on the machine. Which phone?"""
    if not sys.stdin.isatty():
        raise Abort(
            "several iPhone backups on this computer — say which one:\n"
            + "\n".join(f"    --backup \"{b.path}\"   ({b.describe()})" for b in found)
        )
    rule("Which iPhone?")
    print(dim("More than one backup on this computer.\n"))
    labels = [b.describe() for b in found]
    choice = prompts.choose("Pick a number", labels, default="1")
    return found[labels.index(choice)]


def _announce(db, src):
    print(f"database   {db}")
    if src is None:
        return
    print(f"backup     {src.describe()}")
    age = src.age_days
    if age is not None and age > STALE_DAYS:
        print(warn(f"           That backup is {age} days old, so anything said since"))
        print(warn("           then is not in it. Back the phone up again and rerun"))
        print(warn("           to include it."))


# ---------------------------------------------------------------------------
# The wizard
# ---------------------------------------------------------------------------


def wizard(args):
    print(bold("\niMessage Wrapped"))
    print(dim("Reads your Messages history and builds a password-locked page per chat."))
    print(dim("Nothing is uploaded. Everything it writes stays in this folder.\n"))

    try:
        db, src = _source(args)
    except extract.DatabaseError as exc:
        # The permission wall is where every first run stops. Offering to open
        # the right settings pane is the difference between a fixable message
        # and someone giving up here.
        if "Full Disk Access" in str(exc) or "protecting your messages" in str(exc):
            print(bad(str(exc)))
            if prompts.confirm("Open that settings page now", default=True):
                extract.open_settings()
                print(dim("\nOpened it. Turn Terminal on, quit Terminal with Cmd+Q,"))
                print(dim(f"reopen it, and run {invocation()} again."))
            return 1
        raise
    _announce(db, src)
    print(f"workspace  {config.home()}")

    print("\nreading conversations…")
    convos, mine = discover.scan(db)
    if not convos:
        raise Abort("no conversations with enough messages to be worth a page")
    book = contacts.load(src)
    print(f"found {len(convos):,} conversations, {len(book):,} contacts\n")

    if not mine:
        print(warn("Could not work out your own iMessage addresses from the database."))
        print(dim("Your messages will still be counted; they are identified by the"))
        print(dim("database's own is-from-me flag rather than by address.\n"))

    me = prompts.ask("What should the page call you", default=_guess_me(book, mine))

    chosen = _pick_conversations(convos, book)
    if not chosen:
        raise Abort("nothing selected")

    chosen = _drop_already_configured(chosen)
    if not chosen:
        raise Abort("everything you picked is already set up")

    shared = None
    # Only the newly configured chats need a password; the ones being re-read
    # already have theirs.
    if sum(1 for c in chosen if not isinstance(c, _Existing)) > 1:
        print()
        if prompts.confirm("Use one password for all of them", default=False):
            print(dim("  Anyone you give it to can open every page whose link they find."))
            shared = prompts.password("  Password for all of them", passwords.generate())

    configured = []
    taken = set(config.available())
    for n, convo in enumerate(chosen, 1):
        if isinstance(convo, _Existing):
            configured.append(config.load(convo.slug))
            continue
        rule(f"[{n}/{len(chosen)}]  {convo.display_title(book)}")
        cfg = _configure(convo, me, book, taken)
        if cfg is None:
            print(dim("  skipped"))
            continue
        taken.add(cfg.slug)
        pw = shared or prompts.password(
            "  Password for this page", passwords.generate()
        )
        passwords.set(cfg.slug, pw)
        configured.append(cfg)

    if not configured:
        raise Abort("nothing configured")

    rule("Analysing")
    print(dim("This reads the whole conversation. Big chats take a few minutes.\n"))
    analysed = []
    for cfg in configured:
        try:
            _analyse(cfg, db)
            analysed.append(cfg)
        except (extract.ExtractError, extract.DatabaseError) as exc:
            print(bad(f"\n{cfg.slug}: {exc}\n"))

    if not analysed:
        raise Abort("every chat failed to analyse")

    _handoff(analysed)
    return 0


def _drop_already_configured(chosen):
    """Skip conversations that already have a config.

    A first run that fails partway leaves the config behind, so the obvious
    next move — run it again and pick the same chat — used to produce a second
    config for the same conversation under a `-2` name, and then analyse the
    whole thing twice. Offer the two things actually worth doing instead.
    """
    existing = {}
    for slug in config.available():
        try:
            for chat_id in config.load(slug).chat_ids:
                existing[chat_id] = slug
        except config.ConfigError:
            continue

    keep = []
    for convo in chosen:
        slug = next((existing[i] for i in convo.chat_ids if i in existing), None)
        if slug is None:
            keep.append(convo)
            continue
        print(warn(f"\n'{convo.title}' is already set up as '{slug}'."))
        print(dim(f"  re-read it for new messages:  {invocation()} run --chat {slug}"))
        print(dim(f"  start it over from scratch:   {invocation()} forget {slug}"))
        if prompts.confirm("  Re-read it now instead of setting it up again", default=True):
            keep.append(_Existing(slug))
    return keep


class _Existing:
    """A chat the wizard should re-analyse rather than reconfigure."""

    def __init__(self, slug):
        self.slug = slug


def _guess_me(book, mine):
    """A first guess at what to call you. Your own card in Contacts first, then
    the full name the account holds — a login name like `jsmith` or `noelsason`
    is the last resort, not the first."""
    for handle in mine:
        name = contacts.lookup(book, handle)
        if name:
            return name.split()[0]
    try:
        import pwd  # Unix only; Windows has no equivalent worth reading

        full = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
        if full:
            return full.split()[0]
    except Exception:
        pass
    login = os.environ.get("USER") or os.environ.get("USERNAME") or "Me"
    return login.split(".")[0].capitalize()


def _pick_conversations(convos, book):
    """Show the busiest conversations and let the user select or search."""
    rule("Which conversations do you want to wrap?")
    shown = min(PAGE, len(convos))
    view = list(range(shown))

    while True:
        print()
        for i in view:
            c = convos[i]
            print(
                f"{i + 1:>4}. {c.total:>9,}  {c.kind:<5}  {c.span:<20}  "
                f"{c.display_title(book)[:40]}"
            )
        print(dim(f"\n  showing {len(view)} of {len(convos):,}"))
        print(dim("  select with numbers and ranges: 1,3,7  or  1-5"))
        print(dim("  'more' for another page, 'find <text>' to search, 'q' to quit"))

        answer = input("\nselect: ").strip()
        if answer.lower() in ("q", "quit", "exit"):
            return []
        if answer.lower() in ("more", "m"):
            shown = min(shown + PAGE, len(convos))
            view = list(range(shown))
            continue
        if answer.lower().startswith("find "):
            needle = answer[5:].strip().lower()
            view = [
                i for i, c in enumerate(convos)
                if needle in c.display_title(book).lower()
            ]
            if not view:
                print(bad(f"  nothing matching {needle!r}"))
                view = list(range(shown))
            continue
        try:
            picked = prompts.parse_selection(answer, len(convos))
        except ValueError as exc:
            print(bad(f"  {exc}"))
            continue
        if not picked:
            continue
        return [convos[i - 1] for i in picked]


def _configure(convo, me, book, taken):
    """Turn one discovered conversation into a saved chat config."""
    people, handles, ignored = _name_people(convo, me, book)
    if people is None:
        return None

    core = [me] + [p for p in people if p != me]
    if len(core) > palette.MAX_PEOPLE:
        print(bad(f"  {len(core)} people is more than the palette covers "
                  f"({palette.MAX_PEOPLE})."))
        print(dim("  Mark the quieter ones as 'skip' and try again."))
        return None

    kind = "dm" if (not convo.is_group and len(core) == 2) else "group"

    while True:
        title = prompts.ask("  Title for the page", default=_default_title(convo, core))
        # The title is the one string that reaches the page before anyone types
        # a password — it is the browser tab and the words above the lock. A
        # conversation with no name of its own defaults to a phone number, and
        # that would be published in the clear.
        leak = config.contact_detail(title)
        if not leak:
            break
        print(bad(f"  {leak} would be visible to anyone who opens the link."))
        print(dim("  Give it a name instead — 'Sunday Run Club', 'Alex & Robin'."))

    # Derived from the title, not the conversation: the slug is the public URL
    # path, so it must not be a phone number either.
    slug = _slugify(
        prompts.ask("  Short name for the URL", default=_slugify(title, taken)), taken
    )

    raw = {
        "slug": slug,
        "kind": kind,
        "title": title,
        "chat_ids": convo.chat_ids,
        "me": me,
        "core": core,
        "handles": handles,
        "colors": palette.assign(core, me),
        "site": {"title": title, "eyebrow": title, "gate": {"mode": "stack",
                                                            "pre": title.upper()}},
    }
    if ignored:
        raw["ignore"] = sorted(ignored)

    cfg = config.Chat(raw, config.path_for(slug))
    errs = cfg.errors()
    if errs:
        print(bad("  this configuration is not usable:"))
        for e in errs:
            print(bad(f"    - {e}"))
        return None

    cfg.save()
    print(ok(f"  saved {os.path.relpath(cfg.path, config.home())}"))
    return cfg


def _name_people(convo, me, book):
    """Confirm a name for every handle. Returns (people, handles, ignored)."""
    print(dim("\n  Who is in this conversation? Enter to accept, or type a name."))
    print(dim("  Type 'skip' for anyone who should be left out of the page.\n"))

    handles = {}
    people = []
    ignored = set()
    assumed = {}

    for handle in convo.handles:
        count = convo.counts.get(handle, 0)
        guess = assumed.get(contacts.normalize(handle)) or contacts.lookup(book, handle)
        shown = _mask(handle)
        answer = prompts.ask(f"  {shown:<24} {count:>7,} messages", default=guess or "")
        answer = answer.strip()
        if not answer:
            print(bad("    a name is required — use 'skip' to leave them out"))
            answer = prompts.ask(f"  {shown:<24} {count:>7,} messages", default="skip")
        if answer.lower() == "skip":
            ignored.add("(skipped)")
            handles[handle] = "(skipped)"
            continue
        handles[handle] = answer
        # One person often has several handles. Remembering the answer means
        # the second one is prefilled rather than asked cold.
        assumed[contacts.normalize(handle)] = answer
        if answer not in people:
            people.append(answer)

    # Your own addresses must be in the map too: they show up on rows the
    # database did not mark as from-you, and an unmapped handle is fatal later.
    for handle in convo.my_handles:
        handles.setdefault(handle, me)

    if not people:
        print(bad("  nobody left after skips"))
        return None, None, None
    return people, handles, ignored


def _default_title(convo, core):
    """A name for the page, built from the people rather than their addresses.

    The chat's own name wins when it has one. Otherwise it is assembled from the
    names just entered — a group with no title is 'Robin, Sam and Alex', not a
    list of phone numbers.
    """
    for n in convo.names:
        if n and n.strip() and not config.contact_detail(n):
            return n.strip()
    if len(core) == 2:
        return " & ".join(core)
    return ", ".join(core[:-1]) + " and " + core[-1]


def _mask(handle):
    """Show enough of a handle to recognise it, not enough to read over a shoulder."""
    if "@" in handle:
        user, _, domain = handle.partition("@")
        head = user[:2]
        return f"{head}{'*' * max(1, len(user) - 2)}@{domain}"
    digits = re.sub(r"\D", "", handle)
    return f"···{digits[-4:]}" if len(digits) >= 4 else handle


def _slugify(text, taken):
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    base = re.sub(r"-{2,}", "-", base)[:40].strip("-") or "chat"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def _analyse(cfg, db):
    rule(f"{cfg.slug}")
    extract.main(cfg, db)
    metrics.main(cfg)
    digest.main(cfg)


def _handoff(cfgs):
    """Print the judgment-pass instructions. This is the only manual step."""
    paths = [judge_prompt.write(cfg) for cfg in cfgs]

    rule("The numbers are done")
    print("Every statistic, chart and leaderboard is computed. What is left is the")
    print("written part — the era names, the running bits, the hall of fame — and")
    print("that needs a model with taste, not a formula.\n")
    print("So: paste the prompt below into whatever agent CLI you use. It writes")
    print("three JSON files; the build step then checks every quote in them against")
    print("your real messages and throws out anything invented.\n")

    for cfg, path in zip(cfgs, paths):
        print(f"  {bold(cfg.slug):<28} {os.path.relpath(path, config.home())}")

    print(warn("\n  Heads up: those prompts point at digest files containing real"))
    print(warn("  messages. An agent using a hosted model will send them to that"))
    print(warn("  provider. A local model, or skipping this step, does not.\n"))

    slugs = " ".join(f"--chat {c.slug}" for c in cfgs)
    print("Then come back and run:\n")
    print(bold(f"    {invocation()} build {slugs}"))
    print(dim("\nOr skip the prompt entirely and run that now — you get the same page"))
    print(dim("with the statistics and none of the writing.\n"))


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def _slugs_or_all(args):
    slugs = args.chat or config.available()
    if not slugs:
        raise Abort(f"no chats configured yet — run `{invocation()}` with no arguments")
    return slugs


def cmd_chats(args):
    slugs = config.available()
    if not slugs:
        print(f"No chats configured. Run `{invocation()}` to add one.")
        return 0
    store = passwords.all_passwords()
    for slug in slugs:
        cfg = config.load(slug)
        done, missing = judge_prompt.status(cfg)
        built = os.path.exists(os.path.join(cfg.site_dir, "wrapped.enc"))
        bits = [
            f"{len(cfg.core)} people",
            cfg.kind,
            "built" if built else "not built",
        ]
        if missing:
            bits.append(f"no {'/'.join(missing)}")
        if slug not in store:
            bits.append("no password")
        print(f"  {slug:<24} {', '.join(bits)}")
    return 0


def cmd_run(args):
    db, src = _source(args)
    _announce(db, src)
    for slug in _slugs_or_all(args):
        _analyse(config.load(slug), db)
    return 0


def cmd_prompt(args):
    cfgs = config.load_all(_slugs_or_all(args))
    for cfg in cfgs:
        path = judge_prompt.write(cfg)
        if args.show:
            print(open(path, encoding="utf-8").read())
        else:
            print(path)
    return 0


def cmd_build(args):
    cfgs = config.load_all(_slugs_or_all(args))
    for cfg in cfgs:
        rule(cfg.slug)
        done, missing = judge_prompt.status(cfg)
        if missing:
            print(dim(f"  no {', '.join(missing)} — those sections will be left out"))
        build.main(cfg, strict=args.strict)
        encrypt.main(cfg)
        render_site.main(cfg)
    rule("Staging")
    out = publish.main(cfgs, out=args.out, index=args.index)
    return _finish(out, preview=not args.no_preview, port=args.port)


def cmd_publish(args):
    cfgs = config.load_all(_slugs_or_all(args))
    out = publish.main(cfgs, out=args.out, index=args.index)
    return _finish(out, preview=not args.no_preview, port=args.port)


def _finish(out, preview=True, port=None):
    """Show the finished pages, then explain how to publish them.

    Reading it yourself is the step that belongs first. Publishing is
    irreversible in the way that matters — once a link and its password are
    sent, they are sent — so the instructions for that wait until you have
    actually looked at what you would be sending.
    """
    if preview and sys.stdout.isatty():
        _serve(out, port)
    _deploy_hint(out)
    return 0


def _deploy_hint(out):
    rel = os.path.relpath(out, os.getcwd())
    # A workspace outside the current directory relativizes to a wall of
    # '../..', which is not a command anyone should be asked to copy.
    if rel.startswith(".."):
        rel = out
    print(f"\n{bold('To put it online:')}")
    print(f"    npx vercel deploy --prod {rel}")
    print(dim("    (or drag the folder onto app.netlify.com/drop, or commit it to"))
    print(dim("     a repo with GitHub Pages turned on — it is only static files)"))
    print(dim(f"\nTo look at it again:  {invocation()} preview"))
    print(dim(f"To see the passwords: {invocation()} passwords"))
    print(f"\n{warn('A link plus its password is the whole conversation.')}")
    print(dim("Send them to people you would show the messages to."))


def cmd_password(args):
    slug = args.slug
    config.load(slug)  # fails loudly if the slug is wrong
    pw = args.password or prompts.password(
        f"Password for {slug}", passwords.generate()
    )
    passwords.set(slug, pw)
    print(ok(f"saved. Rebuild to apply: {invocation()} build --chat {slug}"))
    return 0


def cmd_passwords(args):
    store = passwords.all_passwords()
    if not store:
        print("No passwords set yet.")
        return 0
    print(dim(f"from {passwords.path()}\n"))
    for slug in sorted(store):
        print(f"  {slug:<24} {store[slug]}")
    return 0


def cmd_doctor(args):
    problems = 0

    print(f"python        {sys.version.split()[0]}")
    if sys.version_info < (3, 9):
        print(bad("              needs 3.9 or newer"))
        problems += 1

    try:
        import cryptography  # noqa: F401

        print(f"cryptography  {cryptography.__version__}")
    except ImportError:
        print(bad("cryptography  missing — pip install cryptography"))
        problems += 1

    src = None
    try:
        db, src = _source(args)
        print(f"messages      {db}")
        if src is not None:
            print(f"backup        {src.describe()}")
    except (extract.DatabaseError, backup.BackupError, Abort) as exc:
        label = "blocked by macOS" if extract.MACOS else "no iPhone backup to read"
        print(bad(f"messages      {label}"))
        print(str(exc))
        problems += 1

    book = contacts.load(src)
    if book:
        print(f"contacts      {len(book):,} handles")
    else:
        print(warn("contacts      unavailable — you will type names by hand"))

    print(f"workspace     {config.home()}")
    print(f"chats         {len(config.available())} configured")

    if problems:
        print(bad(f"\n{problems} problem(s) to fix"))
        return 1
    print(ok("\nready"))
    return 0


def _serve(out, port=None, open_browser=True):
    """Serve the built pages on localhost until Ctrl+C.

    Double-clicking index.html does not work: the page fetches its encrypted
    payload, and a file:// page is not allowed to fetch anything. It needs to be
    served over http, even if only to yourself.
    """
    import http.server
    import socket
    import socketserver
    import webbrowser

    if not os.path.isdir(out):
        raise Abort(f"nothing built yet — run `{invocation()} build` first")
    chats = sorted(
        d for d in os.listdir(out)
        if os.path.isfile(os.path.join(out, d, "index.html"))
    )
    if not chats:
        raise Abort(f"{out} has no pages in it — run `{invocation()} build` first")

    if not port:
        # Any free port. Asking the OS beats guessing and colliding with
        # whatever else is already listening.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=out, **kw)

        def log_message(self, *a):
            pass  # a request log per asset is noise when you are just looking

    handler = Handler

    store = passwords.all_passwords()
    print(f"\n{bold('Have a look')}"
          + dim("   this is only on your computer — nothing is public yet"))
    print()
    for slug in chats:
        pw = store.get(slug)
        print(f"  http://127.0.0.1:{port}/{slug}/"
              + (dim(f"   password: {pw}") if pw else ""))
    print(dim("\n  Press Ctrl+C when you're done looking."))

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{port}/{chats[0]}/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n")
    return chats


def cmd_preview(args):
    _serve(args.out or config.out_dir(), args.port, not args.no_open)
    return 0


def cmd_rename(args):
    """Change a chat's short name. It is the public URL, so it is worth liking."""
    old, new = args.slug, _slugify(args.new, set(config.available()) - {args.slug})
    cfg = config.load(old)
    if new == old:
        print(f"already called {old!r}")
        return 0
    if os.path.exists(config.path_for(new)):
        raise Abort(f"{new!r} is already taken")

    old_data = cfg.data_dir
    new_data = os.path.join(config.data_dir(), new)

    cfg.raw["slug"] = new
    cfg.slug, cfg.path = new, config.path_for(new)
    cfg.save()
    os.remove(config.path_for(old))
    if os.path.isdir(old_data):
        os.rename(old_data, new_data)
    pw = passwords.get(old)
    if pw:
        passwords.set(new, pw)
        passwords.forget(old)

    print(ok(f"{old} → {new}"))
    print(dim(f"Rebuild so the page matches: {invocation()} build --chat {new}"))
    return 0


def cmd_forget(args):
    slug = args.slug
    path = config.path_for(slug)
    data = os.path.join(config.data_dir(), slug)
    print("This deletes, permanently:")
    for p in (path, data):
        if os.path.exists(p):
            print(f"  {p}")
    if not prompts.confirm(f"\nDelete everything for {slug}", default=False):
        print("left alone")
        return 0
    if os.path.exists(data):
        shutil.rmtree(data)
    if os.path.exists(path):
        os.remove(path)
    passwords.forget(slug)
    print(ok(f"{slug} removed"))
    return 0


# ---------------------------------------------------------------------------


def parser():
    p = argparse.ArgumentParser(
        prog="wrapped",
        description="Turn an iMessage conversation into a password-locked page.",
    )
    p.add_argument("--db", help="path to chat.db (default: ~/Library/Messages/chat.db)")
    p.add_argument("--backup", metavar="PATH",
                   help="read an iPhone backup instead of a Mac's Messages "
                        "database; found automatically off macOS")
    sub = p.add_subparsers(dest="command")

    def chat_arg(sp):
        sp.add_argument("--chat", action="append", metavar="SLUG",
                        help="repeatable; default is every configured chat")
        return sp

    chat_arg(sub.add_parser("run", help="re-analyse (extract, metrics, digests)"))

    sp = chat_arg(sub.add_parser("prompt", help="write the judgment-pass prompt"))
    sp.add_argument("--show", action="store_true", help="print it instead of its path")

    sp = chat_arg(sub.add_parser("build", help="build, encrypt, render and stage"))
    sp.add_argument("--strict", action="store_true",
                    help="fail if the judgment pass invented quotes")
    sp.add_argument("--out", help="output directory (default: ./out)")
    sp.add_argument("--index", action="store_true",
                    help="also write a root page listing every chat by name")
    sp.add_argument("--no-preview", action="store_true",
                    help="skip the local preview and just print the publish steps")
    sp.add_argument("--port", type=int, help="port for the preview (default: any free one)")

    sp = chat_arg(sub.add_parser("publish", help="re-stage out/ and run the safety checks"))
    sp.add_argument("--out")
    sp.add_argument("--index", action="store_true")
    sp.add_argument("--no-preview", action="store_true")
    sp.add_argument("--port", type=int)

    sub.add_parser("chats", help="list configured chats")

    sp = sub.add_parser("preview", help="open the built pages in your browser")
    sp.add_argument("--out")
    sp.add_argument("--port", type=int, help="default: any free port")
    sp.add_argument("--no-open", action="store_true", help="print the links, don't open one")

    sp = sub.add_parser("password", help="set one chat's password")
    sp.add_argument("slug")
    sp.add_argument("--password", help="skip the prompt (it will be in your shell history)")

    sub.add_parser("passwords", help="show every saved password")
    sub.add_parser("doctor", help="check this machine is set up")

    sp = sub.add_parser("rename", help="change a chat's short name (its URL)")
    sp.add_argument("slug")
    sp.add_argument("new")

    sp = sub.add_parser("forget", help="delete a chat's config and extracted data")
    sp.add_argument("slug")
    return p


COMMANDS = {
    "run": cmd_run,
    "prompt": cmd_prompt,
    "build": cmd_build,
    "publish": cmd_publish,
    "chats": cmd_chats,
    "preview": cmd_preview,
    "password": cmd_password,
    "passwords": cmd_passwords,
    "doctor": cmd_doctor,
    "rename": cmd_rename,
    "forget": cmd_forget,
}


def main(argv=None):
    args = parser().parse_args(argv)
    handler = COMMANDS.get(args.command, wizard)
    try:
        return handler(args)
    except (
        Abort,
        backup.BackupError,
        config.ConfigError,
        extract.DatabaseError,
        extract.ExtractError,
        build.BuildError,
        publish.PublishError,
        render_site.RenderError,
        ValueError,
    ) as exc:
        print(bad(f"\n{exc}"), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(f"\nstopped. Nothing was lost — run `{invocation()}` again to pick up.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
