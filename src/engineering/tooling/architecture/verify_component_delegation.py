# SPDX-License-Identifier: Apache-2.0
"""Gate requirement allocations against the recorded component delegation status.

An architecture allocation asserts that some component realises a requirement. When the
component's defining behaviour is not implemented by ZARC material, that assertion is
only true if the record says so: `components.csv` carries `Implementation_Status` and a
structured `Delegation_Qualifier`, and every affected traceability row repeats the
component's `ALLOCATION_MARKER` in `Review_Note`. This tool checks both layers and
reports how many requirement allocations depend on delegated behaviour.

`audit()` and `check()` return data; importing this module verifies nothing. A passing
result means the records agree and name existing ZARC symbols. It never demonstrates the
delegated behaviour: a delegate runs on a target this repository does not exercise, so
`HARDWARE_DEMONSTRATION` is pinned to `NOT RUN` and no acceptance is derived here.
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

STATUS_FIELD = "Implementation_Status"
QUALIFIER_FIELD = "Delegation_Qualifier"
STATUS_VALUES = ("NATIVE_PROVIDED", "PARTIALLY_NATIVE", "EXTERNAL_DELEGATED",
                 "NOT_IMPLEMENTED", "NOT_ASSESSED")
# Statuses whose defining behaviour is not provided by ZARC material. An allocation to
# such a component is only honest while the delegation is recorded explicitly.
UNPROVIDED = ("EXTERNAL_DELEGATED", "NOT_IMPLEMENTED")
QUALIFIER_FIELDS = ("DELEGATED_TO", "ALLOCATION_MARKER", "ZARC_PROVIDES",
                    "ZARC_DOES_NOT_PROVIDE", "HARDWARE_DEMONSTRATION")
QUALIFIER_GRAMMAR = ("DELEGATED_TO:<external subsystem>;ALLOCATION_MARKER:<phrase>;"
                     "ZARC_PROVIDES:<path#symbol ...>;ZARC_DOES_NOT_PROVIDE:<behaviours>;"
                     "HARDWARE_DEMONSTRATION:NOT RUN")
DEMONSTRATION = "NOT RUN"
EMPTY_QUALIFIER = "-"
PLACEHOLDERS = {"", "-", "none", "n/a", "na", "tbd", "todo", "fixme", "unspecified"}
# A component type that names a provider outside ZARC cannot also be claimed as fully
# ZARC-provided; that combination is the allocation defect this finding describes.
EXTERNAL_PROVIDER = re.compile(r"subsystem|kernel|hypervisor|middleware", re.I)
SYMBOL_REF = re.compile(r"^(?P<path>[^\s#]+)#(?P<symbol>[^\s#]+)$")


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        return list(reader), tuple(reader.fieldnames or ())


def parse_qualifier(value):
    """Return the qualifier fields in declared order, or None when malformed."""
    fields = {}
    for part in value.split(";"):
        key, separator, text = part.partition(":")
        if not separator or not key.strip() or key.strip() in fields:
            return None
        fields[key.strip()] = text.strip()
    if tuple(fields) != QUALIFIER_FIELDS:
        return None
    return fields


def resolve_provides(token, root):
    """Accept only a `path#symbol` reference that exists in this checkout."""
    match = SYMBOL_REF.match(token)
    if match is None:
        return "not a path#symbol reference"
    path = root / match.group("path")
    if not path.is_file():
        return "referenced source file is absent"
    if match.group("symbol").encode("utf-8") not in path.read_bytes():
        return "referenced symbol is absent from " + match.group("path")
    return None


def inspect(root=ROOT):
    """Return (errors, stats) describing one checkout's delegation records."""
    architecture = root / "docs" / "architecture" / "5.0.0"
    components, header = read_rows(architecture / "components.csv")
    errors = []
    missing = [field for field in (STATUS_FIELD, QUALIFIER_FIELD) if field not in header]
    if missing:
        return ["components.csv: header is missing " + ", ".join(missing)
                + "; the delegation record is mandatory"], {}
    status_of, marker_of = {}, {}
    tally = Counter()
    for row in components:
        component = row["Component_ID"]
        status = row[STATUS_FIELD].strip()
        qualifier = row[QUALIFIER_FIELD].strip()
        tally[status] += 1
        if status not in STATUS_VALUES:
            errors.append(f"{component}: implementation status {status!r} is outside "
                          + "/".join(STATUS_VALUES))
            continue
        if component in status_of:
            errors.append(f"{component}: duplicate component row")
            continue
        status_of[component] = status
        external_type = EXTERNAL_PROVIDER.search(row["Type"])
        if external_type and status == "NATIVE_PROVIDED":
            errors.append(f"{component}: type {row['Type']!r} names an external provider "
                          "(matched " + external_type.group(0).lower()
                          + ") yet claims ZARC-provided behaviour")
        if status not in UNPROVIDED:
            if qualifier != EMPTY_QUALIFIER:
                errors.append(f"{component}: {status} must record "
                              f"{EMPTY_QUALIFIER!r} in {QUALIFIER_FIELD}")
            continue
        fields = parse_qualifier(qualifier)
        if fields is None:
            errors.append(f"{component}: {status} requires a {QUALIFIER_FIELD} of the form "
                          + QUALIFIER_GRAMMAR)
            continue
        marker_of[component] = fields["ALLOCATION_MARKER"]
        for field in QUALIFIER_FIELDS:
            value = fields[field]
            if value.lower() in PLACEHOLDERS:
                errors.append(f"{component}: {field} is a placeholder")
        if fields["HARDWARE_DEMONSTRATION"] != DEMONSTRATION:
            errors.append(f"{component}: HARDWARE_DEMONSTRATION must be {DEMONSTRATION!r}, "
                          f"not {fields['HARDWARE_DEMONSTRATION']!r}; this revision does not "
                          "demonstrate delegated behaviour on a target")
        provided = fields["ZARC_PROVIDES"].split()
        if not provided:
            errors.append(f"{component}: ZARC_PROVIDES names no ZARC-implemented function")
        for token in provided:
            problem = resolve_provides(token, root)
            if problem:
                errors.append(f"{component}: ZARC_PROVIDES {token} is unverifiable: {problem}")
        marker = fields["ALLOCATION_MARKER"]
        if len(marker.split()) < 2 or marker != marker.strip():
            errors.append(f"{component}: ALLOCATION_MARKER must be a stable multi-word phrase")

    affected = Counter()
    unqualified = []
    for path, key in ((architecture / "traceability" / "requirements-traceability.csv", "Requirement_ID"),
                      (architecture / "traceability" / "clause-traceability.csv", "Clause_ID")):
        rows, _ = read_rows(path)
        for row in rows:
            component = row["Component_ID"].strip()
            if status_of.get(component) not in UNPROVIDED or component not in marker_of:
                continue
            affected[component] += 1
            marker = marker_of[component]
            if marker not in row["Review_Note"]:
                unqualified.append(
                    f"{row[key]}: allocated to {component} whose status is "
                    f"{status_of[component]} but the allocation omits the required "
                    f"{marker!r} marker in Review_Note")
    errors.extend(unqualified)
    stats = {
        "components": len(components),
        "status_counts": dict(sorted(tally.items())),
        "delegated_components": sorted(marker_of),
        "affected_allocations": sum(affected.values()),
        "affected_by_component": dict(sorted(affected.items())),
        "unqualified_allocations": len(unqualified),
        "unassessed_components": tally.get("NOT_ASSESSED", 0),
    }
    return errors, stats


def check(root=ROOT):
    """Return every delegation-record error; a non-empty result is a gate failure."""
    return inspect(root)[0]


def main():
    errors, stats = inspect()
    if errors:
        for message in errors:
            print(f"FAIL: {message}", file=sys.stderr)
        print(f"FAIL: {len(errors)} delegation error(s); "
              f"{stats.get('affected_allocations', 0)} requirement allocation(s) depend on "
              f"delegated or unimplemented components, "
              f"{stats.get('unqualified_allocations', 0)} without an explicit qualifier.",
              file=sys.stderr)
        return 1
    print(f"{stats['components']} components recorded: "
          + ", ".join(f"{status}={count}" for status, count in stats["status_counts"].items())
          + f". {stats['affected_allocations']} requirement allocation(s) target "
          + (", ".join(stats["delegated_components"]) or "no")
          + " and carry the explicit delegation qualifier. "
          + f"{stats['unassessed_components']} component(s) have no recorded status yet, "
          "which is an open inventory item and not a pass. "
          "Delegated behaviour is not demonstrated on a target: HARDWARE_DEMONSTRATION NOT RUN.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
