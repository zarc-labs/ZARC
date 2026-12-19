# SPDX-License-Identifier: Apache-2.0
"""Reproduce OAIF's declared canonical form from ZARC code, from committed bytes.

Thirty-one frozen candidate documents carry an upstream authority digest recorded
at the pinned revision. This suite recomputes each one using ZARC's own strict
reader and ZARC's single canonicalization implementation, against ZARC's own
vendored copy under ``docs/upstream/oaif-2.0.0/``. It needs no OAIF checkout, and
it does not skip when one is absent: an anchor that cannot be reproduced is a
finding, not a pass.

The three axes are independent by construction. ``tests/test_oaif_vendor_subset.py``
proves the committed bytes still match ``VENDOR-MANIFEST.json``;
``tests/test_oaif_candidate_authority.py`` proves the manifest describes the pinned
upstream revision; this suite proves that a *different implementation* arriving at
the same bytes also arrives at the same digest. Replacing a vendored document with
an edited copy that keeps its byte length breaks the manifest and the file digest;
changing a key order or a number's spelling breaks the canonical digest while the
file digest changes too; a re-serialized file that lands on the same digest as a
different document would break the per-anchor cross-checks below.

This asserts determinism and byte identity only. It is not conformance, not
qualification, not interoperability with an external target, and not independent
review. Product acceptance is NOT RUN.
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from engineering.integration.oaif_candidate.representation import (  # noqa: E402
    CANONICALIZATION_PROFILE,
    DIGEST_FORM,
    canonical_bytes,
    canonical_digest,
    canonical_length,
)
from engineering.integration.oaif_candidate.source import (  # noqa: E402
    MAX_DEPTH,
    SAFE_INT,
    SourceError,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
)

VENDOR_DIR = REPO_ROOT / "docs" / "upstream" / "oaif-2.0.0"
VENDOR_MANIFEST_PATH = VENDOR_DIR / "VENDOR-MANIFEST.json"
ANCHOR_SET_PATH = (REPO_ROOT / "src" / "engineering" / "integration" / "oaif_candidate"
                   / "vectors" / "oaif200-anchor-set.json")
ANCHOR_SCHEMA = "zarc.oaif200-anchor-set/1"
CANDIDATE_COMMIT = "932cdee7d47ff94adbf844ca27daca90bb932a30"
CANDIDATE_TREE = "69285762bd0720a38ba51d8f2b89a501153d3cf2"
ANCHOR_COUNT = 31

# The same document published in two syntaxes must produce one digest. The value
# is shared with tests/test_oaif_candidate_authority.py, which derives it from the
# upstream bytes with a different reader; both must agree.
CROSS_FORM_PATHS = ("examples/temperature.json", "examples/temperature.yaml")
CROSS_FORM_DIGEST = "aa8a6ea7aef95749215713ea8e322f894f0a59082eae647356cb52f6d09fad03"


def anchor_rows():
    payload = json.loads(ANCHOR_SET_PATH.read_text(encoding="utf-8"))
    assert payload["schema"] == ANCHOR_SCHEMA, "anchor set schema changed"
    assert payload["origin_commit"] == CANDIDATE_COMMIT, "anchor set is no longer bound to the freeze"
    rows = payload["rows"]
    assert len(rows) == ANCHOR_COUNT, f"anchor set shrank to {len(rows)} rows"
    return rows


def manifest_rows():
    manifest = json.loads(VENDOR_MANIFEST_PATH.read_text(encoding="utf-8"))
    return {row["path"]: row for row in manifest["files"]}, manifest


class Oaif200CanonicalAnchorTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.rows = anchor_rows()
        cls.manifest, cls.manifest_doc = manifest_rows()

    def test_the_vendored_surface_exists_and_names_the_pinned_revision(self):
        self.assertTrue(VENDOR_DIR.is_dir(), "the vendored candidate tree is absent")
        self.assertTrue(VENDOR_MANIFEST_PATH.is_file(), "the vendor manifest is absent")
        self.assertEqual(self.manifest_doc["candidate_commit"], CANDIDATE_COMMIT)
        self.assertEqual(self.manifest_doc["candidate_tree"], CANDIDATE_TREE)
        self.assertEqual(self.manifest_doc["schema"], "zarc.oaif-vendor-subset/2.0.0")
        self.assertEqual(self.manifest_doc["file_count"], len(self.manifest))

    def test_the_anchor_set_is_a_subset_of_the_committed_vendor_manifest(self):
        # One vendored copy is the authority for the bytes; the anchors add the
        # canonical-digest axis, they do not redeclare the file inventory.
        missing = [row["path"] for row in self.rows if row["path"] not in self.manifest]
        self.assertEqual(missing, [], "anchors name bytes the vendor manifest does not carry")
        disagreeing = [
            (row["path"], row["sha256_file"], self.manifest[row["path"]]["sha256"])
            for row in self.rows
            if self.manifest[row["path"]]["sha256"] != row["sha256_file"]
        ]
        self.assertEqual(disagreeing, [], "anchor file digest disagrees with the vendor manifest")
        miscounted = [
            (row["path"], row["bytes"], self.manifest[row["path"]]["size"])
            for row in self.rows
            if self.manifest[row["path"]]["size"] != row["bytes"]
        ]
        self.assertEqual(miscounted, [], "anchor byte count disagrees with the vendor manifest")

    def test_every_anchor_reproduces_its_recorded_file_digest_and_length(self):
        for row in self.rows:
            data = (VENDOR_DIR / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"], row["path"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256_file"], row["path"])

    def test_zarc_reproduces_the_upstream_canonical_digest_for_every_anchor(self):
        failures = []
        for row in self.rows:
            document = load_source(VENDOR_DIR / row["path"])
            self.assertIsInstance(document, dict, row["path"])
            got = canonical_digest(document)
            self.assertRegex(got, r"\A[0-9a-f]{64}\Z")
            if got != row["canonical_digest"]:
                failures.append((row["path"], row["canonical_digest"], got))
        self.assertEqual(failures, [], "canonical digest drift:\n" + "\n".join(map(str, failures)))
        self.assertEqual(len({row["canonical_digest"] for row in self.rows}) < len(self.rows), True,
                         "two syntaxes of one document are expected among the anchors")

    def test_the_declared_profile_is_a_declared_profile_and_not_rfc_8785(self):
        self.assertIn("not RFC 8785", CANONICALIZATION_PROFILE)
        self.assertEqual(DIGEST_FORM, "bare 64-character lowercase hexadecimal, unprefixed")
        data = canonical_bytes({"b": 1, "a": [2, {"z": None, "y": "é"}]})
        self.assertEqual(data, b'{"a":[2,{"y":"\xc3\xa9","z":null}],"b":1}')
        self.assertFalse(data.endswith(b"\n"), "the digest covers the canonical bytes only")
        self.assertEqual(canonical_length({"a": 1}), len(canonical_bytes({"a": 1})))
        self.assertEqual(hashlib.sha256(data).hexdigest(), canonical_digest({"b": 1, "a": [2, {"z": None, "y": "é"}]}))

    def test_keys_are_ordered_by_code_point_not_by_case_or_insertion(self):
        document = {"b": 1, "B": 2, "a": 3, "Á": 4, "_": 5, "0": 6, "ä": 7, "A": 8}
        by_code_point = sorted(document, key=lambda s: [ord(c) for c in s])
        self.assertNotEqual(list(document), by_code_point,
                            "the fixture must exercise an order that differs from insertion")
        self.assertNotEqual(by_code_point, sorted(document, key=str.lower),
                            "the fixture must separate code-point order from case-folded order")
        text = canonical_bytes(document).decode("utf-8")
        emitted = [name for name in by_code_point if '"%s":' % name in text]
        self.assertEqual([text.index('"%s":' % name) for name in emitted],
                         sorted(text.index('"%s":' % name) for name in emitted))
        self.assertEqual(emitted, by_code_point)
        self.assertEqual(text, "{" + ",".join('"%s":%d' % (name, document[name])
                                              for name in by_code_point) + "}")

    def test_the_cross_form_pair_is_the_same_document_in_two_syntaxes(self):
        digests = {}
        for rel in CROSS_FORM_PATHS:
            digests[rel] = canonical_digest(load_source(VENDOR_DIR / rel))
        self.assertEqual(digests[CROSS_FORM_PATHS[0]], CROSS_FORM_DIGEST)
        self.assertEqual(digests[CROSS_FORM_PATHS[1]], CROSS_FORM_DIGEST)
        self.assertNotEqual((VENDOR_DIR / CROSS_FORM_PATHS[0]).read_bytes(),
                            (VENDOR_DIR / CROSS_FORM_PATHS[1]).read_bytes(),
                            "identical digests must come from identical semantics, not identical files")

    def test_one_changed_byte_breaks_the_digest_and_the_anchor_would_name_it(self):
        row = next(r for r in self.rows if r["path"] == "examples/temperature.json")
        data = (VENDOR_DIR / row["path"]).read_bytes()
        tampered_raw = data[:-1] + bytes([data[-1] ^ 0x01])
        self.assertNotEqual(hashlib.sha256(tampered_raw).hexdigest(), row["sha256_file"],
                            "the file digest must move when any byte moves")
        cut = data.index(b"cabin")
        tampered = data[:cut] + b"cabir" + data[cut + 5:]
        self.assertEqual(len(tampered), len(data), "the edit preserves the byte count")
        self.assertEqual(canonical_length(parse_json(tampered.decode("utf-8"))),
                         canonical_length(load_source(VENDOR_DIR / row["path"])),
                         "the edit preserves the canonical length")
        self.assertNotEqual(canonical_digest(parse_json(tampered.decode("utf-8"))),
                            row["canonical_digest"],
                            "a one-byte edit must not survive as the pinned digest")
        reordered = json.dumps(json.loads(data.decode("utf-8")), sort_keys=False,
                               separators=(",", ":")).encode("utf-8")
        self.assertNotEqual(reordered, data, "the fixture must actually differ from the file")
        self.assertEqual(canonical_digest(parse_json(reordered.decode("utf-8"))),
                         row["canonical_digest"],
                         "key order in the file must not affect the canonical form")

    def test_the_reader_refuses_what_the_digest_profile_cannot_carry(self):
        self.assertRaises(SourceError, parse_json, '{"a": NaN}')
        self.assertRaises(SourceError, parse_json, '{"a": 1e400}')
        self.assertRaises(SourceError, parse_json, '{"a": 1, "a": 2}')
        self.assertRaises(SourceError, check_tree, {"big": SAFE_INT + 1})
        self.assertRaises(SourceError, check_tree, {"bad": 1.5})
        self.assertRaises(SourceError, check_tree, {1: "non-string key"})
        self.assertRaises(SourceError, check_tree, {"sur": "\ud800"})
        nested = {"a" * 3: None}
        for _ in range(MAX_DEPTH + 3):
            nested = {"a" * 3: nested}
        self.assertRaises(SourceError, check_tree, nested)
        self.assertEqual(canonical_digest({"ok": "1", "n": 0, "t": True, "z": None}),
                         canonical_digest({"n": 0, "t": True, "z": None, "ok": "1"}))

    def test_upstream_executable_code_is_not_part_of_this_proof(self):
        # Vendoring OAIF's checker would replace an independent implementation
        # with the implementation under test, which proves nothing.
        for row in self.rows:
            self.assertFalse(row["path"].startswith("oaif/"), row["path"])
            self.assertFalse(row["path"].endswith(".py"), row["path"])
        python_files = sorted(p.relative_to(VENDOR_DIR).as_posix()
                             for p in VENDOR_DIR.rglob("*.py"))
        self.assertEqual(python_files, [], f"upstream code appeared in the vendored tree: {python_files}")

    def test_the_anchor_register_covers_the_declared_candidate_formats(self):
        formats = {}
        for row in self.rows:
            formats[row["format"] or "none"] = formats.get(row["format"] or "none", 0) + 1
        for expected in ("oaif/2.0.0", "oaif.model-plan/2.0.0", "oaif.value/2.0.0",
                         "oaif.wire-plan/2.0.0", "oaif.composition/2.0.0", "oaif.binding/2.0.0"):
            self.assertIn(expected, formats, f"no anchor carries {expected}")
        self.assertEqual(sum(formats.values()), ANCHOR_COUNT)
        syntaxes = {Path(row["path"]).suffix for row in self.rows}
        self.assertEqual(syntaxes, {".json", ".yaml"})
        self.assertEqual({row["load"] for row in self.rows}, {"OK"})

    def test_the_register_records_no_approval_and_no_reviewer(self):
        payload = json.loads(ANCHOR_SET_PATH.read_text(encoding="utf-8"))
        for forbidden in ("reviewer", "approved", "approval", "review_date", "qualification"):
            self.assertNotIn(forbidden, payload, f"{forbidden} must not appear in an evidence register")
        self.assertNotIn("normative_admission", json.dumps(payload),
                         "the anchor set is a digest register, not an authority statement")
        self.assertEqual(parse_yaml("a: 1\n"), {"a": 1})


if __name__ == "__main__":
    unittest.main()
