# SPDX-License-Identifier: Apache-2.0
"""Require a recorded human review for every blanket-allocated requirement.

`allocation-rules.csv` contains rules whose `Any_Keyword` column is empty. Such a
rule matches every requirement in its family, so the allocation it produces is a
family default, not a reading of the requirement. This gate makes that debt
mechanically visible: the generator records the winning rule and its basis per row,
this verifier re-derives the same result from the rules file, and every
blanket-allocated requirement must carry a review record in
`docs/architecture/5.0.0/review/allocation-review.csv`.

A record seeded as `UNREVIEWED` is not a sign-off, so the gate FAILS until a named
reviewer records a disposition. Importing this module verifies nothing, and a pass
here still asserts nothing about implementation or acceptance.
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

    return errors, counts


def is_iso_date(value: str) -> bool:
    try:
        return date.fromisoformat(value.strip()).isoformat() == value.strip()
    except ValueError:
        return False


def seed_plan(root: Path = ROOT) -> list[dict]:
    """Current blanket inventory; existing human dispositions are preserved."""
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
    if not errors:
        print("PASS: every blanket-allocated requirement carries a bound review disposition.")
        print("Review dispositions are not acceptance and not implementation evidence.")
        return 0
    print(f"FAIL: {len(errors)} allocation review finding(s).", file=sys.stderr)
    shown = 30
    for message in errors[:shown]:
        print(f"  - {message}", file=sys.stderr)
    if len(errors) > shown:
        print(f"  - ... and {len(errors) - shown} more", file=sys.stderr)
    print(f"GATE RED BY DESIGN: {counts['unreviewed']} of {counts['blanket']} "
          "blanket-allocated requirements have no recorded review disposition. "
          "This gate requires a named human disposition per row; it does not certify "
          "that any allocation is semantically correct.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
