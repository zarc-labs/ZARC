# SPDX-License-Identifier: Apache-2.0
"""ZARC-ADOPT-010: bounded hardware lifecycle change assessment.

Inputs are declared inventories and review records, not authenticated vendor
statements. This evaluator cannot authorize substitutions or qualify hardware.
"""
import argparse
from copy import deepcopy
import json

from .profile_budget import digest, fingerprint, identity, read_pinned, require

DOMAINS = ("electrical", "timing", "software", "safety", "environmental")
PHYSICAL = {"electrical", "timing", "environmental"}
MAX_COMPONENTS = 128
MAX_ERRATA = 256


def exact(value, keys, reason):
    require(type(value) is dict and set(value) == set(keys), reason)


def identities(record, fields):
    require(all(identity(record[k]) for k in fields), "invalid hardware identity")


def inventory(value):
    exact(value, ("schema", "target", "board", "configuration_sha256", "components"),
          "invalid hardware inventory")
    require(value["schema"] == "zarc.hardware-inventory/1"
            and identity(value["target"]) and digest(value["configuration_sha256"]),
            "invalid target or configuration")
    board = value["board"]
    exact(board, ("manufacturer", "part", "revision", "design_sha256"),
          "invalid board record")
    identities(board, ("manufacturer", "part", "revision"))
    require(digest(board["design_sha256"]), "board design identity required")
    components = value["components"]
    require(type(components) is dict and 1 <= len(components) <= MAX_COMPONENTS,
            "bounded component inventory required")
    blockers = []
    for slot, component in sorted(components.items()):
        require(identity(slot), "invalid component location")
        exact(component, ("manufacturer", "part", "stepping", "datasheet_sha256",
                          "errata_catalog_sha256", "errata", "safety_document"),
              "invalid component record")
        identities(component, ("manufacturer", "part", "stepping"))
        require(digest(component["datasheet_sha256"]), "datasheet identity required")
        catalog = component["errata_catalog_sha256"]
        require(catalog is None or digest(catalog), "invalid errata catalog identity")
        if catalog is None:
            blockers.append({"slot": slot, "reason": "ERRATA_CATALOG_UNAVAILABLE"})
        errata = component["errata"]
        require(type(errata) is dict and len(errata) <= MAX_ERRATA,
                "invalid errata inventory")
        require(catalog is not None or not errata, "errata require catalog identity")
        for identifier, item in sorted(errata.items()):
            require(identity(identifier), "invalid erratum identity")
            exact(item, ("disposition", "review_sha256"), "invalid erratum record")
            state = item["disposition"]
            require(state in ("UNKNOWN", "AFFECTED_OPEN", "NOT_AFFECTED", "MITIGATED"),
                    "invalid erratum disposition")
            pin = item["review_sha256"]
            require(pin is None or digest(pin), "invalid erratum review reference")
            if state in ("NOT_AFFECTED", "MITIGATED"):
                require(digest(pin), "erratum disposition requires review evidence")
            else:
                blockers.append({"slot": slot, "erratum": identifier,
                                 "reason": state})
        safety = component["safety_document"]
        exact(safety, ("state", "document_sha256", "review_sha256"),
              "invalid safety document record")
        state = safety["state"]
        require(state in ("AVAILABLE", "NOT_APPLICABLE", "UNAVAILABLE"),
                "invalid safety document applicability")
        require(safety["review_sha256"] is None or digest(safety["review_sha256"]),
                "invalid safety review identity")
        if state == "AVAILABLE":
            require(digest(safety["document_sha256"]), "safety document identity required")
            if safety["review_sha256"] is None:
                blockers.append({"slot": slot, "reason": "SAFETY_DOCUMENT_UNREVIEWED"})
        else:
            require(safety["document_sha256"] is None, "excluded document must be absent")
            if state == "NOT_APPLICABLE":
                require(digest(safety["review_sha256"]), "exclusion requires review evidence")
            else:
                blockers.append({"slot": slot, "reason": "SAFETY_DOCUMENT_UNAVAILABLE"})
    return blockers


def changes_between(previous, current):
    """Derive impact domains conservatively from exact inventory differences."""
    changes = []
    def add(key, kind, before, after, domains):
        changes.append({"id": key, "kind": kind, "before_sha256": fingerprint(before),
                        "after_sha256": fingerprint(after), "required_domains": list(domains)})
    if previous["board"] != current["board"]:
        add("board", "BOARD_REVISION_OR_DESIGN", previous["board"], current["board"], DOMAINS)
    if previous["configuration_sha256"] != current["configuration_sha256"]:
        add("configuration", "CONFIGURATION", previous["configuration_sha256"],
            current["configuration_sha256"], DOMAINS)
    old, new = previous["components"], current["components"]
    for slot in sorted(set(old) | set(new)):
        a, b = old.get(slot), new.get(slot)
        if a == b:
            continue
        key = "component/" + slot
        if a is None or b is None:
            add(key, "ADDED" if a is None else "REMOVED", a, b, DOMAINS)
            continue
        if (a["manufacturer"], a["part"]) != (b["manufacturer"], b["part"]):
            kind = "SUBSTITUTION"
        elif a["stepping"] != b["stepping"]:
            kind = "SILICON_STEPPING"
        else:
            kind = "DOCUMENT_OR_ERRATA_CHANGE"
        # Even a document-only change can revise electrical, environmental or
        # timing limits; do not silently narrow the review scope.
        add(key, kind, a, b, DOMAINS)
    return changes


def evaluate(previous, current, review=None):
    """Return digest-bound change inventory and candidate-only review result."""
    inventory(previous)
    blockers = inventory(current)
    require(previous["target"] == current["target"], "cross-target comparison refused")
    previous_pin, current_pin = fingerprint(previous), fingerprint(current)
    changes = changes_between(previous, current)
    change_set = {"previous_sha256": previous_pin, "current_sha256": current_pin,
                  "changes": changes}
    change_pin = fingerprint(change_set)
    review_rows = {}
    decision = "MISSING"
    if review is not None:
        exact(review, ("schema", "change_set_sha256", "decision", "reviewer",
                       "review_id", "changes"), "invalid change review")
        require(review["schema"] == "zarc.hardware-change-review/1"
                and review["change_set_sha256"] == change_pin
                and review["decision"] in ("APPROVED", "REJECTED")
                and identity(review["reviewer"]) and identity(review["review_id"]),
                "review scope mismatch")
        decision = review["decision"]
        require(type(review["changes"]) is dict
                and set(review["changes"]) <= {row["id"] for row in changes},
                "review includes unknown change")
        for key, row in review["changes"].items():
            exact(row, ("impact_sha256", "regressions"), "invalid change impact")
            require(digest(row["impact_sha256"]) and type(row["regressions"]) is dict
                    and set(row["regressions"]) <= set(DOMAINS),
                    "invalid impact or regression inventory")
            for domain, reg in row["regressions"].items():
                exact(reg, ("verdict", "environment", "artifact_sha256"),
                      "invalid regression record")
                require(reg["verdict"] in ("PASS", "FAIL", "NOT_RUN")
                        and reg["environment"] in ("HOST", "SIL", "PHYSICAL")
                        and (digest(reg["artifact_sha256"]) if reg["verdict"] != "NOT_RUN"
                             else reg["artifact_sha256"] is None),
                        "invalid regression evidence")
            review_rows[key] = row
    if decision != "APPROVED":
        blockers.append({"reason": "CHANGE_REVIEW_" + decision})
    for change in changes:
        key = change["id"]
        row = review_rows.get(key)
        if row is None:
            blockers.append({"change": key, "reason": "IMPACT_REVIEW_MISSING"})
            continue
        for domain in change["required_domains"]:
            reg = row["regressions"].get(domain)
            if reg is None or reg["verdict"] != "PASS":
                blockers.append({"change": key, "domain": domain,
                                 "reason": "REGRESSION_MISSING" if reg is None else reg["verdict"]})
            elif domain in PHYSICAL and reg["environment"] != "PHYSICAL":
                blockers.append({"change": key, "domain": domain,
                                 "reason": "PHYSICAL_REGRESSION_REQUIRED"})
    record = {"schema": "zarc.hardware-change-assessment/1",
              "requirement": "ZARC-ADOPT-010", "target": current["target"],
              **change_set, "change_set_sha256": change_pin,
              "declared_review": deepcopy(review), "blockers": blockers,
              "status": "BLOCKED" if blockers else "CANDIDATE_REVIEW_COMPLETE",
              "vendor_inventory_authentication": "NOT ASSERTED",
              "review_authentication": "NOT ASSERTED",
              "physical_qualification": "NOT RUN", "substitution_authority": False,
              "acceptance": "NOT RUN"}
    return {"record": record, "sha256": fingerprint(record)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    from pathlib import Path
    for name in ("previous", "current"):
        parser.add_argument("--" + name, type=Path, required=True)
        parser.add_argument("--" + name + "-sha256", required=True)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--review-sha256")
    args = parser.parse_args()
    if bool(args.review) != bool(args.review_sha256):
        parser.error("review and its file digest must be supplied together")
    try:
        result = evaluate(read_pinned(args.previous, args.previous_sha256),
                          read_pinned(args.current, args.current_sha256),
                          read_pinned(args.review, args.review_sha256) if args.review else None)
    except (ValueError, OSError, TypeError, RecursionError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return 0 if result["record"]["status"] == "CANDIDATE_REVIEW_COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
