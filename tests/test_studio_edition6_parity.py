# SPDX-License-Identifier: Apache-2.0
"""Cross-repo Edition 6 byte parity between ZARC's vendored carrier and Studio's embeds.

The finding this closes is L3 F6's only BLOCKER: nothing proved that the Edition 6 contract bytes
ZARC-Studio embeds in `studio/oaif5-zonal-lab.mjs` (`OAIF6_INPUTS`) and in its generated carrier
`studio/oaif5-authority.mjs` are the bytes ZARC vendored. Studio's `candidateAuthority()` hashes the
module's embedded text against the module's own embedded `blob:` literal — self-consistency, not a
cross-repo check — so re-keying ZARC to OAIF `154a75858` left Studio carrying the superseded
`bundle.schema.json` and `LANGUAGE.md` with every Studio gate green.

Two halves, deliberately different in strength:

  * the ZARC half runs on every pre-merge campaign with no network and no Studio tree. It re-derives
    every `expected_zarc_blob` in the dated parity record from the committed revision AND from the
    working tree, requires them to agree, and re-reads the carrier's
    own OAIF pin. That is the discipline `tests/test_interfaces_coverage_integrity.py:65-76` applies
    to the interface package, applied to Edition 6.
  * the cross-repo half needs two Studio trees (the live pin, and the revision the record was
    measured at). CI supplies both in `.github/workflows/verify-studio-paired-native.yml`. Locally
    they come from `ZARC_STUDIO_PIN_DIR` / `ZARC_STUDIO_BASIS_DIR`; without them that one test skips
    with a stated reason rather than pretending to have compared anything. The mutation controls
    below do not depend on it: they build both repositories in temporary git trees and prove the
    assertion goes red when a single byte differs.

Nothing here asserts that the two sides agree today, because measured on 2026-12-28 they do not: two
of the seven rows are recorded DIVERGENT on purpose. A row may only say PARITY when the bytes are
equal, and the moment a DIVERGENT row's bytes converge the gate refuses the stale label — which is
what stops this from being a register that can never be wrong.
"""
from importlib import util as module_util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "verify-studio-edition6-parity.py"
RECORD_REL = "docs/governance/oaif6-studio-blob-parity-2026-12-28.json"
WORKBENCH = "studio/oaif5-zonal-lab.mjs"
CARRIER = "studio/oaif5-authority.mjs"
MANIFEST = "docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json"
AUTHORITY = "src/engineering/integration/oaif/authority.json"
PIN = ".github/zarc-studio-pin.json"

_SPEC = module_util.spec_from_file_location("verify_studio_edition6_parity", SCRIPT)
PARITY = module_util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(PARITY)

OAIF_PIN = "154a7585881b06a0e45547a9b7536eec277e62d3"
# The Studio-side literal for the divergent row: the pre-re-key schema digest, which is what Studio
# really embeds today. It differs from BUNDLE_TEXT's own hash by construction.
STUDIO_SUPERSEDED = "ef62403bd5c9b2509c531766a24da4be9b446712"
GENESIS_TEXT = '{"genesis": 1}\n'
BUNDLE_TEXT = '{"bundle": 2}\n'
MUTATED_GENESIS_TEXT = '{"genesis": 2}\n'
# A manifest row's git_blob is data inside the manifest, so any well-formed digest may stand in.
PROVENANCE_ROW_BLOB = "a7e719cc3e201d8eaddcff61db14e0bb6a6a53d8"


def git(repo: Path, *args) -> str:
    return subprocess.run(("git", "-C", str(repo), *args), stdin=subprocess.DEVNULL,
                          capture_output=True, check=True).stdout.decode("utf-8").strip()


def init_repo(files: dict) -> Path:
    """A throwaway committed git repository holding `files`, so a mutation can be published."""
    directory = Path(tempfile.mkdtemp())
    git(directory, "init", "-q")
    git(directory, "config", "user.email", "gate@example.invalid")
    git(directory, "config", "user.name", "gate")
    write_repo_files(directory, files)
    git(directory, "add", "-A")
    git(directory, "commit", "-q", "-m", "fixture")
    return directory


def write_repo_files(directory: Path, files: dict) -> None:
    for path, text in files.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")


def publish(directory: Path, path: str, text: str, message: str = "mutate") -> str:
    """Commit a change, because an unpublished byte must not be able to satisfy the gate."""
    (directory / path).write_text(text, encoding="utf-8", newline="\n")
    git(directory, "add", "-A")
    git(directory, "commit", "-q", "-m", message + " " + path)
    return git(directory, "rev-parse", "HEAD")


def digest(text: str) -> str:
    return PARITY.blob_of(text.encode("utf-8"))


def workbench_source(genesis_blob: str, bundle_blob: str) -> str:
    return ('const OAIF6_INPUTS = {\n'
            '  "edition6/genesis-zonal.json": {blob: "%s", source: ["a\\n"]},\n'
            '  "edition6/bundle.schema.json": {blob: "%s", source: ["b\\n"]},\n'
            '};\n' % (genesis_blob, bundle_blob))


def carrier_source(provenance_blob: str) -> str:
    return ('corpus: {"originPath":"edition6/provenance.json","bytes":3467,'
            '"gitBlob":"%s"};\n' % provenance_blob)


def _env_tree(name: str):
    """A Studio tree supplied for the live half of the gate, or None when the host has none."""
    value = os.environ.get(name, "").strip()
    return Path(value) if value else None


class RecordCurrencyTests(unittest.TestCase):
    """The always-on half: the record cannot drift from the tree it describes."""

    @classmethod
    def setUpClass(cls):
        cls.record = json.loads((ROOT / RECORD_REL).read_text(encoding="utf-8"))
        cls.revision, cls.observed = PARITY.zarc_carrier(ROOT, cls.record["rows"])

    def test_record_loads_and_is_internally_consistent(self):
        record = PARITY.load_record(ROOT / RECORD_REL)
        self.assertEqual(record["schema"], "zarc.oaif6-studio-blob-parity/1")
        self.assertEqual(len(record["rows"]), 7)
        keys = [(row["surface"], row["studio_key"]) for row in record["rows"]]
        self.assertEqual(len(keys), len(set(keys)), "a parity row is listed twice")
        carriers = {(row["zarc_carrier"], row["zarc_path"]) for row in record["rows"]}
        self.assertEqual(carriers, set(self.observed),
                         "every ZARC path a row depends on has to be resolved")
        for row in record["rows"]:
            with self.subTest(row=row["studio_key"]):
                self.assertIn(row["relation"], PARITY.RELATIONS)
                self.assertIn(row["zarc_carrier"], PARITY.CARRIERS)
                if row["relation"] == "PARITY":
                    self.assertEqual(row["expected_zarc_blob"], row["expected_studio_blob"])
                else:
                    self.assertNotEqual(row["expected_zarc_blob"], row["expected_studio_blob"])
                    self.assertTrue(row.get("resolves_on"),
                                    "a DIVERGENT row has to name what resolves it")
        # A dated record that cites no measurement basis is prose.
        for field in ("zarc_revision_measured", "studio_revision_measured",
                      "studio_pin_at_measurement", "oaif_pin_of_the_zarc_side"):
            self.assertRegex(self.record["basis"][field], r"\A[0-9a-f]{40}\Z")
        self.assertIsInstance(self.record["basis"]["pin_carries_edition6"], bool)

    def test_every_recorded_zarc_digest_is_what_the_repository_commits(self):
        for row in self.record["rows"]:
            with self.subTest(row=row["studio_key"]):
                self.assertEqual(
                    self.observed[(row["zarc_carrier"], row["zarc_path"])],
                    row["expected_zarc_blob"],
                    "the record quotes a ZARC digest the committed tree does not carry")

    def test_the_carrier_pin_the_record_measures_is_the_pin_the_carrier_publishes(self):
        pins = PARITY.pins_of_the_carrier(ROOT)
        recorded = self.record["basis"]["oaif_pin_of_the_zarc_side"]
        self.assertEqual(pins["vendor_manifest"], recorded)
        self.assertEqual(pins["authority"], recorded,
                         "authority.json and VENDOR-MANIFEST.json must be re-keyed together")

    def test_the_recorded_divergences_are_the_ones_l3_measured(self):
        divergent = sorted(row["studio_key"] for row in self.record["rows"]
                           if row["relation"] == "DIVERGENT")
        self.assertEqual(divergent, ["edition6/LANGUAGE.md", "edition6/bundle.schema.json"],
                         "the divergent set changed; re-measure Studio, do not edit this list")

    def test_parity_rows_are_backed_by_a_digest_the_carrier_actually_publishes(self):
        for row in self.record["rows"]:
            if row["relation"] != "PARITY":
                continue
            with self.subTest(row=row["studio_key"]):
                self.assertEqual(self.observed[(row["zarc_carrier"], row["zarc_path"])],
                                 row["expected_studio_blob"],
                                 "a PARITY row must be parity against the committed bytes, now")


class ParityEnforcementTests(unittest.TestCase):
    """Positive controls: one differing byte makes the assertion red, on either side."""

    def _trees(self, studio_bundle_literal=STUDIO_SUPERSEDED, record_bundle_literal=None,
               provenance_literal=None, bundle_text=BUNDLE_TEXT, record_patch=None,
               pin_blobs=None):
        """Build a ZARC repo and the two Studio trees the gate needs.

        `studio_bundle_literal` is what the Studio workbench actually embeds and
        `record_bundle_literal` is what the record claims it embeds; they are separate knobs on
        purpose, because the defect this gate hunts is precisely the two disagreeing.
        """
        genesis_blob, bundle_blob = digest(GENESIS_TEXT), digest(bundle_text)
        provenance_blob = provenance_literal or PROVENANCE_ROW_BLOB
        claimed_bundle = (STUDIO_SUPERSEDED if record_bundle_literal is None
                          else record_bundle_literal)
        studio_genesis, studio_bundle = genesis_blob, studio_bundle_literal
        record = {
            "schema": "zarc.oaif6-studio-blob-parity/1",
            "basis": {"studio_revision_measured": "0" * 40, "pin_carries_edition6": True,
                      "oaif_pin_of_the_zarc_side": OAIF_PIN},
            "rows": [
                {"surface": "workbench_inputs", "studio_key": "edition6/genesis-zonal.json",
                 "zarc_carrier": "vendored_payload", "zarc_path": "payload/genesis.json",
                 "expected_zarc_blob": genesis_blob, "expected_studio_blob": studio_genesis,
                 "relation": "PARITY"},
                {"surface": "workbench_inputs", "studio_key": "edition6/bundle.schema.json",
                 "zarc_carrier": "vendored_payload", "zarc_path": "payload/bundle.json",
                 "expected_zarc_blob": bundle_blob, "expected_studio_blob": claimed_bundle,
                 "relation": "DIVERGENT",
                 "resolves_on": "fixture: the consumer lane re-embeds the candidate schema"},
                {"surface": "authority_carrier", "studio_key": "edition6/provenance.json",
                 "zarc_carrier": "vendor_manifest_row", "zarc_path": "edition6/provenance.json",
                 "expected_zarc_blob": provenance_blob, "expected_studio_blob": provenance_blob,
                 "relation": "PARITY"},
            ],
        }
        if record_patch:
            record_patch(record)
        manifest = json.dumps({"schema": "zarc.oaif-upstream-vendor-manifest/1",
                               "source_commit": OAIF_PIN,
                               "files": [{"path": "edition6/provenance.json",
                                          "git_blob": provenance_blob, "bytes": 3467,
                                          "sha256": "0" * 64}]}, indent=2, sort_keys=True) + "\n"
        zarc = init_repo({
            RECORD_REL: json.dumps(record, indent=2, sort_keys=True) + "\n",
            MANIFEST: manifest,
            AUTHORITY: json.dumps({"source_commit": OAIF_PIN}, indent=2) + "\n",
            PIN: json.dumps({"studio_commit": "f" * 40}, indent=2) + "\n",
            "payload/genesis.json": GENESIS_TEXT,
            "payload/bundle.json": bundle_text,
        })
        studio = init_repo({WORKBENCH: workbench_source(studio_genesis, studio_bundle),
                            CARRIER: carrier_source(provenance_blob)})
        # The record's basis must be the tree that was measured, so restate it and publish that too.
        record["basis"]["studio_revision_measured"] = git(studio, "rev-parse", "HEAD")
        publish(zarc, RECORD_REL, json.dumps(record, indent=2, sort_keys=True) + "\n", "basis")
        pinned = init_repo({
            WORKBENCH: workbench_source(*(pin_blobs or (genesis_blob, studio_bundle))),
            CARRIER: carrier_source(provenance_blob),
        })
        publish(zarc, PIN, json.dumps({"studio_commit": git(pinned, "rev-parse", "HEAD")},
                                      indent=2) + "\n", "pin")
        return zarc, studio, pinned

    def _audit(self, zarc, studio, pinned):
        try:
            return PARITY.audit(zarc, zarc / RECORD_REL, pinned, studio)
        except PARITY.MeasurementError as error:
            self.fail(f"unexpected measurement failure: {error}")

    def _rebase(self, zarc, studio):
        """Re-publish the record's basis at the mutated Studio tree, so a mismatch can only be the
        byte under test and not the revision the audit refuses to run against."""
        record = json.loads((zarc / RECORD_REL).read_text(encoding="utf-8"))
        record["basis"]["studio_revision_measured"] = git(studio, "rev-parse", "HEAD")
        publish(zarc, RECORD_REL, json.dumps(record, indent=2, sort_keys=True) + "\n", "basis")

    def _kinds(self, findings):
        return [re.match(r"[A-Z_]+", finding).group(0) for finding in findings]

    def test_identical_bytes_pass_and_the_divergent_row_only_warns(self):
        zarc, studio, pinned = self._trees()
        summary, findings, warnings = self._audit(zarc, studio, pinned)
        self.assertEqual(findings, [], "\n".join(findings))
        self.assertEqual(len(warnings), 1)
        self.assertIn("edition6/bundle.schema.json", warnings[0])
        self.assertEqual(summary["rows"], 3)

    def test_one_changed_byte_on_the_zarc_side_is_red(self):
        zarc, studio, pinned = self._trees()
        publish(zarc, "payload/genesis.json", MUTATED_GENESIS_TEXT, "one byte")
        _, findings, _ = self._audit(zarc, studio, pinned)
        kinds = self._kinds(findings)
        self.assertIn("STALE_ZARC_ROW", kinds, findings)
        self.assertIn("PARITY_BROKEN", kinds, findings)

    def test_uncommitted_bytes_cannot_flatter_the_gate(self):
        # The exact hole L5 area 2.1 measured at oaif6_vendor.py:279 and :285: those are filesystem
        # reads, so an edited-but-unpublished payload must be refused outright here.
        zarc, studio, pinned = self._trees()
        (zarc / "payload" / "genesis.json").write_text('{"genesis": 99}\n', encoding="utf-8",
                                                       newline="\n")
        with self.assertRaises(PARITY.MeasurementError) as caught:
            PARITY.audit(zarc, zarc / RECORD_REL, pinned, studio)
        self.assertIn("working tree", str(caught.exception))

    def test_one_changed_hex_digit_on_the_studio_side_is_red(self):
        # Studio's own gate would stay green here: candidateAuthority() re-hashes the embedded text
        # against the embedded literal, so both move together. Only a cross-repo read sees it.
        flipped = STUDIO_SUPERSEDED[:-1] + ("0" if STUDIO_SUPERSEDED[-1] != "0" else "1")
        self.assertNotEqual(flipped, STUDIO_SUPERSEDED)
        # The revision the record names, one hex digit different: the self-consistency inside the
        # module cannot see it, the cross-repo row can.
        zarc, studio, pinned = self._trees(studio_bundle_literal=flipped)
        _, findings, _ = self._audit(zarc, studio, pinned)
        self.assertIn("STUDIO_MOVED", self._kinds(findings), findings)

    def test_claiming_parity_over_actually_divergent_bytes_is_refused(self):
        def patch(record):
            record["rows"][1]["relation"] = "PARITY"
        zarc, studio, pinned = self._trees(record_patch=patch)
        _, findings, _ = self._audit(zarc, studio, pinned)
        kinds = self._kinds(findings)
        self.assertIn("RECORD_CONTRADICTION", kinds, findings)
        self.assertIn("PARITY_BROKEN", kinds, findings)

    def test_a_divergent_label_survives_only_while_the_bytes_differ(self):
        # Studio re-embedding the candidate schema is the act this file exists to catch. When the
        # bytes meet, a row still reading DIVERGENT must fail so it is rewritten to PARITY, which is
        # the only state where equality is enforced from then on.
        converged = digest(BUNDLE_TEXT)
        zarc, studio, pinned = self._trees(studio_bundle_literal=converged,
                                           record_bundle_literal=converged)
        _, findings, _ = self._audit(zarc, studio, pinned)
        self.assertIn("DIVERGENCE_RESOLVED", self._kinds(findings), findings)

    def test_an_unmapped_new_studio_edition6_carry_is_red(self):
        extra = ('const OAIF6_INPUTS = {\n'
                 '  "edition6/genesis-zonal.json": {blob: "%s", source: ["a\\n"]},\n'
                 '  "edition6/bundle.schema.json": {blob: "%s", source: ["b\\n"]},\n'
                 '  "edition6/unaudited.json": {blob: "%s", source: ["c\\n"]},\n'
                 '};\n' % (digest(GENESIS_TEXT), STUDIO_SUPERSEDED, PROVENANCE_ROW_BLOB))
        zarc, studio, pinned = self._trees()
        publish(studio, WORKBENCH, extra, "Studio carries a new surface")
        self._rebase(zarc, studio)
        _, findings, _ = self._audit(zarc, studio, pinned)
        self.assertIn("UNMAPPED_STUDIO_SURFACE", self._kinds(findings), findings)

    def test_a_dropped_studio_surface_is_red(self):
        narrowed = workbench_source(digest(GENESIS_TEXT), STUDIO_SUPERSEDED).replace(
            '  "edition6/genesis-zonal.json": {blob: "%s", source: ["a\\n"]},\n'
            % digest(GENESIS_TEXT), "")
        zarc, studio, pinned = self._trees()
        publish(studio, WORKBENCH, narrowed, "Studio dropped a surface")
        self._rebase(zarc, studio)
        _, findings, _ = self._audit(zarc, studio, pinned)
        self.assertIn("SURFACE_DROPPED", self._kinds(findings), findings)

    def test_the_manifest_row_carrier_is_read_from_the_committed_manifest(self):
        zarc, studio, pinned = self._trees(provenance_literal="b" * 40)
        _, findings, _ = self._audit(zarc, studio, pinned)
        # The record's expected digest for this row is the manifest value supplied above, so a
        # mismatch here can only come from the manifest leg being read rather than assumed.
        self.assertEqual(findings, [], "\n".join(findings))
        zarc2, studio2, pinned2 = self._trees()
        manifest = json.loads(git(zarc2, "show", "HEAD:" + MANIFEST))
        manifest["files"][0]["git_blob"] = "c" * 40
        publish(zarc2, MANIFEST, json.dumps(manifest, indent=2, sort_keys=True) + "\n", "row moved")
        _, findings, _ = self._audit(zarc2, studio2, pinned2)
        self.assertIn("STALE_ZARC_ROW", self._kinds(findings), findings)

    def test_a_studio_re_embed_at_a_new_revision_is_red(self):
        # The honest-follower face of the same control: the record is rebased onto Studio's new
        # revision, so the only thing left wrong is that the row still quotes the old bytes.
        zarc, studio, pinned = self._trees()
        publish(studio, WORKBENCH, workbench_source(digest(GENESIS_TEXT), digest(BUNDLE_TEXT)),
                "Studio re-embeds the candidate schema")
        self._rebase(zarc, studio)
        _, findings, _ = self._audit(zarc, studio, pinned)
        kinds = self._kinds(findings)
        self.assertIn("STUDIO_MOVED", kinds, findings)
        self.assertIn("DIVERGENCE_RESOLVED", kinds, findings)

    def test_a_stale_carrier_pin_is_red(self):
        zarc, studio, pinned = self._trees()
        authority = json.loads(git(zarc, "show", "HEAD:" + AUTHORITY))
        authority["source_commit"] = "9" * 40
        publish(zarc, AUTHORITY, json.dumps(authority, indent=2) + "\n", "re-keyed one carrier")
        _, findings, _ = self._audit(zarc, studio, pinned)
        self.assertIn("CARRIER_PIN_STALE", self._kinds(findings), findings)

    def test_moving_the_pin_onto_a_workbench_is_detected(self):
        # The fixture record says the pinned revision DOES carry a workbench. Point the pin at a
        # Studio tree that carries none and the record must be caught out, not quietly proven right.
        zarc, studio, pinned = self._trees()
        bare = init_repo({WORKBENCH: "export const x = 1;\n", CARRIER: "export const y = 2;\n"})
        publish(zarc, PIN, json.dumps({"studio_commit": git(bare, "rev-parse", "HEAD")},
                                      indent=2) + "\n", "pin moved backwards")
        _, findings, _ = self._audit(zarc, studio, bare)
        self.assertIn("PIN_STATE_STALE", self._kinds(findings), findings)

    def test_an_empty_edition6_read_is_a_measurement_failure_not_a_pass(self):
        # Studio deleting every Edition 6 embed would otherwise read as "nothing to compare", which
        # is the vacuous pass this gate exists to forbid. It has to be a measurement failure.
        zarc, studio, pinned = self._trees()
        publish(studio, WORKBENCH, "export const nothing = 1;\n", "Studio de-carries Edition 6")
        publish(studio, CARRIER, "export const corpus = [];\n", "and the carrier")
        self._rebase(zarc, studio)
        with self.assertRaises(PARITY.MeasurementError) as caught:
            PARITY.audit(zarc, zarc / RECORD_REL, pinned, studio)
        self.assertIn("no Edition 6 digest literal", str(caught.exception))

    def test_the_wrong_basis_revision_is_a_measurement_failure(self):
        zarc, studio, pinned = self._trees()
        wrong = init_repo({WORKBENCH: workbench_source(digest(GENESIS_TEXT), STUDIO_SUPERSEDED)
                           + "// an extra commit\n", CARRIER: carrier_source(PROVENANCE_ROW_BLOB)})
        with self.assertRaises(PARITY.MeasurementError) as caught:
            PARITY.audit(zarc, zarc / RECORD_REL, pinned, wrong)
        self.assertIn("while the record is measured at", str(caught.exception))

    def test_a_non_studio_tree_is_a_measurement_failure(self):
        zarc, studio, pinned = self._trees()
        not_studio = init_repo({"README.md": "nothing here\n"})
        with self.assertRaises(PARITY.MeasurementError) as caught:
            PARITY.audit(zarc, zarc / RECORD_REL, pinned, not_studio)
        self.assertIn("not a Studio tree", str(caught.exception))

    def test_a_row_that_is_missing_its_resolving_act_is_refused(self):
        # A DIVERGENT row without a named act is an open defect with no owner. The record is refused
        # before any measurement, so nobody can park a divergence by simply recording it.
        zarc, studio, pinned = self._trees(
            record_patch=lambda r: r["rows"][1].pop("resolves_on"))
        with self.assertRaises(PARITY.MeasurementError) as caught:
            PARITY.audit(zarc, zarc / RECORD_REL, pinned, studio)
        self.assertIn("resolves it", str(caught.exception))

    def test_enforce_mode_refuses_to_audit_only_one_side(self):
        # A gate that silently audits whichever tree happens to be present is the vacuous pass this
        # file exists to prevent, so the CLI has to say so out loud rather than guess.
        for argv in (["--mode", "enforce"], ["--mode", "enforce", "--studio-dir", "x"]):
            with self.subTest(argv=" ".join(argv)):
                self.assertEqual(PARITY.main(argv + ["--zarc-dir", str(ROOT / "no-such-tree")]),
                                 PARITY.EXIT_MEASUREMENT)

    def test_exit_codes_are_distinct(self):
        self.assertEqual((PARITY.EXIT_PASS, PARITY.EXIT_FINDING, PARITY.EXIT_MEASUREMENT),
                         (0, 1, 2))


class LiveCrossRepoRun(unittest.TestCase):
    """The real comparison, run wherever Studio trees are reachable. CI always has both."""

    pin_dir = _env_tree("ZARC_STUDIO_PIN_DIR")
    basis_dir = _env_tree("ZARC_STUDIO_BASIS_DIR")

    @unittest.skipUnless(pin_dir and basis_dir,
                         "no Studio trees supplied; the hosted leg in "
                         "verify-studio-paired-native.yml is what enforces this comparison")
    def test_the_recorded_parity_reproduces_against_the_real_studio_trees(self):
        summary, findings, warnings = PARITY.audit(ROOT, ROOT / RECORD_REL, self.pin_dir,
                                                   self.basis_dir)
        self.assertEqual(findings, [], "\n".join(findings))
        self.assertEqual(summary["rows"], 7)
        self.assertEqual(summary["warnings"], 2,
                         "the two recorded divergences must stay visible as warnings")


if __name__ == "__main__":
    unittest.main()
