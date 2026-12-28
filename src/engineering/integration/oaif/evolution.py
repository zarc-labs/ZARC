# SPDX-License-Identifier: Apache-2.0
"""OAIF2-084 evolution classification for two pinned declarations sharing one id.

The pinned 5.0.0 specification (`specification/semantics.md` section 3, exercised by
`conformance/evolution-cases.json`) declares a closed change vocabulary -- `version_changed`;
`member_added`, `member_removed`, `member_changed`; the same triplet over named types, facets and
profiles; and `other_changed` for any remaining declared difference -- and five change classes,
with subtraction taking precedence over addition so a release that removes a member cannot be
described as additive because it added another. Two different ids are not evolution; they are
different interfaces.

This module is the consumer-side reading of that clause. It is deliberately separate from the
comparison status in `contracts.candidate_comparison`, which answers "does the peer see the same
pinned release" over edition axes; the specification states the R7 comparison status "does not
substitute for this classification", and neither function's output feeds the other.

A change class is never an interoperability verdict -- the clause forbids emitting one, and this
module carries no compatibility field at all; every record it returns marks the interop question
`NOT_ASSESSED` and the conformance claim `NONE`. Nothing here admits, approves or qualifies.
"""
from __future__ import annotations

import hashlib
from typing import Any, Mapping

import engineering.integration.oaif.authority as auth
from engineering.integration.oaif.canonical import parse_json

EVOLUTION_CASES_PATH = "conformance/evolution-cases.json"

#: `semantics.md` section 3's closed vocabulary, in the order the published change lists use.
CHANGE_VOCABULARY = (
    "version_changed",
    "member_added", "member_removed", "member_changed",
    "type_added", "type_removed", "type_changed",
    "facet_added", "facet_removed", "facet_changed",
    "profile_added", "profile_removed", "profile_changed",
    "other_changed",
)

#: The five classes plus the different-id refusal; there is no sixth disposition.
CHANGE_CLASSES = ("IDENTICAL", "VERSION_ONLY", "ADDITIVE", "SUBTRACTIVE", "MUTATIVE", "REFUSE")

#: Declaration sections whose membership changes carry their own vocabulary triplet.
_DIFF_SECTIONS = (("members", "member"), ("types", "type"), ("facets", "facet"))


class EvolutionError(ValueError):
    """The inputs are not two declarations the classifier may compare at all."""


def _references(name: str, types: Mapping[str, Any], members: Mapping[str, Any]) -> list[str]:
    """Declarations whose reference slots select the type `name` (exact slot match)."""
    found: list[str] = []
    for member_name, spec in sorted(members.items()):
        if not isinstance(spec, Mapping):
            continue
        slots = [spec.get(key) for key in ("type", "input", "output", "feedback")]
        slots.extend((spec.get("errors") or {}).values() if isinstance(spec.get("errors"), Mapping)
                     else [])
        if name in slots:
            found.append(f"members.{member_name}")
    for type_name, spec in sorted(types.items()):
        if type_name == name or not isinstance(spec, Mapping):
            continue
        slots = [spec.get(key) for key in ("items", "value", "element", "base")]
        slots.extend((spec.get("variants") or {}).values() if isinstance(spec.get("variants"),
                                                                       Mapping) else [])
        if isinstance(spec.get("values"), str):
            slots.append(spec["values"])
        slots.extend(entry["type"] for entry in (spec.get("fields") or {}).values()
                     if isinstance(entry, Mapping) and "type" in entry)
        if name in slots:
            found.append(f"types.{type_name}")
    return found


def _section_changes(before: Mapping[str, Any], after: Mapping[str, Any],
                     section: str, prefix: str) -> tuple[list[str], list[str]]:
    old = before.get(section) or {}
    new = after.get(section) or {}
    if not isinstance(old, Mapping) or not isinstance(new, Mapping):
        raise EvolutionError(f"{section}: evolution compares object-valued sections")
    changes: list[str] = []
    referenced_by: list[str] = []
    for name in sorted(set(new) - set(old)):
        changes.append(f"{prefix}_added")
    for name in sorted(set(old) - set(new)):
        changes.append(f"{prefix}_removed")
    for name in sorted(set(old) & set(new)):
        if old[name] != new[name]:
            changes.append(f"{prefix}_changed")
            # The clause: "a type that any member or other type references changes the
            # declarations that reference it, and the diff names each one". Naming lives beside
            # the vocabulary so the change list itself stays closed.
            if section == "types":
                referenced_by.extend(_references(name, new, after.get("members") or {}))
    return changes, referenced_by


def change_list(before: Mapping[str, Any], after: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """The closed-vocabulary change list for one id pair, plus named type reference fallout."""
    if not isinstance(before, Mapping) or not isinstance(after, Mapping):
        raise EvolutionError("evolution compares two declaration objects")
    if "id" not in before or "id" not in after:
        raise EvolutionError("both declarations must carry an id")
    if before["id"] != after["id"]:
        return [], []
    changes: list[str] = []
    referenced_by: list[str] = []
    if before.get("version") != after.get("version"):
        changes.append("version_changed")
    for section, prefix in _DIFF_SECTIONS:
        section_changes, named = _section_changes(before, after, section, prefix)
        changes.extend(section_changes)
        referenced_by.extend(named)
    old_profiles = set(before.get("profiles") or [])
    new_profiles = set(after.get("profiles") or [])
    changes.extend("profile_added" for _ in sorted(new_profiles - old_profiles))
    changes.extend("profile_removed" for _ in sorted(old_profiles - new_profiles))
    remainder = {"id", "version", "members", "types", "facets", "profiles"}
    if any(before.get(key) != after.get(key) for key in
           (set(before) | set(after)) - remainder):
        changes.append("other_changed")
    return changes, referenced_by


def classify(changes: list[str]) -> str:
    """One class per change list, with subtraction taking precedence over addition."""
    substantive = [change for change in changes if change != "version_changed"]
    if not changes:
        return "IDENTICAL"
    if not substantive:
        return "VERSION_ONLY"
    if any(change.endswith("_removed") for change in substantive):
        return "SUBTRACTIVE"
    if any(change.endswith("_changed") for change in substantive):
        return "MUTATIVE"
    return "ADDITIVE"


def classify_declarations(before: Mapping[str, Any], after: Mapping[str, Any]) -> dict[str, Any]:
    """The OAIF2-084 record for two declarations: id equality, change list, class.

    A differing id refuses with an empty change list -- two ids are two interfaces, and there is
    no change class between them. The record carries no compatibility field of any name; the
    interop question is left explicitly `NOT_ASSESSED`.
    """
    if not isinstance(before, Mapping) or not isinstance(after, Mapping):
        raise EvolutionError("evolution compares two declaration objects")
    if "id" not in before or "id" not in after:
        raise EvolutionError("both declarations must carry an id")
    if before["id"] != after["id"]:
        return {"id": None, "before_id": before["id"], "after_id": after["id"],
                "changes": [], "referenced_by": [], "result": "REFUSE",
                "reason": "different ids are different interfaces, not evolution",
                "interoperability": "NOT_ASSESSED", "conformance_claim": "NONE"}
    changes, referenced_by = change_list(before, after)
    return {"id": before["id"], "changes": changes, "referenced_by": sorted(set(referenced_by)),
            "result": classify(changes), "interoperability": "NOT_ASSESSED",
            "conformance_claim": "NONE"}


def run_pinned_cases() -> dict[str, Any]:
    """Score this classifier against the seven pinned upstream cases, bytes re-hashed first.

    The cases file is a published case list (its top level is a JSON array, which the read
    dialect refuses as a document), so it is parsed through the same strict JSON hooks and its
    bytes are checked against the digest the authority record pins before any expectation is read.
    """
    record = auth.authority()
    data = auth.artifact_bytes(EVOLUTION_CASES_PATH, auth=record)
    if hashlib.sha256(data).hexdigest() != record.row(EVOLUTION_CASES_PATH).sha256:
        raise auth.AuthorityError(f"{EVOLUTION_CASES_PATH}: bytes differ from the pinned digest")
    cases = parse_json(data.decode("utf-8"))
    if not isinstance(cases, list) or not cases:
        raise auth.AuthorityError(f"{EVOLUTION_CASES_PATH}: published case list is empty")
    failures: list[str] = []
    results: dict[str, str] = {}
    for case in cases:
        outcome = classify_declarations(case["before"], case["after"])
        if outcome["changes"] != case["changes"]:
            failures.append(f"{case['id']}: change list {outcome['changes']} != published "
                            f"{case['changes']}")
        if outcome["result"] != case["result"]:
            failures.append(f"{case['id']}: class {outcome['result']} != published "
                            f"{case['result']}")
        results[case["id"]] = outcome["result"]
    return {
        "release": record.release,
        "source_commit": record.commit,
        "cases": len(cases),
        "classes": results,
        "failures": failures,
        "conformance_claim": "NONE",
        "note": ("Change classes only. Not a compatibility verdict, an admission, an approval or "
                 "a qualification; comparison status lives in contracts.candidate_comparison."),
    }


__all__ = ["CHANGE_CLASSES", "CHANGE_VOCABULARY", "EVOLUTION_CASES_PATH", "EvolutionError",
           "change_list", "classify", "classify_declarations", "run_pinned_cases"]
