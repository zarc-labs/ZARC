"""Participation barrier register (ZARC-STD-059): barriers, mitigations, owners.

The machine-checkable limb of the obligation is identification: each barrier class is
named with a materiality, a documented mitigation and an accountable owner. The
acceptance limb is human -- review public materials, asynchronous participation, working
hours and small-supplier access "with actual participants" -- and no file in this
repository can perform it. This module therefore reports the register's internal shape
and keeps the participant review NOT RUN. File existence is never read as evidence that
people took part, and a row marked REVIEWED is a declaration the register makes, not a
finding this validator adopts.
"""
# SPDX-License-Identifier: Apache-2.0
import re

MAX_ROWS = 64
MAX_PARTICIPANTS = 256
MAX_TEXT = 512
MAX_BOUNDED_ITEMS = 16
REGISTER_FIELDS = ("schema", "scope", "rows", "external_participants", "remaining",
                   "source", "limitations", "acceptance")
ROW_FIELDS = ("id", "kind", "materiality", "mitigation", "owner_role", "review_status")
SOURCE_FIELDS = ("authorship", "basis_commit", "requirement", "participant_sources")
# The three barrier classes ZARC-STD-059 names. A fourth class is out of scope for this
# register and is refused rather than bucketed into the nearest match.
KINDS = ("ACCESSIBILITY", "CONTRIBUTOR_COST", "GEOGRAPHIC")
MATERIALITY = ("MATERIAL", "NOT MATERIAL", "NOT ASSESSED")
MATERIAL = "MATERIAL"
# Honest review states only: a barrier is either unrevisited or it was reviewed. A token
# claiming a finished outcome -- CLOSED, RESOLVED, MITIGATED, COMPLIANT -- is refused,
# because the register cannot hold a fact it did not observe.
REVIEW_STATUSES = ("NOT RUN", "REVIEWED")
UNREVIEWED = "NOT RUN"
DECLARED_REVIEWED = "REVIEWED"
SCHEMA_TAG = "zarc.participation-barrier-review/1"
VERDICT_TAG = "zarc.participation-barrier-review-verdict/1"
HUMAN_LIMB = "human_participant_review"
NOT_RUN = "NOT RUN"


# Locally scoped predicates. A services module does not add a new import edge onto
# platform: the package-layering census documents exactly six such imports as
# acknowledged debt, so this validator carries its own two helpers instead, the way
# qualification_review.py does.
def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def identity(value):
    return (isinstance(value, str)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value) is not None)


def exact(value, fields, reason):
    require(type(value) is dict and set(value) == set(fields), reason)


def label(value, reason):
    """One-line bounded prose: a register entry is an index, not a transcript."""
    require(isinstance(value, str) and 1 <= len(value) <= MAX_TEXT and value == value.strip()
            and "\n" not in value, reason)


def bounded_items(values, reason):
    require(type(values) is list and len(values) <= MAX_BOUNDED_ITEMS
            and all(isinstance(item, str) and item.strip() and "\n" not in item
                    and 1 <= len(item) <= MAX_TEXT for item in values), reason)


def validate_register(register):
    """Check the identification limb; never infer the human limb from the record's presence.

    The emitted verdict always carries ``human_participant_review: NOT RUN``, and it keeps
    saying NOT RUN even when every row is marked REVIEWED: rows record that a barrier and
    its mitigation are documented, not that actual participants were consulted.
    """
    exact(register, REGISTER_FIELDS, "barrier register keys are not exact")
    require(register["schema"] == SCHEMA_TAG, "barrier register schema tag mismatch")
    require(register["acceptance"] == NOT_RUN, "barrier register claims acceptance")
    label(register["scope"], "barrier register scope unstated")
    exact(register["source"], SOURCE_FIELDS, "barrier provenance keys are not exact")
    source = register["source"]
    label(source["authorship"], "barrier authorship unstated")
    require(identity(source["requirement"]), "barrier provenance names no requirement")
    require(identity(source["basis_commit"]), "barrier provenance lacks a basis revision")
    # An empty list is the claim: no participant session was held, so the register cannot
    # be read as recording one.
    require(type(source["participant_sources"]) is list and not source["participant_sources"],
            "barrier register must state that no participant session was held")
    rows = register["rows"]
    require(type(rows) is list and 1 <= len(rows) <= MAX_ROWS,
            "barrier register row inventory empty or over budget")
    ids, declared = set(), 0
    for row in rows:
        exact(row, ROW_FIELDS, "barrier register row keys are not exact")
        require(identity(row["id"]) and row["id"] not in ids,
                "barrier register repeats or omits a barrier identifier")
        ids.add(row["id"])
        require(row["kind"] in KINDS, "barrier kind outside the named barrier classes")
        # Checked before shape: an unrecorded materiality is an accountability gap, not a
        # type error, and the obligation keys mitigations to material barriers.
        require(isinstance(row["materiality"], str) and row["materiality"].strip(),
                "barrier rows require a recorded materiality")
        require(row["materiality"] in MATERIALITY,
                "barrier materiality outside the register vocabulary")
        # "document mitigations for each material barrier": the field must carry the
        # mitigation itself, not a placeholder promising one later.
        label(row["mitigation"], "barrier mitigation undocumented")
        require(isinstance(row["owner_role"], str) and row["owner_role"].strip(),
                "barrier rows require an accountable owner_role")
        label(row["owner_role"], "barrier owner role malformed")
        status = row["review_status"]
        require(type(status) is str and status in REVIEW_STATUSES,
                "barrier review status claims an outcome the register did not observe")
        declared += status == DECLARED_REVIEWED
    participants = register["external_participants"]
    require(type(participants) is list and len(participants) <= MAX_PARTICIPANTS,
            "barrier participant inventory malformed")
    bounded_items(register["remaining"], "barrier register must name its remaining actions")
    require(register["remaining"], "barrier register leaves no remaining action")
    bounded_items(register["limitations"], "barrier register must bound its own claim")
    require(register["limitations"], "barrier register states no limitation")
    kinds = {row["kind"] for row in rows}
    # REVIEWED counts are reported as declared, never adopted: the participant limb below
    # stays NOT RUN whatever the rows say.
    return {
        "schema": VERDICT_TAG,
        "row_count": len(rows),
        "kinds_present": sorted(kinds),
        "all_named_kinds_present": kinds == set(KINDS),
        "missing_kinds": sorted(set(KINDS) - kinds),
        "material_barriers": sum(row["materiality"] == MATERIAL for row in rows),
        "mitigations_documented": len(rows),
        "declared_reviewed_rows": declared,
        "unreviewed_rows": sum(row["review_status"] == UNREVIEWED for row in rows),
        "external_participant_count": len(participants),
        # The obligation's acceptance limb. Declared participants make the limb
        # addressable, not executed: only an attached accountable review could move it,
        # and this register carries none, so it stays NOT RUN whether the list is empty
        # or populated. Nothing here infers a human review from file existence.
        HUMAN_LIMB: NOT_RUN,
        "participant_attestation": "DECLARED_NOT_VERIFIED" if participants else "NONE_DECLARED",
        "barrier_identification": "COMPLETE" if kinds == set(KINDS) else "INCOMPLETE",
        "remaining_actions": list(register["remaining"]),
        "acceptance": NOT_RUN,
    }
