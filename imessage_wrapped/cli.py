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
from .prompts import bad, bold, dim, ok, rule, warn

# How many conversations the picker shows before you have to ask for more.
PAGE = 25


class Abort(Exception):
    """Something the user needs to fix. Printed without a traceback."""


# ---------------------------------------------------------------------------
# The wizard
# ---------------------------------------------------------------------------


def wizard(args):
    print(bold("\niMessage Wrapped"))
    print(dim("Reads your Messages history and builds a password-locked page per chat."))
    print(dim("Nothing is uploaded. Everything it writes stays in this folder.\n"))

    try:
        db = extract.find_db(args.db)
    except extract.DatabaseError as exc:
        # The permission wall is where every first run stops. Offering to open
        # the right settings pane is the difference between a fixable message
        # and someone giving up here.
        if "Full Disk Access" in str(exc) or "protecting your messages" in str(exc):
            print(bad(str(exc)))
            if prompts.confirm("Open that settings page now", default=True):
                extract.open_settings()
                print(dim("\nOpened it. Turn Terminal on, quit Terminal with Cmd+Q,"))
                print(dim("reopen it, and run ./wrapped again."))
            return 1
        raise
    print(f"database   {db}")
    print(f"workspace  {config.home()}")

    print("\nreading conversations…")
    convos, mine = discover.scan(db)
    if not convos:
        raise Abort("no conversations with enough messages to be worth a page")
    book = contacts.load()
    print(f"found {len(convos):,} conversations, {len(book):,} contacts\n")

    if not mine:
        print(warn("Could not work out your own iMessage addresses from the database."))
        print(dim("Your messages will still be counted; they are identified by the"))
        print(dim("database's own is-from-me flag rather than by address.\n"))

    me = prompts.ask("What should the page call you", default=_guess_me(book, mine))

    chosen = _pick_conversations(convos, book)
    if not chosen:
        raise Abort("nothing selected")

    shared = None
    if len(chosen) > 1:
        print()
        if prompts.confirm("Use one password for all of them", default=False):
            print(dim("  Anyone you give it to can open every page whose link they find."))
            shared = prompts.password("  Password for all of them", passwords.generate())

    configured = []
    taken = set(config.available())
    for n, convo in enumerate(chosen, 1):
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


def _guess_me(book, mine):
    """A first guess at what to call you. Your own card in Contacts first, then
    the full name macOS holds for the account — a login name like `jsmith` or
    `noelsason` is the last resort, not the first."""
    for handle in mine:
        name = contacts.lookup(book, handle)
        if name:
            return name.split()[0]
    try:
        import pwd

        full = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
        if full:
            return full.split()[0]
    except Exception:
        pass
    return os.environ.get("USER", "Me").split(".")[0].capitalize()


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
    print(bold(f"    wrapped build {slugs}"))
    print(dim("\nOr skip the prompt entirely and run that now — you get the same page"))
    print(dim("with the statistics and none of the writing.\n"))


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------


def _slugs_or_all(args):
    slugs = args.chat or config.available()
    if not slugs:
        raise Abort("no chats configured yet — run `wrapped` with no arguments")
    return slugs


def cmd_chats(args):
    slugs = config.available()
    if not slugs:
        print("No chats configured. Run `wrapped` to add one.")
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
    db = extract.find_db(args.db)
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
    _deploy_hint(out)
    return 0


def cmd_publish(args):
    cfgs = config.load_all(_slugs_or_all(args))
    out = publish.main(cfgs, out=args.out, index=args.index)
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
    print(dim("\nA link plus its password is the whole conversation. Send them"))
    print(dim("to people you would show the messages to."))


def cmd_password(args):
    slug = args.slug
    config.load(slug)  # fails loudly if the slug is wrong
    pw = args.password or prompts.password(
        f"Password for {slug}", passwords.generate()
    )
    passwords.set(slug, pw)
    print(ok(f"saved. Rebuild to apply: wrapped build --chat {slug}"))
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

    try:
        db = extract.find_db(args.db)
        print(f"messages      {db}")
    except extract.DatabaseError as exc:
        print(bad("messages      blocked by macOS"))
        print(str(exc))
        problems += 1

    book = contacts.load()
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

    sp = chat_arg(sub.add_parser("publish", help="re-stage out/ and run the safety checks"))
    sp.add_argument("--out")
    sp.add_argument("--index", action="store_true")

    sub.add_parser("chats", help="list configured chats")

    sp = sub.add_parser("password", help="set one chat's password")
    sp.add_argument("slug")
    sp.add_argument("--password", help="skip the prompt (it will be in your shell history)")

    sub.add_parser("passwords", help="show every saved password")
    sub.add_parser("doctor", help="check this machine is set up")

    sp = sub.add_parser("forget", help="delete a chat's config and extracted data")
    sp.add_argument("slug")
    return p


COMMANDS = {
    "run": cmd_run,
    "prompt": cmd_prompt,
    "build": cmd_build,
    "publish": cmd_publish,
    "chats": cmd_chats,
    "password": cmd_password,
    "passwords": cmd_passwords,
    "doctor": cmd_doctor,
    "forget": cmd_forget,
}


def main(argv=None):
    args = parser().parse_args(argv)
    handler = COMMANDS.get(args.command, wizard)
    try:
        return handler(args)
    except (
        Abort,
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
        print("\nstopped. Nothing was lost — run `wrapped` again to pick up.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
