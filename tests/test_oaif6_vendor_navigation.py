# SPDX-License-Identifier: Apache-2.0
"""Keep the vendored OAIF 6.0.0 mirror navigable, and keep its navigation record honest.

Why this gate exists
--------------------
`docs/upstream/oaif-6.0.0/` is byte-pinned prose. Twenty of its inline Markdown links name a sibling
file that the mirror does not carry, because this repository splits the release by use: prose lives in
the documentation mirror and the edition-6 payloads live in the executed contract corpus beside
`authority.json` (`src/engineering/tooling/verification/oaif6_vendor.py:11-21`). The links are upstream's
own sentences and cannot be edited without making the digest record describe bytes that no longer exist
at the revision it names, so the gap is real and permanent unless something closes it on the consumer
side. `docs/governance/oaif6-vendored-link-navigation-2026-12-30.md` is that closure: one row per
dangling link, saying where those bytes are or why they are not vendored.

A hand-kept table rots, which is the failure this repository has already measured once in this exact
shape (`src/engineering/tooling/governance/review_register.py`: "A register nobody executes cannot
support any claim"). So the table is derived on every run and compared against the tree in both
directions:

* a dangling link with no row is a finding — the record stopped describing the mirror;
* a row whose link now resolves, or whose site moved, is a finding — the record grew a claim nothing
  measures;
* an `executed corpus` row must land on bytes that are tracked, present, re-hashable to the digest in
  `authority.json`, and carrying the same `git_blob` as its `VENDOR-MANIFEST.json` census row — so the
  row cannot be pointed at an unpinned copy;
* a `not vendored` row must still be un-vendored in both homes, must have a census row, and must link
  through the commit that `authority.json` actually pins, so a re-key that leaves a stale permalink
  behind is caught rather than admired;
* the prose's own counts are re-derived, not trusted.

What it deliberately does not claim
-----------------------------------
It proves navigation and identity, not correctness of any upstream sentence, and it runs no vendored
payload: byte currency of the mirror against the pinned commit belongs to
`engineering.tooling.verification.oaif6_vendor --verify-committed` and `--check`. Nothing here
admits, approves or qualifies anything: `authority.json` `authorization` is asserted to stay exactly as
hostile as the record states it, which is a claim about the record, not about the release.
"""
from __future__ import annotations

from pathlib import Path
import hashlib
import json
import posixpath
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MIRROR = Path("docs/upstream/oaif-6.0.0")
RECORD = Path("docs/governance/oaif6-vendored-link-navigation-2026-12-30.md")
AUTHORITY = Path("src/engineering/integration/oaif/authority.json")
MANIFEST = MIRROR / "VENDOR-MANIFEST.json"
CONTRACT = Path("src/engineering/integration/oaif/contract")

INLINE_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
ABSOLUTE = re.compile(r"^(?:https?:|mailto:|ftp:|data:|//)", re.I)
# `path:line` in the first column, as the record publishes it.
SITE = re.compile(r"^`(?P<path>[^`]+):(?P<line>\d+)`$")
UPSTREAM_REL = "../../"


def load(rel: Path) -> bytes:
    return (ROOT / rel).read_bytes()


def tracked(root: Path, rel: str) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), "ls-files", "--", rel],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(f"git ls-files failed for {rel}: {done.stderr.strip()}")
    return [x for x in done.stdout.splitlines() if x]


def unresolved(mirror_dir: Path) -> list[dict[str, object]]:
    """Every inline relative link in `mirror_dir` that does not resolve inside `mirror_dir`."""
    out: list[dict[str, object]] = []
    for doc in sorted(mirror_dir.rglob("*.md")):
        site = doc.relative_to(mirror_dir).as_posix()
        for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            for match in INLINE_LINK.finditer(line):
                target = match.group(1)
                if ABSOLUTE.match(target):
                    continue
                path = target.split("#")[0]
                if not path:
                    continue
                if (doc.parent / path).exists() or (mirror_dir / path).exists():
                    continue
                out.append({"site": f"{site}:{number}", "target": target,
                            "upstream": posixpath.normpath(
                                posixpath.join(posixpath.dirname(site), path))})
    return sorted(out, key=lambda r: (r["site"], r["target"]))


def parse_rows(record_dir: Path, record_name: str) -> list[dict[str, str]]:
    """The five-column table rows of a navigation record, exactly as written."""
    rows: list[dict[str, str]] = []
    for line in (record_dir / record_name).read_text(encoding="utf-8").splitlines():
        if not line.startswith("| ") or line.startswith("| ---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or cells[0] == "Mirror site":
            continue
        rows.append({"site": cells[0].strip("`"), "target": cells[1].strip("`"),
                     "upstream": cells[2].strip("`"), "disposition": cells[3], "home": cells[4]})
    return rows


def key(row: dict[str, object]) -> tuple[str, str]:
    return (str(row["site"]), str(row["target"]))


def unquote(link: str) -> str:
    """The `(target)` of the first Markdown link in a table cell."""
    found = re.search(r"\]\(([^)]+)\)", link)
    return found.group(1) if found else ""


def upstream_commit() -> str:
    return json.loads(load(AUTHORITY))["source_commit"]


class VendoredLinkNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.authority = json.loads(load(AUTHORITY))
        cls.manifest = {row["path"]: row for row in
                        json.loads(load(MANIFEST))["files"]}
        cls.measured = unresolved(ROOT / MIRROR)
        cls.rows = parse_rows(ROOT / RECORD.parent, RECORD.name)

    def test_the_record_describes_every_dangling_link_and_no_others(self):
        want = {key(r) for r in self.measured}
        have = {key(r) for r in self.rows}
        missing = sorted(want - have)
        stale = sorted(have - want)
        self.assertEqual([], missing,
                         "dangling links in the vendored mirror that no navigation row names: "
                         + ", ".join(f"{s} -> {t}" for s, t in missing))
        self.assertEqual([], stale,
                         "navigation rows whose link is no longer dangling in the mirror: "
                         + ", ".join(f"{s} -> {t}" for s, t in stale))

    def test_each_row_naming_an_upstream_path_matches_the_link_as_written(self):
        by_site = {key(r): r for r in self.measured}
        for row in self.rows:
            measured = by_site.get(key(row))
            if measured is None:
                continue  # reported as stale above
            self.assertEqual(measured["upstream"], row["upstream"],
                             f"{row['site']}: the row's upstream path {row['upstream']!r} is not "
                             f"what the link {row['target']!r} resolves to upstream")

    def test_executed_rows_land_on_digest_pinned_bytes(self):
        checked = 0
        for row in self.rows:
            if row["disposition"] != "executed corpus":
                continue
            checked += 1
            rel = unquote(row["home"])
            self.assertTrue(rel.startswith(UPSTREAM_REL),
                            f"{row['site']}: executed row does not link into this repository")
            target = rel[len(UPSTREAM_REL):]
            self.assertTrue((ROOT / target).is_file(), f"{row['site']}: {target} is not on disk")
            self.assertEqual([target], tracked(ROOT, target),
                             f"{row['site']}: {target} is not tracked")
            record = (self.authority["files"] or {}).get(row["upstream"])
            self.assertIsNotNone(record,
                                 f"{row['site']}: {row['upstream']} is pinned by no authority row")
            self.assertIn(row["upstream"], self.authority["executed_paths"],
                          f"{row['site']}: {row['upstream']} is not an executed corpus path")
            self.assertEqual((CONTRACT / row["upstream"]).as_posix(), target,
                             f"{row['site']}: the row points at {target}, not at the executed home "
                             "of this release path")
            self.assertEqual(record["sha256"], hashlib.sha256(load(Path(target))).hexdigest(),
                             f"{row['site']}: bytes under {target} no longer match the pin")
            census = self.manifest.get(row["upstream"])
            self.assertIsNotNone(census, f"{row['site']}: no census row for {row['upstream']}")
            self.assertEqual(census["git_blob"], record["git_blob"],
                             f"{row['site']}: authority.json and VENDOR-MANIFEST.json disagree about "
                             f"{row['upstream']}")

    def test_executed_rows_are_not_an_empty_band(self):
        # The control for the test above: a file that only ever iterates an empty list passes for the
        # wrong reason. The count is asserted against the measured scan, not a typed number, and each
        # executed row has to carry its own target.
        executed = [r for r in self.rows if r["disposition"] == "executed corpus"]
        scanned = [m for m in self.measured if m["upstream"] in self.authority["executed_paths"]]
        self.assertEqual(len(scanned), len(executed),
                         "the executed rows and the executed-path scan are not the same set")
        self.assertGreater(len(executed), 10, f"only {len(executed)} executed rows; the payload links "
                                              "of the mirror are no longer being accounted for")
        self.assertEqual(len(executed), len({unquote(r["home"]) for r in executed}),
                         "two executed rows link one file, so at least one link lost its own target")

    def test_not_vendored_rows_stay_unvendored_and_link_the_pinned_commit(self):
        pin = upstream_commit()
        rows = [r for r in self.rows if r["disposition"] == "not vendored"]
        self.assertGreater(len(rows), 0, "the record names no un-vendored target; the census rows this "
                                        "repository publishes without mirroring them are then unexplained")
        for row in rows:
            self.assertIsNone(self.authority["files"].get(row["upstream"]),
                              f"{row['site']}: {row['upstream']} is pinned after all, so the row is "
                              "stale and the mirror or the record moved")
            self.assertFalse((ROOT / MIRROR / row["upstream"]).exists(),
                             f"{row['site']}: {row['upstream']} now sits in the documentation mirror")
            self.assertFalse((CONTRACT / row["upstream"]).exists(),
                             f"{row['site']}: {row['upstream']} now sits in the executed corpus")
            census = self.manifest.get(row["upstream"])
            self.assertIsNotNone(census,
                                 f"{row['site']}: {row['upstream']} is in no census row, so nothing "
                                 "in this tree digests the bytes the permalink offers")
            link = unquote(row["home"])
            self.assertEqual(
                f"https://github.com/zarc-labs/OAIF/blob/{pin}/{row['upstream']}", link,
                f"{row['site']}: permalink {link!r} does not name the commit authority.json pins "
                f"({pin}) for {row['upstream']}")

    def test_unrecognised_dispositions_are_refused(self):
        known = {"executed corpus", "not vendored"}
        odd = [r for r in self.rows if r["disposition"] not in known]
        self.assertEqual([], odd, "navigation rows carry a disposition this gate cannot grade: "
                                  + ", ".join(f"{r['site']}={r['disposition']}" for r in odd))

    def test_the_record_states_the_counts_it_measures(self):
        text = load(RECORD).decode("utf-8")
        executed = len([r for r in self.rows if r["disposition"] == "executed corpus"])
        unvendored = len([r for r in self.rows if r["disposition"] == "not vendored"])
        claim = f"counts: rows={len(self.rows)}, executed={executed}, not-vendored={unvendored}"
        self.assertIn(claim, text, "the record's own count line no longer matches its table")
        self.assertEqual(len(self.rows), len(self.measured), "the table and the scan disagree in size")

    def test_the_record_declares_what_it_was_stated_against(self):
        head = "\n".join(load(RECORD).decode("utf-8").splitlines()[:8])
        stated = re.search(r"^Stated at revision: ([0-9a-f]{40})$", head, re.M)
        self.assertIsNotNone(stated, "the record states no revision it was reconciled against")
        done = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{stated.group(1)}^{{commit}}"],
                              stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(0, done.returncode, f"{stated.group(1)} is not a commit object in this tree")
        self.assertIn("DELEGATED_AGENT", head, "the record carries no provenance token")

    def test_the_authority_block_stays_as_hostile_as_the_record_says(self):
        # The record's closing section quotes these six tokens. If one is promoted, that section is
        # false, and a navigation record that misquotes the pin is worse than one that is missing.
        wanted = {"consumer_cutover": "NOT_AUTHORIZED", "normative_admission": "NOT_APPROVED",
                  "release_authorization": "NOT_GRANTED", "rights_clearance": "NOT_RECORDED",
                  "independent_review": "NOT_RUN"}
        for token, value in wanted.items():
            self.assertEqual(value, self.authority["authorization"][token],
                             f"authority.json authorization.{token} moved; the record must be "
                             "rewritten against the new state, not left quoting the old one")
        self.assertEqual("blocked",
                         json.loads(load(CONTRACT / "edition6/release.json"))["publication"],
                         "the vendored edition6/release.json no longer states publication blocked, "
                         "which the record's last section asserts")

    def test_a_dangling_link_the_record_does_not_name_is_a_finding(self):
        # Positive control for the whole file: with a fixture mirror and an empty table, the scan must
        # report the hole rather than hand back a clean answer.
        with tempfile.TemporaryDirectory() as holder:
            root = Path(holder)
            (root / "edition6").mkdir()
            (root / "edition6" / "README.md").write_text(
                "See [the schema](bundle.schema.json) and [fine](LANGUAGE.md).\n", encoding="utf-8")
            (root / "edition6" / "LANGUAGE.md").write_text("# language\n", encoding="utf-8")
            (root / "edition6" / "VENDOR-MANIFEST.json").write_text("{}\n", encoding="utf-8")
            (root / "nav.md").write_text(
                "# nav\n\n| Mirror site | Link as written | Upstream path | Disposition | Home |\n"
                "| --- | --- | --- | --- | --- |\n", encoding="utf-8")
            found = unresolved(root)
            rows = parse_rows(root, "nav.md")
            self.assertEqual([{"site": "edition6/README.md:1", "target": "bundle.schema.json",
                               "upstream": "edition6/bundle.schema.json"}], found,
                             "the scanner missed the one hole the fixture opens, or invented two")
            self.assertEqual([], rows, "the fixture table parsed a header row as content")
            self.assertTrue((root / "edition6" / "VENDOR-MANIFEST.json").is_file())

    def test_an_extra_row_is_as_bad_as_a_missing_one(self):
        with tempfile.TemporaryDirectory() as holder:
            root = Path(holder)
            (root / "edition6").mkdir()
            (root / "edition6" / "README.md").write_text("Nothing dangling here.\n", encoding="utf-8")
            (root / "nav.md").write_text(
                "| Mirror site | Link as written | Upstream path | Disposition | Home |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| `edition6/README.md:1` | `gone.json` | `edition6/gone.json` | not vendored | x |\n",
                encoding="utf-8")
            self.assertEqual([], unresolved(root), "the fixture unexpectedly dangles")
            self.assertEqual(1, len(parse_rows(root, "nav.md")), "the fixture row was not parsed")
            self.assertNotEqual({key(r) for r in parse_rows(root, "nav.md")},
                                {key(r) for r in unresolved(root)},
                                "a stale row is invisible to the set comparison")


if __name__ == "__main__":
    unittest.main()
