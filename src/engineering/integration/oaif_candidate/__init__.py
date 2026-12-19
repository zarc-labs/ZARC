# SPDX-License-Identifier: Apache-2.0
"""Quarantined OAIF 2.0.0 candidate consumer path (additive, not authoritative).

This package prepares the ZARC consumer adapters and immutable digest pins for
the OAIF 2.0.0 review candidate. It does not change any current authority: OAIF's
own ``governance/release-gates.json`` at the pinned revision reads
``normative_admission: NOT_APPROVED`` and ``consumer_cutover: NOT_AUTHORIZED``,
and ``governance/design-freeze.md`` states that "Consumer use in ZARC or other
projects is not authorized by this freeze." The authorized contract authority
stays at ZARC requirements revision 5.0.0 and the existing REVIEW_ONLY pin in
``docs/oaif-review-pin.json``; ``docs/oaif-2.0.0-candidate-pin.json`` is a
separate candidate pin and does not supersede it.

Modules:

* ``representation`` - the OAIF-declared canonical representation, re-exported
  from ZARC's single canonicalization implementation,
* ``source`` - bounded, strict reading of contract sources (OAIF2-004),
* ``contract`` - structural closure and consumer-side semantic refusals,
* ``capabilities`` - member availability advertisement (OAIF2-034),
* ``checkout`` - 2.0.0 layout discovery, revision and artifact-set identity,
* ``pin`` - the candidate pin record and its verification.

The bytes the vendored-subset verification reads are ``docs/upstream/oaif-2.0.0/``,
committed by ``verification oaif-vendor`` and policed by
``tests/test_oaif_vendor_subset.py``. No test in that path requires an OAIF
checkout: a checkout is mutable, is often at another revision, and does not exist
in ZARC's CI at all. This package additionally carries its own candidate artifact
set under ``vectors/oaif200-candidate/``, which ``verify_artifact_set`` reads.

Every status this package can emit is a review status. It asserts no conformance,
certification, qualification, approval or product acceptance; acceptance is
NOT RUN. Synthetic local exchange only.
"""
from engineering.integration.oaif_candidate.capabilities import advertise
from engineering.integration.oaif_candidate.checkout import (
    checkout_report,
    classify_checkout,
    resolve_candidate_root,
    verify_artifact_set,
)
from engineering.integration.oaif_candidate.contract import (
    ContractRefusal,
    inspect_candidate,
    load_candidate_contract,
    validate_contract,
)
from engineering.integration.oaif_candidate.pin import (
    load_candidate_pin,
    pin_consistency,
    verify_candidate_pin,
)
from engineering.integration.oaif_candidate.representation import (
    CANONICALIZATION_PROFILE,
    DIGEST_FORM,
    canonical_bytes,
    canonical_digest,
    canonical_length,
)
from engineering.integration.oaif_candidate.source import (
    SourceError,
    check_tree,
    load_source,
    parse_json,
    parse_yaml,
)

__all__ = [
    "CANONICALIZATION_PROFILE",
    "DIGEST_FORM",
    "ContractRefusal",
    "SourceError",
    "advertise",
    "canonical_bytes",
    "canonical_digest",
    "canonical_length",
    "check_tree",
    "checkout_report",
    "classify_checkout",
    "inspect_candidate",
    "load_candidate_contract",
    "load_candidate_pin",
    "load_source",
    "parse_json",
    "parse_yaml",
    "pin_consistency",
    "resolve_candidate_root",
    "validate_contract",
    "verify_artifact_set",
    "verify_candidate_pin",
]