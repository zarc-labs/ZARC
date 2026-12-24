# SPDX-License-Identifier: Apache-2.0
"""Currency gate for the derived cross-repository OAIF-revision inventory.

Campaign residuals M15, M20 and M21 asked for the cross-repo revision sweep to be executed by
something, because the stale-reference register made a universal coverage claim ("every tracked
file that names an OAIF revision is named by a row") that no tool derived or enforced. This test
runs the derivation instead of restating it.

What it holds:

* the tool's own ``--check`` returns 0 on the committed tree, and performs no write;
* the denominator is non-empty and every instrumented class is non-empty -- a census that matched
  nothing reads exactly like a clean tree, which is the failure mode the earlier sweep had;
* every row path is a tracked path, and every stale-reference row citation still resolves;
* every token the record attributes to zarc-labs/ZARC is an object this repository contains;
* the authority digests the record publishes still match the bytes on disk;
* and the two fail-closed classes are live rather than decorative: removing an adjudication makes
  the derivation refuse.

Deterministic, reads tracked files only, no network, no build. A sweep costs seconds, so the
derivation runs once for the class and the mutating tests reuse it through a patched table.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.tooling.verification import oaif200_cross_repo_inventory as inv  # noqa: E402

INVENTORY = REPO / inv.INVENTORY
MODULE = "engineering.tooling.verification.oaif200_cross_repo_inventory"
RUN_ENV = {**os.environ, "PYTHONPATH": str(REPO / "src")}
# A record that grants something would be a different kind of document than the one this
# campaign is allowed to produce. Keys are scanned; prose that disclaims is not a grant.
FORBIDDEN_KEYS = ("reviewer", "approver", "approvedby", "approvaldate", "acceptedby",
                  "acceptancedate", "admittedby", "signedoff", "cutoverauthorized", "reviewdate")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], stdin=subprocess.DEVNULL,
                          capture_output=True)


def walk_keys(node, trail: str = ""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield f"{trail}.{key}"
            yield from walk_keys(value, f"{trail}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from walk_keys(value, f"{trail}[{index}]")


class CrossRepoInventoryCurrency(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            cls.document = inv.build(REPO)
        cls.committed = json.loads(INVENTORY.read_text(encoding="utf-8"))
        cls.tracked = set(inv.tracked_files(REPO))

    # --- the gate itself ---------------------------------------------------------------

    def test_check_reports_current_on_the_committed_tree(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = inv.check(REPO)
        self.assertEqual(code, 0, out.getvalue()[:600])
        self.assertIn("cross-repo inventory current", out.getvalue())

    def test_check_performs_no_write(self) -> None:
        """A tool that accepts --check and writes anyway turns a verification into a mutation."""
        before = git("status", "--porcelain").stdout.decode()
        result = subprocess.run([sys.executable, "-m", MODULE, "--check"], cwd=str(REPO),
                                stdin=subprocess.DEVNULL, capture_output=True, env=RUN_ENV)
        after = git("status", "--porcelain").stdout.decode()
        self.assertEqual(result.returncode, 0, result.stderr.decode()[:400])
        self.assertEqual(before, after, "--check changed the working tree")
        self.assertIn(b"cross-repo inventory current", result.stdout)

    def test_read_only_guard_actually_refuses_writes(self) -> None:
        """The guard is tested, not assumed: check() leans on it to make its claim true."""
        probe = REPO / "build" / "z6b-guard-probe.txt"
        with self.assertRaises(inv.Refused):
            with inv.read_only_tree():
                probe.write_text("x", encoding="utf-8")
        with self.assertRaises(inv.Refused):
            with inv.read_only_tree():
                probe.write_bytes(b"x")
        with self.assertRaises(inv.Refused):
            with inv.read_only_tree():
                (REPO / "build" / "z6b-guard-probe-dir").mkdir()
        self.assertFalse(probe.exists())

    def test_routed_command_exists_in_the_catalog(self) -> None:
        """The layout gate only holds while the module is registered and guarded."""
        from engineering.tooling.catalog import TOOLS
        tool = TOOLS["oaif200_cross_repo_inventory"]
        self.assertTrue(tool.executable)
        self.assertEqual(tool.module, MODULE)
        self.assertEqual(tool.domain, "verification")
        source = (REPO / "src" / (Path(*MODULE.split(".")) .with_suffix(".py"))).read_text(encoding="utf-8")
        self.assertIn('if __name__ == "__main__":', source)

    # --- the denominator ---------------------------------------------------------------

    def test_denominator_is_non_empty_and_bounded(self) -> None:
        """An empty census must fail, never pass."""
        d = self.document["denominator"]
        self.assertGreaterEqual(d["tracked_paths"], inv.MIN_TRACKED_PATHS)
        self.assertGreaterEqual(d["row_count"], inv.MIN_ROWS)
        self.assertEqual(d["unreadable_paths"], 0)
        self.assertEqual(d["paths_read"], d["tracked_paths"])
        self.assertEqual(d["row_count"], len(self.document["rows"]))
        self.assertGreater(d["named_by_a_stale_reference_row"], 0)
        self.assertGreater(d["closed_by_this_inventory"], 0,
                           "this inventory closed nothing, so it added no coverage")

    def test_every_class_the_tool_claims_to_measure_fires(self) -> None:
        """A matcher that never fires is indistinguishable from a clean tree."""
        counts = self.document["denominator"]["class_counts"]
        for name in ("REVISION_PREFIX", "RETIRED_LAYOUT", "OAIF_ADJACENT_REVISION"):
            self.assertGreater(counts[name], 0, f"{name} derived no rows")

    def test_coverage_claim_is_bounded_by_a_derivation(self) -> None:
        """The register's universal claim is replaced by measured numbers, including the misses."""
        remeasure = self.document["coverage_remeasurement"]
        self.assertEqual(
            remeasure["files_naming_a_declared_prefix"],
            remeasure["of_those_named_by_a_row"] + remeasure["of_those_named_by_no_row"])
        self.assertGreater(remeasure["of_those_named_by_a_row"], 0)
        self.assertIn("git ls-files", remeasure["method"])
        self.assertEqual(len(remeasure["unnamed_paths"]), remeasure["of_those_named_by_no_row"])
        # The out-of-scope class is a measured count, not an assertion that nothing else exists.
        scope = self.document["denominator"]["out_of_scope_classes_measured"]
        self.assertTrue(scope)
        self.assertGreater(scope[0]["tokens_measured"], 0)

    def test_no_row_is_unadjudicated(self) -> None:
        self.assertEqual(self.document["unclassified_paths"], [])
        self.assertEqual(self.document["counts"]["UNCLASSIFIED"], 0)

    def test_every_row_path_is_a_tracked_path(self) -> None:
        stale = sorted(r["path"] for r in self.document["rows"] if r["path"] not in self.tracked)
        self.assertEqual(stale, [], "row(s) name a path git ls-files does not list")

    def test_every_stale_reference_citation_still_resolves(self) -> None:
        broken = [c["row"] for c in self.document["stale_reference_citations"] if not c["tracked"]]
        self.assertEqual(broken, [], "register row(s) cite a path that is no longer tracked")
        self.assertEqual(
            self.committed["denominator"]["stale_reference_rows_citing_untracked_paths"], broken)
        self.assertGreater(len(self.document["stale_reference_citations"]), 0)

    # --- the RC-5 attribution fields ---------------------------------------------------

    def test_zarc_attributions_resolve_in_this_object_store(self) -> None:
        checked = 0
        for row in self.document["rows"]:
            for entry in row["revisions"]:
                if entry["resolves_in"] != inv.ZARC:
                    continue
                checked += 1
                self.assertEqual(inv._object_measure(REPO, entry["full"]), entry["object_kind"],
                                 f"{row['path']} cites {entry['full']} as {entry['object_kind']}")
        self.assertGreater(checked, 0, "no ZARC attribution exercised this assertion")

    def test_revision_entries_publish_an_attribution(self) -> None:
        entries = self.document["revision_set"]["entries"]
        self.assertTrue(entries)
        for prefix, entry in entries.items():
            self.assertIn(entry["resolves_in"], inv.KNOWN_REPOSITORIES, prefix)
            self.assertIn(entry["object_kind"], ("commit", "tree", "blob", "tag"), prefix)
            self.assertEqual(entry["oaif_revision"],
                             entry["resolves_in"] == inv.OAIF and entry["object_kind"] == "commit",
                             prefix)
        self.assertGreater(self.document["revision_set"]["oaif_revisions"], 0)

    def test_committed_record_matches_rederived_bytes(self) -> None:
        self.assertEqual(inv.render(self.document), INVENTORY.read_text(encoding="utf-8"))

    def test_authority_digests_still_match_the_bytes(self) -> None:
        recorded = {e["path"]: e["digest"] for e in self.committed["authority_digests"]}
        self.assertEqual(sorted(recorded), sorted(inv.authority_paths()))
        for entry in self.document["authority_digests"]:
            blob = (REPO / entry["path"]).read_bytes()
            self.assertEqual(entry["digest"], "sha256:" + hashlib.sha256(blob).hexdigest(),
                             entry["path"])
            self.assertEqual(entry["bytes"], len(blob), entry["path"])
            self.assertEqual(recorded[entry["path"]], entry["digest"], entry["path"])

    # --- the fail-closed classes are live ---------------------------------------------

    def test_m21_class_refuses_an_undecided_adjacent_token(self) -> None:
        """Drop one adjudication and the M21 class must fire, proving it is enforced."""
        self.assertGreater(len(inv.DECLARED_ADJACENT), 1)
        dropped = inv.DECLARED_ADJACENT[-1]
        with mock.patch.object(inv, "DECLARED_ADJACENT", inv.DECLARED_ADJACENT[:-1]):
            with self.assertRaises(inv.Refused) as caught:
                inv.build(REPO)
        self.assertIn("M21 fail-closed class", str(caught.exception))
        self.assertIn(dropped["full"], str(caught.exception))

    def test_rc5_class_refuses_an_unadjudicated_prose_attribution(self) -> None:
        """The committed register still holds one live RC-5-class claim; the gate knows it."""
        contradictions = [c for c in self.document["revision_set"]["register_revision_prose_claims"]
                          if c["contradiction"]]
        self.assertTrue(contradictions, "no prose attribution left for this gate to police")
        with mock.patch.object(inv, "PROSE_CLAIM_ADJUDICATIONS", ()):
            with self.assertRaises(inv.Refused) as caught:
                inv.build(REPO)
        self.assertIn("RC-5 class", str(caught.exception))

    def test_prose_contradictions_are_published_as_residuals(self) -> None:
        residual = self.document["revision_set"]["register_prose_claims_adjudicated_as_wrong"]
        self.assertTrue(residual)
        for entry in residual:
            self.assertTrue(entry["residual"], entry["pointer"])
            self.assertTrue(entry["correction"], entry["pointer"])
            self.assertIn(entry["measured_resolves_in"], inv.KNOWN_REPOSITORIES, entry["pointer"])

    # --- retired-layout coverage (M20) -------------------------------------------------

    def test_retired_roots_are_derived_from_the_checker(self) -> None:
        roots = inv.retired_roots(REPO)
        self.assertEqual(roots, sorted(set(roots)))
        self.assertTrue(roots, "the retirement checker yielded no retired root")
        published = self.document["retired_layout"]
        self.assertEqual(published["roots"], roots)
        self.assertTrue(set(published["matched_roots"]) <= set(roots))
        unmatched = {e["root"] for e in published["roots_not_string_matched"]}
        for root in roots:
            self.assertIn(root, unmatched | set(published["matched_roots"]), root)
            if root in unmatched:
                self.assertTrue(next(e for e in published["roots_not_string_matched"]
                                     if e["root"] == root)["reason"], root)

    def test_the_two_m20_sites_carry_a_disposition_and_are_not_excluded(self) -> None:
        rows = {r["path"]: r for r in self.document["rows"]}
        for site in ("src/engineering/integration/oaif_candidate/checkout.py",
                     "tests/test_e02_oaif_contract_surface.py"):
            self.assertIn(site, rows,
                          f"{site} is not a row; M20 asked for a disposition, not a gap")
            self.assertNotEqual(rows[site]["disposition"], "UNCLASSIFIED", site)
            self.assertIn("RETIRED_LAYOUT", rows[site]["hit_classes"], site)
        self.assertIn("RETIRED_LAYOUT_CHECKER",
                      self.document["retired_layout"]["declared_instruments"])
        self.assertIn("RETIRED_LAYOUT_ASSERTION",
                      self.document["retired_layout"]["declared_instruments"])

    # --- the subject block (RC-5 made checkable) ----------------------------------------

    def test_subject_state_is_read_from_the_register_block_not_from_prose(self) -> None:
        """The remote-state revisions live in a keyed block whose repository is a field."""
        self.assertEqual(len(inv.SUBJECT_STATE_POINTERS), 3)
        published = self.document["revision_set"]["derived_subject_state"]
        self.assertEqual([e["pointer"] for e in published],
                         [f"subject.{dotted}" for dotted, _ in inv.SUBJECT_STATE_POINTERS])
        entries = self.document["revision_set"]["entries"]
        sourced = {p: e for p, e in entries.items() if "subject." in e["source"]}
        self.assertTrue(sourced, "no revision token came from the subject block")
        for entry in sourced.values():
            self.assertEqual(entry["resolves_in"], inv.OAIF, entry["full"][:8])
            self.assertEqual(entry["object_kind"], "commit", entry["full"][:8])
        # These are OAIF objects, so this repository's object store cannot decide them; the
        # attribution is published as a field and measured by --verify-checkout against a real OAIF
        # checkout rather than asserted from here. A ZARC attribution would be a different claim.
        self.assertNotIn(inv.ZARC, {e["resolves_in"] for e in sourced.values()})
        # The frozen commit is the one token this campaign has always named; the two remote-state
        # heads are what the block adds, and each carries the dated-measurement identity.
        identities = {e["identity"] for e in sourced.values()}
        self.assertTrue(any("origin/main" in i for i in identities), identities)
        self.assertTrue(any("origin/pre-main" in i for i in identities), identities)

    def test_subject_state_refuses_a_block_that_stops_naming_oaif(self) -> None:
        """The attribution is data, so changing the field must change the verdict, not the prose."""
        real = inv.load_json

        def lying(root, rel):
            document = real(root, rel)
            if rel == inv.SOURCE_REGISTER and isinstance(document.get("subject"), dict):
                document["subject"]["repository"] = "zarc-labs/ZARC"
            return document

        with mock.patch.object(inv, "load_json", lying):
            with self.assertRaises(inv.Refused) as caught:
                inv.build(REPO)
        self.assertIn("subject.repository", str(caught.exception))

    def test_subject_state_refuses_a_lag_that_is_not_a_count(self) -> None:
        """'105 commits ahead' is only checkable while the register states it as a number."""
        real = inv.load_json

        def softened(root, rel):
            document = real(root, rel)
            if rel == inv.SOURCE_REGISTER and isinstance(document.get("subject"), dict):
                document["subject"].setdefault("remote_state_measured", {})["origin_main_ahead_by"] = \
                    "about a hundred"
            return document

        with mock.patch.object(inv, "load_json", softened):
            with self.assertRaises(inv.Refused) as caught:
                inv.build(REPO)
        self.assertIn("origin_main_ahead_by", str(caught.exception))

    def test_an_authority_that_will_not_parse_refuses_instead_of_crashing(self) -> None:
        """A gate that crashes cannot distinguish itself from one that failed."""
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "docs" / "governance").mkdir(parents=True)
            rel = "docs/governance/truncated.json"
            (root / rel).write_text('{"subject": {"repos', encoding="utf-8")
            with self.assertRaises(inv.Refused) as caught:
                inv.load_json(root, rel)
            self.assertIn("not valid JSON", str(caught.exception))

    def test_one_write_leaves_a_tree_that_check_calls_current(self) -> None:
        """The record cites its own tokens, so --write must reach the fixed point itself.

        The round-trip used to run with ``cwd=REPO`` against the tracked register and restore
        the original bytes in a ``finally``. That is a test that mutates the audit tree: an
        interrupt between the write and the restore leaves a generated register rewritten, and
        the author's own note about a text-mode restore leaving a CRLF diff shows the hazard was
        already understood. The same round-trip now runs in a throwaway clone that shares this
        repository's object store, so the pinned revision tokens still resolve and the record
        still cites real git state -- while the tracked file is never opened for writing.
        """
        committed = INVENTORY.read_bytes()
        before = git("status", "--porcelain").stdout.decode()
        with tempfile.TemporaryDirectory() as raw:
            sandbox = Path(raw) / "repo"
            cloned = subprocess.run(
                ["git", "clone", "--local", "--shared", "--no-hardlinks", "--no-tags",
                 "--quiet", str(REPO), str(sandbox)],
                stdin=subprocess.DEVNULL, capture_output=True)
            self.assertEqual(cloned.returncode, 0, cloned.stderr.decode()[:400])
            env = {**os.environ, "PYTHONPATH": str(sandbox / "src")}
            result = subprocess.run([sys.executable, "-m", MODULE, "--write"],
                                    cwd=str(sandbox), stdin=subprocess.DEVNULL,
                                    capture_output=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr.decode()[:400])
            self.assertIn(b"fixed point", result.stdout)
            rewritten = (sandbox / INVENTORY.relative_to(REPO)).read_bytes()
            self.assertNotEqual(rewritten, b"", "the sandbox write produced no record")
            second = subprocess.run([sys.executable, "-m", MODULE, "--check"],
                                    cwd=str(sandbox), stdin=subprocess.DEVNULL,
                                    capture_output=True, env=env)
            self.assertEqual(second.returncode, 0, second.stderr.decode()[:400])
            self.assertIn(b"cross-repo inventory current", second.stdout)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = inv.check(REPO)
        self.assertEqual(code, 0, out.getvalue()[:400])
        self.assertEqual(INVENTORY.read_bytes(), committed,
                         "the tracked register was written to during the round-trip")
        self.assertEqual(git("status", "--porcelain").stdout.decode(), before,
                         "the round-trip disturbed the audit tree")

    # --- what the record is not --------------------------------------------------------

    def test_record_grants_nothing(self) -> None:
        """Field names are scanned; a disposition vocabulary is not a grant and is exempt."""
        leaves = []
        for trail in walk_keys(self.committed):
            if trail.startswith((".counts", ".disposition_vocabulary")):
                continue
            leaves.append(trail.rpartition(".")[2].lower().replace("_", "").replace("-", ""))
        joined = " ".join(leaves)
        for word in FORBIDDEN_KEYS:
            self.assertNotIn(word, joined, f"the record carries a {word} field")
        self.assertEqual(self.committed["provenance"], inv.PROVENANCE)
        self.assertEqual(sorted(self.committed["counts"]), sorted(inv.DISPOSITIONS))
        self.assertIn("normative_admission NOT_APPROVED",
                      json.dumps(self.committed["non_claims"]))
        self.assertIn("consumer_cutover NOT_AUTHORIZED",
                      json.dumps(self.committed["non_claims"]))


if __name__ == "__main__":
    unittest.main()
