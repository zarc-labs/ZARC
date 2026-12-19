# SPDX-License-Identifier: Apache-2.0
"""Pointer from the per-tool OAIF revision constants to one authority record.

Provenance: ``DELEGATED_AGENT_IMPLEMENTATION_2026-12-19``. Agent-authored. This
module is not an independent human review and does not become one by being
committed, merged or repeated. No reviewer, approver or review date is recorded
here; none was supplied.

Why this module exists
----------------------
Several ZARC tools name an OAIF revision as a module-level constant. Every one of
those constants is a **per-tool historical attestation of the review base that
tool measured**. It is not the current authority, and it must not be repointed:
rewriting a recorded revision so that it matches today's candidate would falsify
what that tool measured and destroy the evidence it holds. The disposition is
fixed by the migration decision record, section 5, item D5 -- these constants
"keep their revisions and gain a pointer to the single authority record rather
than being repointed".

What a future re-pin changes
----------------------------
A re-pin lands here, once, at ``AUTHORITY_RECORD_PATH``. The historical
constants stay exactly as they are. Nothing else needs to move.

Limits of this module
---------------------
It is a pointer and a statement, not a gate. It does not verify a digest, does
not resolve or fetch the authority record, does not admit anything, and does not
authorise consumer cutover. It adds no runtime dependency.

The authority record is referenced by **path, as data**. It is not imported and
it is not present on every revision this module is read at, so absence is an
ordinary reported state rather than an error -- see ``record_status``.
"""
from pathlib import Path

#: Repo-root-relative path of the single authority record.
AUTHORITY_RECORD_PATH = "docs/governance/oaif-2-0-0-candidate-pin.json"

SCHEMA = "zarc.oaif-revision-authority-pointer/1"

#: The sites whose constants attest to a historical review base. The recorded
#: revision values are deliberately NOT restated here: a second copy of a
#: revision is a second thing that can drift away from the first.
ATTESTATION_SITES = (
    {
        "module": "engineering.tooling.verification.check_oaif_consumer_review",
        "constants": ("OAIF_SOURCE", "OAIF_CONTRACT_REFERENCE"),
        "attests": "the OAIF review checkout and the older embedded artifact "
                   "identity that tool measured",
    },
    {
        "module": "engineering.tooling.verification.check_oaif_governed_history",
        "constants": ("OAIF_COMMIT",),
        "attests": "the pinned OAIF source its lifecycle campaign replayed",
    },
    {
        "module": "engineering.tooling.verification.check_oaif_numeric",
        "constants": ("OAIF_COMMIT",),
        "attests": "the OAIF revision its native numeric review ran against",
    },
    {
        "module": "engineering.simulation.oaif_review",
        "constants": ("OAIF_REVIEW_COMMIT", "OAIF_PROFILE_BLOB",
                      "OAIF_VALIDATOR_BLOB"),
        "attests": "the review base the read-only projections were built at; "
                   "oaif_host_review and oaif_collection_review import these "
                   "and carry no revision literal of their own",
    },
)

#: The authority record itself, and the older pin it supersedes, are separate
#: concerns. The superseded pin is a historical record, not this pointer.
SUPERSEDED_PIN_PATH = "docs/oaif-review-pin.json"


def repository_root():
    """Return the repository root derived from this module's location."""
    return Path(__file__).resolve().parents[4]


def authority_record_path():
    """Return the authority record path, as data."""
    return AUTHORITY_RECORD_PATH


def attestation_sites():
    """Return the tools whose revision constants are historical attestations."""
    return ATTESTATION_SITES


def record_status(repo_root=None):
    """Report whether the authority record is present. Never raises on absence.

    Absence is a measurement about this revision, not a defect: the record
    arrives on a later change and every consumer must read cleanly before it
    does.
    """
    root = Path(repo_root) if repo_root is not None else repository_root()
    target = root / AUTHORITY_RECORD_PATH
    if target.is_file():
        state = "PRESENT"
        detail = "The authority record exists at the stated path on this tree."
    else:
        state = "ABSENT_ON_THIS_REVISION"
        detail = (
            "No authority record at " + AUTHORITY_RECORD_PATH + " on this tree. "
            "The historical attestation constants are unaffected by this and "
            "must not be repointed to compensate."
        )
    return {
        "schema": SCHEMA,
        "authority_record_path": AUTHORITY_RECORD_PATH,
        "present": target.is_file(),
        "state": state,
        "detail": detail,
        "superseded_pin_path": SUPERSEDED_PIN_PATH,
        "attestation_site_count": len(ATTESTATION_SITES),
        "acceptance": "NOT RUN",
        "normative_admission": False,
        "consumer_cutover_authorized": False,
    }
