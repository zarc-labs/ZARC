"""Check scoped positive, negative and boundary unit evidence without granting acceptance."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from engineering.output_policy import add_read_only_option, dry_run_notice, resolve_report_path
from engineering.local_exchange.serialization import sha256_object

CATEGORIES = ("positive", "negative", "boundary")


def digest(value):
    # Canonical shared encoding (sorted keys, compact separators, ensure_ascii=False,
    # allow_nan=False, UTF-8), identical to structural_coverage_gate.digest so both
    # gates agree on the bytes they hash.
    return sha256_object(value)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def text(value):
    return type(value) is str and 0 < len(value.strip()) <= 512 and len(value) <= 512


def check_categories(register, execution, plan, expected_plan_sha256):
    """Use a separately pinned scope plan and recorded exact-revision unit outcomes.

    Plan approval identities are supplied references, not signatures verified here.
    The CLI additionally reconstructs the execution trace from the clean checkout.
    """
    identity = {k: register[k] for k in ("source_commit", "requirements_manifest_sha256")}
    require(type(plan) is dict and set(plan) == {"schema", *identity, "profile",
            "configuration_sha256", "rows"} and plan["schema"] == "zarc.test-category-plan/1"
            and all(plan[k] == v for k, v in identity.items())
            and text(plan["profile"]) and pin(plan["configuration_sha256"])
            and pin(expected_plan_sha256) and digest(plan) == expected_plan_sha256,
            "category plan identity or scope mismatch")
    require(execution.get("schema") == "zarc.unit-execution/1"
            and all(execution.get(k) == v for k, v in identity.items())
            and execution.get("acceptance") == "NOT RUN", "execution identity mismatch")
    outcomes = execution["test_outcomes"]
    require(type(outcomes) is dict, "invalid execution outcomes")
    controlled = {r["id"]: r for r in register["rows"]}
    require(len(controlled) == len(register["rows"]), "duplicate controlled ID")
    require(type(plan["rows"]) is list and len(plan["rows"]) <= len(controlled), "invalid plan inventory")
    scoped = {}
    for row in plan["rows"]:
        require(type(row) is dict and set(row) == {"requirement_id", "applicability", "owner",
                "rationale", "approval_sha256", "categories"}, "invalid category plan row")
        rid = row["requirement_id"]
        require(type(rid) is str and rid in controlled and rid not in scoped
                and text(row["owner"]) and text(row["rationale"]), "invalid scope disposition")
        state = row["applicability"]
        require(state in ("APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED")
                and type(row["categories"]) is dict and set(row["categories"]) <= set(CATEGORIES),
                "invalid applicability or category inventory")
        require(pin(row["approval_sha256"]) if state != "UNRESOLVED"
                else row["approval_sha256"] is None, "invalid scope approval reference")
        require(state == "APPLICABLE" or not row["categories"], "categories outside applicable scope")
        scoped[rid] = row
    evidence = digest(execution)
    results = []
    for rid, item in controlled.items():
        row = scoped.get(rid)
        state = row["applicability"] if row else "UNRESOLVED"
        results_row = {"requirement_id": rid, "acceptance_criteria": item["acceptance_criteria"],
                       "profile": plan["profile"], "configuration_sha256": plan["configuration_sha256"],
                       "applicability": state, "scope_disposition": row, "categories": {},
                       "verdict": "BLOCKED"}
        if state == "NOT_APPLICABLE":
            results_row["verdict"] = "NOT APPLICABLE"
        elif state == "APPLICABLE":
            link = (item.get("candidate") or {}).get("additional_links", {})
            allowed = set(link.get("unit_test_ids", []))
            for category in CATEGORIES:
                case = row["categories"].get(category)
                result = {"verdict": "BLOCKED", "reason": "category missing"}
                if case is not None:
                    require(type(case) is dict and set(case) == {"test_ids", "waiver"}
                            and type(case["test_ids"]) is list, "invalid test category")
                    ids = case["test_ids"]
                    require(all(type(t) is str and t in allowed for t in ids)
                            and len(ids) == len(set(ids)), "unlinked or duplicate test selector")
                    waiver = case["waiver"]
                    require(bool(ids) != (waiver is not None), "choose tests or a waiver")
                    if waiver is not None:
                        require(type(waiver) is dict and set(waiver) == {"reviewer", "basis", "approval_sha256"}
                                and text(waiver["reviewer"]) and text(waiver["basis"])
                                and pin(waiver["approval_sha256"]), "invalid waiver reference")
                        result = {"verdict": "NOT APPLICABLE", "waiver": waiver}
                    else:
                        tests = [{"test_id": t, "outcome": outcomes.get(t, "NOT RUN"),
                                  "evidence_id": digest({"execution_sha256": evidence, "test_id": t})}
                                 for t in ids]
                        result = {"verdict": "PASS" if all(t["outcome"] == "PASS" for t in tests)
                                  else "BLOCKED", "tests": tests}
                results_row["categories"][category] = result
            # A waiver records a scope disposition; it never executes a test. At least
            # one category must be backed by a passing recorded test outcome, otherwise
            # the requirement carries no executed evidence and stays blocked.
            verified = sorted(name for name, case in results_row["categories"].items()
                              if case["verdict"] == "PASS" and case.get("tests"))
            unverified = sorted(name for name, case in results_row["categories"].items()
                                if case["verdict"] not in ("PASS", "NOT APPLICABLE"))
            results_row["executed_pass_categories"] = verified
            results_row["unverified_categories"] = unverified
            if verified and not unverified:
                results_row["verdict"] = "PASS"
            else:
                results_row["reason"] = ("NO_EXECUTED_PASSING_TEST" if not verified
                                         else "UNVERIFIED_CATEGORY_DISPOSITION")
        results.append(results_row)
    blocked = [r["requirement_id"] for r in results if r["verdict"] == "BLOCKED"]
    return {"schema": "zarc.test-category-review/1", **identity, "plan_sha256": expected_plan_sha256,
            "execution_sha256": evidence, "rows": results, "blocked_ids": blocked,
            "development_verdict": "BLOCKED" if blocked or execution.get("development_verdict") != "PASS" else "PASS",
            "approval_authenticity": "NOT VERIFIED", "acceptance": "NOT RUN"}


def main():
    # Absolute targets. These three modules live in engineering.pipeline and no module of that
    # name exists in this package, so the sibling form raised ModuleNotFoundError before argparse
    # could print usage: `python -m <this module> --help` failed on the first import before this
    # change. The defect survived because nothing executes this entry point --
    # tests/test_test_category_gate.py imports check_categories and digest only and never calls
    # main(), and no workflow names this CLI.
    from engineering.pipeline.generate_implementation_register import make
    from engineering.pipeline.record_unit_execution import checkout_identity
    from engineering.pipeline.reconcile_completion import reconcile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    add_read_only_option(parser)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    args.out = resolve_report_path(args.out, Path(__file__).resolve().parents[4],
                               usage=parser.error)
    revision = checkout_identity(root)
    register = make(root)
    execution = json.loads(args.execution.read_text(encoding="utf-8"))
    reconcile(register, execution)
    report = check_categories(register, execution, json.loads(args.plan.read_text(encoding="utf-8")),
                              args.plan_sha256)
    if checkout_identity(root) != revision or report["source_commit"] != revision:
        raise ValueError("checkout changed during category review")
    if not dry_run_notice(args.out, dry_run=args.dry_run):
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, sort_keys=True, indent=2)
            handle.write("\n")
    return int(report["development_verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
