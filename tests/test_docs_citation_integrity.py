# SPDX-License-Identifier: Apache-2.0
"""Prove every ``path:line`` pointer in a current-state document lands on a line that states something.

Why this file exists
--------------------
Three citations in current-state prose had already drifted onto lines that say nothing by the time the
wave that added the CAN FD provisioning block and the Z5-017 portal-comparison block moved the
workflows underneath them: ``src/runtime/core/README.md`` pointed at a blank line of
``smoke-test.yml``, ``docs/guides/python-packaging-boundary.md`` pointed at a bare ``run: |`` of
``native-review.yml``, and ``docs/guides/surface-prerequisites.md`` closed a range one line past the
last line of content. The WP-14 register cites workflow lines too and IS gated
(``tests/test_wp14_register_binding.py``), so the identical shift was caught in a generated artifact and
went unnoticed in the documents an engineer actually reads.

What this gate proves
---------------------
For every tracked Markdown document that makes an undated, current-state claim, each ``path:line``
citation must (a) resolve to exactly one tracked file and (b) land on a line carrying content: not
blank, not past the end of the file, and not a bare structural token such as ``run: |`` whose only
information is that some block follows. A pointer to a scaffold line is not evidence, which is exactly
what a moved workflow leaves behind.

What it deliberately does not claim
-----------------------------------
It cannot know whether the line it lands on is the line the author *meant*. Two further pointers were
repaired by hand in the same commit -- ``native-review.yml:176`` -> ``:178`` and ``:181`` -> ``:183``,
where the old targets were real content belonging to a different dependency install. That judgement is
not mechanical and is not asserted here.

Revision-pinned documents are excluded, and not as an escape hatch: they are a different kind of claim.
``docs/verification/native-harness-placement.md`` cites ``verify-native-core.yml:47`` for a
``unittest discover`` command, which is *true at its own declared pin* ``03b53865f`` -- measured with
``git show 03b53865f:.github/workflows/verify-native-core.yml`` the command is on line 47, while at HEAD
line 47 is a bare ``run: |`` and the command has moved to ``:56``. Rewriting such a pointer would falsify
the record it belongs to. The exclusion therefore uses the same marker vocabulary as the instrument that
governs pins, ``engineering.tooling.verification.check_verification_commit_pins`` (``Commit pin:`` /
``Stated at revision:``), so a document cannot be pinned for that gate and current-state for this one.
``test_historical_records_are_out_of_scope_by_declaration_not_by_accident`` holds both halves: pinned
docs excluded, live docs included.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from engineering.tooling.verification.check_verification_commit_pins import PIN_PATTERN

ROOT = Path(__file__).resolve().parents[1]

# Extensions a prose citation may legitimately point into.
TARGET_EXT = ("yml", "yaml", "py", "json", "toml", "csv", "md", "txt", "c", "h", "cpp", "hpp",
              "in", "cfg", "pyi", "rs", "go", "java", "mmd", "html", "scss", "sh", "toml")
CITATION = re.compile(r"(?P<path>[A-Za-z0-9_.\-/]+\.(?:" + "|".join(sorted(set(TARGET_EXT))) + r"))"
                      r":(?P<lines>[0-9]+(?:[,\-][0-9]+)*)")
# A line that is only a key with no value, optionally opening a block scalar. It states that a block
# follows, which is not a statement about the thing being cited.
BARE_STRUCTURAL = re.compile(r"^\s*(?:-\s*)?(?:run|script|env|with|if|uses|steps|jobs|services|"
                             r"parameters|returns|raises|case|default|else|try|do|dependencies)"
                             r"\s*[:=]\s*[|>]?-?\s*$")
# Narrative by construction: dated decision records, release evidence, upstream copies, and the
# changelog, which cites files as they were when each entry was written.
HISTORICAL_PREFIXES = ("CHANGELOG.md", "docs/governance/", "release-evidence/", "archive/",
                       "docs/upstream/", "vendor/")
DATED_NAME = re.compile(r"20\d\d-\d\d-\d\d")


def git(root: Path, *args: str) -> list[str]:
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if proc.returncode != 0:
        raise AssertionError("git %s failed (%d): %s -- a failed census is not a clean verdict"
                             % (" ".join(args), proc.returncode,
                                proc.stderr.decode("utf-8", "replace")[:300]))
    return [x for x in proc.stdout.decode("utf-8", "replace").split("\0") if x]


def is_pinned(text: str) -> bool:
    """True when the document declares the revision it was written against, in the header region."""
    return bool(PIN_PATTERN.search("\n".join(text.splitlines()[:60])))


def is_historical(rel: str, text: str) -> bool:
    return rel.startswith(HISTORICAL_PREFIXES) or bool(DATED_NAME.search(rel)) or is_pinned(text)


def resolve(rel_path: str, doc_dir: str, tracked: set[str],
            by_base: dict[str, list[str]]) -> list[str]:
    """Tracked files a cited path could mean: repo-root form, installed-module form, document-relative
    form, or a basename that is unique in the repository."""
    found: list[str] = []
    for base in ("", "src/", doc_dir + "/"):
        cand = rel_path if not base else (base if base.endswith("/") else base + "/") + rel_path
        cand = re.sub(r"^\./", "", cand.replace("\\", "/"))
        if cand in tracked and cand not in found:
            found.append(cand)
    hits = by_base.get(Path(rel_path).name, [])
    if len(hits) == 1 and hits[0] not in found:
        found.append(hits[0])
    return found


def citation_problems(root: Path, doc: str, tracked: set[str],
                      by_base: dict[str, list[str]]) -> list[tuple[str, str, str, str]]:
    """(citation_site, target, cited_line, reason) for each pointer that cannot carry its claim."""
    out: list[tuple[str, str, str, str]] = []
    prose_lines = (root / doc).read_text(encoding="utf-8", errors="replace").splitlines()
    for i, prose in enumerate(prose_lines, 1):
        for m in CITATION.finditer(prose):
            cands = resolve(m["path"], str(Path(doc).parent), tracked, by_base)
            if not cands:
                out.append(("%s:%d" % (doc, i), m["path"], m["lines"], "UNRESOLVED"))
                continue
            if len(cands) > 1:
                out.append(("%s:%d" % (doc, i), m["path"], m["lines"],
                            "AMBIGUOUS " + "|".join(cands)))
                continue
            target = cands[0]
            body = (root / target).read_text(encoding="utf-8", errors="replace").splitlines()
            for tok in re.split(r"[,\-]", m["lines"]):
                ln = int(tok)
                if ln < 1 or ln > len(body):
                    out.append(("%s:%d" % (doc, i), target, tok,
                                "OUT-OF-RANGE target has %d lines" % len(body)))
                    continue
                line = body[ln - 1]
                if not line.strip():
                    out.append(("%s:%d" % (doc, i), target, tok, "BLANK"))
                elif BARE_STRUCTURAL.match(line):
                    out.append(("%s:%d" % (doc, i), target, tok,
                                "BARE-STRUCTURAL %r" % line.strip()))
    return out


def census(root: Path) -> tuple[list[str], int, list]:
    """(in-scope docs, citations scanned, problems) measured against the tracked file set."""
    files = git(root, "ls-files", "-z")
    tracked = set(files)
    by_base: dict[str, list[str]] = defaultdict(list)
    for rel in files:
        by_base[Path(rel).name].append(rel)
    docs = []
    for rel in sorted(files):
        if not rel.endswith(".md") or not (root / rel).is_file():
            continue
        if is_historical(rel, (root / rel).read_text(encoding="utf-8", errors="replace")):
            continue
        docs.append(rel)
    problems: list = []
    scanned = 0
    for doc in docs:
        text = (root / doc).read_text(encoding="utf-8", errors="replace")
        scanned += sum(len(CITATION.findall(line)) for line in text.splitlines())
        problems.extend(citation_problems(root, doc, tracked, by_base))
    return docs, scanned, problems


class CurrentStateCitationTests(unittest.TestCase):
    """The pointer-accuracy law for undated documentation."""

    def test_every_citation_in_a_current_state_document_lands_on_content(self):
        docs, scanned, problems = census(ROOT)
        self.assertGreater(len(docs), 100,
                           "the scope census found almost nothing; the exclusion rule or the tracked-"
                           "file read is broken rather than the documents being clean")
        self.assertGreater(scanned, 40,
                           "only %d citations were scanned; the extraction pattern regressed rather "
                           "than the documents being accurate" % scanned)
        self.assertEqual([], problems,
                         "%d citation(s) in current-state docs point at a line that cannot carry the "
                         "claim made about them" % len(problems))

    def test_the_repaired_pointers_stay_repaired(self):
        """Named probes so a re-drift is reported as itself, not only through the census above."""
        for doc, needle in (("src/runtime/core/README.md", "smoke-test.yml:96"),
                            ("docs/guides/python-packaging-boundary.md", "native-review.yml:177"),
                            ("docs/guides/surface-prerequisites.md", "surface_report.py:43-51")):
            text = (ROOT / doc).read_text(encoding="utf-8", errors="replace")
            with self.subTest(doc=doc):
                self.assertIn(needle, text,
                              "%s no longer carries %s; if the target moved again, correct the "
                              "document and this probe together" % (doc, needle))

    def test_historical_records_are_out_of_scope_by_declaration_not_by_accident(self):
        docs, _, _ = census(ROOT)
        for pinned in ("docs/verification/native-harness-placement.md",
                       "docs/verification/vhl-physical-replacement-review.md",
                       "docs/verification/configuration-control.md"):
            self.assertIn(pinned, git(ROOT, "ls-files", "-z"),
                          "%s is not tracked, so this census could not exclude it deliberately" % pinned)
            self.assertNotIn(pinned, docs,
                             "%s declares a revision pin; it must be excluded by that marker rather "
                             "than by a path rule that could also swallow live guidance" % pinned)
        for live in ("src/runtime/core/README.md", "docs/guides/python-packaging-boundary.md",
                     "docs/guides/python-tooling.md", "docs/guides/surface-prerequisites.md"):
            self.assertIn(live, docs, "%s is current-state guidance and must be gated" % live)


class CitationProbeFalsifiabilityTests(unittest.TestCase):
    """Each predicate must fire on a fixture, or the census above passes for the wrong reason."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".github" / "workflows").mkdir(parents=True)
        # lines: 1 jobs: 2 x: 3 steps: 4 - name: Build 5 run: | 6 make all 7 (blank) 8 - run: python3 …
        (self.root / ".github" / "workflows" / "w.yml").write_text(
            "jobs:\n  x:\n    steps:\n      - name: Build\n        run: |\n          make all\n\n"
            "      - run: python3 -m unittest discover -s t -p test_x.py -v\n", encoding="utf-8")
        (self.root / "src").mkdir()
        (self.root / "src" / "mod.py").write_text("A = 1\nB = 2\n", encoding="utf-8")
        self.files = [".github/workflows/w.yml", "src/mod.py"]

    def tearDown(self):
        self._tmp.cleanup()

    def _problems(self, prose: str, extra: list[str] | None = None) -> list:
        tracked = set(self.files) | set(extra or ())
        (self.root / "guide.md").write_text(prose + "\n", encoding="utf-8")
        return citation_problems(self.root, "guide.md", tracked, basename_index(sorted(tracked)))

    def test_blank_scaffold_and_over_range_pointers_are_all_refused(self):
        cases = {
            "See `w.yml:7`": "BLANK",
            "See `w.yml:5`": "BARE-STRUCTURAL",
            "See `.github/workflows/w.yml:999`": "OUT-OF-RANGE",
            "See `nope.yml:1`": "UNRESOLVED",
        }
        for prose, expected in cases.items():
            got = self._problems(prose)
            with self.subTest(citation=prose):
                self.assertEqual(1, len(got), "expected one %s problem, got %r" % (expected, got))
                self.assertIn(expected, got[0][3])

    def test_a_pointer_at_real_content_passes(self):
        """Positive control: the refusals above are about the line, not the extractor failing."""
        self.assertEqual([], self._problems("See `.github/workflows/w.yml:8`"))
        self.assertEqual([], self._problems("See `src/mod.py:2`"))

    def test_module_paths_resolve_against_src(self):
        """`mod.py:2` names the installed module; the wheel namespace is a convention, not a defect."""
        self.assertEqual([], self._problems("`mod.py:2` and `src/mod.py:2`"))

    def test_an_ambiguous_basename_is_refused_rather_than_guessed(self):
        (self.root / "dup.py").write_text("X = 1\n", encoding="utf-8")
        (self.root / "src" / "dup.py").write_text("Y = 1\nZ = 2\n", encoding="utf-8")
        got = self._problems("See `dup.py:2`", extra=["dup.py", "src/dup.py"])
        self.assertEqual(1, len(got))
        self.assertIn("AMBIGUOUS", got[0][3])

    def test_a_pinned_document_is_not_gated_as_current_state(self):
        header = "# Report\n\nCommit pin: %s\n\n" % ("0" * 40)
        self.assertTrue(is_pinned(header + "See `w.yml:7`\n"))
        self.assertFalse(is_pinned("# Guide\n\nSee `w.yml:7`\n"))


def basename_index(files: list[str]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = defaultdict(list)
    for rel in files:
        index[Path(rel).name].append(rel)
    return index


if __name__ == "__main__":
    unittest.main()
