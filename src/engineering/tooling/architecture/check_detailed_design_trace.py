"""Check candidate detailed-design bidirectional allocations and tracked references."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import json
from pathlib import Path
import re
import subprocess
import sys

from engineering.services.configuration_applicability import CLAUSE_ROWS, REGISTER_ROWS

ARCH = Path("docs/architecture/5.0.0")
SRS = Path("docs/requirements/5.0.0")
DESIGN = Path("docs/design/engineering-services")
RID = re.compile(r"ZARC-[A-Z0-9-]+(?:\.\d+)?")


def read_rows(root, path):
    with (root / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def index(rows, field):
    result = {}
    for row in rows:
        key = row[field]
        if not key or key in result:
            raise ValueError(f"duplicate or empty {field}: {key}")
        result[key] = row
    return result


def ids(value):
    return {x.strip() for x in value.split(";") if x.strip() not in {"", "-"}}


def sections(document, kind):
    result = {}
    for section in re.split(r"^## ", document, flags=re.M)[1:]:
        heading = section.splitlines()[0]
        pattern = r"^(CMP-\d{3})\b" if kind == "component" else r"^ICD-(\d{3}) — (INT-\d{3}):"
        match = re.match(pattern, heading)
        if not match:
            continue
        key = match.group(1) if kind == "component" else match.group(2)
        if kind == "interface" and match.group(1) != key[-3:]:
            raise ValueError(f"ICD identity mismatch: {heading}")
        if key in result:
            raise ValueError(f"duplicate design section: {key}")
        prefix = r"^Allocated entries \((\d+)\): (.*)$" if kind == "component" else r"^\*\*Primary allocation \((\d+)\):\*\* (.*)$"
        lines = re.findall(prefix, section, re.M)
        if len(lines) != 1:
            raise ValueError(f"missing or duplicate allocation list: {key}")
        count, text = lines[0]
        refs = RID.findall(text)
        if len(refs) != int(count) or len(set(refs)) != len(refs):
            raise ValueError(f"invalid allocation count: {key}")
        paths = set(re.findall(r"\x60((?:src|tests|tools|simulation|docs|interfaces|\.github)/[^\x60]+)\x60", section))
        result[key] = (set(refs), paths, section)
    return result


def check_icd_dispositions(interface_doc, decisions):
    """Compare rendered ICD dispositions with the reviewed registry, not acceptance."""
    actual = sections(interface_doc, "interface")
    if not isinstance(decisions, dict) or decisions.get("schema") != "zarc.interface-anchor-reconciliation/1":
        raise ValueError("unsupported interface anchor reconciliation")
    records = decisions.get("secondary_anchors")
    if not isinstance(records, list):
        raise ValueError("invalid secondary anchor registry")
    by_interface = {key: [] for key in actual}
    seen = set()
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("invalid secondary anchor record")
        iid, rid, finding = (record.get(k) for k in ("interface_id", "requirement_id", "finding"))
        if (not all(isinstance(v, str) and v.strip() for v in (iid, rid, finding))
                or iid not in actual or not RID.fullmatch(rid) or len(finding.splitlines()) != 1):
            raise ValueError("invalid secondary anchor record")
        if (iid, rid) in seen:
            raise ValueError(f"duplicate secondary anchor: {iid}/{rid}")
        seen.add((iid, rid))
        by_interface[iid].append(f"{rid}: {finding}")
    prefix = "**Secondary anchor dispositions:**"
    for key, (_, _, section) in actual.items():
        expected = prefix + " " + (" ".join(by_interface[key]) or "None outside primary allocation.")
        if [line for line in section.splitlines() if line.startswith(prefix)] != [expected]:
            raise ValueError(f"{key} secondary anchor disposition drift")
    return len(seen)


def check(requirements, clauses, requirement_trace, clause_trace, components,
          interfaces, component_doc, interface_doc, tracked):
    req = index(requirements, "ID")
    cls = index(clauses, "Clause_ID")
    rt = index(requirement_trace, "Requirement_ID")
    ct = index(clause_trace, "Clause_ID")
    cmp = index(components, "Component_ID")
    itf = index(interfaces, "Interface_ID")
    if (len(req), len(cls), len(cmp), len(itf)) != (REGISTER_ROWS, CLAUSE_ROWS, 30, 28):
        raise ValueError("unexpected baseline cardinality")
    if req.keys() != rt.keys() or cls.keys() != ct.keys() or req.keys() & cls.keys():
        raise ValueError("controlled and allocation identity sets differ")
    for key, row in cls.items():
        if row["Parent_ID"] not in req or ct[key]["Parent_ID"] != row["Parent_ID"]:
            raise ValueError(f"clause parent mismatch: {key}")
    all_rows = {**rt, **ct}
    expected = {key: set() for key in cmp}
    expected_if = {key: set() for key in itf}
    programme_only = set()
    for key, row in all_rows.items():
        component = row["Component_ID"]
        if component == "-":
            if (row.get("Subsystem") != "PROGRAMME" or
                    row.get("Disposition") not in {"PROCESS", "OUTCOME"} or
                    row["Interface_IDs"] != "-"):
                raise ValueError(f"invalid programme-only allocation: {key}")
            programme_only.add(key)
            continue
        if row.get("Subsystem") == "PROGRAMME":
            raise ValueError(f"programme row has a component allocation: {key}")
        if component not in cmp:
            raise ValueError(f"unknown component: {key}")
        expected[component].add(key)
        for interface in ids(row["Interface_IDs"]):
            if interface not in itf:
                raise ValueError(f"unknown interface: {key}")
            expected_if[interface].add(key)
    endpoints = {key: set(re.findall(r"CMP-\d{3}", row["Provider"] + ";" + row["Consumer"]))
                 for key, row in itf.items()}
    for key, row in itf.items():
        if row["ICD_Ref"] != "ICD-" + key[-3:] or not endpoints[key] <= cmp.keys():
            raise ValueError(f"invalid catalog endpoint or ICD: {key}")
    for key, row in cmp.items():
        if ids(row["Interface_IDs"]) != {i for i, members in endpoints.items() if key in members}:
            raise ValueError(f"component/interface endpoint mismatch: {key}")
    path_count = set()
    for kind, document, allocation in (("component", component_doc, expected),
                                       ("interface", interface_doc, expected_if)):
        actual = sections(document, kind)
        if actual.keys() != allocation.keys():
            raise ValueError(f"{kind} design identity set differs")
        for key, (refs, paths, section) in actual.items():
            if kind == "component":
                row = cmp[key]
                member_text = (", ".join(row["Interface_IDs"].split(";"))
                               if row["Interface_IDs"] != "-" else "None (controlled records)")
                fields = {
                    "Architecture:": f"Architecture: {row['Subsystem']}; {row['Decision']}. Profiles: {row['Applicable_Profiles']}. Interfaces: {member_text}.",
                    "Responsibility:": "Responsibility: " + row["Responsibility"],
                }
            else:
                row = itf[key]
                fields = {
                    "Provider:": f"Provider: {row['Provider']}. Consumer: {row['Consumer']}.",
                    "Purpose:": f"Purpose: {row['Purpose']}.",
                    "**Architecture data fields:": f"**Architecture data fields:** {row['Data_Content']}.",
                    "**Selected binding and pattern:": f"**Selected binding and pattern:** {row['Protocol_Binding']}; {row['Interaction_Pattern']}.",
                    "**Catalog anchors:": f"**Catalog anchors:** {row['Requirements']}.",
                }
            for prefix, expected_line in fields.items():
                if [line for line in section.splitlines() if line.startswith(prefix)] != [expected_line]:
                    raise ValueError(f"{key} catalog/design drift: {prefix}")
            if refs != allocation[key]:
                raise ValueError(f"{key} allocation mismatch: missing={sorted(allocation[key]-refs)}, extra={sorted(refs-allocation[key])}")
            if paths - tracked:
                raise ValueError(f"{key} untracked design references: {sorted(paths-tracked)}")
            path_count.update(paths)
    return {"requirements": len(req), "clauses": len(cls), "components": len(cmp),
            "interfaces": len(itf), "tracked_reference_paths": len(path_count),
            "component_allocated_rows": len(all_rows) - len(programme_only),
            "programme_only_rows": len(programme_only),
            "programme_only_ids": sorted(programme_only),
            "structural_verdict": "PASS", "acceptance": "NOT RUN"}


def main():
    root = Path(__file__).resolve().parents[4]
    try:
        # Validate a clean committed checkout; do not infer path existence from an
        # untracked local file or accept a stale design on a dirty worktree.
        if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root):
            raise ValueError("tracked checkout is dirty")
        tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0"))
        anchor_path = DESIGN / "interface-anchor-reconciliation.json"
        if anchor_path.as_posix() not in tracked:
            raise ValueError("untracked interface anchor registry")
        interface_doc = (root / DESIGN / "interface-control-documents.md").read_text(encoding="utf-8")
        report = check(
            read_rows(root, SRS / "requirements.csv"), read_rows(root, SRS / "clauses.csv"),
            read_rows(root, ARCH / "traceability/requirements-traceability.csv"),
            read_rows(root, ARCH / "traceability/clause-traceability.csv"),
            read_rows(root, ARCH / "components.csv"), read_rows(root, ARCH / "interfaces.csv"),
            (root / DESIGN / "component-detailed-design.md").read_text(encoding="utf-8"),
            interface_doc, tracked)
        report["secondary_anchor_dispositions"] = check_icd_dispositions(
            interface_doc, json.loads((root / anchor_path).read_text(encoding="utf-8")))
        report["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root).decode().strip()
        print(json.dumps(report, sort_keys=True))
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        print(f"detailed design trace HOLD: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
