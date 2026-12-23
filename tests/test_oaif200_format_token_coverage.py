# SPDX-License-Identifier: Apache-2.0
"""Inflation guard for the OAIF 2.0.0 format-token coverage record (matrix D-15).

The committed record at ``docs/governance/oaif-200-format-token-coverage-2026-12-19.json``
is claimed to be a projection of live runs, not a prose artifact. This suite proves the
claim in the only way that matters: it re-derives the fixture and the record from the
vendored authority and ZARC's own code paths, byte-compares them against the committed
files, and independently re-executes every synthetic leg against the fixture it gates.
If a future edit inflates a status without the exercise actually running, the byte
comparison or a live leg fails.

Guards, in order:

1. ``tests/fixtures/oaif-200/vectors.json`` is still the shared set both consumers
   byte-pinned (blob e97b5d640c5d23572e0eaf16bdd3bf986bb2e743): this coverage work and
   its fixture additions must never have touched it.
2. The committed fixture and the committed record equal a fresh live derivation.
3. The census is derived from the vendored tree: ten instance tokens, three
   schema-const-only tokens, exactly the guard-rail sets.
4. Every synthetic leg (parse, canonicalize, schema-pass, four refusals) passes when
   this test executes ZARC's own code now - the record's PASS statuses are not inherited.
5. Evidence classes are not inflated: only the upstream-anchored vector row may carry
   AGREE_MEASURED, only real vendored bytes may carry SINGLE_SIDE_MEASURED, every
   NOT_RUN row states a reason, and per-token classes equal the best class of their legs.

This asserts consumer-side determinism and refusal behaviour on synthetic inputs plus
reproduction of upstream-published anchors on the vendored subset. It is not conformance,
not qualification, not interoperability with a real target, and not independent review.
Product acceptance is NOT RUN.
"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from engineering.tooling.verification import oaif_candidate_authority as A  # noqa: E402
from engineering.tooling.verification import oaif_candidate_vectors as V  # noqa: E402
from engineering.tooling.verification import oaif_format_tokens as T  # noqa: E402

FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "oaif-200" / "format-tokens.json"
RECORD_PATH = (REPO_ROOT / "docs" / "governance"
               / "oaif-200-format-token-coverage-2026-12-19.json")
VECTORS_PATH = REPO_ROOT / "tests" / "fixtures" / "oaif-200" / "vectors.json"
VECTORS_GIT_BLOB = "e97b5d640c5d23572e0eaf16bdd3bf986bb2e743"
VECTORS_SHA256 = "7df67c787d14cbedb066326b5899e8429bf9f4bff3f4c85b4bd2fb9e90638993"
VECTORS_BYTES = 26571


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class SharedVectorsUntouched(unittest.TestCase):
    def test_vectors_fixture_is_the_byte_pinned_shared_set(self) -> None:
        data = VECTORS_PATH.read_bytes()
        self.assertEqual(len(data), VECTORS_BYTES)
        self.assertEqual(git_blob(data), VECTORS_GIT_BLOB)
        self.assertEqual(hashlib.sha256(data).hexdigest(), VECTORS_SHA256)

    def test_record_still_points_at_the_same_shared_set(self) -> None:
        record = T._load_json(RECORD_PATH)
        self.assertEqual(record["shared_vectors"]["git_blob"], VECTORS_GIT_BLOB)
        self.assertEqual(record["shared_vectors"]["sha256"], VECTORS_SHA256)


class CommittedFilesMatchLiveDerivation(unittest.TestCase):
    def test_fixture_bytes(self) -> None:
        self.assertTrue(FIXTURE_PATH.is_file(), "format-token fixture is not committed")
        self.assertEqual(
            FIXTURE_PATH.read_bytes().decode("utf-8"), T.serialise(T.build_fixture()),
            "committed fixture differs from a fresh derivation from the vendored authority")

    def test_record_bytes(self) -> None:
        self.assertTrue(RECORD_PATH.is_file(), "coverage record is not committed")
        record = T.build_record(T.build_fixture())
        self.assertEqual(
            RECORD_PATH.read_bytes().decode("utf-8"), T.serialise(record),
            "committed record differs from a fresh live derivation; statuses cannot be "
            "inflated by editing prose")
        fixture_bytes = FIXTURE_PATH.read_bytes()
        self.assertEqual(record["fixture"]["sha256"], hashlib.sha256(fixture_bytes).hexdigest())
        self.assertEqual(record["fixture"]["git_blob"], git_blob(fixture_bytes))

    def test_check_mode_passes(self) -> None:
        self.assertEqual(T.check_all()["status"], "PASS")


class CensusIsDerived(unittest.TestCase):
    def test_census_sets_match_the_guard_rails(self) -> None:
        census = T.scan_census()
        self.assertEqual(
            {entry["token"] for entry in census["tokens"]}, set(T.EXPECTED_INSTANCE_TOKENS))
        self.assertEqual(
            {entry["token"] for entry in census["schema_only_tokens"]},
            set(T.EXPECTED_SCHEMA_ONLY_TOKENS))

    def test_every_instance_token_carries_declared_sites(self) -> None:
        for entry in T.scan_census()["tokens"]:
            declared = entry["declared_at"]
            self.assertGreaterEqual(declared["instance_count"], 1, entry["token"])
            if declared["schema"]:
                const, _document = T.schema_const(declared["schema"])
                self.assertEqual(const, entry["token"], entry["token"])

    def test_schema_only_tokens_have_no_instances(self) -> None:
        for entry in T.scan_census()["schema_only_tokens"]:
            self.assertEqual(entry["declared_at"]["instances"], [], entry["token"])


class LiveExerciseLegs(unittest.TestCase):
    """Re-execute every synthetic leg here; the record's PASSes are not taken on faith."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = T._load_json(FIXTURE_PATH)
        cls.legs = T.run_zarc_exercises(cls.fixture)

    def test_one_block_per_instance_token(self) -> None:
        self.assertEqual({b["token"] for b in self.fixture["blocks"]},
                         set(T.EXPECTED_INSTANCE_TOKENS))

    def test_all_legs_pass_now(self) -> None:
        failures = [(token, leg["id"], leg.get("detail"))
                    for token, legs in self.legs.items() for leg in legs
                    if leg["status"] != "PASS"]
        self.assertEqual(failures, [], f"live legs failed: {failures}")

    def test_leg_shape_per_token(self) -> None:
        for token, legs in self.legs.items():
            kinds = [leg["kind"] for leg in legs]
            self.assertEqual(kinds, ["canonicalize", "schema-pass", "refuse", "refuse",
                                     "refuse", "refuse"], token)

    def test_canonicalization_actually_moves_bytes(self) -> None:
        for block in self.fixture["blocks"]:
            parsed = A.loads(block["input_text"])
            self.assertEqual(list(parsed), block["key_order"], block["token"])
            canonical = A.canonical_bytes(parsed).decode("utf-8")
            self.assertEqual(canonical, block["canonical_text"], block["token"])
            self.assertNotEqual(block["input_text"], canonical + "\n", block["token"])
            self.assertEqual(hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                             block["digest"], block["token"])

    def test_refusals_are_nonvacuous(self) -> None:
        for block in self.fixture["blocks"]:
            by_id = {r["id"]: r for r in block["refusals"]}
            self.assertEqual(set(by_id), {"F-CONST", "F-DUP", "F-RANGE", "F-CLOSED"},
                             block["token"])
            # the baseline itself parses and validates clean
            self.assertEqual(V.top_level_violations(A.loads(block["input_text"]),
                                                    block["projection"]), [], block["token"])
            stale = A.loads(by_id["F-CONST"]["input_text"])
            self.assertEqual(stale["format"], T.RETIRED_TOKEN, block["token"])
            self.assertTrue(V.top_level_violations(stale, block["projection"]), block["token"])
            with self.assertRaises(A.RuleRefusal):
                A.loads(by_id["F-DUP"]["input_text"])
            with self.assertRaises(A.RuleRefusal):
                A.loads(by_id["F-RANGE"]["input_text"])
            extra = A.loads(by_id["F-CLOSED"]["input_text"])
            self.assertIn("zarc_extra", " ".join(
                V.top_level_violations(extra, block["projection"])), block["token"])

    def test_vendored_legs_run_against_real_bytes(self) -> None:
        vendored = T.run_vendored_legs(self.fixture)
        for token, detail in vendored.items():
            self.assertEqual(detail["status"], "PASS", token)
            rows = T.vendor_rows()
            rel = T.VENDORED_EXERCISE_PATHS[token]
            self.assertEqual(detail["detail"]["file_sha256"], rows[rel]["sha256"], token)
            if token in T.ANCHORED_TOKENS:
                self.assertTrue(detail["detail"]["anchor_digest_matches"], token)


class EvidenceClassesNotInflated(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.record = T._load_json(RECORD_PATH)
        cls.fixture = T._load_json(FIXTURE_PATH)
        cls.vectors = V.check()

    def rows(self):
        for row in self.record["rows"]:
            for exercise in row["exercises"]:
                yield row["token"], exercise

    def test_vocabulary_membership(self) -> None:
        for token, exercise in self.rows():
            self.assertIn(exercise["evidence_class"], T.EVIDENCE_VOCABULARY, token)
            self.assertIn(exercise["kind"], T.EXERCISE_KINDS, token)

    def test_agree_measured_only_via_upstream_anchor(self) -> None:
        for token, exercise in self.rows():
            if exercise["evidence_class"] == "AGREE_MEASURED":
                self.assertEqual(exercise["id"], "X-VECTORS-UPSTREAM-ANCHOR", token)
                self.assertEqual(exercise["basis"], "shared-vector-set", token)
                self.assertEqual(self.vectors["status"], "PASS")

    def test_single_side_only_on_vendored_bytes(self) -> None:
        for token, exercise in self.rows():
            if exercise["evidence_class"] == "SINGLE_SIDE_MEASURED":
                self.assertEqual(exercise["basis"], "vendored-bytes", token)
                self.assertEqual(exercise["status"], "PASS", token)

    def test_no_run_rows_state_reasons(self) -> None:
        for token, exercise in self.rows():
            if exercise["evidence_class"] == "NOT_RUN" or exercise["status"] == "NOT_RUN":
                self.assertTrue(exercise.get("reason"), token + " " + exercise["id"])

    def test_token_class_is_the_best_leg_class(self) -> None:
        for row in self.record["rows"]:
            self.assertEqual(
                row["token_class"],
                T._best_class([e["evidence_class"] for e in row["exercises"]]), row["token"])

    def test_schema_only_tokens_decline_exercise(self) -> None:
        schema_only = {e["token"] for e in T.scan_census()["schema_only_tokens"]}
        for row in self.record["rows"]:
            if row["token"] in schema_only:
                self.assertEqual(row["token_class"], "NOT_RUN", row["token"])
                ids = {e["id"] for e in row["exercises"]}
                self.assertEqual(ids, {"X-CENSUS-INVENTORY", "X-NO-EXERCISE"}, row["token"])

    def test_counts_match_rows(self) -> None:
        counts = self.record["counts"]
        self.assertEqual(counts["tokens"], len(self.record["rows"]))
        by_class: dict[str, int] = {}
        by_kind: dict[str, int] = {}
        for _token, exercise in self.rows():
            by_class[exercise["evidence_class"]] = by_class.get(exercise["evidence_class"], 0) + 1
            by_kind[exercise["kind"]] = by_kind.get(exercise["kind"], 0) + 1
        self.assertEqual(counts["by_exercise_class"], by_class)
        self.assertEqual(counts["by_kind"], by_kind)

    def test_claim_limit_present(self) -> None:
        self.assertIn("NOT_RUN", self.record["claim_limit"])
        self.assertIn("not upstream bytes", self.fixture["claim_limit"])


class UpstreamDialectClaimLivesAsData(unittest.TestCase):
    """Pin the shape of the collision fix, not just its green colour.

    The observed upstream release identity is byte-identical to the declared ZARC product version
    after main's 4.0.0 declaration, so it may not sit in ``src/**/*.py`` as a quoted literal:
    ``tests/test_version_authority.py`` refuses that shape and cannot tell the two axes apart. The
    claim therefore lives under ``docs/governance/`` and the module loads it. These three checks are
    what stop that arrangement from decaying silently: a future agent who re-inlines the literal
    breaks the version guard, and one who lets the record and the module disagree about which
    revision was observed breaks the first check here.
    """

    def test_the_module_exports_exactly_what_the_record_carries(self) -> None:
        path = REPO_ROOT / T.UPSTREAM_DIALECT_CLAIM_RECORD
        self.assertTrue(path.is_file(), f"{T.UPSTREAM_DIALECT_CLAIM_RECORD} is missing; the module "
                                        "refuses to fall back to a literal, so so does everything "
                                        "that reads the coverage record")
        import json as _json
        document = _json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(dict(document["release"], read_from=tuple(document["release"]["read_from"])),
                         dict(T.UPSTREAM_OBSERVATION_RELEASE))
        self.assertEqual(document["upstream_gates"], dict(T.UPSTREAM_OBSERVATION_GATES))
        self.assertEqual(document["observed_at"]["revision"], T.UPSTREAM_OBSERVATION_REVISION)
        self.assertFalse(document["observed_at"]["revision_is_a_pin"])

    def test_the_claim_refuses_a_revision_other_than_the_observed_one(self) -> None:
        """The binding is enforced by execution, and the same call succeeds against the real tree."""
        import json as _json
        import tempfile
        from unittest import mock

        document = _json.loads((REPO_ROOT / T.UPSTREAM_DIALECT_CLAIM_RECORD)
                               .read_text(encoding="utf-8"))
        document["observed_at"]["revision"] = "f" * 40
        with tempfile.TemporaryDirectory() as tmp:
            staged = Path(tmp) / T.UPSTREAM_DIALECT_CLAIM_RECORD
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_text(_json.dumps(document), encoding="utf-8")
            with mock.patch.object(T, "REPO", Path(tmp)):
                with self.assertRaises(RuntimeError) as caught:
                    T.upstream_dialect_claim()
            self.assertIn("cannot be carried under another", str(caught.exception))
        # Positive control: the untampered tree passes through the same code path.
        self.assertEqual(T.upstream_dialect_claim()["observed_at"]["revision"],
                         T.UPSTREAM_OBSERVATION_REVISION)

    def test_the_pattern_that_moved_the_claim_still_bites(self) -> None:
        """Prove the reason is live rather than historical: scan, then match the pattern somewhere."""
        import re
        import subprocess

        number = T.UPSTREAM_OBSERVATION_RELEASE["VERSION"]
        literal = re.compile(rf"""["']{re.escape(number)}["']""")
        tracked = subprocess.run(("git", "ls-files", "-z"), cwd=str(REPO_ROOT), capture_output=True)
        paths = [p for p in tracked.stdout.decode("utf-8", "replace").split("\0") if p]
        offenders = [f"{rel}:{lineno}" for rel in paths
                     if rel.startswith("src/") and rel.endswith(".py")
                     for lineno, line in enumerate(
                         (REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace")
                         .splitlines(), 1)
                     if literal.search(line)]
        self.assertEqual([], offenders,
                         f"the observed release number is spelled as a bare literal in live source "
                         f"again: {offenders}")
        hits = [rel for rel in paths
                if rel.startswith("docs/governance/") and (REPO_ROOT / rel).is_file()
                and literal.search((REPO_ROOT / rel).read_text(encoding="utf-8", errors="replace"))]
        self.assertIn(T.UPSTREAM_DIALECT_CLAIM_RECORD, hits,
                      "the pattern matched no governance record at all, so the check above is "
                      "vacuous rather than satisfied")


if __name__ == "__main__":
    unittest.main(verbosity=2)
