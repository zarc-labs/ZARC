# SPDX-License-Identifier: Apache-2.0
"""The pinned OAIF 6.0.0 corpus is scored from this repository's own bytes.

Successor to the sibling-checkout observation in `tests/test_oaif2_conformance_corpus.py`, which
could only run where a neighbouring OAIF clone happened to exist. These tests read the vendored
`contract/` tree, so they run from an installed wheel as well as a checkout.

Posture, stated because it is the whole point: OAIF's manifest disclaims that matching every vector
"proves byte-identical canonicalisation and nothing else". Nothing here advances an admission, a
review, a rights clearance or a release claim, and `test_the_runner_still_disclaims` keeps that in
code so a future edit cannot quietly turn an observation into a certificate.
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif import conformance as C  # noqa: E402
from engineering.integration.oaif.canonical import InvalidContract  # noqa: E402


class VendoredCorpusTests(unittest.TestCase):
    def test_authority_matches_the_pinned_release(self) -> None:
        """Every vendored byte still hashes to what the pin recorded for upstream `8db91c4f0`."""
        self.assertEqual(C.verify_pinned_bytes(), [])

    def test_the_edition_axes_are_kept_distinct(self) -> None:
        """Release 6.0.0, interface format `oaif/3.0.0`, canonicalisation profile version 4.0.0.

        These three numbers are independent identities and a bulk "make it 6.0.0" edit would
        falsify two of them. `specification/core.md` declares the interface format literally.
        """
        record = C.authority()
        self.assertEqual(record["release"], "6.0.0")
        self.assertEqual(record["format"], "oaif/3.0.0")
        self.assertEqual(record["profile_version"], "4.0.0")
        self.assertEqual(record["profile"], "oaif-canonical-json/1")
        self.assertEqual(record["source_commit"], "8db91c4f068f02be5e23f890462ee686e042eb05")
        self.assertEqual(record["source_tree"], "2118c0bc6ff61712f27c89dd71e4e1429db40672")
        self.assertEqual(record["canonicalization_rules"], C.NORMALIZATION_RULES)

    def test_declared_ceilings_come_from_the_pinned_specification(self) -> None:
        """`specification/core.md` section 2 bounds source to 1 MiB, 48 levels, 50,000 nodes.

        The retired 4.0.0 record carried different figures; inheriting them would describe a
        ceiling this release no longer declares.
        """
        limits = C.authority()["limits"]
        self.assertEqual(limits, {"json_depth": 48, "json_nodes": 50_000, "source_bytes": 1_048_576})

    def test_the_corpus_is_not_hollow(self) -> None:
        """A census that matched nothing reads exactly like a clean tree, so bound the denominator."""
        corpus = C.load_corpus()
        self.assertEqual(len(corpus), 35)
        self.assertEqual(sum(1 for d in corpus if d["outcome"] == "ACCEPT"), 22)
        self.assertEqual(sum(1 for d in corpus if d["outcome"] == "REFUSE"), 13)
        self.assertEqual({d["reader"] for d in corpus}, {"strict-json", "restricted-yaml"})

    def test_every_published_vector_scores_clean(self) -> None:
        result = C.run_corpus()
        self.assertEqual(result["failures"], [], "ZARC's reader disagrees with the published corpus")
        self.assertEqual(result["vectors"], 35)

    def test_the_runner_still_disclaims(self) -> None:
        self.assertEqual(C.run_corpus()["conformance_claim"], "NONE")

    def test_an_unknown_reader_refuses_instead_of_defaulting(self) -> None:
        with self.assertRaises(C.CorpusError):
            C.read_source("{}", "toml-ish")

    def test_an_unsupported_input_mode_refuses(self) -> None:
        with self.assertRaises(C.CorpusError):
            C.vector_input({"vector": "X", "input": {"mode": "carrier_pigeon"}})

    def test_a_tampered_vector_is_caught_as_drift_not_as_agreement(self) -> None:
        """Mutation control: if the digest leg were dead, a rewritten expectation would pass silently.

        `authority()` re-reads from disk on every call, so mutating its return value proves nothing;
        the read itself is patched.
        """
        from unittest import mock

        target = "conformance/vectors/OAIF-CAN-001.json"
        record = C.authority()
        record["files"][target]["sha256"] = hashlib.sha256(b"tampered").hexdigest()
        with mock.patch.object(C, "authority", return_value=record):
            drift = C.verify_pinned_bytes()
        self.assertTrue(any(target in line for line in drift),
                        "a falsified pin did not surface as drift")
        self.assertEqual(C.verify_pinned_bytes(), [])

    def test_a_tampered_expectation_breaks_the_leg_it_claims(self) -> None:
        """Per-arm control: each ACCEPT field is independently load-bearing.

        Tampering one field must break exactly the legs that read it. Asserting a wider blast radius
        would be a fiction, and asserting none would leave a vacuous runner untested.
        """
        doc = next(d for d in C.load_corpus() if d["outcome"] == "ACCEPT")
        self.assertEqual(C.score_vector(doc), [])

        by_hex = json.loads(json.dumps(doc))
        by_hex["expected"]["canonical_hex"] = hashlib.sha256(b"other").hexdigest()
        self.assertEqual(C.score_vector(by_hex),
                         [f"{doc['vector']}: canonical bytes differ from canonical_hex"])

        by_digest = json.loads(json.dumps(doc))
        by_digest["expected"]["sha256"] = "0" * 64
        self.assertEqual(C.score_vector(by_digest),
                         [f"{doc['vector']}: digest differs from the published sha256"])

        by_octets = json.loads(json.dumps(doc))
        by_octets["expected"]["octets"] = 999_999
        self.assertTrue(any("octets" in line for line in C.score_vector(by_octets)))

        by_text = json.loads(json.dumps(doc))
        by_text["expected"]["canonical_text"] = "not-canonical"
        self.assertTrue(any("canonical text" in line for line in C.score_vector(by_text)))

    def test_a_refusal_that_stops_being_a_refusal_is_reported(self) -> None:
        doc = next(d for d in C.load_corpus() if d["outcome"] == "REFUSE")
        flipped = json.loads(json.dumps(doc))
        flipped["outcome"] = "ACCEPT"
        flipped["expected"] = {"canonical_hex": "00", "canonical_text": "x", "octets": 1,
                              "sha256": "0" * 64}
        self.assertTrue(C.score_vector(flipped))

    def test_read_refusals_carry_the_published_reference_text(self) -> None:
        """Three refusals are a decoder message, not a dialect rule; they must not escape as crashes."""
        for name in ("OAIF-REF-008", "OAIF-REF-010", "OAIF-REF-011", "OAIF-REF-012"):
            doc = next(d for d in C.load_corpus() if d["vector"] == name)
            self.assertEqual(C.score_vector(doc), [], f"{name} did not reproduce its refusal text")
        with self.assertRaises(InvalidContract):
            C.read_source("[1,2]", "strict-json")

    def test_no_sibling_checkout_is_read(self) -> None:
        """The successor's whole purpose: no neighbour, no network, no git object store.

        Structural rather than textual: the module's prose *names* the git object store it
        replaced, so a substring scan would fail on the explanation instead of the dependency.
        """
        import ast

        home = Path(C.__file__).resolve().parent
        tree = ast.parse(home.joinpath("conformance.py").read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        for banned in ("subprocess", "socket", "urllib", "http", "git"):
            self.assertNotIn(banned, imported, f"{banned!r} is imported by the in-tree runner")
        self.assertNotIn("os.environ", home.joinpath("conformance.py").read_text(encoding="utf-8"))
        self.assertTrue(home.joinpath("contract", "conformance", "manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
