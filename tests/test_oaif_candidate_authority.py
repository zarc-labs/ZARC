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
