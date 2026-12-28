# SPDX-License-Identifier: Apache-2.0
"""The pinned OAIF 6.0.0 consumer surface: what this build can see, and what it refuses to claim.

Everything here is measured from installed package data -- `authority.json` and the `contract/`
corpus vendored beside it. No sibling checkout is scanned, no environment variable is consulted,
and no answer depends on what else happens to be cloned next to this repository.

What was deleted from this module, and why it was deleted rather than renamed
--------------------------------------------------------------------------
The previous form of this file existed to answer "which OAIF checkout layout is sitting next to
this workspace, and therefore which of the DRAFT guarantees may run". That question is retired
with the four era surfaces it served:

* `contracts.resolve_oaif_root`, `contracts.DEFAULT_OAIF_ROOT_CANDIDATES`,
  `contracts.repository_root`, `contracts.describe_checkout`, `contracts._oaif_checkout_status`,
  `contracts._oaif_head_commit`, `contracts.LEGACY_SPECIFICATION_DIRECTORY`,
  `contracts.RETIRED_LEGACY_SURFACE`, `contracts.CANDIDATE_CONSUMER_PACKAGE` -- 0 definitions
  anywhere in `src/`; the classifier, the candidate-root scan and the git-head guard are gone.
* `docs/oaif-review-pin.json` and `docs/governance/oaif-2-0-0-candidate-pin.json` are still committed
  records, but nothing in `engineering.integration.oaif` resolves them any more: the consumer of the
  revision guard (`contracts._oaif_head_commit`) and the candidate-pin resolver are gone, and the only
  remaining reader is the offline tooling module `engineering.tooling.verification.oaif_revision_authority`.
* `engineering.tooling.verification.oaif_candidate_authority` -- module absent.

Consequently the five-state refusal taxonomy (`live` / `retired-legacy-surface` /
`wrong-pinned-revision` / `no-checkout` / `unpinned-generation`), the `requires_legacy_surface`
skip decorator, the DRAFT-vector classes that read `OAIF_ROOT/test-vectors/`, and the two coverage
tables that partitioned them (`LEGACY_GUARANTEE_COUNTERPARTS`, `LEGACY_GUARANTEE_GAPS`) were
removed as a unit: each asserted something about a checkout this product no longer reads. The
counterpart modules those tables pointed at (`tests.test_oaif_candidate_authority`,
`tests.test_oaif200_canonical_anchors`, `tests.test_oaif_200_cross_product_e2e`) are themselves
gone, so the tables could not have been retargeted honestly even in place.

What was kept is the part of the old intent that survives the consolidation, and it is now
asserted unconditionally instead of being skipped on a layout probe: the pinned authority resolves
and hash-verifies in a clean clone, the consumer reports an explicit `UNRESOLVED` state rather than
a degraded skip, and the retired 0.1.x/2.0.0 layout names must not come back. Byte-level digest
provenance with a tamper control lives in `tests/test_oaif6_conformance_corpus.py`; the in-process
admission, sequencing, lifecycle and negotiation rules live in
`tests/test_e02_oaif_consumer.py`.
"""
from __future__ import annotations

import hashlib
import importlib.util
import inspect
import unittest

from engineering.integration.oaif import OaifConsumer
from engineering.integration.oaif import authority as auth
from engineering.integration.oaif import conformance, contracts, negotiation
from engineering.local_exchange.serialization import sha256_object

#: Measured from `src/engineering/integration/oaif/authority.json` at this revision: 145 pinned
#: paths, 118 of them executable corpus under `contract/`, 28 normative prose under
#: `docs/upstream/oaif-6.0.0`, and exactly one (`schemas/README.md`) on both legs. 21 of the pinned
#: paths are the vendored `edition6/` bundle: 16 executed, 5 documented.
PINNED_PATHS = 145
EXECUTED_PATHS = 118
DOCUMENTED_PATHS = 28
#: The release census the record states for the vendored corpus, read from the same file.
CENSUS_PATHS = 162

#: The era-named packages and the checkout-scanning entry points retired at the 5.0.0
#: consolidation and still absent at 6.0.0. A rerun
#: of the consolidation must not resurrect any of them, so their absence is asserted, not assumed.
RETIRED_PACKAGES = ("engineering.oaif2", "engineering.integration.oaif_consumer",
                    "engineering.integration.oaif_candidate", "engineering.integration.oaif4")
RETIRED_CHECKOUT_API = ("resolve_oaif_root", "describe_checkout", "_oaif_checkout_status",
                        "_oaif_head_commit", "repository_root", "DEFAULT_OAIF_ROOT_CANDIDATES",
                        "LEGACY_SPECIFICATION_DIRECTORY", "RETIRED_LEGACY_SURFACE",
                        "CANDIDATE_CONSUMER_PACKAGE", "CANDIDATE_DIRECTORY")


class PinnedSurfaceTests(unittest.TestCase):
    """The surface report is the pinned record, verified, with its identity axes kept apart."""

    def setUp(self):
        self.surface = contracts.load_surface()

    def test_the_pinned_corpus_verifies_and_names_no_finding(self):
        self.assertEqual(self.surface["schema"], contracts.SURFACE_SCHEMA)
        self.assertEqual(self.surface["status"], "AVAILABLE",
                         f"reason: {self.surface['reason']}")
        self.assertIsNone(self.surface["reason"])
        # `verified` counts every pinned leg that resolved, so it is at least the executable corpus
        # and equals the whole record when the normative prose mirror is shipped too.
        self.assertEqual(self.surface["verification"]["status"], "PASS")
        self.assertEqual(self.surface["verification"]["unresolved"], [])
        self.assertGreaterEqual(self.surface["verification"]["verified"], EXECUTED_PATHS)
        self.assertEqual(self.surface["findings"], [])
        self.assertEqual(contracts.surface_findings(self.surface), [])
        self.assertEqual(self.surface["counts"],
                         {"pinned": PINNED_PATHS, "executed": EXECUTED_PATHS,
                          "documented": DOCUMENTED_PATHS})

    def test_the_edition_axes_are_distinct_and_bound_to_the_source_identity(self):
        # Release, interface format and canonicalisation profile version are three independent
        # identities; a bulk edit that made them equal would falsify two of them.
        self.assertEqual(self.surface["release"], "6.0.0")
        self.assertEqual(self.surface["interface_format"], "oaif/3.0.0")
        self.assertEqual(self.surface["profile"],
                         {"id": "oaif-canonical-json/1", "version": "4.0.0",
                          "rules": list(auth.authority().canonicalization_rules)})
        self.assertEqual(self.surface["source"],
                         {"repository": auth.UPSTREAM_REPOSITORY, "commit": auth.SOURCE_COMMIT,
                          "tree": auth.SOURCE_TREE})
        self.assertEqual(auth.authority().record["release_census"]["paths"], CENSUS_PATHS)

    def test_the_record_grants_no_authorization_and_diverges_from_no_upstream_gate(self):
        self.assertEqual(self.surface["record_status"], "CANDIDATE_INTEGRATION")
        self.assertEqual(self.surface["status"], "AVAILABLE",
                         "the record's disposition and this build's visibility are different axes")
        self.assertEqual(self.surface["authorization"], {
            "consumer_cutover": "NOT_AUTHORIZED", "independent_review": "NOT_RUN",
            "normative_admission": "NOT_APPROVED", "release_authorization": "NOT_GRANTED",
            "rights_clearance": "NOT_RECORDED",
            "upstream_status": "CONTRACT_REVIEW_CANDIDATE"})
        gates = auth.gate_comparison()
        self.assertEqual(self.surface["gate_divergence"], [],
                         f"authority.json and upstream's gate table disagree: {gates['divergent']}")
        self.assertEqual(self.surface["upstream_status"], gates["upstream_status"])
        self.assertTrue(gates["non_claims_present"],
                        "upstream's disclaimers must still be in the pinned tree: deleting them is "
                        "how a review candidate reads as an approved dependency")

    def test_the_pinned_document_kinds_are_the_ones_with_a_vendored_schema(self):
        self.assertEqual(sorted(self.surface["contracts"]), sorted(contracts.SCHEMAS))
        self.assertEqual(sorted(self.surface["schemas"]), sorted(contracts.SCHEMAS))
        self.assertEqual(self.surface["conformance_claim"], "NONE")
        self.assertEqual(len(self.surface["vectors"]), 35,
                         "the corpus the conformance runner scores is the pinned 35 vectors")


class SurfaceDigestProvenanceTests(unittest.TestCase):
    """Every digest the surface publishes is a hash of verified bytes, not a quoted constant.

    This is the surviving half of the retired pin-cache digest tests: a stated digest is only worth
    what the file behind it hashes to, and the surface must say so from the vendored bytes.
    """

    def test_each_schema_digest_equals_a_fresh_hash_of_the_pinned_bytes(self):
        surface = contracts.load_surface()
        for kind, relative in sorted(contracts.SCHEMAS.items()):
            with self.subTest(kind=kind):
                entry = surface["contracts"][kind]["schema"]
                self.assertTrue(entry["exists"])
                self.assertEqual(entry["path"], f"contract/{relative}")
                data = auth.artifact_bytes(relative)
                self.assertEqual(entry["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual(entry["sha256"], auth.resolve(relative, auth=None).sha256)

    def test_reading_a_pinned_artifact_through_the_authority_legs_agrees(self):
        corpus = auth.verify_corpus()
        self.assertEqual(corpus["status"], "PASS")
        self.assertEqual(corpus["counts"]["executed"], EXECUTED_PATHS)
        self.assertEqual(corpus["counts"]["documented"], DOCUMENTED_PATHS)
        self.assertEqual(corpus["unresolved"], [])
        self.assertEqual(conformance.verify_pinned_bytes(), [],
                         "vendored bytes drifted from the pin")

    def test_an_unpinned_path_refuses_rather_than_resolving(self):
        with self.assertRaises(auth.UnknownArtifact):
            auth.artifact_bytes("schemas/not-in-the-record.schema.json")


class ConsumerFacadeTests(unittest.TestCase):
    """The facade over the verified authority: available, marked draft, and claiming nothing."""

    def setUp(self):
        self.consumer = OaifConsumer()

    def test_a_verified_authority_resolves_instead_of_degrading(self):
        self.assertEqual(self.consumer.status, "AVAILABLE")
        self.assertTrue(self.consumer.available)
        self.assertFalse(self.consumer.unresolved)
        self.assertEqual(self.consumer.resolution_status, "RESOLVED")
        self.assertIsNone(self.consumer.skip_reason)
        self.assertEqual(self.consumer.findings, [])

    def test_the_consumer_takes_no_checkout_root(self):
        # The retired facade accepted `root=` and fell back to sibling directories. The single
        # contract has one source of bytes, so the signature itself is the guarantee.
        self.assertEqual(set(inspect.signature(OaifConsumer.__init__).parameters),
                         {"self", "verify"})

    def test_review_report_is_marked_draft_and_digests_its_own_record(self):
        review = self.consumer.review()
        record = review["record"]
        self.assertEqual(record["schema"], "zarc.oaif-draft-consumer-report/1")
        self.assertIs(record["normative_admission"], False)
        self.assertIs(record["qualified_consumer"], False)
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["independent_review"], "NOT RUN")
        self.assertEqual(record["physical_qualification"], "NOT RUN")
        self.assertEqual(record["network"], "NOT_USED")
        self.assertIn("PENDING", record["normative_approval"])
        payload = record["payload"]
        self.assertEqual(payload["surface_status"], "AVAILABLE")
        self.assertEqual(payload["resolution_status"], "RESOLVED")
        self.assertEqual(payload["release"], "6.0.0")
        self.assertEqual(payload["interface_format"], "oaif/3.0.0")
        self.assertEqual(payload["pinned_paths"], PINNED_PATHS)
        # The review must never state a declaration it cannot evidence: exactly one of the two is
        # set. Which contract name the facade declares by default is a separate open item, recorded
        # in findings/zarc-e02-retarget.md, and this invariant holds either way it is settled.
        self.assertEqual(payload["endpoint_declared"], payload["endpoint_reason"] is None)
        self.assertEqual(payload["findings"], [])
        self.assertEqual(payload["release_comparison"]["compatible"], True)
        self.assertEqual(payload["release_comparison"]["conformance_claim"], "NONE")
        self.assertEqual(payload["authorization"]["consumer_cutover"], "NOT_AUTHORIZED")
        for prerequisite in payload["open_prerequisites"]:
            self.assertTrue(prerequisite.endswith(("NOT_APPROVED", "NOT_AUTHORIZED",
                                                  "NOT_RECORDED", "NOT_RUN")), prerequisite)
        self.assertEqual(review["record_sha256"], sha256_object(record))

    def test_the_consumer_negotiates_against_its_own_pinned_declaration(self):
        # The pinned surface publishes a schema digest per document kind, so the kind name is the
        # contract a declaration can be made for. `interface` is the kind with the vendored
        # `schemas/interface.schema.json` behind it.
        endpoint, reason = self.consumer.declare_endpoint("interface")
        self.assertIsNone(reason, reason)
        self.assertEqual(endpoint["contract"], "interface")
        self.assertEqual(endpoint["revisions"][0]["representations"], ["parsed-json"])
        self.assertEqual(endpoint["revisions"][0]["digest"],
                         self.consumer.surface["contracts"]["interface"]["schema"]["sha256"])
        # A peer declaring the same schema digest and representation negotiates OK.
        self.assertEqual(
            self.consumer.negotiate_with_peer(endpoint, contract="interface")["record"]
            ["payload"]["status"], "OK")
        # A peer with a mismatched digest is INCOMPATIBLE, never fabricated OK.
        mismatched = {"contract": "interface", "revisions": [{
            "revision": "1.0.0", "digest": "f" * 64,
            "representations": ["parsed-json"], "offered": [], "required": []}]}
        self.assertEqual(
            self.consumer.negotiate_with_peer(mismatched, contract="interface")["record"]
            ["payload"]["status"], "INCOMPATIBLE")
        # A contract the pinned surface does not declare is a refusal naming the gap, not an
        # empty declaration and not an OK.
        endpoint, reason = self.consumer.declare_endpoint("draft.oaif.not-pinned/1")
        self.assertIsNone(endpoint)
        self.assertIn("no schema digest", reason)

    def test_self_comparison_reports_compatibility_without_a_conformance_claim(self):
        comparison = self.consumer.compare_candidate()
        self.assertTrue(comparison["compatible"])
        self.assertEqual(comparison["mismatched_axes"], [])
        self.assertEqual(comparison["conformance_claim"], "NONE")


class UnresolvedAuthorityControlTests(unittest.TestCase):
    """Absence of verification is an explicit state, and it is never reported as a degraded pass.

    Retargeted from the classes that forced an unresolved pin through `OAIF_CANDIDATE_PIN`: there is
    no environment override to drive any more, so the unverified legs are produced through the
    surviving knobs -- a surface built without re-hashing, and a surface report that does not claim
    to be available.
    """

    def test_a_surface_built_without_rehashing_names_that_gap(self):
        surface = contracts.load_surface(verify=False)
        self.assertIsNone(surface["verification"])
        self.assertEqual(surface["status"], "AVAILABLE",
                         "the record still reads; only the verification leg is absent")
        self.assertIn("surface was built without re-hashing the vendored corpus",
                      contracts.surface_findings(surface))

    def test_an_unavailable_surface_refuses_to_declare_and_to_pin(self):
        # The retired facade answered these with a `SKIPPED` degraded pass built from a missing
        # checkout. With one contract there is one refusal word, and it refuses rather than serves.
        for status in (auth.UNRESOLVED, auth.NOT_SHIPPED, auth.UNKNOWN):
            surface = {"status": status, "reason": f"measured: {status}"}
            with self.subTest(status=status):
                endpoint, reason = negotiation.consumer_endpoint(surface, "interface")
                self.assertIsNone(endpoint)
                self.assertEqual(reason, f"measured: {status}")
                self.assertEqual(negotiation.registry_pins(surface), {})

    def test_a_per_document_kind_without_a_schema_digest_refuses(self):
        surface = {"status": "AVAILABLE",
                   "contracts": {"interface": {"schema": {"exists": False, "sha256": ""}}}}
        endpoint, reason = negotiation.consumer_endpoint(surface, "interface")
        self.assertIsNone(endpoint)
        self.assertIn("no schema digest", reason)
        self.assertEqual(negotiation.registry_pins(surface), {})


class NoMovingDependencySurfaceTests(unittest.TestCase):
    """Ratchet: the checkout-scanning subjects this module used to test stay deleted.

    Each of these names had a definition before the consolidation. Re-adding one reopens the
    question the directive closed -- resolving a moving dependency at run time -- so the guard is
    cheap, always runs, and fails on the specific regression.
    """

    def test_the_era_named_packages_are_not_importable(self):
        for package in RETIRED_PACKAGES:
            with self.subTest(package=package):
                self.assertIsNone(importlib.util.find_spec(package),
                                  f"{package} was retired into engineering.integration.oaif")

    def test_no_checkout_resolution_api_survives_on_the_pinned_surfaces(self):
        for module in (contracts, OaifConsumer, conformance, auth):
            for name in RETIRED_CHECKOUT_API:
                with self.subTest(module=getattr(module, "__name__", module), name=name):
                    self.assertFalse(hasattr(module, name),
                                     f"{name} must not return to {module.__name__}")

    def test_the_vendored_corpus_carries_neither_the_01x_nor_the_200_layout(self):
        root = auth.CONTRACT
        for retired in ("specifications", "test-vectors", "registry", "candidates"):
            self.assertFalse((root / retired).exists(),
                             f"{retired}/ is a retired layout and must not reappear in the corpus")
        # 6.0.0 prose is documented outside the executable corpus, in its own versioned mirror.
        self.assertTrue((auth.DOCS_MIRROR / "specification").is_dir(),
                        f"normative prose is missing from {auth.DOCS_MIRROR}")
        self.assertTrue((root / "conformance" / "vectors").is_dir())


if __name__ == "__main__":
    unittest.main()
