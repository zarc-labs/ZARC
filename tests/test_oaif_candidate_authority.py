# SPDX-License-Identifier: Apache-2.0
"""Gate the pinned OAIF 2.0.0 candidate authority without skipping when absent.

Every expected digest below was read from the upstream repository at the pinned
revision and is reproduced here deliberately. They are not copied from ZARC's own
vendored files, so substituting a locally edited copy breaks this suite rather than
satisfying it. That property is the point: the previous consumer pin asserted a
blob identity that existed only inside the consumer's own repository.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "engineering"))

from tooling.verification import oaif_candidate_authority as authority  # noqa: E402

CANDIDATE_COMMIT = "932cdee7d47ff94adbf844ca27daca90bb932a30"
CANDIDATE_TREE = "69285762bd0720a38ba51d8f2b89a501153d3cf2"

# Upstream authority for the integrity record itself.
BASELINE_BLOB = "ad65c4ef7df670c08f7ab5108cbb8a327aa10b77"
BASELINE_SHA256 = "b2ada6b42b9b5d77d7ca4e1b919dffaea48518635058063d446e2a7e8a9de051"
BASELINE_SIZE = 18756
GATES_BLOB = "e0e4919c5bcda977ced5cfa8e557b786a84294bf"
GATES_SHA256 = "b5a87fa3fc1c80c9a4412c52dffba7f6093b1389cad371038d3882900c1bcfda"

# sha256 of each schema document as published at CANDIDATE_COMMIT.
EXPECTED_SCHEMAS = {
    "schemas/baseline.schema.json": "f707b0b141a9d903308ed475bcda53b97a9212ee6105e70dfc6a1e2b78da6092",
    "schemas/binding-catalog.schema.json": "bbdf885daa1523ed8b837bd7a37a7ff4d25383c4ea64bfeda7331bd1f8a86f2e",
    "schemas/binding.schema.json": "53d172a22f23d5d204d20e23abd6ff859d596665e9885a8d8b4ceb568ce8fd5e",
    "schemas/composition.schema.json": "29e3229c6ad79635dfcd9b516cca764ef35716d34a36c358a658e35eb622a26e",
    "schemas/interface.schema.json": "7726c5039d35c3719054b2d72ae51bdb6ee7932cda558705fae5f7abdc61dd88",
    "schemas/model-plan.schema.json": "81d75aa55de319e75787244a38f336ef076f89084989c414fd1717c97db5ce60",
    "schemas/native-plan.schema.json": "eac8e6a748bb88fe07dab9e1721621eda50cc6de06471dcde141565213c61882",
    "schemas/profiles.json": "4ef1977d9e456655863d94625ed0f4411188cfe87e0352ef289a68a60301c984",
    "schemas/qualification.schema.json": "25e860fe1b93b020b03fcedd648785cec68cdedfc422478d8c5af3cf8f20ae8b",
    "schemas/review-payload.schema.json": "4f1a8dff058e98beb7e99af5fc2dedeed2de0f54b1d11bfd1aaa59268f014d81",
    "schemas/value.schema.json": "11d3bef41a096daf8b1a66dab3cd19cacf88f79e73182d0230ae662dc9b0d483",
    "schemas/wire-plan.schema.json": "6fa34bd11df638e615f7d6dcb6c869478cded46b235cd929aea190ff5f974c0e",
}

# OAIF canonical form: compact UTF-8 JSON, keys by code point, no trailing LF in
# the hashed bytes. examples/temperature is published in both YAML and JSON form.
CANONICAL_TEMPERATURE_SHA256 = "aa8a6ea7aef95749215713ea8e322f894f0a59082eae647356cb52f6d09fad03"

# ---------------------------------------------------------------------------
# Upstream's declared release-gate set, measured at the pinned revision.
#
# Source of truth for this block: the GitHub contents API on zarc-labs/OAIF with
# ``?ref=932cdee7d47ff94adbf844ca27daca90bb932a30`` (the full 40-hex candidate
# revision, never a branch), base64-decoded from ``.content`` for
# ``governance/release-gates.json``. The returned object reported blob
# ``e0e4919c5bcda977ced5cfa8e557b786a84294bf`` and size 729, matching GATES_BLOB
# above, so these thirteen names and values are upstream's, not ZARC's summary of them.
#
# They are literals on purpose. The suite has no way to reach upstream and must not
# need one: these values are the independent measurement that the vendored copy and
# the consumer pin are each checked against. Deriving the expected set from
# ``docs/oaif-2.0.0-candidate-pin.json`` instead would make the pin grade its own
# homework, which is the exact tautology this file exists to refuse.
# ---------------------------------------------------------------------------
GATES_VENDORED_REL = "governance/release-gates.json"
GATES_SIZE = 729
GATES_FORMAT = "oaif.release-gates/2"
GATES_CANDIDATE_VERSION = "2.0.0"
GATES_RECORD_STATUS = "FROZEN_REVIEW_CANDIDATE"
UPSTREAM_GATES = {
    "owner_design_direction": "RECORDED",
    "normative_admission": "NOT_APPROVED",
    "rights_clearance": "NOT_RECORDED",
    "independent_review": "NOT_RUN",
    "independent_implementations": "NOT_RUN",
    "external_binding_qualification": "NOT_RUN",
    "hardware_and_runtime_qualification": "NOT_RUN",
    "production_qualification": "NOT_RUN",
    "release_authorization": "NOT_GRANTED",
    "consumer_cutover": "NOT_AUTHORIZED",
    "binding_reference_slice_campaign": "LOCAL_PASS",
    "global_binding_completion": "BLOCKED",
    "design_baseline_freeze": "OWNER_DIRECTED_CANDIDATE_FREEZE",
}

# The gate values that carry a positive upstream condition. Anything in a consumer
# pin that is not one of upstream's own values is an invention, and the only reason
# this list is written down is so a future edit cannot add a friendly one.
UPSTREAM_POSITIVE_GATE_STATES = {
    gate: value for gate, value in UPSTREAM_GATES.items()
    if not value.startswith(("NOT_", "BLOCKED"))
}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class OaifCandidateAuthorityTest(unittest.TestCase):
    def test_surface_is_available_without_any_external_checkout(self):
        self.assertNotIn("OAIF_ROOT", os.environ)
        result = authority.surface()
        self.assertEqual(
            result["status"],
            "AVAILABLE",
            f"candidate authority must resolve from the pinned copy, got {result['reason']}",
        )
        self.assertEqual(result["candidate_commit"], CANDIDATE_COMMIT)
        self.assertEqual(result["candidate_tree"], CANDIDATE_TREE)
        self.assertEqual(result["format"], "oaif/2.0.0")
        self.assertEqual(result["candidate_status"], "FROZEN_REVIEW_CANDIDATE")

    def test_every_schema_matches_the_digest_published_upstream(self):
        result = authority.surface()
        self.assertEqual(result["status"], "AVAILABLE")
        for rel, want in EXPECTED_SCHEMAS.items():
            self.assertEqual(result["digests"][rel], want, f"{rel} is not the upstream bytes")

    def test_integrity_record_identity_matches_upstream(self):
        pinned = authority.pin()
        self.assertEqual(pinned["manifest_git_blob"], BASELINE_BLOB)
        self.assertEqual(pinned["manifest_sha256"], BASELINE_SHA256)
        self.assertEqual(pinned["manifest_size"], BASELINE_SIZE)
        self.assertEqual(pinned["gate_snapshot_git_blob"], GATES_BLOB)
        self.assertEqual(pinned["gate_snapshot_sha256"], GATES_SHA256)
        raw = (authority.authority_root() / pinned["manifest_path"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), BASELINE_SHA256)
        self.assertEqual(
            hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest(), BASELINE_BLOB
        )

    def test_upstream_counts_are_carried_verbatim_and_not_relabeled(self):
        # The catalog is representative, not a certification of interoperability.
        counts = authority.pin()["upstream_counts"]
        self.assertEqual(counts["catalog_entries"], 103)
        self.assertEqual(counts["executable_slices"], 48)
        self.assertEqual(counts["wire_slices"], 15)
        self.assertEqual(counts["model_slices"], 8)
        self.assertEqual(counts["native_slices"], 25)
        self.assertEqual(counts["planned_not_tested"], 55)
        self.assertEqual(counts["fully_qualified"], 0)

    def test_no_gate_is_reported_as_passed_by_this_consumer(self):
        # A candidate pin must not launder an unapproved gate into a satisfied one.
        authorization = authority.pin()["authorization"]
        self.assertEqual(authorization["normative_admission"], "NOT_APPROVED")
        self.assertEqual(authorization["release_authorization"], "NOT_GRANTED")
        self.assertEqual(authorization["consumer_cutover"], "NOT_AUTHORIZED")
        self.assertEqual(authorization["rights_clearance"], "NOT_RECORDED")
        self.assertEqual(authorization["global_binding_completion"], "BLOCKED")
        self.assertEqual(authority.DISPOSITION, "CANDIDATE_NOT_AUTHORIZED")

    # -- gate parity: the pin against upstream's declared set -----------------
    #
    # RI-10 was a *silent* defect: the consumer pin carried 10 of upstream's 13 gates,
    # with every value it did carry correct. Nothing failed, because nothing compared
    # the pin with the set upstream declares. These legs re-derive the comparison.
    #
    # Where the bytes come from, stated rather than left implicit: this suite reads the
    # vendored byte-verified subset at ``docs/upstream/oaif-2.0.0/governance/release-gates.json``,
    # because that copy does contain the file. A vendored copy is only authority if its
    # identity is pinned by something it cannot rewrite, so the first leg checks those
    # bytes against the literals measured at the revision (GATES_BLOB / GATES_SHA256 /
    # GATES_SIZE above) BEFORE any pin field is consulted. Re-derivation straight from
    # the upstream object store stays the job of ``python -m
    # engineering.tooling.verification.oaif_vendor --verify-upstream --oaif-root <clone>``,
    # which refuses rather than skips when no checkout resolves; nothing here is
    # conditional on the environment, so nothing here can be green by absence.

    def _vendored_gate_document(self):
        raw = (authority.authority_root() / GATES_VENDORED_REL).read_bytes()
        self.assertTrue(raw, "the vendored gate record is empty")
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(), GATES_SHA256,
            "the vendored gate record is not the upstream bytes at the pinned revision",
        )
        self.assertEqual(
            hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest(), GATES_BLOB,
            "the vendored gate record has a different git blob identity than upstream's",
        )
        self.assertEqual(len(raw), GATES_SIZE, "the vendored gate record size drifted")
        document = json.loads(raw.decode("utf-8"))
        self.assertEqual(document["format"], GATES_FORMAT)
        self.assertEqual(document["candidate_version"], GATES_CANDIDATE_VERSION)
        self.assertEqual(document["status"], GATES_RECORD_STATUS)
        self.assertEqual(document["gates"], UPSTREAM_GATES, "the gate set upstream declares is not the recorded one")
        return document["gates"]

    def test_the_vendored_gate_record_agrees_with_upstream_before_any_pin_is_read(self):
        # Positive control: the file the parity legs read is the object upstream published.
        gates = self._vendored_gate_document()
        self.assertEqual(len(gates), 13)
        pinned = authority.pin()
        self.assertEqual(pinned["gate_snapshot_path"], GATES_VENDORED_REL)
        self.assertEqual(pinned["gate_snapshot_git_blob"], GATES_BLOB)
        self.assertEqual(pinned["gate_snapshot_sha256"], GATES_SHA256)
        self.assertEqual(pinned["gate_snapshot_size"], GATES_SIZE)

    def test_the_pin_carries_every_declared_gate_and_invents_none(self):
        gates = self._vendored_gate_document()
        authorization = authority.pin()["authorization"]
        omitted = sorted(set(gates) - set(authorization))
        invented = sorted(set(authorization) - set(gates))
        paraphrased = sorted(
            f"{key}: pin={authorization[key]!r} upstream={gates[key]!r}"
            for key in set(gates) & set(authorization) if authorization[key] != gates[key]
        )
        self.assertEqual(
            (omitted, invented, paraphrased), ([], [], []),
            "consumer pin disagrees with upstream's declared gates: "
            f"omitted={omitted} invented={invented} paraphrased={paraphrased}",
        )
        self.assertEqual(authorization, gates, "the authorization block is not the verbatim gate set")
        self.assertEqual(len(authorization), 13, "the authorization block does not carry all declared gates")

    def test_the_pin_declares_its_own_completeness_and_that_declaration_is_remeasured(self):
        # The completeness block is a claim; recompute it instead of accepting it.
        gates = self._vendored_gate_document()
        pinned = authority.pin()
        claimed = pinned["authorization_completeness"]
        authorization = pinned["authorization"]
        self.assertEqual(claimed["declared_gate_count"], len(gates))
        self.assertEqual(claimed["carried_gate_count"], len(authorization))
        self.assertEqual(claimed["omitted_gate_count"], len(set(gates) - set(authorization)))
        self.assertEqual(claimed["omitted_gate_count"], 0, "the pin still omits a declared gate")
        self.assertTrue(claimed["key_names_are_upstream"])
        self.assertTrue(claimed["values_are_verbatim"])
        for field, want in (("git_blob", GATES_BLOB), ("sha256", GATES_SHA256), ("size", GATES_SIZE)):
            self.assertEqual(claimed["source"][field], want, f"authorization_completeness.source.{field} is stale")
        self.assertEqual(claimed["source"]["path"], GATES_VENDORED_REL)
        self.assertEqual(claimed["source"]["candidate_commit"], pinned["candidate_commit"])
        self.assertIn("932cdee7d47ff94adbf844ca27daca90bb932a30", claimed["read_via"])
        vendored_prefix = "docs/upstream/oaif-2.0.0/"
        self.assertTrue(claimed["read_from"].startswith(vendored_prefix),
                        "the pin must name the vendored subset it read, not a mutable source")
        self.assertTrue((authority.authority_root() / claimed["read_from"].removeprefix(vendored_prefix)).is_file(),
                        "the named read source does not exist")

    def test_completeness_added_no_readiness_and_broke_no_negatives(self):
        # Closing an omission must not move a gate, add an approval, or soften cutover.
        gates = self._vendored_gate_document()
        pinned = authority.pin()
        authorization = pinned["authorization"]
        for key, value in authorization.items():
            self.assertEqual(value, gates[key], f"{key} was rewritten while closing the omission")
        for key in ("normative_admission", "release_authorization", "consumer_cutover", "rights_clearance",
                    "independent_review", "independent_implementations", "external_binding_qualification",
                    "hardware_and_runtime_qualification", "production_qualification"):
            self.assertTrue(authorization[key].startswith("NOT_"), f"{authorization[key]} is not a negative state")
        self.assertEqual(authorization["global_binding_completion"], "BLOCKED")
        self.assertEqual(pinned["formal_approval"], "NOT_RECORDED")
        self.assertIsNone(pinned["reviewer"])
        self.assertIsNone(pinned["review_date"])
        self.assertEqual(pinned["status"], GATES_RECORD_STATUS)
        self.assertEqual(pinned["authority"]["duplicate_canonical_contract_model_in_ZARC"], False)
        # Only upstream's own positive values may appear; anything else is invented here.
        self.assertIn("owner_design_direction", authorization)
        self.assertIn("binding_reference_slice_campaign", authorization)
        self.assertTrue(authorization["binding_reference_slice_campaign"] in set(UPSTREAM_GATES.values()))
        self.assertEqual(
            {k: v for k, v in authorization.items() if not v.startswith(("NOT_", "BLOCKED"))},
            UPSTREAM_POSITIVE_GATE_STATES,
            "a positive gate state was introduced that upstream does not publish",
        )

    def test_the_pin_cannot_be_quoted_as_current_upstream_state(self):
        # RI-10's companion risk: a faithful-but-stale record read as a live statement.
        pinned = authority.pin()
        self.assertIn("staleness", pinned, "the pin carries no staleness relationship to upstream")
        stale = pinned["staleness"]
        self.assertRegex(stale["measured_utc"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$",
                         "staleness must be dated to the second in UTC")
        self.assertRegex(stale["upstream_main_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(stale["upstream_pre_main_commit"], r"^[0-9a-f]{40}$")
        self.assertNotEqual(stale["upstream_main_commit"], pinned["candidate_commit"],
                            "a pin that names the candidate as current upstream proves nothing")
        self.assertIsInstance(stale["candidate_commits_behind_upstream_main"], int)
        self.assertGreater(stale["candidate_commits_behind_upstream_main"], 0)
        self.assertTrue(stale["candidate_is_ancestor_of_upstream_main"])
        # The field that makes the count falsifiable, and the rule that bounds the claim.
        self.assertIn("gh api", stale["method"])
        self.assertIn(pinned["candidate_commit"], stale["point_in_time_observation"])
        self.assertIn(pinned["candidate_commit"], stale["reading_rule"])
        for token in ("must not be quoted", "current upstream"):
            self.assertIn(token, stale["reading_rule"])
        # Whatever the record asserts about today must be an identity it can prove.
        if stale["gate_snapshot_unchanged_between_candidate_and_upstream_main"]:
            self.assertEqual(stale["gate_snapshot_blob_at_upstream_main"], GATES_BLOB,
                             "the gate blob claimed unchanged at main is not the pinned object")

    def test_canonical_digest_rule_is_reproducible_from_vendored_bytes(self):
        root = authority.authority_root()
        as_json = json.loads((root / "examples/temperature.json").read_bytes().decode("utf-8"))
        text = canonical(as_json)
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest(), CANONICAL_TEMPERATURE_SHA256)
        # The final LF is a file delimiter, not part of the hashed canonical form.
        self.assertNotEqual(
            hashlib.sha256((text + "\n").encode("utf-8")).hexdigest(), CANONICAL_TEMPERATURE_SHA256
        )
        yaml_form = (root / "examples/temperature.yaml").read_bytes().decode("utf-8")
        self.assertIn("format: oaif/2.0.0", yaml_form)

    def test_executable_upstream_code_is_absent_from_the_subset(self):
        # Vendoring the upstream checker would create a duplicated validator.
        result = authority.surface()
        for rel in result["digests"]:
            self.assertFalse(rel.startswith("oaif/"), f"{rel} is upstream code")
            self.assertFalse(rel.startswith("tests/"), f"{rel} is an upstream unit test")


if __name__ == "__main__":
    unittest.main()
