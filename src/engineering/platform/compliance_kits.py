"""Regional compliance kit records (ZARC-GOV-003): reviewed scope, never a legal claim.

A kit is an internally authored candidate: it indexes clause areas a regional review is
expected to cover, it does not read, quote or certify any statute. Only what a record
declares about itself is checkable here -- that the kit names a jurisdiction, an exact
release and a scope, that every row carries an accountable owner role, and that no row
uses a compliance-asserting vocabulary. Whether a clause area actually applies to the
declared release, whether a review took place, and whether the mapped requirements are
met are external facts and stay NOT VERIFIED / NOT RUN. No legal advice, no legal
compliance claim, and no approval is produced or implied.
"""
# SPDX-License-Identifier: Apache-2.0
from .physical_records import identity, integer, require

MAX_KITS = 8
MAX_ROWS_PER_KIT = 64
MAX_ROWS_PER_PORTFOLIO = MAX_KITS * MAX_ROWS_PER_KIT
MAX_TEXT = 512
MAX_IDS_PER_ROW = 32
MAX_BOUNDED_ITEMS = 16

# The five regions ZARC-GOV-003 names: European Union, United States, China, India,
# Japan. The tuple is the portfolio key and is exact; JP is the ISO short label for
# Japan, whose requirement text supplies no code of its own.
JURISDICTIONS = ("EU", "US", "CN", "IN", "JP")
# The four obligation categories the requirement names. These are category labels, not
# statutes: a kit must not assert legal content this repository has not reviewed.
CATEGORIES = ("PRIVACY", "EXPORT_CONTROL", "HOMOLOGATION", "LOCALIZATION")
KIT_FIELDS = ("schema", "jurisdiction", "release", "scope", "rows")
ROW_FIELDS = ("clause_area", "ordinal", "topic", "applicable_requirement_ids",
              "status", "owner_role", "evidence")
# The authored candidate file wraps the validated kit envelope in the estate candidate
# shape: the kit's own fields plus the provenance and claim-bounding fields around it.
RECORD_FIELDS = KIT_FIELDS + ("source", "limitations", "acceptance")
SOURCE_FIELDS = ("authorship", "basis_commit", "requirement", "external_legal_sources",
                 "clause_naming")
# Admitted review states only. Any token asserting a legal outcome -- COMPLIANT,
# CERTIFIED, CLEARED, CONFORMS, APPROVED -- falls outside this vocabulary and is refused
# outright: the acceptance criterion forbids a legal compliance claim beyond the
# reviewed scope, and this repository is not the legal reviewer of record.
KIT_STATUSES = ("NOT VERIFIED", "REVIEWED")
UNREVIEWED = "NOT VERIFIED"
DECLARED_REVIEWED = "REVIEWED"
SCHEMA_TAG = "zarc.jurisdictional-kit/1"
VERDICT_TAG = "zarc.jurisdictional-kit-verdict/1"
PORTFOLIO_TAG = "zarc.jurisdictional-kit-portfolio-verdict/1"
NO_CLAIM = "NOT MADE"
NOT_RUN = "NOT RUN"


def exact(value, fields, reason):
    require(type(value) is dict and set(value) == set(fields), reason)


def label(value, reason):
    """One-line bounded prose: a kit row is an index entry, not an essay or a quotation."""
    require(isinstance(value, str) and 1 <= len(value) <= MAX_TEXT and value == value.strip()
            and "\n" not in value, reason)


def category_of(clause_area):
    """The named category a clause area is filed under, or None when it is unfiled."""
    head = clause_area.split(":", 1)[0].strip() if isinstance(clause_area, str) else ""
    return head if head in CATEGORIES else None


def validate_kit(kit):
    """Check one kit envelope's shape and vocabulary; assert nothing about the law.

    The returned verdict carries counts, the release/scope identification the acceptance
    criterion names, and explicit NOT VERIFIED / NOT RUN axes. A REVIEWED row is only a
    row the record declares reviewed: the declaration is reported, never adopted, and it
    never becomes a compliance claim here.
    """
    exact(kit, KIT_FIELDS, "compliance kit envelope keys are not exact")
    require(kit["schema"] == SCHEMA_TAG, "compliance kit schema tag mismatch")
    require(kit["jurisdiction"] in JURISDICTIONS, "compliance kit jurisdiction unnamed")
    require(identity(kit["release"]), "compliance kit does not identify an exact release")
    label(kit["scope"], "compliance kit does not state a scope")
    rows = kit["rows"]
    require(type(rows) is list and 1 <= len(rows) <= MAX_ROWS_PER_KIT,
            "compliance kit row inventory empty or over budget")
    seen, ordinals, declared = set(), set(), 0
    for row in rows:
        exact(row, ROW_FIELDS, "compliance kit row keys are not exact")
        area = row["clause_area"]
        label(area, "compliance kit clause area unlabeled")
        require(category_of(area) is not None,
                "compliance kit clause area outside the named obligation categories")
        require(integer(row["ordinal"], 1) and row["ordinal"] not in ordinals,
                "compliance kit ordinal is not a distinct positive integer")
        ordinals.add(row["ordinal"])
        label(row["topic"], "compliance kit topic unlabeled")
        ids = row["applicable_requirement_ids"]
        require(type(ids) is list and 1 <= len(ids) <= MAX_IDS_PER_ROW
                and len(set(ids)) == len(ids) and all(identity(value) for value in ids),
                "compliance kit row maps no distinct requirement identifiers")
        status = row["status"]
        # Membership first: an asserting token is refused rather than bucketed as unknown.
        require(type(status) is str and status in KIT_STATUSES,
                "compliance kit status asserts a legal compliance claim")
        # An owner-less gap is the named failure mode: "gaps have an owner". Checked
        # before shape so the refusal states the accountability reason, not a type error.
        require(isinstance(row["owner_role"], str) and row["owner_role"].strip(),
                "kit rows require an accountable owner_role")
        label(row["owner_role"], "compliance kit owner role malformed")
        label(row["evidence"], "compliance kit evidence statement malformed")
        key = (area, row["ordinal"])
        require(key not in seen, "compliance kit repeats a clause area row")
        seen.add(key)
        declared += status == DECLARED_REVIEWED
    return {
        "schema": VERDICT_TAG,
        "jurisdiction": kit["jurisdiction"],
        "release": kit["release"],
        "scope": kit["scope"],
        "row_count": len(rows),
        "categories_covered": sorted({category_of(row["clause_area"]) for row in rows}),
        "requirement_ids": sorted({value for row in rows for value in row["applicable_requirement_ids"]}),
        "unreviewed_rows": sum(row["status"] == UNREVIEWED for row in rows),
        "declared_reviewed_rows": declared,
        # True only as a consequence of the checks above: the envelope had to carry a
        # well-formed release identifier and a non-empty scope. It is not a review finding.
        "kit_identifies_release_and_scope": True,
        "clause_applicability": "NOT VERIFIED",
        "reviewed_kit_evidence": NOT_RUN,
        "independent_legal_review": NOT_RUN,
        "legal_compliance_claim": NO_CLAIM,
        "acceptance": NOT_RUN,
    }


def kit_of(record):
    """Project the validated kit envelope out of an authored candidate record.

    The record carries provenance and claim-bounding fields the kit envelope does not;
    checking them here keeps validate_kit's exact-key contract instead of widening it.
    """
    exact(record, RECORD_FIELDS, "compliance kit record keys are not exact")
    require(record["schema"] == SCHEMA_TAG, "compliance kit record schema tag mismatch")
    require(record["acceptance"] == NOT_RUN, "compliance kit record claims acceptance")
    exact(record["source"], SOURCE_FIELDS, "compliance kit provenance keys are not exact")
    source = record["source"]
    label(source["authorship"], "compliance kit authorship unstated")
    require(identity(source["requirement"]), "compliance provenance names no requirement")
    require(identity(source["basis_commit"]), "compliance provenance lacks a basis revision")
    # An empty list is the claim: this record cites no external legal source, so it
    # cannot be read as having consulted one.
    require(type(source["external_legal_sources"]) is list and not source["external_legal_sources"],
            "compliance kit record must state that no external legal source was read")
    label(source["clause_naming"], "compliance kit clause naming unstated")
    limits = record["limitations"]
    require(type(limits) is list and 1 <= len(limits) <= MAX_BOUNDED_ITEMS
            and all(isinstance(item, str) and item.strip() and "\n" not in item
                    and 1 <= len(item) <= MAX_TEXT for item in limits),
            "compliance kit record must bound its own claim in limitations")
    return {key: record[key] for key in KIT_FIELDS}


def validate_record(record):
    """Validate one authored kit file: provenance envelope first, then the kit itself."""
    return validate_kit(kit_of(record))


def validate_portfolio(kits):
    """Require every named jurisdiction exactly once and aggregate the kit verdicts.

    Completeness is a shape property: five well-formed candidate kits prove that a kit
    exists per region, not that any region is compliant, reviewed or covered.
    """
    require(type(kits) is list and 1 <= len(kits) <= MAX_KITS,
            "compliance kit portfolio empty or over budget")
    counts = {code: sum(type(kit) is dict and kit.get("jurisdiction") == code for kit in kits)
              for code in JURISDICTIONS}
    unknown = sorted({kit.get("jurisdiction") for kit in kits if type(kit) is dict}
                     - set(JURISDICTIONS))
    require(not unknown, "compliance kit portfolio names an unnamed jurisdiction")
    missing = [code for code in JURISDICTIONS if not counts[code]]
    require(not missing, "compliance kit portfolio omits a jurisdiction: " + ",".join(missing))
    duplicated = [code for code in JURISDICTIONS if counts[code] > 1]
    require(not duplicated, "compliance kit portfolio duplicates a jurisdiction: " + ",".join(duplicated))
    verdicts = [validate_kit(kit) for kit in kits]
    require(sum(verdict["row_count"] for verdict in verdicts) <= MAX_ROWS_PER_PORTFOLIO,
            "compliance kit portfolio row budget exceeded")
    areas = {category for verdict in verdicts for category in verdict["categories_covered"]}
    return {
        "schema": PORTFOLIO_TAG,
        "jurisdictions": list(JURISDICTIONS),
        "kit_count": len(verdicts),
        "row_count": sum(verdict["row_count"] for verdict in verdicts),
        "unreviewed_rows": sum(verdict["unreviewed_rows"] for verdict in verdicts),
        "declared_reviewed_rows": sum(verdict["declared_reviewed_rows"] for verdict in verdicts),
        "categories_covered": sorted(areas),
        "all_named_categories_present": areas == set(CATEGORIES),
        "requirement_ids": sorted({value for verdict in verdicts for value in verdict["requirement_ids"]}),
        "kits_identify_release_and_scope": all(verdict["kit_identifies_release_and_scope"]
                                               for verdict in verdicts),
        "verdicts": verdicts,
        "clause_applicability": "NOT VERIFIED",
        "reviewed_kit_evidence": NOT_RUN,
        "independent_legal_review": NOT_RUN,
        "legal_compliance_claim": NO_CLAIM,
        "acceptance": NOT_RUN,
    }


def validate_portfolio_records(records):
    """Aggregate the portfolio over authored candidate records instead of bare envelopes."""
    return validate_portfolio([kit_of(record) for record in records])
