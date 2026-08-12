#!/usr/bin/env python3
"""End-to-end test against a synthetic database. No real messages involved.

Run it with:  python3 tests/test_e2e.py

It exercises the whole pipeline — discovery, extraction, statistics, digests,
build, encryption, page render, publish — and then checks the things that would
actually hurt if they broke: that the payload is encrypted, that the wrong
password fails, and that nothing private reaches the staged output.
"""

import base64
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import make_fixture  # noqa: E402

PASSWORD = "OpalThicket42"

FAILURES = []


def check(label, condition, detail=""):
    mark = "ok  " if condition else "FAIL"
    print(f"  {mark}  {label}" + (f"  ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def run():
    work = tempfile.mkdtemp(prefix="wrapped-e2e-")
    os.environ["WRAPPED_HOME"] = work
    os.environ["WRAPPED_PASSWORD"] = PASSWORD

    # Imported after WRAPPED_HOME is set; the workspace is read at call time,
    # but keeping the order explicit avoids a confusing failure if that changes.
    from imessage_wrapped import (build, config, digest, discover, encrypt, extract,
                         judge_prompt, metrics, palette, publish, render_site)

    try:
        db = os.path.join(work, "fixture", "chat.db")
        info = make_fixture.build(db)

        print("\ndiscovery")
        convos, mine = discover.scan(db, min_messages=10)
        check("both conversations found", len(convos) == 2, f"got {len(convos)}")
        check("own address detected", info["me"] in mine, str(mine))
        group = next((c for c in convos if c.is_group), None)
        dm = next((c for c in convos if not c.is_group), None)
        check("group has two other participants", group and len(group.handles) == 2)
        check("dm has one other participant", dm and len(dm.handles) == 1)
        check("group keeps its display name", group and group.title == "Test Group")
        check("own handle excluded from roster",
              group and info["me"] not in group.handles)
        check("own handle offered for the identity map",
              group and info["me"] in group.my_handles)

        print("\nconfiguration")
        cfgs = []
        for convo, slug, kind, core in (
            (group, "test-group", "group", ["Alex", "Robin", "Sam"]),
            (dm, "test-dm", "dm", ["Alex", "Robin"]),
        ):
            handles = {"+15550000002": "Robin", "+15550000003": "Sam"}
            handles = {h: n for h, n in handles.items() if h in convo.handles}
            handles[info["me"]] = "Alex"
            title = "Test Group" if kind == "group" else "Alex & Robin"
            raw = {
                "slug": slug, "kind": kind, "title": title,
                "chat_ids": convo.chat_ids, "me": "Alex", "core": core,
                "handles": handles, "colors": palette.assign(core, "Alex"),
                "site": {"title": title},
            }
            cfg = config.Chat(raw, config.path_for(slug))
            check(f"{slug} config validates", not cfg.errors(), str(cfg.errors()))
            cfg.save()
            cfgs.append(config.load(slug))

        check("palette clears the contrast floor",
              all(config.contrast(c, config.INK) >= config.MIN_CONTRAST
                  for c in cfgs[0].colors.values()))

        print("\nextract")
        report = extract.main(cfgs[0], db)
        check("reconciliation balances", report["accounted"] == report["rows_fetched"])
        check("no unattributed handles", not report["unknown_handles"],
              str(report["unknown_handles"]))
        check("blob text recovered", report["text_recovered_from_blob"] > 0,
              str(report["text_recovered_from_blob"]))
        check("blob decode failures none", report["blob_failures"] == 0)
        check("structured tapbacks resolved", report["tapback_resolved"] > 0)
        check("sms tapbacks resolved", report["text_tapback_resolved"] > 0)
        check("replies resolved", report["reply_resolved"] > 0)
        check("renames captured as events", report["events"] > 0)
        check("everyone has messages",
              all(report["raw_person_counts"].get(p) for p in cfgs[0].core))
        extract.main(cfgs[1], db)

        print("\nmetrics and digests")
        for cfg in cfgs:
            metrics.main(cfg)
            digest.main(cfg)
            w = json.load(open(os.path.join(cfg.data_dir, "wrapped.json"),
                               encoding="utf-8"))
            check(f"{cfg.slug} wrapped.json has every person",
                  set(w["people"]) == set(cfg.core))
            check(f"{cfg.slug} totals are non-zero", w["volume"]["total"] > 0)
            for name in ("awards.md", "eras.md", "bits.md", "quotes.md"):
                check(f"{cfg.slug} digest {name}",
                      os.path.getsize(os.path.join(cfg.digest_dir, name)) > 0)

        check("dm gets two-person statistics", "duo" in json.load(
            open(os.path.join(cfgs[1].data_dir, "wrapped.json"), encoding="utf-8")))

        print("\njudgment handoff")
        path = judge_prompt.write(cfgs[0])
        text = open(path, encoding="utf-8").read()
        check("prompt written", os.path.exists(path))
        check("prompt has no placeholders left", "{SLUG}" not in text and
              "{PEOPLE}" not in text)
        check("prompt points at the digests", cfgs[0].digest_dir in text)
        check("prompt warns about sending messages off-device",
              "provider" in text.lower())
        check("all three artifacts still pending",
              judge_prompt.pending(cfgs[0]) == ["awards", "eras", "bits"])

        print("\nbuild, encrypt, render  (no judgment output — the skip path)")
        for cfg in cfgs:
            build.main(cfg)
            encrypt.main(cfg)
            render_site.main(cfg)
            page = open(os.path.join(cfg.site_dir, "index.html"), encoding="utf-8").read()
            check(f"{cfg.slug} page renders", len(page) > 20_000)
            check(f"{cfg.slug} page has no unsubstituted tokens", "__TITLE__" not in page)

        blob = open(os.path.join(cfgs[0].site_dir, "wrapped.enc"), encoding="utf-8").read()
        check("payload is a STW1 container", blob.startswith("U1RXMQ"))
        raw_container = base64.b64decode(blob)
        import gzip
        plain = gzip.decompress(encrypt.decrypt(raw_container, PASSWORD))
        check("correct password decrypts", b'"people"' in plain)
        for variant in (PASSWORD.lower(), PASSWORD.upper(), f"  {PASSWORD} "):
            try:
                gzip.decompress(encrypt.decrypt(raw_container, variant))
                good = True
            except Exception:
                good = False
            check(f"case/space variant unlocks ({variant!r})", good)
        try:
            encrypt.decrypt(raw_container, PASSWORD + "x")
            wrong_rejected = False
        except Exception:
            wrong_rejected = True
        check("wrong password rejected", wrong_rejected)

        print("\npublish")
        out = publish.main(cfgs)
        files = sorted(
            os.path.relpath(os.path.join(r, f), out)
            for r, _, fs in os.walk(out) for f in fs
        )
        check("staged tree holds only the allowlist",
              set(files) == {
                  ".nojekyll", "robots.txt",
                  "test-group/index.html", "test-group/wrapped.enc",
                  "test-dm/index.html", "test-dm/wrapped.enc",
              }, str(files))
        check("no root index by default", "index.html" not in files)

        published = open(os.path.join(out, "test-group", "index.html"),
                         encoding="utf-8").read()
        check("no phone numbers in the page",
              not publish.PHONE_RE.search(published))
        check("no email addresses in the page",
              not publish.EMAIL_RE.search(published))
        check("password not in the page", PASSWORD.lower() not in published.lower())
        corpus = open(os.path.join(cfgs[0].data_dir, "messages.jsonl"),
                      encoding="utf-8").read()
        check("long message text not in the page",
              "the part i want everyone to focus on" not in published)
        check("corpus stayed out of the staged tree",
              len(corpus) > 0 and "messages.jsonl" not in str(files))

        print("\npublish refuses a bad payload")
        sabotaged = os.path.join(cfgs[0].site_dir, "wrapped.enc")
        backup = open(sabotaged, encoding="utf-8").read()
        with open(sabotaged, "w") as fh:
            fh.write('{"people": "plaintext, obviously"}')
        try:
            publish.main(cfgs)
            refused = False
        except publish.PublishError:
            refused = True
        check("plaintext payload is refused", refused)
        with open(sabotaged, "w") as fh:
            fh.write(backup)

        print("\nbuild --strict rejects invented quotes")
        with open(os.path.join(cfgs[0].data_dir, "bits.json"), "w") as fh:
            json.dump({"hall_of_fame": [
                {"person": "Robin", "text": f"invented line {i}", "why": "no"}
                for i in range(10)
            ]}, fh)
        try:
            build.main(cfgs[0], strict=True)
            caught = False
        except build.BuildError:
            caught = True
        check("hallucinated quotes fail the strict build", caught)

    finally:
        shutil.rmtree(work, ignore_errors=True)
        os.environ.pop("WRAPPED_HOME", None)
        os.environ.pop("WRAPPED_PASSWORD", None)

    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: {', '.join(FAILURES)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(run())
