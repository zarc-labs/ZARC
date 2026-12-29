# SPDX-License-Identifier: Apache-2.0
"""The public runtime header surface must record a status for every header.

Positive and negative cases are mutation-verified against a synthetic tree, so
a gate that stops reporting cannot pass silently. The real-tree case asserts
today's recorded designations; it does not claim any target behaviour works.
"""
from pathlib import Path, PurePosixPath
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from engineering.tooling.verification.header_status_surface import (
    CANDIDATE_PATH, INCLUDE_DIR, inspect)

REPO_ROOT = Path(__file__).resolve().parents[1]
HEADER = "zarc_widget.h"
REQUIREMENT = "ZARC-RT-999"
CONSUMER = "src/runtime/core/zephyr-tests/rt-999/src/main.c"


def _write(root, relative, text):
    path = root / Path(*relative.split("/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _candidate_record(header, requirement=REQUIREMENT):
    return {"schema": 1, "links": [{
        "requirement_id": requirement, "design": "docs/design/x.md",
        "source_paths": [f"{INCLUDE_DIR.as_posix()}/{header}"],
        "test_paths": [], "native_source_anchors": [
            {"path": f"{INCLUDE_DIR.as_posix()}/{header}", "symbol": "zarc_widget_f",
             "anchor": "static inline int zarc_widget_f(void)", "scope": "held design"}]}]}


def _commit_fixture(root, env=None):
    """Make ``root`` a committed repository whose identity never comes from the host.

    The fixture tree is committed because the gate reads its consumer population from
    Git: an uncommitted file is not a tracked includer (audit H4). A hosted runner has no
    global ``user.name``, and no workflow configures one, so the identity is written into
    the fixture repository itself before the commit. Run 52545709803 leg native-review
    failed on the one bootstrap site in this file that did not, and #1847 repaired that
    site by repeating the sequence a second time; this function is the single place the
    sequence lives, so the third copy cannot be written without the identity.
    """
    for command in (("init", "-q"), ("config", "user.name", "Header fixture"),
                    ("config", "user.email", "fixture@example.invalid"),
                    ("add", "-A"), ("-c", "commit.gpgsign=false", "commit", "-qm", "fixture")):
        subprocess.check_output(["git", *command], cwd=root, env=env)
    return root


def _host_identity_free_env():
    """An environment in which no ambient Git identity can be reached *and* none can be
    guessed.

    ``HOME`` and ``USERPROFILE`` point at an empty directory and ``GIT_CONFIG_SYSTEM`` at a
    file that does not exist, so neither a user nor a machine configuration is consulted,
    and the variables Git reads when nothing is configured are dropped. That alone is not
    enough: when no identity is configured Git falls back to the account name and the host,
    which succeeds on some machines and fails on a runner, so the isolated global file also
    sets ``user.useConfigOnly``, making a missing configured identity a refusal instead of a
    guess. This reproduces the hosted condition on any machine, which is what makes the two
    tests below portable instead of host-dependent.
    """
    empty = Path(tempfile.mkdtemp())
    (empty / "isolated-gitconfig").write_text("[user]\n\tuseConfigOnly = true\n",
                                              encoding="utf-8")
    env = dict(os.environ)
    env.update(HOME=str(empty), USERPROFILE=str(empty),
               GIT_CONFIG_GLOBAL=str(empty / "isolated-gitconfig"),
               GIT_CONFIG_SYSTEM=str(empty / "absent-gitconfig"))
    for name in ("EMAIL", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME",
                 "GIT_COMMITTER_EMAIL"):
        env.pop(name, None)
    return env, empty


def _build(test, header_text, consumers=(), extras=None, record=None):
    """Write a committed, repository-shaped tree and return its root.

    A baseline translation unit keeps the support header genuinely consumed,
    so a test only reports the condition it is about to mutate. ``extras``
    adds further headers under test without disturbing that baseline. The tree
    is committed because the gate reads its consumer population from Git: an
    uncommitted file is not a tracked includer (audit H4).
    """
    root = Path(tempfile.mkdtemp())
    test.addCleanup(shutil.rmtree, root, True)
    _write(root, INCLUDE_DIR.as_posix() + "/core.h",
           "/* SPDX-License-Identifier: MIT */\n#ifndef ZARC_CORE_H\n#endif\n")
    _write(root, INCLUDE_DIR.as_posix() + "/" + HEADER, header_text)
    _write(root, "src/runtime/core/src/core.c", '#include "zarc/core.h"\nint zarc_core(void);\n')
    for name, text in (extras or {}).items():
        _write(root, INCLUDE_DIR.as_posix() + "/" + name, text)
    _write(root, CANDIDATE_PATH.as_posix(),
           json.dumps(record if record is not None else _candidate_record(HEADER),
                      indent=2) + "\n")
    for consumer in consumers:
        _write(root, consumer, '#include "zarc/%s"\n' % HEADER)
    return _commit_fixture(root)


def _tree(test, header_text, consumers=(), safety_adjacent=(), extras=None, record=None,
          untracked=None):
    """Classify a built tree, optionally after adding files Git has never seen."""
    root = _build(test, header_text, consumers=consumers, extras=extras, record=record)
    for relative, text in (untracked or {}).items():
        _write(root, relative, text)
    return inspect(root, safety_adjacent=frozenset(safety_adjacent))


def _header(marker=""):
    guard = "#ifndef ZARC_WIDGET_H\n#define ZARC_WIDGET_H\n"
    return ("/* SPDX-License-Identifier: MIT */\n" + marker + guard
            + "static inline int zarc_widget_f(void);\n#endif\n")


def _findings(report, header=HEADER):
    return [f for f in report["findings"] if f.startswith(header + ":")]


def _row(report, header):
    return next(row for row in report["rows"] if row["header"] == header)


class HeaderStatusSurfaceTests(unittest.TestCase):
    CANDIDATE = "/* ZARC-SURFACE: candidate (%s) */\n" % REQUIREMENT
    CONSUMED = "/* ZARC-SURFACE: consumed (%s) */\n" % REQUIREMENT

    def test_recorded_candidate_without_consumer_passes(self):
        report = _tree(self, _header(self.CANDIDATE))
        self.assertEqual(_findings(report), [])
        self.assertEqual(_row(report, HEADER)["status"], "candidate")
        self.assertEqual(report["verdict"], "PASS")

    def test_new_header_with_no_status_is_rejected(self):
        # This is the audit's condition: nobody includes it, nobody designated
        # it. Adding a status marker is the only way to clear the finding.
        report = _tree(self, _header())
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("no recorded status and no consumer", findings[0])
        self.assertEqual(report["verdict"], "FAIL")
        self.assertEqual(_row(report, HEADER)["status"], "unrecorded")

    def test_candidate_header_that_gains_a_consumer_is_flagged(self):
        quiet = _tree(self, _header(self.CANDIDATE))
        self.assertEqual(_findings(quiet), [])
        report = _tree(self, _header(self.CANDIDATE), consumers=(CONSUMER,))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("declared candidate but now included by", findings[0])
        self.assertIn(CONSUMER, findings[0])

    def test_declared_consumed_header_without_consumer_is_rejected(self):
        report = _tree(self, _header(self.CONSUMED))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("declared consumed but no tracked source includes it", findings[0])
        self.assertEqual(report["verdict"], "FAIL")

    def test_consumed_declaration_is_accepted_with_a_consumer(self):
        report = _tree(self, _header(self.CONSUMED), consumers=(CONSUMER,))
        self.assertEqual(_findings(report), [])
        self.assertEqual(_row(report, HEADER)["status"], "consumed")

    def test_candidate_citation_outside_the_implementation_links_is_rejected(self):
        report = _tree(self, _header("/* ZARC-SURFACE: candidate (ZARC-RT-777) */\n"))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("candidate citation not in the implementation links", findings[0])

    def test_anchor_only_link_is_not_a_candidate_designation(self):
        # The register refuses a candidate source path that is not tracked, so
        # only a source_paths entry holds a header open. An anchor alone does
        # not make the designation safe to rely on.
        record = _candidate_record(HEADER)
        record["links"][0]["source_paths"] = []
        report = _tree(self, _header(self.CANDIDATE), record=record)
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("source_paths", findings[0])

    def test_candidate_status_without_requirement_ids_is_rejected(self):
        report = _tree(self, _header("/* ZARC-SURFACE: candidate */\n"))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("must cite the requirement ids", findings[0])

    def test_retired_header_must_be_withdrawn_from_the_record(self):
        # Retiring while a candidate link still names the header is a
        # contradiction: the design obligation has not been closed.
        report = _tree(self, _header("/* ZARC-SURFACE: retired (%s) */\n" % REQUIREMENT))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("still carries a candidate implementation link", findings[0])

    def test_retired_header_still_included_is_rejected(self):
        # old.h is withdrawn from the record but zarc_widget.h includes it.
        retired = "/* ZARC-SURFACE: retired (ZARC-RT-001) */\n#ifndef ZARC_OLD_H\n#endif\n"
        report = _tree(self, _header(self.CANDIDATE).replace(
            "#ifndef ZARC_WIDGET_H", '#include "zarc/old.h"\n#ifndef ZARC_WIDGET_H'),
            extras={"old.h": retired})
        findings = [f for f in report["findings"] if f.startswith("old.h:")]
        self.assertEqual(len(findings), 1)
        self.assertIn("declared retired but still included by", findings[0])

    def test_retired_header_with_no_consumers_and_no_link_passes(self):
        retired = "/* ZARC-SURFACE: retired (ZARC-RT-001) */\n#ifndef ZARC_OLD_H\n#endif\n"
        report = _tree(self, _header(self.CANDIDATE), extras={"old.h": retired})
        self.assertEqual(report["verdict"], "PASS", report["findings"])
        self.assertEqual(_row(report, "old.h")["status"], "retired")

    def test_consumption_alone_is_enough_for_an_ordinary_header(self):
        # core.h carries no marker at all and must not be reported: the
        # baseline translation unit includes it.
        report = _tree(self, _header(self.CANDIDATE))
        self.assertEqual(_findings(report, "core.h"), [])
        self.assertEqual(_row(report, "core.h")["status"], "consumed")
        self.assertEqual(report["verdict"], "PASS", report["findings"])

    def test_safety_adjacent_header_still_needs_a_status_when_consumed(self):
        # Without designation an ordinary consumed header is quiet; naming the
        # header safety-adjacent must reopen the finding.
        text = _header()
        ordinary = _tree(self, text, consumers=(CONSUMER,))
        self.assertEqual(_findings(ordinary), [])
        report = _tree(self, text, consumers=(CONSUMER,), safety_adjacent=(HEADER,))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("safety-adjacent header needs an explicit", findings[0])
        self.assertEqual(_row(report, HEADER)["status"], "unrecorded")

    def test_duplicate_markers_are_rejected(self):
        marker = ("/* ZARC-SURFACE: candidate (%s) */\n"
                  "/* ZARC-SURFACE: retired (%s) */\n" % (REQUIREMENT, REQUIREMENT))
        report = _tree(self, _header(marker))
        findings = _findings(report)
        self.assertEqual(len(findings), 1)
        self.assertIn("multiple ZARC-SURFACE markers", findings[0])

    def test_missing_candidate_record_is_an_error_not_a_skip(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        _write(root, INCLUDE_DIR.as_posix() + "/core.h", "#ifndef ZARC_CORE_H\n#endif\n")
        _commit_fixture(root)
        with self.assertRaisesRegex(ValueError, "candidate implementation links"):
            inspect(root)

    def test_the_fixture_bootstrap_does_not_inherit_a_host_identity(self):
        """The property whose absence made run 52545709803 leg native-review fail.

        Committed under an environment with no reachable Git identity, which is the hosted
        condition, then the resulting identity is read back from the object store so the
        assertion is about what the commit recorded rather than about it not raising.
        """
        env, empty = _host_identity_free_env()
        self.addCleanup(shutil.rmtree, empty, True)
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        _write(root, INCLUDE_DIR.as_posix() + "/core.h", "#ifndef ZARC_CORE_H\n#endif\n")
        _commit_fixture(root, env=env)
        author = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%an <%ae>"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                check=True).stdout.decode("utf-8").strip()
        self.assertEqual("Header fixture <fixture@example.invalid>", author)

    def test_a_host_identity_dependent_fixture_commit_fails_for_real(self):
        """Control for the case above: the same commit without the fixture-local identity
        must fail in that environment. Without this, the immunity test could be passing
        because a developer's configuration leaked through the sanitising.
        """
        env, empty = _host_identity_free_env()
        self.addCleanup(shutil.rmtree, empty, True)
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        _write(root, INCLUDE_DIR.as_posix() + "/core.h", "#ifndef ZARC_CORE_H\n#endif\n")
        for command in (("init", "-q"), ("add", "-A")):
            subprocess.check_output(["git", *command], cwd=root, env=env)
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "fixture"],
                           cwd=root, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, check=True)
        self.assertNotEqual(0, caught.exception.returncode)
        # The refusal has to be about identity. A non-zero exit for any other reason (no Git
        # on PATH, an unwritable directory) would leave this control passing vacuously.
        self.assertIn("identity unknown",
                      (caught.exception.output or b"").decode("utf-8", "replace").lower())
        head = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "HEAD"], cwd=root,
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.assertEqual("", head.stdout.decode("utf-8", "replace").strip())
        self.assertNotEqual(0, head.returncode)

    def test_untracked_includer_does_not_discharge_the_surface(self):
        """H4: `consumed` is a claim about tracked sources, so a scratch file must not satisfy it."""
        report = _tree(self, _header(self.CANDIDATE), untracked={
            CONSUMER: '#include "zarc/%s"\n' % HEADER})
        self.assertEqual(_row(report, HEADER)["consumers"], [])
        self.assertEqual(_findings(report), [])
        baseline = _tree(self, _header(self.CANDIDATE), consumers=(CONSUMER,))
        self.assertEqual(_row(baseline, HEADER)["consumers"], [CONSUMER])
        self.assertIn("declared candidate but now included by", _findings(baseline)[0])

    def test_a_consumer_modified_after_commit_is_a_measurement_failure(self):
        """The population is HEAD's, so a locally edited tracked file must refuse the run."""
        root = _build(self, _header(self.CANDIDATE), consumers=(CONSUMER,))
        (root / CONSUMER).write_text('#include "zarc/other.h"\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs from HEAD"):
            inspect(root)

    def test_a_header_with_two_markers_still_appears_in_rows(self):
        """M5: `headers`, `rows` and `counts` must add up even when a marker scan raises."""
        marker = ("/* ZARC-SURFACE: candidate (%s) */\n"
                  "/* ZARC-SURFACE: retired (%s) */\n" % (REQUIREMENT, REQUIREMENT))
        report = _tree(self, _header(marker), extras={"plain.h": "#ifndef PLAIN_H\n#endif\n"})
        self.assertEqual(report["headers"], len(report["rows"]))
        self.assertEqual(sum(report["counts"].values()), report["headers"])
        self.assertEqual(_row(report, HEADER)["status"], "invalid")
        self.assertEqual(_row(report, "plain.h")["status"], "unrecorded")
        self.assertEqual(len(report["findings"]), 2, report["findings"])


class DeliveredSurfaceTests(unittest.TestCase):
    """The audited headers are designated; no target behaviour is claimed."""

    CANDIDATE_HEADERS = {
        "zephyr_dma_boundary.h": "ZARC-RT-023",
        "zephyr_pm_guard.h": "ZARC-RT-021",
        "zephyr_progress_watchdog.h": "ZARC-RT-016",
        "zephyr_smp_channel.h": "ZARC-RT-022",
        "zephyr_timing_marker.h": "ZARC-RT-010",
        "zephyr_trigger_capture.h": "ZARC-RT-024",
    }

    @classmethod
    def setUpClass(cls):
        cls.report = inspect(REPO_ROOT)

    def test_public_include_surface_is_fully_recorded(self):
        self.assertEqual(self.report["verdict"], "PASS", self.report["findings"])
        self.assertEqual(self.report["counts"].get("unrecorded", 0), 0)
        self.assertEqual(self.report["acceptance"], "NOT RUN")

    def test_six_audit_headers_are_candidates_without_consumers(self):
        for header, requirement in self.CANDIDATE_HEADERS.items():
            with self.subTest(header=header):
                row = _row(self.report, header)
                self.assertEqual(row["status"], "candidate")
                self.assertEqual(row["consumers"], [])
                self.assertIn(requirement, row["requirements"])
                self.assertIn(requirement, row["candidate_source_requirements"])

    def test_five_of_six_are_also_symbol_pinned(self):
        # The timing marker is held as a whole file only; its laboratory-only
        # role needs no per-symbol anchor. The others are anchor-pinned.
        for header in self.CANDIDATE_HEADERS.keys() - {"zephyr_timing_marker.h"}:
            with self.subTest(header=header):
                self.assertTrue(_row(self.report, header)["candidate_anchor_requirements"])

    def test_readme_table_matches_the_gate(self):
        # The prose table is documentation of recorded state, so bind it to the
        # classification instead of trusting a hand-maintained count.
        text = (REPO_ROOT / "docs/design/engineering-services/README.md").read_text(
            encoding="utf-8")
        rows = re.findall(r"^\| `(zephyr_\w+\.h)` \| (\w+) \| (.+?) \|$", text, re.M)
        self.assertEqual(len(rows), len(self.CANDIDATE_HEADERS) + 1, rows)
        for header, status, cited in rows:
            with self.subTest(header=header):
                row = _row(self.report, header)
                self.assertEqual(row["status"], status)
                self.assertEqual(sorted(cited.replace(" ", "").split(",")),
                                 sorted(row["requirements"]))

    def test_deleting_a_designated_header_would_break_the_register(self):
        # The candidate record lists each header under source_paths, which
        # generate_implementation_register rejects when untracked. This is the
        # migration requirement that rules out quiet removal.
        record = json.loads((REPO_ROOT / Path(*CANDIDATE_PATH.parts)).read_text(encoding="utf-8"))
        linked = {PurePosixPath(p).name
                  for link in record["links"] for p in link.get("source_paths") or []}
        for header in self.CANDIDATE_HEADERS:
            self.assertIn(header, linked, header + " is not held by the register")

    def test_health_header_is_consumed_and_still_recorded(self):
        row = _row(self.report, "zephyr_health.h")
        self.assertEqual(row["status"], "consumed")
        self.assertTrue(row["consumers"])

    def test_designated_candidates_are_outside_the_installed_sdk(self):
        installed = (REPO_ROOT / "src" / "runtime" / "core" / "CMakeLists.txt").read_text(
            encoding="utf-8")
        block = installed[installed.index("set(native_headers"):]
        block = block[:block.index(")")]
        for header in self.CANDIDATE_HEADERS:
            self.assertNotIn(header, block, header + " is SDK-exposed; revisit status")


if __name__ == "__main__":
    unittest.main()
