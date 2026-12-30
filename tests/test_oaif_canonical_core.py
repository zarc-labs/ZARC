# SPDX-License-Identifier: Apache-2.0
"""Golden and negative vectors for the OAIF 6.0.0 canonical core.

The authority record pins upstream's own byte digests *and* its own git blob ids, so agreement
here is evidence that ZARC reads the frozen contract the same way OAIF publishes it, not that the
two were made to agree by construction. Successor to the OAIF 2.0.0-era gate, which read
`docs/governance/oaif-2-0-0-candidate-pin.json` through `authority.load_pin` and reached a
sibling `../OAIF` checkout (and its git object database) whenever the pin wanted a second opinion.
That authority API is retired: `engineering.integration.oaif.authority` now resolves only from
`authority.json` and the digested `contract/` tree beside it, with no root, cache, sibling or
fetch knob, so every differential leg below runs from vendored bytes alone.

Posture, stated because it is the gate: nothing here asserts that 6.0.0 is authorised for
anything. `test_the_record_states_no_authorization` and `test_the_gates_are_verbatim_upstream_*`
are the legs that would fire if the record were edited toward an approval, and
`test_tampering_a_disposition_is_refused_as_drift` keeps that true of a *doctored* copy too.

Retired with the 2.0.0 subject they measured, and where the claim now lives instead:

* ``test_fetch_actually_fetches_the_pinned_revision_through_the_runner`` and
  ``test_a_failed_fetch_is_never_an_acceptance`` -- 6.0.0 has no fetch path, so there is no runner
  to inject. ``authority.py`` imports no `subprocess`/`urllib`/`socket` and reads no `os.environ`,
  and `resolve`/`artifact_bytes`/`document` reject `root`/`cache`/`fetch`/`source` outright:
  `test_the_reader_offers_no_route_around_the_digests` and
  `test_the_reader_imports_no_process_or_network_surface` carry the refusal structurally, which a
  defaulted flag could not.
* ``test_agrees_with_the_upstream_module_on_the_same_bytes`` and
  ``test_astral_key_ordering_matches_upstream`` -- both imported upstream's `oaif` package out of a
  sibling clone, and 6.0.0 vendors the contract payload rather than upstream's Python. The claim is
  now made against upstream's *published* answer: `OAIF-CAN-013` (an escaped surrogate pair emitted
  as raw `f0 9f 98 80`) and `OAIF-CAN-004` (code-point key order across `b`, `c`, `E-acute`, `CJK`)
  in `test_escape_forms_and_astral_keys_match_the_published_vectors` and
  `test_key_ordering_matches_the_published_vectors`, plus the 22-vector census in
  `test_every_published_accept_vector_reproduces_its_declared_answer`. Not ZARC compared to ZARC.
* The `_verified_root` / `_upstream_blob` / `_upstream_package` / `_upstream_contract` scaffold and
  the `OAIF2_ROOT` / `OAIF_REPO` / `OAIF2_REFERENCE` / `NEEDS_SOURCE` knobs -- an absent neighbour
  turned those legs into skips. `authority.CONTRACT` plus `verify_corpus()` are the only sources,
  and they fail loudly: this file contains no `skipTest`, `skipIf` or `unittest.skip` call at all.
"""
from pathlib import Path
import ast
import atexit
import hashlib
import inspect
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from engineering.integration.oaif import authority
from engineering.integration.oaif.authority import AuthorityError
from engineering.integration.oaif.canonical import (canonical, canonical_file, check_tree, digest,
                                                    load_document, load_schema_carrier, parse_json)
from engineering.integration.oaif.validate import validate
from engineering.integration.oaif.yaml_subset import InvalidContract, parse_yaml

ROOT = Path(__file__).resolve().parents[1]
#: The single authority for the release this build consumes. `authority.AUTHORITY_PATH` is the
#: reader's own answer, so this file never hand-builds the path it is meant to audit.
RECORD_PATH = authority.AUTHORITY_PATH
RECORD = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
#: The digested payload root (`authority.json` `files` keys are relative to this).
CONTRACT = authority.CONTRACT

# --- Measured at this revision; each number is a cross-check of a census, not a floor the
# --- census is allowed to fall under. `PYTHONPATH=src python -c` recipes are in the comments.
#: `len(authority.load().files)` -- 145 pinned paths.
EXPECTED_PINNED_PATHS = 145
#: `len(authority.load().executed_paths)` -- the corpus under `contract/`. Equals the file count of
#: `Path(authority.CONTRACT).rglob('*')` measured here (118 files on disk, set difference empty
#: both ways), which is what makes the payload-root guard below a real equality.
EXPECTED_EXECUTED_PATHS = 118
#: `len(authority.load().documented_paths)` -- normative prose under `docs/upstream/oaif-6.0.0/`.
EXPECTED_DOCUMENTED_PATHS = 28
#: `set(executed) & set(documented)` measured to exactly one path: `schemas/README.md` is both a
#: shipped payload file and a cited prose document, so the two roots are not disjoint.
SHARED_ROOT_PATHS = ("schemas/README.md",)
#: `authority.load().release` / `.interface_format` / `.profile` / `.profile_version`.
#: Three independent identity axes: a bulk "make it 6.0.0" edit falsifies the format and profile.
EXPECTED_RELEASE = "6.0.0"
EXPECTED_FORMAT = "oaif/3.0.0"
EXPECTED_PROFILE = "oaif-canonical-json/1"
EXPECTED_PROFILE_VERSION = "4.0.0"
EXPECTED_STATUS = "CANDIDATE_INTEGRATION"
EXPECTED_SOURCE_COMMIT = "154a7585881b06a0e45547a9b7536eec277e62d3"
EXPECTED_SOURCE_TREE = "6b3383249af01d112cf28739d8de2ceb5b4786de"
#: `governance/release-gates.json` `candidate_version` -- a fourth axis, and NOT the release.
#: Measured at `154a75858`, the file upstream ships is byte-identical to the one at `f449a242`
#: (blob `8bf391b8e4` at all three of `f449a242`, `8db91c4f` and `154a7585`; the last window does
#: touch `governance/README.md` and `governance/verification.md`, but not this file), so upstream's
#: own release-gates record still names the candidate it froze: 5.0.0. At the 5.0.0 vendoring this
#: value coincided with the release and the guard below read it as one axis; that coincidence is
#: what broke, not the record. Keeping it separate is what lets the same assertion refuse a real
#: drift in either direction.
UPSTREAM_CANDIDATE_VERSION = "5.0.0"
#: `conformance/manifest.json` `counts`, and the round-trip census measured with
#: `canonical_file(authority.document(rel)) == authority.artifact_bytes(rel)` over every executed
#: `*.json`: 36 files = the manifest + its 35 vectors, i.e. exactly the published corpus.
PUBLISHED_VECTORS = 35
PUBLISHED_ACCEPTS = 22
PUBLISHED_REFUSES = 13
CANONICAL_ROUND_TRIP_FILES = 36
#: Vectors whose source is a payload file rather than inline text (`input.mode ==
#: "tracked_file"`), measured over all 35. Each names the file and declares its `source_sha256` /
#: `source_octets`; all 6 resolve to `authority.json` rows and reproduce `expected.sha256`.
TRACKED_SOURCE_VECTORS = 6
#: Executed-census extensions, measured with `collections.Counter` over `load().executed_paths`:
#: 95 `*.json`, 14 `*.yaml` (all under `examples/`), 6 `*.md`, plus LICENSE/NOTICE/VERSION = 118.
#: The 16 added `*.json` are the vendored `edition6/` bundle bytes: nine bundle files plus the
#: seven example documents named by `edition6/cases.json`.
JSON_PAYLOAD_FILES = 95
YAML_PAYLOAD_FILES = 14
#: `authority.document(rel)` returning a dict, measured over the 109 executed `.json`/`.yaml`
#: paths: 100 parse, the 6 below are refused as array-topped, the 1 carrier below is refused
#: because it states a numeric bound as a JSON number, and the 2 payload-route examples below
#: carry float tokens the instance-document rule rejects.
DOCUMENTS_PARSING = 100
#: Executed `.json` documents the declared read dialect refuses because their top level is an
#: array. Enumerated rather than ignored, so a seventh one is a diff. The three `edition6/` case
#: corpora join at 6.0.0 with the same shape their 5.0.0-era `conformance/*-cases.json` siblings
#: already had, so this is a measured widening of a census, not a relaxed rule.
ARRAY_TOP_LEVEL_DOCUMENTS = ("bindings/projections.json", "conformance/evolution-cases.json",
                             "conformance/semantic-cases.json",
                             "edition6/cases.json", "edition6/profile-cases.json",
                             "edition6/result-cases.json")
#: Executed `.schema.json` carriers that the instance-document rule of `specification/core.md`
#: section 2 refuses because they state a numeric bound as a JSON number. Measured at `154a75858`,
#: only this one of the 19 carriers on `authority.schema_carriers()` is affected -- the other 18
#: are integer-bounded and parse as documents -- so it is a per-file admission where the two
#: dialects genuinely collide, not a class exemption. Enumerated so a second member is a diff.
CARRIER_ROUTE_REFUSALS = ("edition6/bundle.schema.json",)
#: Executed example documents the instance-document route refuses because their PAYLOAD carries
#: float tokens (`twin/0/measured`, `twin/0/simulated`, `twin/0/tolerance` -- 42.25 and 1.5 at
#: `154a75858`), which `edition6/LANGUAGE.md` states as Edition 6 payload data (finite binary
#: float32/64 formats) rather than a declaration defect. These two are read on the payload route
#: (`authority.edition6_payload_document`); every other example parses on the document route
#: unchanged. Enumerated so a third float-bearing example is a diff, not a quiet admission.
PAYLOAD_ROUTE_REFUSALS = ("edition6/links.json", "edition6/typed.json")
#: The example set derived from the vendored `edition6/cases.json` bytes by
#: `authority.edition6_case_examples` -- seven paths, asserted equal to this literal so a case
#: list naming a file nobody vendored fails here instead of inside the scorer.
EDITION6_EXAMPLES = ("edition6/links.json", "edition6/mappings.json", "edition6/perception.json",
                     "edition6/sessions.json", "edition6/speed.json", "edition6/typed.json",
                     "edition6/vehicle.json")
#: `RECORD['release_census']`, measured from the record itself.
RELEASE_CENSUS = {"bytes": 958_898, "paths": 162}
#: Published vectors carrying the ordering and encoding parity the 2.0.0-era file proved against
#: an upstream Python module: code-point order across ASCII/non-ASCII keys, raw U+2028/U+2029, and
#: a surrogate pair decoded to raw UTF-8.
ORDERING_VECTORS = ("OAIF-CAN-002", "OAIF-CAN-004")
ENCODING_VECTORS = ("OAIF-CAN-009", "OAIF-CAN-013")


def _scratch_record(mutator) -> Path:
    """A copy of the authority record with `mutator` applied, in a temp dir.

    Every tampering leg below perturbs the *record*, never `contract/**` bytes: those are
    digest-gated and shared with the other lanes, and a falsified expectation tests the reader
    just as hard as a falsified tree -- while `test_a_payload_whose_bytes_moved_is_unresolved`
    covers the tree case from a private copy.
    """
    scratch = Path(tempfile.mkdtemp(prefix="zarc-oaif6-authority-"))
    atexit.register(shutil.rmtree, scratch, ignore_errors=True)
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    mutator(record)
    target = scratch / "authority.json"
    target.write_text(json.dumps(record), encoding="utf-8")
    return target


def _retargeted(name: str) -> str:
    return f"authority.{name} is gone with the 2.0.0-era authority API; a leg that needs it is a leg that reads a checkout again"


class PayloadRootTests(unittest.TestCase):
    def test_the_payload_root_is_the_digested_one(self):
        # Guard for the failure this file had: the tree it audited was deleted and the walk
        # answered with nothing. The payload root is taken from the reader, and asserted to be
        # this checkout's digested corpus before any census below means anything.
        self.assertTrue(CONTRACT.is_dir(), f"vendored payload root absent: {CONTRACT}")
        self.assertEqual(CONTRACT.resolve(), (ROOT / "src" / "engineering" / "integration"
                                             / "oaif" / "contract").resolve(), CONTRACT)
        self.assertEqual(RECORD_PATH.resolve(),
                         (CONTRACT.parent / "authority.json").resolve(), RECORD_PATH)
        self.assertEqual(authority.DOCS_MIRROR, ROOT / "docs" / "upstream" / "oaif-6.0.0",
                         authority.DOCS_MIRROR)
        self.assertTrue(authority.DOCS_MIRROR.is_dir(),
                        f"normative prose mirror absent: {authority.DOCS_MIRROR}")
        on_disk = sorted(p.relative_to(CONTRACT).as_posix() for p in CONTRACT.rglob("*")
                         if p.is_file())
        record = authority.load()
        self.assertEqual(len(on_disk), EXPECTED_EXECUTED_PATHS, on_disk[-5:])
        # The executed census IS the tree census: nothing on disk is unpinned, nothing pinned is
        # missing. An unlisted extra file would pass a `>=` reading and fail this one.
        self.assertEqual(on_disk, sorted(record.executed_paths),
                         "the payload tree and the record's executed census differ")
        self.assertEqual(sorted(set(on_disk) - set(record.files)), [],
                         "a file inside the payload root is not pinned by the record")
        self.assertEqual(len(record.files), EXPECTED_PINNED_PATHS, len(record.files))
        self.assertEqual(len(record.executed_paths), EXPECTED_EXECUTED_PATHS)
        self.assertEqual(len(record.documented_paths), EXPECTED_DOCUMENTED_PATHS)
        self.assertEqual(sorted(set(record.executed_paths) & set(record.documented_paths)),
                         sorted(SHARED_ROOT_PATHS), SHARED_ROOT_PATHS)

    def test_the_reader_offers_no_route_around_the_digests(self):
        # The 2.0.0 file's sibling/cache/fetch legs retired with the surface they tested. Asserting
        # the retirement (rather than deleting it) is what stops a re-introduced fallback root
        # from passing the rest of this module unnoticed.
        for gone in ("load_pin", "resolve_path", "resolve_from", "SIBLING_ROOTS", "WORKTREE",
                     "ROOT_ENVIRONMENT", "PinError", "Unresolved"):
            self.assertFalse(hasattr(authority, gone), _retargeted(gone))
        for name in ("resolve", "artifact_bytes", "document"):
            fn = getattr(authority, name)
            for forbidden in ("root", "cache", "fetch", "source"):
                with self.subTest(function=name, keyword=forbidden):
                    with self.assertRaises(TypeError):
                        fn("VERSION", **{forbidden: "somewhere/else"})
            # `auth=` is the only override, and it accepts a record, not a directory.
            self.assertEqual([p for p in inspect.signature(fn).parameters
                              if p != "relative" and p != "auth"], [], name)

    def test_the_reader_imports_no_process_or_network_surface(self):
        # `test_resolver_does_not_fetch_from_the_network_unprompted` could only check a defaulted
        # flag. In 6.0.0 there is no flag, so the claim is structural: the reader's own imports.
        tree = ast.parse(Path(authority.__file__).read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
        self.assertEqual(imported, {"__future__", "dataclasses", "hashlib", "json", "pathlib",
                                    "typing", "engineering"}, sorted(imported))
        for forbidden in ("subprocess", "socket", "urllib", "http", "requests", "os"):
            self.assertNotIn(forbidden, imported, forbidden)
        source = Path(authority.__file__).read_text(encoding="utf-8")
        self.assertNotIn("environ", source, "the reader consults the environment again")


class RecordShapeTests(unittest.TestCase):
    def setUp(self):
        self.record = authority.load()

    def test_pin_self_validates_as_a_not_authorized_candidate(self):
        self.assertEqual(self.record.commit, EXPECTED_SOURCE_COMMIT)
        self.assertEqual(self.record.tree, EXPECTED_SOURCE_TREE)
        self.assertEqual(self.record.repository, authority.UPSTREAM_REPOSITORY)
        self.assertEqual(self.record.status, EXPECTED_STATUS)
        self.assertEqual(self.record.release, EXPECTED_RELEASE)
        self.assertEqual(self.record.interface_format, EXPECTED_FORMAT)
        self.assertEqual(self.record.profile, EXPECTED_PROFILE)
        self.assertEqual(self.record.profile_version, EXPECTED_PROFILE_VERSION)
        self.assertEqual(len(self.record.files), EXPECTED_PINNED_PATHS)
        self.assertEqual(len(self.record.executed_paths), EXPECTED_EXECUTED_PATHS)
        self.assertEqual(len(self.record.documented_paths), EXPECTED_DOCUMENTED_PATHS)
        # `limits` are the ceilings `specification/core.md` section 2 declares; the 2.0.0-era
        # numbers were different, so inheriting them would describe a ceiling 6.0.0 does not state.
        self.assertEqual(self.record.limits, {"source_bytes": 1_048_576, "json_depth": 48,
                                             "json_nodes": 50_000}, self.record.limits)
        self.assertEqual(len(self.record.canonicalization_rules), 6,
                         self.record.canonicalization_rules)
        self.assertEqual(self.record.findings, (), self.record.findings)

    def test_the_record_states_no_authorization(self):
        # Direct successor of the 2.0.0 `candidate_version == "2.0.0"` /
        # `contract_format == "oaif/2.0.0"` assertions: the axes that carry the *disposition*.
        self.assertEqual(self.record.authorization, dict(authority.REQUIRED_AUTHORIZATION),
                         self.record.authorization)
        self.assertEqual(sorted(self.record.authorization),
                         ["consumer_cutover", "independent_review", "normative_admission",
                          "release_authorization", "rights_clearance", "upstream_status"])
        self.assertEqual(self.record.gate("consumer_cutover"), "NOT_AUTHORIZED")
        self.assertEqual(self.record.gate("un-invented-disposition"), "UNRECORDED")
        self.assertEqual(authority.authorization_findings(self.record.authorization), [])
        affirmative = [name for name, value in self.record.authorization.items()
                       if value in {"PASS", "AUTHORIZED", "APPROVED", "GRANTED", "LOCAL_PASS",
                                    "FROZEN", "CONTRACT_REVIEW_CANDIDATE"} and value !=
                       authority.REQUIRED_AUTHORIZATION[name]]
        self.assertEqual(affirmative, [], f"a candidate record must not report an authorized "
                                         f"disposition: {affirmative}")

    def test_artifact_paths_are_posix_and_unique(self):
        paths = sorted(RECORD["files"])
        self.assertEqual(len(paths), EXPECTED_PINNED_PATHS)
        self.assertEqual(paths, sorted(self.record.files), "the raw record and the reader disagree")
        self.assertEqual(len(paths), len(set(paths)))
        for path in paths:
            self.assertNotIn("\\", path, path)
            self.assertNotIn(":", path, path)
            self.assertNotIn("..", path.split("/"), path)
            self.assertFalse(path.startswith("/"), path)
            self.assertFalse(path.endswith("/"), path)
            self.assertTrue(path, path)
        # The two path lists the record publishes are rows of `files`, not free-floating claims.
        rows = set(paths)
        self.assertFalse(set(RECORD["executed_paths"]) - rows, "executed path with no files row")
        self.assertFalse(set(RECORD["documented_paths"]) - rows, "documented path with no files row")
        for row in RECORD["files"].values():
            self.assertEqual(len(row["sha256"]), 64, row)
            self.assertEqual(len(row["git_blob"]), 40, row)
            self.assertIsInstance(row["bytes"], int, row)

    def test_the_gates_are_verbatim_upstream_including_the_cutover_refusal(self):
        comparison = authority.gate_comparison()
        self.assertEqual(comparison["divergent"], [], comparison)
        self.assertEqual(comparison["upstream_status"], "CONTRACT_REVIEW_CANDIDATE")
        self.assertEqual(comparison["upstream_candidate_version"], UPSTREAM_CANDIDATE_VERSION,
                         "upstream's release-gates candidate_version is its own axis; it reads "
                         "5.0.0 at the 6.0.0 commit, and this guard refuses a vendored byte that "
                         "says otherwise -- it is not an assertion about ZARC's release")
        self.assertEqual(comparison["upstream_format"], "oaif.contract-release/1")
        self.assertEqual(comparison["record_status"], EXPECTED_STATUS)
        self.assertTrue(comparison["non_claims_present"], comparison)
        self.assertEqual(len(comparison["non_claims"]), 3, comparison["non_claims"])
        # Measured: the two records name disjoint dispositions (upstream states what the contract
        # release did, ZARC states what this build may act on), so "verbatim" in 6.0.0 means
        # "no shared name disagrees" plus "every ZARC disposition is a refusal".
        self.assertEqual(comparison["shared"], [])
        self.assertEqual(comparison["only_upstream"], ["binding_catalog_integrity",
                                                      "contract_conformance",
                                                      "design_baseline_freeze",
                                                      "requirements_traceability"])
        self.assertEqual(comparison["only_record"], sorted(authority.REQUIRED_AUTHORIZATION))
        for name in comparison["record"]:
            self.assertEqual(comparison["record"][name], authority.REQUIRED_AUTHORIZATION[name],
                             name)
        promoted = [name for name, value in comparison["upstream"].items()
                    if value in {"AUTHORIZED", "APPROVED", "GRANTED", "PASSED"}]
        self.assertEqual(promoted, [], f"upstream's own gates do not carry an authorization word: "
                                       f"{promoted}")
        self.assertEqual(sorted(comparison["upstream"]), sorted(comparison["only_upstream"]))

    def test_tampering_a_disposition_is_refused_as_drift(self):
        # 2.0.0 expected `load_pin` to raise on a promoted gate. The 6.0.0 reader must still
        # *report* a promoted gate rather than serve it, so the refusal moves to the record's own
        # findings channel -- asserted per tamper, with the untouched record as the control.
        self.assertEqual(authority.load().findings, ())
        cases = {
            "consumer_cutover=AUTHORIZED": (
                lambda r: r["authorization"].__setitem__("consumer_cutover", "AUTHORIZED"),
                "consumer_cutover"),
            "consumer_cutover=PARTIAL_CUTOVER_AUTHORIZED": (
                lambda r: r["authorization"].__setitem__("consumer_cutover",
                                                         "PARTIAL_CUTOVER_AUTHORIZED"),
                "consumer_cutover"),
            "invented runtime_qualification": (
                lambda r: r["authorization"].__setitem__("runtime_qualification", "AUTHORIZED"),
                "runtime_qualification"),
            "dropped consumer_cutover": (
                lambda r: r["authorization"].pop("consumer_cutover"), "consumer_cutover"),
        }
        for label, (mutator, named) in sorted(cases.items()):
            with self.subTest(tamper=label):
                findings = authority.load(_scratch_record(mutator)).findings
                self.assertTrue(findings, f"{label} produced no finding at all")
                self.assertIn(named, " ".join(findings), findings)
        # A promotion is a governance act, not an edit to the constant: the required state is
        # unchanged by the tampering above.
        self.assertEqual(authority.REQUIRED_AUTHORIZATION["consumer_cutover"], "NOT_AUTHORIZED")

    def test_a_foreign_edition_record_is_refused_rather_than_read(self):
        cases = {
            "release": lambda r: r.__setitem__("release", "2.0.0"),
            "format": lambda r: r.__setitem__("format", "oaif/2.0.0"),
            "profile": lambda r: r.__setitem__("profile", "oaif-canonical-json/0"),
            "profile_version": lambda r: r.__setitem__("profile_version", "2.0.0"),
            "repository": lambda r: r.__setitem__("source_repository", "someone-else/OAIF"),
            "commit": lambda r: r.__setitem__("source_commit", "not-hex"),
            "empty files": lambda r: r.__setitem__("files", {}),
            "bad digest width": lambda r: r["files"]["VERSION"].__setitem__("sha256", "ZZ"),
            "escaping path": lambda r: r["files"].__setitem__(
                "../evil.json", dict(RECORD["files"]["VERSION"])),
            "absolute path": lambda r: r["files"].__setitem__(
                "C:/evil.json", dict(RECORD["files"]["VERSION"])),
        }
        for label, mutator in sorted(cases.items()):
            with self.subTest(tamper=label):
                with self.assertRaises(authority.RecordError):
                    authority.load(_scratch_record(mutator))
        with tempfile.TemporaryDirectory() as work:
            broken = Path(work) / "authority.json"
            broken.write_text('{"files": ', encoding="utf-8")
            with self.assertRaises(authority.AuthorityError):
                authority.load(broken)
            with self.assertRaises(authority.AuthorityError):
                authority.load(Path(work) / "absent.json")

    def test_an_unknown_artifact_is_refused_rather_than_read(self):
        for relative in ("schemas/not-pinned.json", "contract/VERSION", "VERSION/../VERSION",
                         "governance/release-gates.json.bak"):
            with self.subTest(path=relative):
                with self.assertRaises(authority.UnknownArtifact):
                    authority.resolve(relative)
                with self.assertRaises(authority.UnknownArtifact):
                    authority.document(relative)
        # The pinned name is readable; the unpinned neighbour of the same directory is not.
        self.assertEqual(authority.resolve("VERSION").size, RECORD["files"]["VERSION"]["bytes"])


class GoldenVectorTests(unittest.TestCase):
    def setUp(self):
        self.record = authority.load()

    def test_every_executed_artifact_digest_matches_the_pinned_record(self):
        checked = 0
        for relative in self.record.executed_paths:
            row = self.record.row(relative)
            with self.subTest(path=relative):
                resolved = authority.resolve(relative)
                self.assertEqual(hashlib.sha256(authority.artifact_bytes(relative)).hexdigest(),
                                 row.sha256, relative)
                self.assertEqual(resolved.sha256, row.sha256, relative)
                self.assertEqual(resolved.size, row.size, relative)
                self.assertEqual(resolved.path, CONTRACT / relative, relative)
                checked += 1
        self.assertEqual(checked, EXPECTED_EXECUTED_PATHS, checked)

    def test_the_whole_corpus_verifies_across_both_roots(self):
        report = authority.verify_corpus()
        self.assertEqual(report["status"], "PASS", report["unresolved"])
        self.assertEqual(report["counts"], {"pinned": EXPECTED_PINNED_PATHS,
                                           "verified": EXPECTED_PINNED_PATHS,
                                           "executed": EXPECTED_EXECUTED_PATHS,
                                           "documented": EXPECTED_DOCUMENTED_PATHS,
                                           "not_shipped": 0, "unresolved": 0}, report["counts"])
        self.assertEqual(report["unresolved"], [])
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["release"], EXPECTED_RELEASE)
        self.assertEqual(report["interface_format"], EXPECTED_FORMAT)
        self.assertEqual(report["profile"], {"id": EXPECTED_PROFILE,
                                            "version": EXPECTED_PROFILE_VERSION})
        self.assertEqual(report["limits"], self.record.limits)
        self.assertEqual(report["source"], {"repository": self.record.repository,
                                           "commit": EXPECTED_SOURCE_COMMIT,
                                           "tree": EXPECTED_SOURCE_TREE})
        self.assertEqual(Path(report["roots"]["contract"]).resolve(), CONTRACT.resolve())
        self.assertTrue(report["roots"]["docs_mirror_present"], report["roots"])
        # Executed bytes resolve under `contract/`; prose under the mirror. The two roots are
        # reported per path so a reader sees which one was hashed, and the shared path is executed.
        states = report["paths"]
        self.assertEqual({states[rel]["root"] for rel in self.record.executed_paths},
                         {"contract"}, "an executed path verified outside the payload root")
        prose = sorted(rel for rel in self.record.documented_paths
                       if rel not in set(self.record.executed_paths))
        self.assertEqual(len(prose), EXPECTED_DOCUMENTED_PATHS - len(SHARED_ROOT_PATHS), prose)
        self.assertEqual({states[rel]["root"] for rel in prose}, {"docs-mirror"}, prose)
        self.assertTrue(all(states[rel]["state"] == authority.RESOLVED for rel in states))
        # The report's rows are the same digests the record holds. `corpus_digests` is the reader's
        # own aggregator and needs a `path` key, so the rows are labelled here rather than assumed.
        digests = authority.corpus_digests([dict(row, path=rel) for rel, row in states.items()])
        self.assertEqual(len(digests), EXPECTED_PINNED_PATHS, len(digests))
        self.assertEqual(digests, {rel: self.record.row(rel).sha256 for rel in self.record.files})

    def test_vendored_bytes_hash_to_the_pinned_git_blob_ids(self):
        # Successor to `test_git_object_db_holds_the_same_bytes_as_the_source_tree`, which needed a
        # sibling OAIF clone and skipped (or died) wherever the clone was absent. A git blob id is
        # sha1("blob <len>\\0" + bytes), computable here: so the vendored bytes are checked against
        # the object id the record recorded at `source_tree`, with no checkout involved.
        checked = 0
        for relative in self.record.executed_paths:
            row = self.record.row(relative)
            with self.subTest(path=relative):
                data = authority.artifact_bytes(relative)
                self.assertEqual(hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(),
                                 row.git_blob, relative)
                checked += 1
        self.assertEqual(checked, EXPECTED_EXECUTED_PATHS, checked)
        # The record's own release census: 162 paths / 958,898 bytes in the whole upstream release
        # tree (unchanged by this build vendoring 7 more of them), against the 145 paths pinned here.
        # A silent narrowing of the vendored
        # subset changes this line, which is the point of keeping it next to the blob census.
        self.assertEqual(RECORD["release_census"], RELEASE_CENSUS, RECORD["release_census"])

    def test_the_record_and_the_vectors_declare_the_same_source_digests(self):
        # Six published vectors read a *payload* file (`input.mode == "tracked_file"`) and declare
        # its `source_sha256`/`source_octets`. Those are upstream's digests of ZARC's own vendored
        # bytes, so they have to equal the `authority.json` row and the recomputed hash -- three
        # independent statements of one fact. This is the exact shape of the retired
        # `pin.contract_digests` (13 entries) leg, which compared ZARC's digest of a checkout.
        checked = []
        for relative in self.vector_paths():
            vector = authority.document(relative)
            source = vector["input"]
            if source["mode"] != "tracked_file":
                continue
            with self.subTest(vector=vector["vector"]):
                row = self.record.row(source["path"])
                data = authority.artifact_bytes(source["path"])
                self.assertEqual(source["source_sha256"], row.sha256, source["path"])
                self.assertEqual(source["source_octets"], row.size, source["path"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), source["source_sha256"],
                                 source["path"])
                self.assertEqual(digest(load_document(data, source["path"])),
                                 vector["expected"]["sha256"], source["path"])
                checked.append((vector["reader"], Path(source["path"]).suffix))
        self.assertEqual(len(checked), TRACKED_SOURCE_VECTORS, checked)
        self.assertEqual(checked.count(("strict-json", ".json")), 4, checked)
        self.assertEqual(checked.count(("restricted-yaml", ".yaml")), 2, checked)

    @staticmethod
    def vector_paths():
        return sorted(rel for rel in authority.load().executed_paths
                      if rel.startswith("conformance/vectors/"))

    def test_the_upstream_manifest_and_the_record_pin_the_same_corpus(self):
        manifest = authority.document("conformance/manifest.json")
        self.assertEqual(manifest["counts"], {"accept": PUBLISHED_ACCEPTS,
                                             "refuse": PUBLISHED_REFUSES,
                                             "total": PUBLISHED_VECTORS}, manifest["counts"])
        self.assertEqual(len(manifest["vectors"]), PUBLISHED_VECTORS)
        self.assertEqual(manifest["profile"], EXPECTED_PROFILE)
        self.assertEqual(manifest["profile_version"], EXPECTED_PROFILE_VERSION)
        self.assertEqual(manifest["normalization_rules"],
                        list(self.record.canonicalization_rules), manifest["normalization_rules"])
        # Upstream's own per-vector digest, ZARC's record row, and the recomputed hash are one
        # value -- the differential that the retired `pin.contract_digests` leg used to need a
        # checkout for. A manifest that stopped matching the record is a different corpus.
        matched = 0
        for entry in manifest["vectors"]:
            relative = "conformance/" + entry["path"]
            with self.subTest(vector=entry["vector"]):
                row = self.record.row(relative)
                data = authority.artifact_bytes(relative)
                self.assertEqual(entry["sha256"], row.sha256, relative)
                self.assertEqual(entry["octets"], row.size, relative)
                self.assertEqual(entry["octets"], len(data), relative)
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"], relative)
                matched += 1
        self.assertEqual(matched, PUBLISHED_VECTORS, matched)

    def test_the_canonicaliser_reproduces_every_published_canonical_document(self):
        # Successor to `test_independent_implementation_reproduces_every_upstream_semantic_digest`
        # and `test_agrees_with_the_upstream_module_on_the_same_bytes`. The 36 files are enumerated
        # from the payload rather than trusted from a constant: the census is the manifest plus its
        # vectors, i.e. upstream's own canonical-bytes-with-one-LF artefacts.
        candidates = sorted(rel for rel in self.record.executed_paths if rel.endswith(".json"))
        reproduces = []
        for relative in candidates:
            with self.subTest(path=relative):
                shipped = authority.artifact_bytes(relative)
                try:
                    produced = canonical_file(authority.document(relative))
                except InvalidContract as exc:
                    if relative in CARRIER_ROUTE_REFUSALS:
                        # A carrier whose numeric bounds are JSON numbers has no canonical form by
                        # construction, so no digest is claimed for it: its integrity rests on the
                        # `artifact_bytes` hash above, and its readability on the carrier route.
                        self.assertIn("non-integer or non-finite numeric token", str(exc), exc)
                        with self.assertRaises(InvalidContract):
                            canonical_file(authority.schema_carrier(relative))
                        continue
                    if relative in PAYLOAD_ROUTE_REFUSALS:
                        # Same discipline for the two payload-route examples: readable under the
                        # LANGUAGE.md float law, but the profile itself refuses their float tokens,
                        # so they join neither the canonical census nor a quiet skip.
                        self.assertIn("non-integer or non-finite numeric token", str(exc), exc)
                        with self.assertRaises(InvalidContract):
                            canonical_file(authority.edition6_payload_document(relative))
                        continue
                    # Measured: only the array-top-level case corpora are refused this way, and the
                    # refusal names the declared dialect rule rather than crashing opaquely.
                    self.assertIn(relative, ARRAY_TOP_LEVEL_DOCUMENTS, relative)
                    self.assertIn("top-level document must be an object", str(exc), exc)
                    continue
                if produced == shipped:
                    reproduces.append(relative)
                    self.assertTrue(shipped.endswith(b"\n"), relative)
                    self.assertFalse(shipped.endswith(b"\n\n"), relative)
                    self.assertEqual(digest(authority.document(relative)),
                                     hashlib.sha256(shipped[:-1]).hexdigest(), relative)
        self.assertEqual(len(reproduces), CANONICAL_ROUND_TRIP_FILES, reproduces)
        self.assertEqual(sorted(reproduces),
                         sorted(["conformance/manifest.json"] +
                                [f"conformance/vectors/{name}.json" for name in
                                 (f"OAIF-CAN-{i:03d}" for i in range(1, 23))] +
                                [f"conformance/vectors/{name}.json" for name in
                                 (f"OAIF-REF-{i:03d}" for i in range(1, 14))]),
                         "the canonical-bytes census moved off the published corpus")

    def test_only_the_declared_read_route_carries_pinned_bytes(self):
        # `authority.document` is the single entrance for upstream bytes, and it is the route that
        # applies the ceilings `specification/core.md` section 2 declares -- measured against the
        # record's own `limits` rather than asserted in prose.
        self.assertEqual(Path(inspect.getsourcefile(load_document)).name, "canonical.py")
        relative = "governance/release-gates.json"
        self.assertEqual(authority.document(relative),
                         load_document(authority.artifact_bytes(relative), relative))
        with self.assertRaises(InvalidContract):
            load_document(authority.artifact_bytes(relative), "release-gates.txt")
        oversized = b'{"a": "' + b"x" * self.record.limits["source_bytes"] + b'"}'
        with self.assertRaises(InvalidContract):
            load_document(oversized, "oversize.json")
        depth = self.record.limits["json_depth"] + 2
        with self.assertRaises(InvalidContract):
            load_document(b"[" * depth + b"]" * depth, "deep.json")
        with self.assertRaises(InvalidContract):
            load_document(b'{"a": 1e3}', "float.json")
        with self.assertRaises(InvalidContract):
            load_document(b'{"a": 1, "a": 2}', "duplicate.json")


class PublishedVectorParityTests(unittest.TestCase):
    """The ordering and encoding claims the upstream-module legs used to make, now published.

    Each vector carries `expected.canonical_hex`, `canonical_text`, `octets` and `sha256`, so the
    comparison is against upstream's own declared answer for a named input -- not against a second
    call into ZARC, which would be agreement by construction.
    """

    def _vector(self, name: str) -> dict:
        return authority.document(f"conformance/vectors/{name}.json")

    def _read(self, vector: dict):
        """The vector's own source, read through the reader the vector names.

        `tracked_file` sources go through `load_document`, the same route the pinned payload uses,
        so the example corpus is exercised by extension dispatch rather than by a hand-picked call.
        """
        source = vector["input"]
        mode = source["mode"]
        if mode == "tracked_file":
            return load_document(authority.artifact_bytes(source["path"]), source["path"])
        text = source["text"] if mode == "inline_text" else \
            bytes.fromhex(source["hex"]).decode("utf-8")
        if vector["reader"] == "restricted-yaml":
            return parse_yaml(text)
        self.assertEqual(vector["reader"], "strict-json", vector["vector"])
        return parse_json(text)

    def test_every_published_accept_vector_reproduces_its_declared_answer(self):
        # Successor to `test_independent_implementation_reproduces_every_upstream_semantic_digest`:
        # upstream declares the digest, ZARC's reader produces it. Driven straight at the reader
        # rather than through `conformance.run_corpus`, so a change in the runner's wiring cannot
        # mask a change in the canonicaliser -- and each field is checked separately.
        checked = 0
        for relative in self.vector_paths():
            vector = authority.document(relative)
            if vector["outcome"] != "ACCEPT":
                continue
            with self.subTest(vector=vector["vector"]):
                produced = canonical(self._read(vector))
                self.assertEqual(produced.hex(), vector["expected"]["canonical_hex"],
                                 vector["title"])
                self.assertEqual(produced.decode("utf-8"), vector["expected"]["canonical_text"],
                                 vector["title"])
                self.assertEqual(len(produced), vector["expected"]["octets"], vector["title"])
                self.assertEqual(digest(self._read(vector)), vector["expected"]["sha256"],
                                 vector["title"])
                self.assertEqual(tuple(vector["normalization_rules"]),
                                 tuple(authority.load().canonicalization_rules), vector["vector"])
                checked += 1
        self.assertEqual(checked, PUBLISHED_ACCEPTS, checked)

    def test_key_ordering_matches_the_published_vectors(self):
        # `OAIF-CAN-002` (digits, uppercase, low line, lowercase, tilde) and `OAIF-CAN-004`
        # ("café", "bü", "中文", "É") are upstream's own answer on code-point key order, which the
        # retired leg proved by importing `oaif.contract` from a sibling checkout.
        for name in ORDERING_VECTORS:
            vector = self._vector(name)
            with self.subTest(vector=name):
                self.assertEqual(vector["outcome"], "ACCEPT", vector["title"])
                parsed = self._read(vector)
                produced = canonical(parsed)
                self.assertEqual(produced.decode("utf-8"), vector["expected"]["canonical_text"],
                                 vector["title"])
                self.assertEqual(produced.hex(), vector["expected"]["canonical_hex"],
                                 vector["title"])
                self.assertEqual(len(produced), vector["expected"]["octets"], vector["title"])
                self.assertEqual(digest(parsed), vector["expected"]["sha256"], vector["title"])
        # The published key order is the assertion, stated independently of the vector's own text:
        # sorted by code point, not by any locale or by insertion.
        ordered = self._vector("OAIF-CAN-004")
        keys = list(json.loads(canonical(self._read(ordered)).decode("utf-8")))
        # Measured from the vector's own source keys, sorted by code point: U+0062, U+0063, U+00C9,
        # U+4E2D. Written out here so a locale-aware or insertion-order sort fails visibly.
        self.assertEqual(keys, sorted(["bü", "café", "É", "中文"]),
                         f"published code-point order not reproduced: {keys}")
        self.assertEqual(keys, json.loads(ordered["expected"]["canonical_text"],
                                         object_pairs_hook=lambda pairs: [k for k, _ in pairs]),
                         "the published text and the recomputed order disagree")

    def test_escape_forms_and_astral_keys_match_the_published_vectors(self):
        for name in ENCODING_VECTORS:
            vector = self._vector(name)
            with self.subTest(vector=name):
                self.assertEqual(vector["outcome"], "ACCEPT", vector["title"])
                self.assertIn("raw", vector["title"].lower(), vector["title"])
                produced = canonical(self._read(vector))
                self.assertEqual(produced.hex(), vector["expected"]["canonical_hex"],
                                 vector["title"])
                self.assertEqual(digest(self._read(vector)), vector["expected"]["sha256"],
                                 vector["title"])
        # `OAIF-CAN-013` is the successor of `test_astral_key_ordering_matches_upstream` (which
        # imported the upstream module): the escaped surrogate pair must come out as raw UTF-8
        # `f0 9f 98 80`, not as an escape, and behind the ASCII keys `A` and `e`.
        astral = canonical(self._read(self._vector("OAIF-CAN-013")))
        self.assertEqual(astral, b'{"A":"A","e":"\xc3\xa9","g":"\xf0\x9f\x98\x80"}', astral)

    def test_every_published_vector_is_scored_against_its_own_declared_outcome(self):
        vectors = [authority.document(rel) for rel in self.vector_paths()]
        self.assertEqual(len(vectors), PUBLISHED_VECTORS)
        self.assertEqual(sum(1 for v in vectors if v["outcome"] == "ACCEPT"), PUBLISHED_ACCEPTS)
        self.assertEqual(sum(1 for v in vectors if v["outcome"] == "REFUSE"), PUBLISHED_REFUSES)
        self.assertEqual({v["reader"] for v in vectors}, {"strict-json", "restricted-yaml"})
        self.assertEqual({v["profile"] for v in vectors}, {EXPECTED_PROFILE})
        self.assertEqual({tuple(v["normalization_rules"]) for v in vectors},
                        {tuple(authority.load().canonicalization_rules)})
        self.assertEqual({v["input"]["mode"] for v in vectors},
                         {"inline_hex", "inline_text", "tracked_file"})
        self.assertEqual(sum(1 for v in vectors if v["input"]["mode"] == "tracked_file"),
                         TRACKED_SOURCE_VECTORS)
        self.assertEqual(sorted(v["vector"] for v in vectors if v["reader"] == "restricted-yaml"),
                         ["OAIF-CAN-021", "OAIF-CAN-022"], "the YAML leg of the published corpus")

    @staticmethod
    def vector_paths():
        return sorted(rel for rel in authority.load().executed_paths
                      if rel.startswith("conformance/vectors/"))

    def test_a_tampered_expectation_stops_matching_the_implementation(self):
        # Non-vacuity control for the legs above: if the comparison were dead, a rewritten
        # expectation would still pass. It must not.
        vector = self._vector("OAIF-CAN-002")
        forged = json.loads(json.dumps(vector))
        forged["expected"]["canonical_hex"] = hashlib.sha256(b"other").hexdigest()
        forged["expected"]["sha256"] = "0" * 64
        forged["expected"]["octets"] = 999_999
        produced = canonical(self._read(vector))
        self.assertNotEqual(produced.hex(), forged["expected"]["canonical_hex"])
        self.assertNotEqual(digest(self._read(vector)), forged["expected"]["sha256"])
        self.assertNotEqual(len(produced), forged["expected"]["octets"])
        self.assertEqual(self._vector("OAIF-CAN-002"), vector, "the payload itself moved")


class StructuralNumberTests(unittest.TestCase):
    def test_non_integer_structural_number_is_refused(self):
        for value in (1.5, 0.1, -2.75, float("inf"), float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(InvalidContract):
                    digest({"n": value})

    def test_yaml_decimal_and_exponent_tokens_are_refused(self):
        for source in (b"n: 1.5\n", b"n: 1e3\n", b"n: -0.25\n", b"n: .5\n", b"n: +5\n", b"n: 007\n"):
            with self.subTest(source=source):
                with self.assertRaises(InvalidContract):
                    parse_yaml(source)

    def test_ambiguous_yaml_scalars_stay_strings_exactly_as_upstream_does(self):
        # PyYAML 1.1 would coerce these to ints/bools; the restricted subset must not.
        for source, expected in ((b"n: 1_000\n", "1_000"), (b"n: 0x10\n", "0x10"),
                                 (b"n: 0o17\n", "0o17"), (b"n: yes\n", "yes"),
                                 (b"n: 'null'\n", "null")):
            with self.subTest(source=source):
                self.assertEqual(parse_yaml(source), {"n": expected})

    def test_integers_are_accepted_and_distinguishable(self):
        # "Accepted" needs its own assertion. Comparing digest({"n": 0}) with a second call of the
        # same pure function on the same literal is true for every possible implementation, so the
        # claim was carried only by the two NotEqual lines below. The constant is the digest
        # measured for that document, not a value re-derived inside this test.
        self.assertEqual(digest({"n": 0}),
                         "f3013f933b9fb80ab6d995e7ad9da36f683837ba1d81e950c943d40111eac2f0")
        self.assertNotEqual(digest({"n": -5}), digest({"n": 5}))
        self.assertNotEqual(digest({"n": 1}), digest({"n": True}))
        # An integer and the string that spells it are different documents; collapsing them is the
        # failure mode this method is named for.
        self.assertNotEqual(digest({"n": 0}), digest({"n": "0"}))


class UnicodeTests(unittest.TestCase):
    def test_lone_surrogate_is_refused(self):
        for value in ("\ud800", "abc\udfff"):
            with self.subTest(value=repr(value)):
                with self.assertRaises(InvalidContract):
                    digest({"s": value})
        with self.assertRaises(InvalidContract):
            digest({"\ud800": 1})

    def test_astral_plane_characters_are_encoded_not_refused(self):
        self.assertEqual(len(digest({"s": "\U0001F600"})), 64)

    def test_keys_are_emitted_in_unicode_code_point_order(self):
        # Same key set in any insertion order must canonicalize identically, and the
        # emitted order must be code-point (Z, a, a-acute, a-diaeresis, astral).
        produced = canonical({"é": 3, "😀": 6, "a": 2, "ä": 4, "Z": 1})
        self.assertEqual(produced, b'{"Z":1,"a":2,"\xc3\xa4":4,"\xc3\xa9":3,"\xf0\x9f\x98\x80":6}')
        self.assertEqual(canonical({"Z": 1, "a": 2, "é": 3}), canonical({"é": 3, "a": 2, "Z": 1}))


class OrderingTests(unittest.TestCase):
    def test_digest_is_invariant_to_object_key_order(self):
        self.assertEqual(digest({"x": 1, "y": {"p": 1, "q": 2}}),
                         digest({"y": {"q": 2, "p": 1}, "x": 1}))

    def test_digest_is_sensitive_to_array_order(self):
        self.assertNotEqual(digest({"l": [1, 2]}), digest({"l": [2, 1]}))

    def test_nested_empty_containers_are_distinguishable(self):
        self.assertNotEqual(digest({"a": {}}), digest({"a": []}))


class FileTerminatorTests(unittest.TestCase):
    def test_canonical_file_bytes_end_with_exactly_one_lf(self):
        produced = canonical_file({"a": 1})
        self.assertTrue(produced.endswith(b"\n"), produced)
        self.assertFalse(produced.endswith(b"\n\n"), produced)

    def test_digest_covers_the_canonical_bytes_without_the_trailing_lf(self):
        self.assertEqual(digest({"a": 1}), hashlib.sha256(canonical({"a": 1})).hexdigest())
        self.assertNotEqual(canonical_file({"a": 1}), canonical({"a": 1}))

    def test_missing_versus_single_trailing_lf_parse_identically(self):
        self.assertEqual(digest(parse_yaml(b"a: 1")), digest(parse_yaml(b"a: 1\n")))

    def test_the_pinned_corpus_follows_the_declared_file_delimiter(self):
        # `digest-input-has-no-trailing-newline` is one of the six pinned rules, and the manifest
        # states the shipped form as "canonical document plus a single trailing LF". Measured on
        # the shipped form as "canonical document plus a single trailing LF". Measured over the
        # executed corpus the record pins, not on a hand-built example: 118 executed paths, of which
        # 95 are `.json`. (The 36-file figure in CANONICAL_ROUND_TRIP_FILES is the narrower
        # manifest-plus-vectors census used by the round-trip leg, not this walk.) The guard is
        # here because emptying `executed_paths` inside `authority.load` left this leg printing
        # `Ran 1 test ... OK` with no assertion executed at all.
        json_paths = [relative for relative in authority.load().executed_paths
                      if relative.endswith(".json")]
        self.assertGreater(len(json_paths), 1,
                           "the pinned authority record carries no .json artefact, so the "
                           "delimiter rule below would be certified over nothing")
        for relative in json_paths:
            with self.subTest(path=relative):
                data = authority.artifact_bytes(relative)
                self.assertFalse(data.endswith(b"\n\n"), relative)


class RestrictedYamlTests(unittest.TestCase):
    def test_structure_outside_the_subset_is_refused_not_guessed(self):
        cases = {
            "tab indentation": b"a:\n\tb: 1\n",
            "anchor": b"a: &x 1\n",
            "alias": b"a: *x\n",
            "tag": b"a: !!str 1\n",
            "unterminated_quote": b'a: "oops\n',
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(InvalidContract):
                    parse_yaml(source)

    def test_empty_quoted_scalars_are_complete_not_unterminated(self):
        # plain_scalar's refusal advises "use null or quoted empty string", so a
        # quoted empty string must parse in block position exactly as `{a: ""}`
        # already does in the flow reader.
        self.assertEqual(parse_yaml(b'key: ""\n'), {"key": ""})
        self.assertEqual(parse_yaml(b"key: ''\n"), {"key": ""})
        self.assertEqual(parse_yaml(b'- ""\n'), [""])
        self.assertEqual(parse_yaml(b"- ''\n"), [""])
        for refused in (b'key: "oops\n', b'key: ""x\n', b"key: ''x\n"):
            with self.subTest(source=refused):
                with self.assertRaises(InvalidContract):
                    parse_yaml(refused)

    def test_pinned_documents_all_parse_through_the_declared_route(self):
        # Was `test_pinned_examples_all_parse` over `pin.contract_digests` (13 files). The 6.0.0
        # corpus is 145 pinned paths, of which 109 executed ones are `.json`/`.yaml` documents; the
        # array-topped ones are refused as case lists, the one float-bounded carrier is refused
        # as an instance, and the two float-bearing edition-6 examples are refused by the
        # instance-document rule and read on the payload route, so the leg counts all four
        # outcomes instead of only the pass.
        record = authority.load()
        parsed = 0
        refused = []
        carriers = []
        payloads = []
        for relative in record.executed_paths:
            if not relative.endswith((".json", ".yaml", ".yml")):
                continue
            with self.subTest(path=relative):
                try:
                    document = authority.document(relative)
                except InvalidContract as exc:
                    if relative in CARRIER_ROUTE_REFUSALS:
                        self.assertIn("non-integer or non-finite numeric token", str(exc), exc)
                        carriers.append(relative)
                        continue
                    if relative in PAYLOAD_ROUTE_REFUSALS:
                        self.assertIn("non-integer or non-finite numeric token", str(exc), exc)
                        payloads.append(relative)
                        continue
                    self.assertIn("top-level document must be an object", str(exc), exc)
                    refused.append(relative)
                    continue
                self.assertIsInstance(document, dict, relative)
                parsed += 1
        self.assertEqual(parsed, DOCUMENTS_PARSING, parsed)
        self.assertEqual(sorted(refused), sorted(ARRAY_TOP_LEVEL_DOCUMENTS), refused)
        self.assertEqual(sorted(carriers), sorted(CARRIER_ROUTE_REFUSALS), carriers)
        self.assertEqual(sorted(payloads), sorted(PAYLOAD_ROUTE_REFUSALS), payloads)
        # The example set the corpus names is derived from the vendored case list, and it is
        # pinned here as a measured census: the seven files, the two refusals as its float subset,
        # and every name resolved inside `executed_paths` (the derivation refuses otherwise).
        self.assertEqual(sorted(authority.edition6_case_examples()), sorted(EDITION6_EXAMPLES))
        self.assertEqual(sorted(set(PAYLOAD_ROUTE_REFUSALS)
                                & set(authority.edition6_case_examples())),
                         sorted(PAYLOAD_ROUTE_REFUSALS), PAYLOAD_ROUTE_REFUSALS)
        # The admission is real reading, not a skip: the carrier parses under every ceiling, and its
        # tree still cannot be canonicalised, which is what keeps the instance-document ban on
        # numeric tokens meaningful for everything that is not a declared carrier.
        for relative in carriers:
            with self.subTest(carrier=relative):
                self.assertIsInstance(authority.schema_carrier(relative), dict, relative)
                with self.assertRaises(InvalidContract):
                    canonical(authority.schema_carrier(relative))
        # Same discipline for the payload examples: the route reads them, the tree is a document,
        # and the profile still refuses their float payloads -- the admission moves the read
        # dialect only, never the canonical form. The gate is also narrow: a path the case list
        # does not name cannot use the route.
        for relative in payloads:
            with self.subTest(payload=relative):
                value = authority.edition6_payload_document(relative)
                self.assertIsInstance(value, dict, relative)
                with self.assertRaises(InvalidContract):
                    canonical(value)
        with self.assertRaises(authority.AuthorityError):
            authority.edition6_payload_document("edition6/bundle.schema.json")

    def test_the_pinned_yaml_corpus_is_the_example_tree(self):
        # Measured: 14 executed `.yaml` paths, all under `examples/`, none of which are byte-exact
        # canonical output (YAML source is not canonical JSON), and 2 published vectors that read a
        # tracked YAML source. Pinning the census is what makes a fifth YAML vector or a YAML file
        # outside `examples/` a diff here instead of an untested extra.
        record = authority.load()
        yaml_files = sorted(rel for rel in record.executed_paths if rel.endswith((".yaml", ".yml")))
        self.assertEqual(len(yaml_files), YAML_PAYLOAD_FILES, yaml_files)
        self.assertEqual({str(Path(rel).parent) for rel in yaml_files}, {"examples"}, yaml_files)
        self.assertEqual(len([rel for rel in record.executed_paths if rel.endswith(".json")]),
                         JSON_PAYLOAD_FILES, JSON_PAYLOAD_FILES)
        non_canonical = [rel for rel in yaml_files
                         if canonical_file(authority.document(rel)) != authority.artifact_bytes(rel)]
        self.assertEqual(len(non_canonical), YAML_PAYLOAD_FILES,
                         "a YAML example started shipping as byte-exact canonical JSON")
        readers = [authority.document(rel)["reader"] for rel in self.vector_paths()]
        self.assertEqual(readers.count("restricted-yaml"), 2, readers)

    @staticmethod
    def vector_paths():
        return sorted(rel for rel in authority.load().executed_paths
                      if rel.startswith("conformance/vectors/"))


class ConstTypeDiscriminationTests(unittest.TestCase):
    def test_boolean_never_satisfies_an_integer_const_or_enum(self):
        # draft 2020-12 treats booleans and numbers as type-distinct, so Python's
        # `True == 1` must not leak into const/enum comparison.
        self.assertTrue(validate(True, {"const": 1}))
        self.assertTrue(validate(1, {"const": True}))
        self.assertTrue(validate(True, {"enum": [1, 2]}))
        self.assertFalse(validate(1, {"const": 1}))
        self.assertFalse(validate(True, {"const": True}))
        self.assertFalse(validate(False, {"enum": [False, 0]}))
        self.assertFalse(validate("x", {"const": "x"}))
        self.assertFalse(validate("1", {"enum": [1, "1"]}))


class SchemaCarrierTests(unittest.TestCase):
    """The carrier route: the smallest admission that resolves the collision, and nothing more.

    Upstream's #508 tightened `edition6/bundle.schema.json` by writing its IEEE-754 bounds as JSON
    numbers. `specification/core.md` section 2 forbids that token in an authored *declaration*, and
    upstream applies no such rule to its own schema -- its CI compiles the file with
    `Draft202012Validator`. Two readers therefore cannot share one entrance. These tests hold the
    exemption to its description: derived from the record, reachable only for a pinned
    `.schema.json` path, with every ceiling intact and no canonical digest claimed for a carrier.
    """

    def setUp(self):
        self.record = authority.load()
        self.carriers = authority.schema_carriers(auth=self.record)

    def test_the_carrier_set_is_derived_from_the_record(self):
        self.assertEqual(list(self.carriers),
                         sorted(p for p in self.record.executed_paths
                                if p.endswith(".schema.json")))
        self.assertTrue(self.carriers, "a corpus with no carrier cannot need this route")
        for relative in self.carriers:
            self.assertTrue(relative.endswith(".schema.json"), relative)
        self.assertEqual(len(self.carriers), 19, self.carriers)

    def test_every_carrier_resolves_and_no_non_carrier_does(self):
        for relative in self.carriers:
            with self.subTest(carrier=relative):
                self.assertIsInstance(authority.schema_carrier(relative, auth=self.record),
                                      dict, relative)
        for relative, why in (("governance/release-gates.json", "not a .schema.json name"),
                              ("schemas/nonexistent.schema.json", "not a pinned path"),
                              ("edition6/bundle.schema.yaml", "wrong extension")):
            with self.subTest(path=relative, reason=why):
                self.assertNotIn(relative, self.carriers, why)
                with self.assertRaises(AuthorityError):
                    authority.schema_carrier(relative, auth=self.record)

    def test_the_carrier_route_keeps_every_instance_document_ceiling(self):
        # Exactly one rule is relaxed -- a finite float may reach the tree. Every other refusal the
        # declared read dialect makes still applies to carrier bytes.
        limits = self.record.limits
        cases = [
            ("duplicate key", b'{"a": 1.5, "a": 2.5}'),
            ("non-finite NaN literal", b'{"a": NaN}'),
            ("non-finite Infinity literal", b'{"a": Infinity}'),
            ("oversized source", b'{"a": "' + b"x" * limits["source_bytes"] + b'"}'),
            ("too deep", b"[" * (limits["json_depth"] + 2) + b"]" * (limits["json_depth"] + 2)),
            ("integer out of range", b'{"a": ' + b"9" * 400 + b"}"),
            ("not valid UTF-8", b'{"a": "\xff"}'),
            ("array at the top level", b"[1.5]"),
            ("not a .json name", b'{"a": 1.5}'),
        ]
        for why, payload in cases:
            with self.subTest(case=why):
                name = "carrier.txt" if why == "not a .json name" else "carrier.schema.json"
                with self.assertRaises(InvalidContract):
                    load_schema_carrier(payload, name)
        # The one relaxation is finite floats, and `check_tree` still refuses a non-finite one that
        # reached the tree by another route -- while the instance-document route refuses it unread.
        self.assertEqual(load_schema_carrier(b'{"a": 1.5}', "carrier.schema.json"), {"a": 1.5})
        with self.assertRaises(InvalidContract):
            check_tree({"a": float("inf")}, carrier=True)

    def test_a_carrier_with_a_float_bound_never_canonicalises(self):
        tree = authority.schema_carrier(CARRIER_ROUTE_REFUSALS[0], auth=self.record)
        with self.assertRaises(InvalidContract):
            canonical(tree)
        with self.assertRaises(InvalidContract):
            check_tree(tree)

    def test_a_float_bounded_non_carrier_is_still_refused_as_a_document(self):
        # The admission must not become a way to read an instance document loosely: the same token
        # in a pinned path that is not a carrier still refuses, on both routes.
        relative = "governance/release-gates.json"
        payload = json.dumps({"floatBound": -1.7976931348623157e+308}).encode("utf-8")
        self.assertNotIn(relative, self.carriers)
        with self.assertRaises(InvalidContract):
            load_document(payload, relative)
        with self.assertRaises(AuthorityError):
            authority.schema_carrier(relative, auth=self.record)


class AuthorityBoundaryTests(unittest.TestCase):
    """The record refuses tampering; these legs prove which tamper trips which refusal."""

    def setUp(self):
        self.record = authority.load()

    def _corrupt_copy(self, relative: str, payload: bytes) -> Path:
        """A private copy of the payload with one named file replaced, for root-patch legs."""
        work = Path(tempfile.mkdtemp(prefix="zarc-oaif6-corpus-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        shutil.copytree(CONTRACT, work / "contract")
        (work / "contract" / relative).write_bytes(payload)
        return work / "contract"

    def test_digest_mismatch_raises_rather_than_returning_unverified_bytes(self):
        victim = "VERSION"
        falsified = _scratch_record(
            lambda r: r["files"][victim].__setitem__("sha256", "0" * 64))
        scratched = authority.load(falsified)
        self.assertEqual(authority.resolve(victim).sha256, self.record.row(victim).sha256)
        with self.assertRaises(authority.DigestMismatch) as caught:
            authority.resolve(victim, auth=scratched)
        self.assertIn(victim, str(caught.exception))
        self.assertIn("is not the pinned", str(caught.exception), caught.exception)
        report = authority.verify_corpus(auth=scratched)
        self.assertEqual(report["status"], authority.UNRESOLVED, report["status"])
        self.assertEqual(report["unresolved"], [victim], report["unresolved"])

    def test_size_change_alone_is_caught(self):
        # The victim has to be an *executed* path: `artifact_bytes` reads `contract/` only, so a
        # documented path fails as absent rather than as a length that moved (the documented route
        # is `test_a_prose_mirror_that_moved_is_reported_*`). Measured on `conformance/manifest.json`
        # (7,622 bytes, the record's own row).
        victim = "conformance/manifest.json"
        row = self.record.row(victim)
        self.assertIn(victim, self.record.executed_paths)
        falsified = _scratch_record(
            lambda r: r["files"][victim].__setitem__("bytes", row.size + len(b"\n# appended\n")))
        scratched = authority.load(falsified)
        self.assertEqual(authority.verify_corpus()["paths"][victim]["state"], authority.RESOLVED)
        with self.assertRaises(authority.DigestMismatch) as caught:
            authority.artifact_bytes(victim, auth=scratched)
        self.assertIn(f"{row.size} bytes on disk, record says {row.size + 12}",
                      str(caught.exception), caught.exception)
        report = authority.verify_corpus(auth=scratched)
        self.assertEqual(report["status"], authority.UNRESOLVED, report["status"])
        self.assertEqual(report["unresolved"], [victim], report["unresolved"])

    def test_a_pinned_row_with_no_bytes_behind_it_is_refused(self):
        ghost = "schemas/definitely-not-shipped.json"
        falsified = _scratch_record(lambda r: r["files"].__setitem__(
            ghost, dict(RECORD["files"]["VERSION"])))
        scratched = authority.load(falsified)
        self.assertIn(ghost, scratched.files)
        with self.assertRaises(authority.DigestMismatch) as caught:
            authority.resolve(ghost, auth=scratched)
        self.assertIn("pinned but not present", str(caught.exception), caught.exception)

    def test_a_payload_whose_bytes_moved_is_unresolved_not_verified(self):
        # The 2.0.0 leg perturbed a candidate *tree*; the 6.0.0 tree is digest-gated and shared, so
        # the same claim is made against a private copy with the reader's own root pointed at it.
        victim = "conformance/vectors/OAIF-CAN-001.json"
        corrupted = self._corrupt_copy(victim, b"not the pinned bytes\n")
        with mock.patch.object(authority, "CONTRACT", corrupted):
            with self.assertRaises(authority.DigestMismatch):
                authority.artifact_bytes(victim)
            with self.assertRaises(authority.DigestMismatch):
                authority.document(victim)
            report = authority.verify_corpus()
        self.assertEqual(report["status"], authority.UNRESOLVED, report["status"])
        self.assertEqual(report["unresolved"], [victim], report["unresolved"])
        # `counts.verified` spans both roots, so one drifted payload file is 145 - 1.
        self.assertEqual(report["counts"]["verified"], EXPECTED_PINNED_PATHS - 1,
                         report["counts"])
        # Restored root, restored verdict: the perturbation is what failed, not the environment.
        self.assertEqual(authority.verify_corpus()["status"], "PASS")

    def test_a_prose_mirror_that_moved_is_reported_but_does_not_gate_the_corpus(self):
        # The 2.0.0 file perturbed a candidate tree directly; here the mirror root is patched to a
        # private copy so `docs/upstream/oaif-6.0.0` is never written to, and both drift wordings
        # are exercised: same-length substitution trips the sha256 branch, appended bytes trip the
        # length branch.
        prose = "specification/core.md"
        original = (authority.DOCS_MIRROR / prose).read_bytes()
        work = Path(tempfile.mkdtemp(prefix="zarc-oaif6-prose-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        tampered = work / "oaif-6.0.0"
        (tampered / "specification").mkdir(parents=True)
        target = tampered / "specification" / "core.md"
        same_length = bytearray(original)
        same_length[0] = ord("z") if original[0] != ord("z") else ord("y")
        self.assertEqual(len(same_length), len(original))
        target.write_bytes(bytes(same_length))
        with mock.patch.object(authority, "DOCS_MIRROR", tampered):
            moved = authority.verify_corpus()
        self.assertIn(prose, moved["unresolved"], moved["unresolved"])
        self.assertEqual(moved["status"], "PASS", "prose drift must not read as corpus drift")
        self.assertEqual(moved["counts"]["unresolved"],
                         EXPECTED_DOCUMENTED_PATHS - len(SHARED_ROOT_PATHS), moved["counts"])
        self.assertEqual(moved["paths"][prose]["state"], authority.UNRESOLVED,
                         moved["paths"][prose])
        self.assertIn("sha256", moved["paths"][prose]["reason"], moved["paths"][prose])
        target.write_bytes(original + b"\n# appended\n")
        with mock.patch.object(authority, "DOCS_MIRROR", tampered):
            lengthened = authority.verify_corpus()
        self.assertIn(f"{len(original) + 12} bytes on disk, record says {len(original)}",
                      lengthened["paths"][prose]["reason"], lengthened["paths"][prose])
        self.assertEqual(lengthened["status"], "PASS", lengthened["status"])
        with mock.patch.object(authority, "DOCS_MIRROR", work / "absent-mirror"):
            absent = authority.verify_corpus()
        self.assertEqual(absent["roots"]["docs_mirror_present"], False, absent["roots"])
        self.assertEqual(absent["counts"]["not_shipped"],
                         EXPECTED_PINNED_PATHS - EXPECTED_EXECUTED_PATHS, absent["counts"])
        self.assertEqual(absent["counts"]["unresolved"], 0, absent["counts"])
        self.assertEqual(absent["status"], "PASS", absent["status"])

    def test_prose_paths_do_not_resolve_through_the_executed_route(self):
        # `resolve`/`document` read only `contract/`; `verify_corpus` is the two-root reader. If a
        # prose path ever resolved through the payload route, a wheel that ships no docs would be
        # claiming verification it cannot perform.
        for prose in sorted(set(self.record.documented_paths) -
                            set(self.record.executed_paths))[:4]:
            with self.subTest(path=prose):
                with self.assertRaises(authority.DigestMismatch):
                    authority.resolve(prose)
        self.assertEqual(authority.resolve(SHARED_ROOT_PATHS[0]).sha256,
                        self.record.row(SHARED_ROOT_PATHS[0]).sha256)

    def test_no_candidate_is_trusted_without_digest_verification(self):
        # Pre-migration, contracts.py returned whatever a sibling ../OAIF checkout happened to
        # contain. The 6.0.0 reader has no candidate list at all, so the invariant is stated
        # against the only two routes bytes can enter: the record's own root, and an
        # `auth=`-supplied record -- and against an environment that names a decoy payload.
        victim = "VERSION"
        decoy = self._corrupt_copy(victim, b"corrupted under a trusted label\n")
        saved = {name: os.environ.get(name)
                 for name in ("OAIF2_ROOT", "OAIF_REPO", "OAIF2_REFERENCE", "OAIF_ROOT")}
        try:
            for name in saved:
                os.environ[name] = str(decoy)
            with mock.patch.object(authority, "CONTRACT", decoy):
                with self.assertRaises(authority.DigestMismatch):
                    authority.resolve(victim)
                with self.assertRaises(authority.DigestMismatch):
                    authority.document(victim)
            for label, record in (("loaded record", self.record),
                                  ("freshly loaded", authority.load())):
                with self.subTest(source=label):
                    self.assertEqual(authority.resolve(victim, auth=record).sha256,
                                    self.record.row(victim).sha256, label)
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        self.assertEqual(authority.verify_corpus()["status"], "PASS")

    def test_the_environment_cannot_select_a_different_corpus(self):
        # The honest successor of the `OAIF2_ROOT` candidate-walk legs. There is no candidate walk
        # to refuse, so the leg asserts the stronger fact: an environment that points every
        # legacy knob at a decoy changes no digest and no verdict.
        victim = "conformance/manifest.json"
        work = Path(tempfile.mkdtemp(prefix="zarc-oaif6-decoy-"))
        self.addCleanup(shutil.rmtree, work, ignore_errors=True)
        (work / "conformance").mkdir(parents=True)
        (work / "conformance" / "manifest.json").write_bytes(b'{"decoy": true}\n')
        with mock.patch.dict(os.environ, {"OAIF2_ROOT": str(work), "OAIF_REPO": str(work),
                                         "OAIF2_REFERENCE": str(work)}):
            resolved = authority.resolve(victim)
            report = authority.verify_corpus()
            roots = {str(Path(value)) for value in report["roots"].values() if isinstance(value, str)}
        self.assertEqual(resolved.sha256, self.record.row(victim).sha256)
        self.assertEqual(resolved.path, CONTRACT / victim, resolved.path)
        self.assertEqual(report["status"], "PASS", report["unresolved"])
        self.assertNotIn(str(work), roots, roots)
        self.assertTrue(all(str(CONTRACT) in root or "oaif-6.0.0" in root
                            for root in roots), roots)


class YamlEmitTests(unittest.TestCase):
    def test_roundtrip_independent_json_reader(self):
        import json
        from engineering.integration.oaif.yaml_subset import dump_yaml, parse_yaml
        value = {"z": [True, None, -7, "hello # world"], "a": "😀\\n"}
        output = dump_yaml(value)
        self.assertEqual(json.loads(output), value)
        self.assertEqual(parse_yaml(output), value)
        self.assertEqual(dump_yaml(dict(reversed(list(value.items())))), output)

    def test_outside_dialect_refused(self):
        from engineering.integration.oaif.yaml_subset import dump_yaml, InvalidContract
        for bad in (1.25, 2**53, {1: "not a string key"}, "\\ud800".encode().decode("unicode_escape"),
                    "x" * 1048577):
            with self.assertRaises(InvalidContract):
                dump_yaml(bad)


if __name__ == "__main__":
    unittest.main()
