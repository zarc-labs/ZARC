"""Verify reciprocal architecture relationships without implying acceptance."""
# SPDX-License-Identifier: Apache-2.0
import re


def split_refs(value):
    return [x.strip() for x in value.split(";") if x.strip() and x.strip() != "-"]


def relationship_errors(capabilities, components, interfaces):
    component_ids = {row["Component_ID"] for row in components}
    expected_caps = {cid: set() for cid in component_ids}
    expected_interfaces = {cid: set() for cid in component_ids}
    errors = []

    def unique_refs(row, field, label):
        values = split_refs(row[field])
        if len(values) != len(set(values)):
            errors.append(f"{label}: duplicate {field} reference")
        return set(values)

    for row in capabilities:
        cap = row["Capability_ID"]
        for cid in unique_refs(row, "Components", cap):
            if cid not in component_ids:
                errors.append(f"{cap}: unknown component {cid}")
            else:
                expected_caps[cid].add(cap)
    for row in interfaces:
        iid = row["Interface_ID"]
        providers = unique_refs(row, "Provider", iid)
        consumers = unique_refs(row, "Consumer", iid)
        if not providers:
            errors.append(f"{iid}: missing provider")
        for cid in providers | {c for c in consumers if re.fullmatch(r"CMP-\d{3}", c)}:
            if cid not in component_ids:
                errors.append(f"{iid}: unknown endpoint {cid}")
            else:
                expected_interfaces[cid].add(iid)
        for consumer in consumers:
            if consumer.startswith("CMP-") and not re.fullmatch(r"CMP-\d{3}", consumer):
                errors.append(f"{iid}: malformed component endpoint {consumer}")
    for row in components:
        cid = row["Component_ID"]
        for field, expected in (("Capability_IDs", expected_caps[cid]),
                                ("Interface_IDs", expected_interfaces[cid])):
            declared = unique_refs(row, field, cid)
            for ref in sorted(expected - declared):
                errors.append(f"{cid}: missing reciprocal {field} {ref}")
            for ref in sorted(declared - expected):
                errors.append(f"{cid}: undeclared reciprocal {field} {ref}")
    return errors
