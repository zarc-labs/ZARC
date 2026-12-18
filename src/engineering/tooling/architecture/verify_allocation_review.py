# SPDX-License-Identifier: Apache-2.0
"""Require a recorded, provenance-bound review disposition per blanket allocation.

What the gate records is a *reviewer identity*, not a human being. `Reviewer` is
mandatory and the disposition must bind the digest of the requirement text,
acceptance and winning rule, but the identity may be a delegated-owner record
executed by an agent. At the revision this text was written, every row of
`allocation-review.csv` carries exactly that kind of delegated, agent-executed
disposition and no row records an independent human review; the numbers are
recomputed from the data by `tests/test_review_provenance_truth.py`, which refuses
any document that claims human review for rows recorded as AI-delegated. Whether a
genuinely independent human assessed these allocations remains OPEN and is not
something this gate can settle.

`allocation-rules.csv` contains rules whose `Any_Keyword` column is empty. Such a
rule matches every requirement in its family, so the allocation it produces is a
family default, not a reading of the requirement. This gate makes that debt
mechanically visible: the generator records the winning rule and its basis per row,
this verifier re-derives the same result from the rules file, and every
blanket-allocated requirement must carry a review record in
`docs/architecture/5.0.0/review/allocation-review.csv`.

A record seeded as `UNREVIEWED` is not a sign-off, so the gate FAILS until a
reviewer identity records a disposition. Importing this module verifies nothing, and
a pass here still asserts nothing about implementation, acceptance or independence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from engineering.tooling.architecture import gen_architecture_traceability as gen

ROOT = Path(__file__).resolve().parents[4]
REVIEW_STATUS = gen.UNREVIEWED
DATE_FIELDS = ("Review_Date",)


def review_path(root: Path) -> Path:
    return resolve(root, gen.ALLOCATION_REVIEWS)


def trace_path(root: Path) -> Path:
    return resolve(root, gen.OUT)


def resolve(root: Path, path: Path) -> Path:
    """Rebase one of the generator's absolute input paths onto `root`."""
    return Path(root) / Path(path).relative_to(gen.ROOT)


def review_basis(req: dict, rule: dict) -> str:
    """Digest of the exact decision a reviewer signed: text, acceptance and outcome."""
    payload = "\0".join(
        [req["ID"], req["Requirement"], req["Acceptance"], rule["Rule_ID"]]
        + [rule[field] for field in gen.ALLOCATION_FIELDS]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def derive(root: Path) -> tuple[dict, dict, dict, dict]:
    """Re-apply the controlled rules to the controlled register from source."""
    reqs = {r["ID"]: r for r in gen.read_csv(resolve(root, gen.REQ))}
    rules = gen.read_csv(resolve(root, gen.RULES))
    winners: dict[str, dict] = {}
    for req in reqs.values():
        rule = gen.choose_rule(rules, req)
        if rule is not None:
            winners[req["ID"]] = rule
    trace = {r["Requirement_ID"]: r for r in read_rows(trace_path(root))}
    reviews = read_rows(review_path(root))
    return reqs, winners, trace, {r["Requirement_ID"]: r for r in reviews}


def read_rows(path: Path) -> list[dict]:
    if not Path(path).is_file():
        return []
    with Path(path).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def blanket_ids(winners: dict) -> list[str]:
    return sorted(rid for rid, rule in winners.items() if gen.is_blanket(rule))


def clause_trace_path(root: Path) -> Path:
    return resolve(root, gen.CL_OUT)


# --- blanket-allocated clause rows: declared out of this gate's obligation set -------
# `check()` derives its obligation population from the requirement register and
# `allocation-review.csv` is keyed on `Requirement_ID`, so a clause decided by a
# keyword-free rule is not covered by either. `verify_clause_review.py` reviews every
# frozen clause, but a clause review record binds the clause text
# (`Scope`/`Requirement`/`Acceptance`) and carries no winning-rule identity or
# `Allocation_Basis`, so nothing there distinguishes a blanket clause row from a
# keyword-matched one. Rather than fabricate review records for them, the blanket clause
# population is declared out of scope here, per identity and with a reason. The list is
# compared against the population recomputed from `clause-traceability.csv`, so a new
# blanket-allocated clause turns this gate red until it is brought into an obligation set
# or declared here. Declaring a row out of scope records no review and grants no
# acceptance; independent review of these rows remains OPEN.
CLAUSE_BLANKET_REASON = (
    "Blanket clause allocation is outside the requirement-keyed obligation set of "
    "allocation-review.csv; the clause carries a delegated-owner clause review record "
    "bound to clause text only, not a rule-bound blanket allocation review. "
    "Independent review of these rows is not recorded and remains OPEN.")
CLAUSE_BLANKET_OUT_OF_SCOPE: dict[str, str] = {
    cid: CLAUSE_BLANKET_REASON for cid in (
        "ZARC-ENG-016.1", "ZARC-GOV-001.1", "ZARC-GOV-003.1", "ZARC-INT-001.1",
        "ZARC-INT-003.1", "ZARC-PL-024.1", "ZARC-PRF-001.1", "ZARC-PRF-003.1",
        "ZARC-R3-CO-02.1", "ZARC-R3-CO-05.1", "ZARC-R3-EC-01.1", "ZARC-R3-EC-03.1",
        "ZARC-R3-GV-05.1", "ZARC-R3-GV-06.1", "ZARC-R3-GV-07.1", "ZARC-SEC-001.1",
        "ZARC-SUP-004.1", "ZARC-SYS-003.1", "ZARC-SYS-017.1",
    )
}


def blanket_clause_ids(root: Path) -> list[str]:
    """Blanket-allocated clause identities recomputed from the published artefact."""
    rows = read_rows(clause_trace_path(root))
    if not rows:
        return []
    if any("Allocation_Basis" not in row for row in rows):
        raise ValueError(f"{clause_trace_path(root).relative_to(root)}: no Allocation_Basis column")
    return sorted(row["Clause_ID"] for row in rows
                  if row.get("Allocation_Basis") == gen.BLANKET_DEFAULT)


def check_clause_scope(root: Path) -> tuple[list[str], list[str]]:
    """Return (findings, recomputed blanket clause ids); no clause is reviewed here."""
    path = clause_trace_path(root)
    if not Path(path).is_file():
        # Fixture roots without a clause artefact carry no clause population to police;
        # the published package always has one (asserted by tests/test_review_provenance_truth.py).
        return [], []
    try:
        blanket = blanket_clause_ids(root)
    except ValueError as error:
        return [str(error)], []
    errors: list[str] = []
    undeclared = sorted(set(blanket) - set(CLAUSE_BLANKET_OUT_OF_SCOPE))
    stale = sorted(set(CLAUSE_BLANKET_OUT_OF_SCOPE) - set(blanket))
    for cid in undeclared:
        errors.append(f"{cid}: blanket-allocated clause has no declared scope decision; "
                      "bring it into an obligation set or declare it out of scope with a reason")
    for cid in stale:
        errors.append(f"{cid}: declared out of scope as a blanket clause but the artefact no "
                      f"longer allocates it that way; remove the declaration")
    for cid, reason in sorted(CLAUSE_BLANKET_OUT_OF_SCOPE.items()):
        if not reason.strip():
            errors.append(f"{cid}: out-of-scope declaration carries no reason")
    return errors, blanket


def check(root: Path = ROOT) -> tuple[list[str], dict]:
    """Return (errors, counts). Errors are findings; nothing here grants approval."""
    errors: list[str] = []
    reqs, winners, trace, review_rows = derive(root)
    raw_reviews = read_rows(review_path(root))
    rules = gen.read_csv(resolve(root, gen.RULES))
    blanket = blanket_ids(winners)
    blanket_set = set(blanket)

    counts = {
        "requirements": len(reqs),
        "allocated": len(winners),
        "semantic": len(winners) - len(blanket),
        "blanket": len(blanket),
        "blanket_component": sum(
            1 for rid in blanket if winners[rid]["Disposition"] == "COMPONENT"),
        "blanket_family": sum(1 for rid in blanket
                              if gen.blanket_kind(winners[rid], rid) == gen.FAMILY_DEFAULT),
        "blanket_identity": sum(1 for rid in blanket
                                if gen.blanket_kind(winners[rid], rid) == gen.IDENTITY_DEFAULT),
        "keyword_free_rules": sum(1 for rule in rules if gen.is_blanket(rule)),
        "rules": len(rules),
        "records": len(raw_reviews),
        "unreviewed": 0,
        "blanket_clauses": 0,
        "blanket_clause_declared": len(CLAUSE_BLANKET_OUT_OF_SCOPE),
    }
    if not trace:
        errors.append(f"{trace_path(root).relative_to(root)}: missing or empty; "
                      "the published allocation artefact carries no provenance to check")

    if not review_path(root).is_file():
        errors.append(f"{review_path(root).relative_to(root)}: missing; "
                      f"{len(blanket)} blanket-allocated requirements need a review record")
        return errors, counts

    with review_path(root).open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        header = tuple(reader.fieldnames or ())
    if header != tuple(gen.REVIEW_HEADER):
        errors.append(f"allocation-review.csv: header {header} does not bind "
                      "reviewers to the reviewed allocation")
        return errors, counts

    # The published artefact must agree with the rules it was generated from, and a
    # rule that carries no keyword may not be published as a semantic match.
    for rid, rule in sorted(winners.items()):
        row = trace.get(rid)
        if row is None:
            continue
        basis = gen.match_basis(rule)
        if row.get("Allocation_Rule_ID") != rule["Rule_ID"]:
            errors.append(f"{rid}: artefact records rule {row.get('Allocation_Rule_ID')}, "
                          f"rules file decides {rule['Rule_ID']}")
        if row.get("Allocation_Basis") != basis:
            errors.append(f"{rid}: artefact claims {row.get('Allocation_Basis')}, "
                          f"winning rule {rule['Rule_ID']} is {basis}")

    seen = Counter(r["Requirement_ID"] for r in raw_reviews)
    for rid, times in sorted(seen.items()):
        if times > 1:
            errors.append(f"{rid}: {times} allocation review records")
    for rid in sorted(set(review_rows) - blanket_set):
        errors.append(f"{rid}: review record for a requirement that is not "
                      "blanket-allocated; remove it or fix the rule")
    for rid in blanket:
        if rid not in review_rows:
            errors.append(f"{rid}: blanket allocation by {winners[rid]['Rule_ID']} "
                          "has no review record")

    for rid in blanket:
        record = review_rows.get(rid)
        if record is None:
            continue
        disposition = record["Review_Disposition"]
        rule = winners[rid]
        # A record may not relabel how it was allocated.
        if record["Winning_Rule_ID"] != rule["Rule_ID"]:
            errors.append(f"{rid}: review record names rule {record['Winning_Rule_ID']}, "
                          f"current winning rule is {rule['Rule_ID']}")
        if record["Allocation_Basis"] != gen.BLANKET_DEFAULT:
            errors.append(f"{rid}: record claims {record['Allocation_Basis']} but winning "
                          f"rule {rule['Rule_ID']} carries no Any_Keyword (BLANKET_DEFAULT)")
        if record["Blanket_Kind"] != gen.blanket_kind(rule, rid):
            errors.append(f"{rid}: record Blanket_Kind {record['Blanket_Kind']!r} does not "
                          f"match rule {rule['Rule_ID']} family {rule['Family']!r}")
        if disposition == REVIEW_STATUS:
            counts["unreviewed"] += 1
            errors.append(f"{rid}: blanket allocation by {rule['Rule_ID']} has no "
                          "recorded review disposition (UNREVIEWED)")
            continue
        if disposition not in gen.REVIEWED_DISPOSITIONS:
            errors.append(f"{rid}: unknown Review_Disposition {disposition!r}")
            continue
        if not record["Reviewer"].strip():
            errors.append(f"{rid}: {disposition} requires a named Reviewer")
        if not is_iso_date(record["Review_Date"]):
            errors.append(f"{rid}: {disposition} requires an ISO Review_Date")
        if disposition == "DEFERRED_CHANGE_REQUEST" and not record["Change_Request"].strip():
            errors.append(f"{rid}: DEFERRED_CHANGE_REQUEST requires a Change_Request reference")
        if record["Reviewed_Basis"] != review_basis(reqs[rid], rule):
            errors.append(f"{rid}: sign-off is not bound to the current requirement text "
                          "and allocation; it must be re-reviewed")

    clause_errors, clause_blanket = check_clause_scope(root)
    errors.extend(clause_errors)
    counts["blanket_clauses"] = len(clause_blanket)
    counts["blanket_clause_declared"] = len(CLAUSE_BLANKET_OUT_OF_SCOPE)
    return errors, counts


def is_iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value.strip()).isoformat() == value.strip()
    except ValueError:
        return False


def seed_plan(root: Path = ROOT) -> list[dict]:
    """Current blanket inventory; existing recorded dispositions are preserved."""
    reqs, winners, _, _ = derive(root)
    existing = {r["Requirement_ID"]: r for r in read_rows(review_path(root))}
    records = []
    for rid in blanket_ids(winners):
        rule = winners[rid]
        prior = existing.get(rid, {})
        reviewed = prior.get("Review_Disposition") in gen.REVIEWED_DISPOSITIONS
        records.append({
            "Requirement_ID": rid,
            "Winning_Rule_ID": rule["Rule_ID"],
            "Rule_Family": rule["Family"],
            "Allocation_Basis": gen.BLANKET_DEFAULT,
            "Blanket_Kind": gen.blanket_kind(rule, rid),
            "Disposition": rule["Disposition"],
            "Component_ID": rule["Component_ID"],
            "Reviewed_Basis": review_basis(reqs[rid], rule),
            "Review_Disposition": prior.get("Review_Disposition") or gen.UNREVIEWED,
            "Reviewer": prior.get("Reviewer", "") if reviewed else "",
            "Review_Date": prior.get("Review_Date", "") if reviewed else "",
            "Change_Request": prior.get("Change_Request", "") if reviewed else "",
            "Review_Note": prior.get("Review_Note", "") if reviewed else "",
        })
    return records


def write_review_records(root: Path, records: list[dict]) -> None:
    path = review_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    gen.write_csv(path, list(gen.REVIEW_HEADER), records)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", action="store_true",
                    help="write the blanket allocation review inventory; new rows are UNREVIEWED")
    args = ap.parse_args(argv)

    if args.seed:
        records = seed_plan(ROOT)
        write_review_records(ROOT, records)
        pending = sum(1 for r in records if r["Review_Disposition"] == gen.UNREVIEWED)
        print(f"Seeded {len(records)} blanket allocation review records; "
              f"{pending} UNREVIEWED. No allocation was marked reviewed.")
        return 0

    errors, counts = check(ROOT)
    print("Allocation basis summary")
    print(f"  Requirements in register: {counts['requirements']}")
    print(f"  Allocated: {counts['allocated']}")
    print(f"  SEMANTIC_KEYWORD (a keyword matched): {counts['semantic']}")
    print(f"  BLANKET_DEFAULT (keyword-free catch-all won): {counts['blanket']}")
    print(f"  BLANKET_DEFAULT with Disposition=COMPONENT: {counts['blanket_component']}")
    print(f"  BLANKET_DEFAULT by kind: family default {counts['blanket_family']}, "
          f"identity default {counts['blanket_identity']}")
    print(f"  Keyword-free rules: {counts['keyword_free_rules']}/{counts['rules']}")
    print(f"  Review records: {counts['records']}, outstanding sign-off: {counts['unreviewed']}")
    print(f"  Blanket-allocated clauses outside this obligation set: "
          f"{counts['blanket_clauses']}/{counts['blanket_clause_declared']} declared out of "
          "scope with a reason; none of them is reviewed by that declaration.")
    if not errors:
        print("PASS: every blanket-allocated requirement carries a bound review disposition.")
        print("Review dispositions are not acceptance, not implementation evidence and not"
          " evidence of an independent human review; independence remains OPEN.")
        return 0
    print(f"FAIL: {len(errors)} allocation review finding(s).", file=sys.stderr)
    shown = 30
    for message in errors[:shown]:
        print(f"  - {message}", file=sys.stderr)
    if len(errors) > shown:
        print(f"  - ... and {len(errors) - shown} more", file=sys.stderr)
    print(f"GATE RED BY DESIGN: {counts['unreviewed']} of {counts['blanket']} "
          "blanket-allocated requirements have no recorded review disposition. "
          "This gate requires a recorded reviewer-identity disposition per row "
          "(delegated, agent-executed owner records are permitted and must disclose "
          "their delegation); it does not certify that any allocation is semantically "
          "correct and it records no independent human review.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
