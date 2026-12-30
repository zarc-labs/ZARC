# SPDX-License-Identifier: Apache-2.0
"""The Edition 6 authority record is a derivation, and a hand edit of it is a finding.

Z-WP02 asks one thing of the vendored authority: that `authority.json` and
`docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json` are reproducible from the pinned OAIF revision alone
rather than maintained as digest tables somebody types. The upstream half of that proof cannot run
here (it needs the read-only OAIF object store, which the hosted integrity leg has), but every
consequence of it can: the record must cross-check the manifest, the manifest must cross-check the
record, both must cross-check the bytes on disk, and the two consumer modules that restate part of
the pin as source literals must agree with it.

Posture. These tests refuse a *silently edited* pin; they do not certify the pin's content. Nothing
here advances an admission, a release, a rights clearance or a conformance claim -- the record's own
authorization block says `consumer_cutover NOT_AUTHORIZED` and upstream says publication `blocked`,
and `test_the_fail_closed_tokens_stay_exactly_as_measured` keeps that in code.

Expectation sources, per WP13: counts come from `docs/governance/oaif6-authority-reconciliation-2026-12-28.json`
(measured from the record, the manifest and the object store) rather than from the module under test;
the git-blob vectors come from `git hash-object -t blob`, an independent instrument; the verifier
revision was read from `docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json`'s sibling record and confirmed
against OAIF-verification `main` by the orchestrator's `ls-remote` measurement (FACTS/LEDGER, 2026-12-28).
"""
from __future__ import annotations

import contextlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif import authority as A  # noqa: E402
from engineering.tooling.verification import oaif6_vendor as V  # noqa: E402

REGISTER = (REPO / "docs" / "governance"
            / "oaif6-authority-reconciliation-2026-12-28.json")
#: Measured with `git hash-object -t blob` on files written outside this repository, then quoted.
#: `git` is the instrument that defines a blob id, so it is the only honest oracle for this one.
BLOB_VECTORS = (
    (b"hello world\n", "3b18e512dba79e4c8300dd08aeb37f8e728b8dad"),
    (b'{"a": 1, "b": [true, null]}\n', "525ab740ffbbdbf48d8a62f3207f688e71ce48f0"),
    (b"", "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"),
)
#: The verifier revision the vendored Edition 6 bundle declares, as an independently checked fact.
VERIFIER_REVISION = "e3abfa19259351655c8884bd89a5faec5eea93ac"


class CanonicalArtifactPathTests(unittest.TestCase):
    def test_only_canonical_relative_paths_are_accepted(self):
        self.assertEqual(A.checked_path("edition6/bundle.schema.json"),
                         "edition6/bundle.schema.json")
        for path in ("", ".", "./a", "a/./b", "a//b", "a/", "../a",
                     "/a", "C:/a", "a\\b", "a\x00b"):
            with self.subTest(path=path), self.assertRaises(A.RecordError):
                A.checked_path(path)


def flip(value: str) -> str:
    """The same 40 hex characters with exactly one digit changed -- a transcription slip, not a rewrite."""
    return value[:-1] + ("0" if value[-1] != "0" else "1")


def record() -> dict:
    return json.loads((REPO / V.AUTHORITY).read_bytes().decode("utf-8"))


def manifest() -> dict:
    return json.loads((REPO / V.MANIFEST).read_bytes().decode("utf-8"))


class HandEditIsDetectedTests(unittest.TestCase):
    """The requirement, stated as the only failure mode that matters: a digit moved by hand."""

    def test_the_committed_pair_cross_checks_clean(self) -> None:
        """Positive control: without a tamper, the offline leg is silent.

        An empty answer here is what makes every red result below a detection rather than a probe
        that fires on everything.
        """
        self.assertEqual(V.cross_check_records(record(), manifest()), [])

    def test_one_hex_digit_in_a_manifest_sha256_is_a_finding(self) -> None:
        rows = manifest()["files"]
        # Only a path the record also pins can disagree with it; the release census deliberately
        # carries un-vendored rows, and editing one of those is the manifest's business alone.
        target = next(row["path"] for row in rows if row["path"] in record()["files"])
        for row in rows:
            if row["path"] == target:
                row["sha256"] = flip(row["sha256"])
        findings = V.cross_check_records(record(), manifest_value(rows))
        self.assertTrue(any(target in line and "sha256" in line for line in findings), findings)

    def test_one_hex_digit_in_a_record_blob_is_a_finding(self) -> None:
        auth = record()
        target = sorted(auth["files"])[0]
        auth["files"][target]["git_blob"] = flip(auth["files"][target]["git_blob"])
        findings = V.cross_check_records(auth, manifest())
        self.assertTrue(any(target in line and "git_blob" in line for line in findings), findings)

    def test_one_hex_digit_in_the_pinned_commit_is_a_finding(self) -> None:
        auth = record()
        auth["source_commit"] = flip(auth["source_commit"])
        findings = V.cross_check_records(auth, manifest())
        self.assertIn("source_commit", " ".join(findings))
        # The same edit must also put the consumer's own literal out of agreement with the record,
        # which is the leg that stops a re-key from being half applied.
        self.assertTrue(any("SOURCE_COMMIT" in line for line in
                            V.consumer_literal_findings(auth)), findings)

    def test_a_record_row_with_no_manifest_counterpart_is_a_finding(self) -> None:
        """A pin that names a path nobody inventoried is the invented-row shape this leg exists for."""
        auth = record()
        invented = "edition6/synthetic-invented.json"
        auth["files"][invented] = {"bytes": 1, "sha256": "0" * 64, "git_blob": "0" * 40}
        auth["executed_paths"] = sorted([*auth["executed_paths"], invented])
        findings = V.cross_check_records(auth, manifest())
        self.assertTrue(any(invented in line and "no VENDOR-MANIFEST row" in line
                            for line in findings), findings)
        # The same record also fails the byte leg: the file it claims is not in the corpus.
        self.assertTrue(any(invented in line for line in V.verify_vendored_bytes(auth)), findings)

    def test_removing_a_pin_leaves_an_unpinned_sibling_in_the_corpus(self) -> None:
        """The other direction: bytes that ship without a row are a finding, not silent packaging."""
        auth = record()
        victim = sorted(auth["executed_paths"])[0]
        auth["files"].pop(victim)
        auth["executed_paths"] = [p for p in auth["executed_paths"] if p != victim]
        findings = V.verify_vendored_bytes(auth)
        self.assertTrue(any(victim in line and "pinned by nothing" in line for line in findings),
                        findings)

    def test_tampered_vendored_bytes_are_a_finding_and_the_clean_corpus_is_not(self) -> None:
        self.assertEqual(V.verify_vendored_bytes(record()), [])
        auth = record()
        victim = sorted(auth["files"])[3]
        auth["files"][victim]["sha256"] = flip(auth["files"][victim]["sha256"])
        findings = V.verify_vendored_bytes(auth)
        self.assertTrue(any(victim in line for line in findings), findings)
        auth = record()
        victim = sorted(auth["files"])[3]
        auth["files"][victim]["bytes"] += 1
        self.assertTrue(any(victim in line and "bytes on disk" in line
                            for line in V.verify_vendored_bytes(auth)))

    def test_a_hand_edited_consumer_literal_is_refused(self) -> None:
        self.assertEqual(V.consumer_literal_findings(record()), [])
        for name, key in (("PROFILE_VERSION", "profile_version"), ("RELEASE", "release"),
                          ("INTERFACE_FORMAT", "format"), ("SOURCE_TREE", "source_tree")):
            auth = record()
            auth[key] = flip(auth[key]) if key in ("source_tree",) else auth[key] + "x"
            findings = V.consumer_literal_findings(auth)
            self.assertTrue(any(name in line for line in findings), f"{name}: {findings}")

    def test_a_hand_edited_candidate_pin_is_refused(self) -> None:
        auth = record()
        victim = "edition6/genesis-zonal.json"
        auth["files"][victim]["git_blob"] = flip(auth["files"][victim]["git_blob"])
        findings = V.consumer_literal_findings(auth)
        self.assertTrue(any("GENESIS_PIN" in line for line in findings), findings)
        for path in ("edition6/bundle.schema.json", "edition6/release.json"):
            auth = record()
            auth["files"][path]["bytes"] += 1
            self.assertTrue(any(path in line for line in V.consumer_literal_findings(auth)), path)

    def test_a_hand_edited_verifier_identity_is_refused(self) -> None:
        """The verifier revision is not a typed constant anyone may edit in one place.

        Two vendored documents state it, so the tamper is applied to one of them and both the
        bundle-internal disagreement and the candidate's stale copy have to surface.
        """
        with tempfile_tree() as root:
            self.assertEqual(V.consumer_literal_findings(record(), root), [])
            provenance = root / V.CONTRACT_DIR / "edition6/provenance.json"
            document = json.loads(provenance.read_bytes().decode("utf-8"))
            document["references"]["verifier"]["revision"] = flip(VERIFIER_REVISION)
            provenance.write_text(json.dumps(document), encoding="utf-8")
            findings = V.consumer_literal_findings(record(), root)
            joined = " ".join(findings)
            self.assertIn("verifier identity", joined, findings)
            self.assertIn("VERIFIER literal", joined, findings)

    def test_the_reader_audit_fires_on_a_synthetic_second_reader(self) -> None:
        self.assertEqual(V.reader_findings(), [])
        self.assertGreaterEqual(len(V.READER_ALLOWLIST), 1)
        with tempfile_tree() as root:
            rogue = root / "src/engineering/integration/oaif/second_reader.py"
            rogue.write_text('DATA = (REPO / "oaif/contract").read_bytes()\n', encoding="utf-8")
            findings = V.reader_findings(root)
            self.assertTrue(any("second_reader.py" in line and "READER_ALLOWLIST" in line
                                for line in findings), findings)


class ReaderAuthorityTests(unittest.TestCase):
    """Every pinned byte enters Python through the one reader, and the reader states one identity."""

    def test_pinned_bytes_are_rehashed_at_the_read_site(self) -> None:
        data = A.artifact_bytes("edition6/provenance.json")
        row = record()["files"]["edition6/provenance.json"]
        self.assertEqual(len(data), row["bytes"])
        self.assertEqual(A.git_blob_id(data), row["git_blob"])

    def test_one_hex_digit_in_a_vendored_file_raises_instead_of_resolving(self) -> None:
        source = REPO / "src/engineering/integration/oaif/contract/edition6/provenance.json"
        with tempfile.TemporaryDirectory() as raw:
            staged = Path(raw) / "contract"
            (staged / "edition6").mkdir(parents=True)
            tampered = source.read_bytes().replace(
                b"349cd42133645709a52eade61afa34f82dbee9b8",
                b"349cd42133645709a52eade61afa34f82dbee9b9", 1)
            self.assertNotEqual(tampered, source.read_bytes())
            self.assertEqual(len(tampered), len(source.read_bytes()),
                             "the tamper must be one digit, not one byte of length")
            (staged / "edition6/provenance.json").write_bytes(tampered)
            with mock.patch.object(A, "CONTRACT", staged):
                with self.assertRaises(A.DigestMismatch):
                    A.artifact_bytes("edition6/provenance.json")
                # The record's own arithmetic still reproduces git's answer for the real bytes, so
                # the refusal above is about the bytes and not about a broken hash helper.
                self.assertEqual(A.git_blob_id(source.read_bytes()),
                                 record()["files"]["edition6/provenance.json"]["git_blob"])

    def test_git_blob_id_matches_the_independent_vectors(self) -> None:
        for data, expected in BLOB_VECTORS:
            with self.subTest(expected=expected):
                self.assertEqual(A.git_blob_id(data), expected)

    def test_the_record_identity_and_the_reader_identity_are_one_statement(self) -> None:
        auth = record()
        self.assertEqual(A.SOURCE_COMMIT, auth["source_commit"])
        self.assertEqual(A.SOURCE_TREE, auth["source_tree"])
        with self.assertRaises(A.RecordError):
            A.validate_record(dict(auth, source_tree=flip(auth["source_tree"])), "synthetic")
        with self.assertRaises(A.RecordError):
            A.validate_record(dict(auth, source_commit=flip(auth["source_commit"])), "synthetic")

    def test_checked_path_refuses_an_escape_from_a_corpus_document(self) -> None:
        for bad in ("../outside", "/abs/path", "a\\b", "C:/x", "", "..", "a/../b"):
            with self.subTest(bad=bad):
                with self.assertRaises(A.AuthorityError):
                    A.checked_path(bad, "synthetic corpus read")
        self.assertEqual(A.checked_path("edition6/cases.json", "synthetic"),
                         "edition6/cases.json")

    def test_the_fail_closed_tokens_stay_exactly_as_measured(self) -> None:
        auth = record()
        self.assertEqual(auth["authorization"], {
            "consumer_cutover": "NOT_AUTHORIZED", "normative_admission": "NOT_APPROVED",
            "release_authorization": "NOT_GRANTED", "rights_clearance": "NOT_RECORDED",
            "independent_review": "NOT_RUN", "upstream_status": "CONTRACT_REVIEW_CANDIDATE"})
        self.assertEqual(auth["status"], "CANDIDATE_INTEGRATION")
        self.assertEqual(A.EDITION6_PUBLICATION, "blocked")


class VerifierIdentityTests(unittest.TestCase):
    def test_the_bundle_declares_one_verifier_and_the_reader_returns_it(self) -> None:
        identity = A.verifier_identity()
        self.assertEqual(identity["repository"], "zarc-labs/OAIF-verification")
        self.assertEqual(identity["revision"], VERIFIER_REVISION)
        self.assertEqual(len(identity["revision"]), 40)
        self.assertEqual(identity["bundle_format"], "oaif/6.0.0")
        self.assertEqual(identity["publication"], "blocked")
        # Not a pin this package owns: the reader states what it attests and nothing more.
        self.assertIn("declaration", identity["attests"])

    def test_the_candidate_module_agrees_with_the_bundle_it_ships(self) -> None:
        from engineering.integration.oaif import edition6_candidate as C
        self.assertEqual(C.VERIFIER, A.verifier_identity()["revision"])
        self.assertEqual(C.authority_pin_findings(), [])

    def test_a_bundle_whose_two_verifier_statements_disagree_is_refused(self) -> None:
        """`provenance.json` and `release.json` are the witnesses; if they disagree, refuse.

        The documents are patched in memory, never on disk: the corpus bytes are digest-pinned, so
        an on-disk edit fails the read leg before reaching this comparison, and the test would be
        measuring the wrong refusal. The unmutated pair is the positive control.
        """
        provenance = json.loads(A.artifact_bytes("edition6/provenance.json").decode("utf-8"))
        release = json.loads(A.artifact_bytes("edition6/release.json").decode("utf-8"))
        self.assertEqual(provenance["references"]["verifier"]["revision"],
                         release["dependencies"]["verifier"],
                         "the pinned bundle already disagrees with itself")
        cases = {
            "the provenance revision moves one hex digit": (
                lambda doc: doc["references"]["verifier"].__setitem__(
                    "revision", flip(VERIFIER_REVISION)), "two pinned documents"),
            "the provenance revision is an abbreviation": (
                lambda doc: doc["references"]["verifier"].__setitem__("revision", "e3abfa192"),
                "full 40-lowercase-hex"),
            "the provenance names another repository": (
                lambda doc: doc["references"]["verifier"].__setitem__("repository", "someone/else"),
                "zarc-labs/OAIF-verification"),
        }
        for label, (mutate, expected) in cases.items():
            with self.subTest(case=label):
                document = json.loads(json.dumps(provenance))
                mutate(document)
                docs = {"edition6/provenance.json": document, "edition6/release.json": release}
                with mock.patch.object(A, "document", side_effect=lambda rel, **_: docs[rel]):
                    with self.assertRaises(A.AuthorityError) as caught:
                        A.verifier_identity()
                self.assertIn(expected, str(caught.exception), label)


class ReconciliationRegisterTests(unittest.TestCase):
    """The published matrix is a checked claim about the record, not a paragraph beside it."""

    def test_the_register_agrees_with_the_committed_pair(self) -> None:
        register = json.loads(REGISTER.read_bytes().decode("utf-8"))
        auth, listed = record(), manifest()
        pinned = set(auth["files"])
        rows = {row["path"] for row in listed["files"]}
        census = register["record_census"]
        self.assertEqual(census["pinned_paths"], len(pinned))
        self.assertEqual(census["manifest_rows"], len(rows))
        self.assertEqual(census["manifest_file_count_field"], listed["file_count"])
        self.assertEqual(census["executed_paths"], len(auth["executed_paths"]))
        self.assertEqual(census["documented_paths"], len(auth["documented_paths"]))
        self.assertEqual([p for p in auth["executed_paths"] if p.startswith("edition6/")],
                         sorted(p for p in auth["executed_paths"] if p.startswith("edition6/")))
        self.assertEqual(census["edition6_executed"],
                         sum(1 for p in auth["executed_paths"] if p.startswith("edition6/")))
        self.assertEqual(census["edition6_documented"],
                         sum(1 for p in auth["documented_paths"] if p.startswith("edition6/")))
        self.assertEqual(census["vendored_edition6_paths"],
                         sum(1 for p in pinned if p.startswith("edition6/")))
        self.assertEqual(census["vendored_edition6_paths"],
                         census["edition6_executed"] + census["edition6_documented"],
                         "the bundle split double-counts a path that is on both legs")
        self.assertFalse({p for p in auth["executed_paths"] if p.startswith("edition6/")}
                         & {p for p in auth["documented_paths"] if p.startswith("edition6/")})
        self.assertEqual(census["on_both_legs"],
                         sorted(set(auth["executed_paths"]) & set(auth["documented_paths"])))
        self.assertEqual(census["release_census_paths"], auth["release_census"]["paths"])
        self.assertEqual(census["release_census_bytes"], auth["release_census"]["bytes"])

    def test_the_remainder_is_exactly_the_recorded_families(self) -> None:
        register = json.loads(REGISTER.read_bytes().decode("utf-8"))
        matrix = register["manifest_vs_record"]
        pinned = set(record()["files"])
        rows = {row["path"] for row in manifest()["files"]}
        self.assertEqual(sorted(rows - pinned), matrix["manifest_only"])
        self.assertEqual(matrix["manifest_only_count"], len(matrix["manifest_only"]))
        self.assertEqual(sorted(pinned - rows), matrix["record_only"])
        self.assertEqual(matrix["record_only_count"], 0)
        flattened = sorted(p for family in matrix["manifest_only_families"].values() for p in family)
        self.assertEqual(flattened, matrix["manifest_only"],
                         "the families must partition the remainder, not restate part of it")

    def test_the_axes_the_register_keeps_apart_are_the_axes_the_code_keeps_apart(self) -> None:
        register = json.loads(REGISTER.read_bytes().decode("utf-8"))
        axes = register["identity_axes_not_unified"]
        auth = record()
        self.assertEqual(axes["oaif_interface_format"], auth["format"])
        self.assertEqual(axes["oaif_release"], auth["release"])
        self.assertEqual(axes["canonicalisation_profile"],
                         "%s at profile_version %s" % (auth["profile"], auth["profile_version"]))
        self.assertEqual(A.EDITION6_BUNDLE_FORMAT, "oaif/6.0.0")
        self.assertNotEqual(A.EDITION6_BUNDLE_FORMAT, A.INTERFACE_FORMAT)
        self.assertEqual(A.PROFILE_VERSION, "4.0.0")  # version-axis: profile_version

    def test_the_registered_verifier_and_reproduction_claims_still_hold(self) -> None:
        """Every derived claim in the register is re-read, so the file cannot age into fiction."""
        register = json.loads(REGISTER.read_bytes().decode("utf-8"))
        verifier = register["verifier_identity"]
        self.assertEqual(verifier["revision"], A.verifier_identity()["revision"])
        self.assertEqual(verifier["repository"], A.verifier_identity()["repository"])
        self.assertTrue(verifier["authority_json_has_no_verifier_key"])
        self.assertNotIn("verifier", record())
        reproduction = register["record_reproduction"]["result"]
        self.assertEqual(reproduction["release_paths"], len(manifest()["files"]))
        self.assertEqual(reproduction["release_path_bytes"], record()["release_census"]["bytes"])
        self.assertEqual(reproduction["authority_json_bytes"],
                         len((REPO / V.AUTHORITY).read_bytes()))
        self.assertEqual(reproduction["vendor_manifest_json_bytes"],
                         len((REPO / V.MANIFEST).read_bytes()))
        # The four offline legs the reproduction claim rests on are silent on the committed tree.
        self.assertEqual(V.cross_check_records(record(), manifest()), [])
        self.assertEqual(V.verify_vendored_bytes(record()), [])
        self.assertEqual(V.consumer_literal_findings(record()), [])
        self.assertEqual(V.reader_findings(), [])

    def test_the_legacy_axis_is_not_an_edition6_source(self) -> None:
        """The historical `oaif/3.0.0` consumer pin survives only as explicitly-labelled history."""
        register = json.loads(REGISTER.read_bytes().decode("utf-8"))
        historical = register["axes"]["historical_consumer_authority"]["revision"]
        self.assertNotEqual(historical, record()["source_commit"])
        self.assertNotIn(historical[:9], (REPO / V.AUTHORITY).read_bytes().decode("utf-8"))
        self.assertNotIn(historical[:9], (REPO / V.MANIFEST).read_bytes().decode("utf-8"))
        text = (REPO / "src/engineering/integration/oaif/authority.json").read_bytes()
        self.assertNotIn(b"8db91c4f", text)


def manifest_value(rows: list) -> dict:
    """A manifest-shaped dict carrying the given rows, header fields otherwise untouched."""
    document = manifest()
    document["files"] = rows
    document["file_count"] = len(rows)
    return document


@contextlib.contextmanager
def tempfile_tree():
    """A repository-shaped tree carrying exactly what the offline legs consult.

    The legs read two consumer modules and two edition-6 control documents; nothing else. Copying
    them is the point: a tamper test must not edit the working tree, because an edit anyone has to
    undo is an edit that eventually gets committed.
    """
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        wanted = [V.CONSUMER_MODULES["authority"], V.CONSUMER_MODULES["edition6_candidate"],
                  V.CONTRACT_DIR / "edition6/provenance.json",
                  V.CONTRACT_DIR / "edition6/release.json"]
        for rel in wanted:
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / rel, target)
        yield root


class CorpusReadRouteTests(unittest.TestCase):
    """The corpus scorer reads through the authority, so it inherits the refusal."""

    def setUp(self) -> None:
        from engineering.integration.oaif import conformance as C
        self.C = C

    def test_a_path_taken_from_inside_a_corpus_document_cannot_escape_the_root(self) -> None:
        for bad in ("../../pyproject.toml", "/etc/passwd", "contract/VERSION"):
            with self.subTest(bad=bad):
                with self.assertRaises(self.C.CorpusError):
                    self.C._pinned(bad)
        self.assertEqual(self.C.source_text("VERSION").strip(), "6.0.0")

    def test_a_vector_root_outside_the_corpus_is_refused_not_read(self) -> None:
        with self.assertRaises(self.C.CorpusError):
            self.C._load(REPO / "pyproject.toml")

    #: A token that the vendored case list really carries. Measured on the pinned bytes at this
    #: revision: `edition6/cases.json` is a top-level array of cases, each naming its payload under
    #: `"example"`, and it carries no `"cases"` key at all -- `git log --all -S'"cases"'` on that
    #: path is empty, so an earlier spelling of this vector tampered with nothing and the refusal
    #: below could never have fired. The sibling leg
    #: :meth:`ReaderAuthorityTests.test_one_hex_digit_in_a_vendored_file_raises_instead_of_resolving`
    #: carries the same guard for the same reason.
    TAMPER_TOKEN = b'"example"'
    TAMPER_REPLACEMENT = b'"examplz"'

    def test_a_tampered_corpus_byte_is_refused_at_the_read_site(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            staged = Path(raw) / "contract"
            (staged / "edition6").mkdir(parents=True)
            source = REPO / "src/engineering/integration/oaif/contract/edition6/cases.json"
            original = source.read_bytes()
            tampered = original.replace(self.TAMPER_TOKEN, self.TAMPER_REPLACEMENT, 1)
            # The premise, checked rather than assumed: a tamper that changes nothing turns this into
            # a positive control that passes for the wrong reason.
            self.assertNotEqual(tampered, original,
                                f"{self.TAMPER_TOKEN!r} is not in the vendored case list, so this "
                                "tamper edits nothing")
            self.assertEqual(len(tampered), len(original),
                             "the tamper must swap digits, not add or remove a byte")
            self.assertEqual(tampered.count(self.TAMPER_TOKEN),
                             original.count(self.TAMPER_TOKEN) - 1,
                             "the tamper must touch exactly one occurrence")
            (staged / "edition6/cases.json").write_bytes(tampered)
            with mock.patch.object(A, "CONTRACT", staged):
                with self.assertRaises(self.C.CorpusError) as caught:
                    self.C.source_text("edition6/cases.json")
            self.assertIn("edition6/cases.json", str(caught.exception))
            # The same call on the untouched route returns the document: the refusal is the edit.
            self.assertIn(self.TAMPER_TOKEN, A.artifact_bytes("edition6/cases.json"))


if __name__ == "__main__":
    unittest.main()
