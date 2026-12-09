#!/usr/bin/env python3
"""Validate the ZARC 5.0.0 architecture package.

Checks structure, registers, traceability, views, identifier references,
document links, defined-ID ranges and status labels. Exit 0 on PASS, 1 on errors.

`verify()` performs the checks and returns every error; importing this module
has no effect. `main()` prints the summary and writes the complete error
register, so no error is only visible as truncated console output.
"""
import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from engineering.tooling.architecture.architecture_relationships import relationship_errors
from engineering.tooling.architecture.verify_architecture_views import diagram_errors

ROOT = Path(__file__).resolve().parents[4]
ARCH = ROOT / "docs" / "architecture" / "5.0.0"
REQ_DIR = ROOT / "docs" / "requirements" / "5.0.0"
ERROR_REGISTER = ROOT / "build" / "architecture-verification-errors.json"

# The four characters an ADR filename must start with, and the chapter files
# the README register names. Both are populations, not "whatever was found".
ADR_ID_LENGTH = 8
REGISTER_ROW = re.compile(r"^\| (ARC-\d{3}) \| (.*?) \| (.*?) \| (.*?) \|$", re.M)
CHAPTER_FILE = re.compile(r"\b(\d\d-[a-z0-9-]+\.md)\b")
LINK = re.compile(r"\]\(([^)\s]+)\)")
ANCHOR_LINK = re.compile(r"\]\(([^)\s#]*)#([^)\s]+)\)")
REQUIREMENT = re.compile(r"\bZARC-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+\b")
CLAUSE = re.compile(r"\bZARC-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+\.[1-9][0-9]*\b")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_text(path):
    return Path(path).read_text(encoding="utf-8")


def refs(value):
    return {x.strip() for x in value.split(";") if x.strip() and x.strip() != "-"}


def heading_slugs(text):
    """The anchors a Markdown document actually defines."""
    slugs = set()
    for line in text.splitlines():
        match = re.match(r"#{1,6}\s+(.*)", line)
        if not match:
            continue
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match.group(1))
        title = re.sub(r"[`*_~]", "", title).strip().lower()
        slugs.add(re.sub(r"[^a-z0-9 -]", "", title).replace(" ", "-"))
    slugs.update(re.findall(r"\{#([^}]+)\}", text))
    slugs.update(re.findall(r"<a\s+(?:id|name)=\"([^\"]+)\"", text))
    return slugs


def git_object_type(commit):
    """The Git object type, or None when the object does not exist."""
    result = subprocess.run(["git", "cat-file", "-t", commit], cwd=ROOT,
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def evidence_resolves(cell):
    """Whether a finalization row names evidence that exists in this repository."""
    for target in LINK.findall(cell):
        if not target.startswith("http") and (ARCH / target.split("#")[0]).exists():
            return True
    for command in re.findall(r"`([^`]+)`", cell):
        words = command.split()
        if len(words) >= 2 and words[0] in {"python", "python3"} and (ROOT / words[1]).is_file():
            return True
    return False


def verify():
    """Every architecture consistency error, in check order."""
    errors = []

    def err(msg):
        errors.append(msg)

    # ---------- A. baseline ----------
    baseline = json.loads(read_text(ARCH / "baseline.json"))
    rb = baseline.get("requirements_baseline", {})
    for key in ("version", "tag", "tag_commit", "approval_decision", "acceptance_evidence", "counts"):
        if key not in rb:
            err(f"baseline.json: requirements_baseline missing {key}")
    approval = json.loads(read_text(REQ_DIR / "approval.json"))["decision"]
    if rb.get("approval_decision") != approval.get("status") or rb.get("approval_decision") not in {"APPROVED", "PENDING"}:
        err("baseline.json: approval state differs from the active requirements")
    if rb.get("version") != approval.get("baseline", "").removeprefix("requirements-v"):
        err("baseline.json: active requirements revision mismatch")
    if rb.get("approval_decision") == "PENDING" and (rb.get("tag") is not None or rb.get("tag_commit") is not None):
        err("baseline.json: pending revision cannot claim a published tag")
    if rb.get("acceptance_evidence") != "NOT RUN":
        err("baseline.json: acceptance_evidence is not NOT RUN")
    if rb.get("counts", {}).get("requirements") != 380 or rb.get("counts", {}).get("clauses") != 46:
        err("baseline.json: recorded counts are not 380/46")
    # Every recorded population is reconciled with the controlled manifest, not
    # only the two headline counts.
    manifest_counts = json.loads(read_text(REQ_DIR / "manifest.json")).get("counts", {})
    for recorded, published in (("requirements", "requirements"), ("clauses", "clauses"),
                                ("stakeholder_needs", "needs"), ("activation_conditions", "activation_conditions"),
                                ("scope_qualifiers", "scope_qualifiers"), ("trace_rows", "trace_rows"),
                                ("historical_mapping_rows", "historical_mapping_rows")):
        if rb.get("counts", {}).get(recorded) != manifest_counts.get(published):
            err(f"baseline.json: {recorded} {rb.get('counts', {}).get(recorded)!r} != manifest {manifest_counts.get(published)!r}")
    if not re.fullmatch(r"[0-9a-f]{40}", baseline.get("recorded_commit", "")):
        err("baseline.json: recorded_commit is not a full commit hash")
    elif git_object_type(baseline["recorded_commit"]) != "commit":
        err("baseline.json: recorded_commit is not a commit object in this repository")
    expected_artifacts = {p.relative_to(ROOT).as_posix() for p in REQ_DIR.iterdir() if p.is_file()}
    if set(baseline.get("artifact_sha256", {})) != expected_artifacts:
        err("baseline.json: active requirements artifact inventory mismatch")
    for rel, digest in baseline.get("artifact_sha256", {}).items():
        artifact = ROOT / rel
        if not artifact.exists():
            err(f"baseline artifact missing: {rel}")
            continue
        actual = hashlib.sha256(artifact.read_bytes()).hexdigest()
        if actual != digest:
            err(f"baseline hash mismatch: {rel}")
    req_rows = read_csv(REQ_DIR / "requirements.csv")
    clause_rows = read_csv(REQ_DIR / "clauses.csv")
    if len(req_rows) != 380:
        err(f"requirements.csv: expected 380 rows, found {len(req_rows)}")
    if len(clause_rows) != 46:
        err(f"clauses.csv: expected 46 rows, found {len(clause_rows)}")
    req_ids = [r["ID"].strip() for r in req_rows]
    if len(set(req_ids)) != len(req_ids):
        err("requirements.csv: duplicate IDs")
    clause_ids = [r["Clause_ID"].strip() for r in clause_rows]
    clause_id_set = set(clause_ids)

    # ---------- B. deliverable register and links ----------
    readme = read_text(ARCH / "README.md")
    register = {}
    for identifier, title, links, status in REGISTER_ROW.findall(readme):
        if identifier in register:
            err(f"README.md: {identifier} registered twice")
        if not title.strip():
            err(f"README.md: {identifier} has no title")
        if status.strip() != "Draft":
            err(f"README.md: {identifier} status {status.strip()!r} is not Draft")
        targets = LINK.findall(links)
        if not targets:
            err(f"README.md: {identifier} names no deliverable")
        register[identifier] = targets
    expected_register = {f"ARC-{i:03d}" for i in range(1, 31)}
    if set(register) != expected_register:
        err(f"README.md: deliverable register differs from ARC-001..ARC-030: "
            f"{sorted(set(register) ^ expected_register)}")
    for target in LINK.findall(readme):
        if target.startswith("http"):
            continue
        if not (ARCH / target).exists():
            err(f"README.md: broken link {target}")
    # An anchor that no heading defines leads the reader nowhere.
    for target, anchor in ANCHOR_LINK.findall(readme):
        destination = ARCH / target if target else ARCH / "README.md"
        if not destination.is_file():
            continue
        if anchor not in heading_slugs(read_text(destination)):
            err(f"README.md: link {target or 'README.md'}#{anchor} has no matching heading")

    # The register names the chapters; a chapter nobody registered, or a
    # registered chapter that does not exist, is a structural defect.
    expected_chapters = {name for targets in register.values() for name in targets
                         if CHAPTER_FILE.fullmatch(name)}
    discovered = {path.name for path in ARCH.glob("[0-9][0-9]-*.md")}
    if discovered != expected_chapters:
        err(f"chapters: discovered {sorted(discovered)} but the register names {sorted(expected_chapters)}")
    arc_docs = sorted(ARCH.glob("[0-9][0-9]-*.md"))
    for doc in arc_docs:
        text = read_text(doc)
        if "Status: draft" not in text:
            err(f"{doc.name}: missing 'Status: draft'")

    # ---------- C. registers ----------
    caps = read_csv(ARCH / "capabilities.csv")
    comps = read_csv(ARCH / "components.csv")
    ints = read_csv(ARCH / "interfaces.csv")
    cap_ids = [r["Capability_ID"] for r in caps]
    comp_ids = [r["Component_ID"] for r in comps]
    int_ids = [r["Interface_ID"] for r in ints]
    for name, ids in (("capabilities", cap_ids), ("components", comp_ids), ("interfaces", int_ids)):
        if len(ids) != len(set(ids)):
            err(f"{name}.csv: duplicate IDs")
    if len(cap_ids) != 23:
        err(f"capabilities.csv: expected 23, found {len(cap_ids)}")
    if len(comp_ids) != 30:
        err(f"components.csv: expected 30, found {len(comp_ids)}")
    if len(int_ids) != 28:
        err(f"interfaces.csv: expected 28, found {len(int_ids)}")
    cap_set, comp_set, int_set = set(cap_ids), set(comp_ids), set(int_ids)

    comp_subsystem = {r["Component_ID"]: r["Subsystem"] for r in comps}
    for r in caps:
        for ref in [x for x in r["Components"].split(";") if x.strip() and x.strip() != "-"]:
            if ref.strip() not in comp_set:
                err(f"capabilities.csv {r['Capability_ID']}: unknown component {ref.strip()}")
    for r in comps:
        for ref in [x for x in r["Capability_IDs"].split(";") if x.strip() and x.strip() != "-"]:
            if ref.strip() not in cap_set:
                err(f"components.csv {r['Component_ID']}: unknown capability {ref.strip()}")
        for ref in [x for x in r["Interface_IDs"].split(";") if x.strip() and x.strip() != "-"]:
            if ref.strip() not in int_set:
                err(f"components.csv {r['Component_ID']}: unknown interface {ref.strip()}")
    # The ICD plan is the authority a reference must resolve to, not merely a
    # nonempty cell.
    icd_text = read_text(ARCH / "08-interfaces.md")
    icd_rows = {icd: iid for icd, iid in
                re.findall(r"^\| (ICD-\d{3}) \| (INT-\d{3}) \|", icd_text, re.M)}
    for r in ints:
        declared = r["ICD_Ref"].strip()
        if not declared:
            err(f"interfaces.csv {r['Interface_ID']}: missing ICD_Ref")
        elif declared not in icd_rows:
            err(f"interfaces.csv {r['Interface_ID']}: ICD {declared} is not declared in 08-interfaces.md")
        elif icd_rows[declared] != r["Interface_ID"]:
            err(f"interfaces.csv {r['Interface_ID']}: ICD {declared} belongs to {icd_rows[declared]}")
    for icd, iid in icd_rows.items():
        if iid not in int_set:
            err(f"08-interfaces.md: {icd} names unknown interface {iid}")

    adr_names = [p.name[:ADR_ID_LENGTH] for p in (ARCH / "adr").glob("ADR-*.md")]
    adr_ids = set(adr_names)
    for identifier, count in Counter(adr_names).items():
        if count > 1:
            err(f"adr/: {identifier} is used by {count} files")
    if len(adr_ids) != 20:
        err(f"adr/: expected 20 ADRs, found {len(adr_ids)}")

    # ---------- D. traceability ----------
    trace = read_csv(ARCH / "traceability" / "requirements-traceability.csv")
    if len(trace) != 380:
        err(f"traceability.csv: expected 380 rows, found {len(trace)}")
    trace_ids = [r["Requirement_ID"] for r in trace]
    if len(set(trace_ids)) != len(trace_ids):
        err("traceability.csv: duplicate requirement IDs")
    missing = set(req_ids) - set(trace_ids)
    extra = set(trace_ids) - set(req_ids)
    if missing:
        err(f"traceability.csv: {len(missing)} requirements missing: {sorted(missing)[:5]}")
    if extra:
        err(f"traceability.csv: {len(extra)} unknown requirements: {sorted(extra)[:5]}")
    scope_of = {r["ID"]: r["Scope"] for r in req_rows}
    allowed_disp = {"COMPONENT", "PROCESS", "DOCUMENT", "OUTCOME"}
    used_caps, used_comps = set(), set()
    for r in trace:
        rid = r["Requirement_ID"]
        if r["Disposition"] not in allowed_disp:
            err(f"traceability {rid}: invalid disposition {r['Disposition']}")
        if not r["Capability_ID"].strip() or r["Capability_ID"].strip() == "-":
            err(f"traceability {rid}: missing capability")
        elif r["Capability_ID"].strip() not in cap_set:
            err(f"traceability {rid}: unknown capability {r['Capability_ID']}")
        else:
            used_caps.add(r["Capability_ID"].strip())
        comp = r["Component_ID"].strip()
        if comp not in ("", "-"):
            if comp not in comp_set:
                err(f"traceability {rid}: unknown component {comp}")
            else:
                used_comps.add(comp)
                if r["Subsystem"].strip() != comp_subsystem[comp]:
                    err(f"traceability {rid}: subsystem {r['Subsystem']} != component subsystem {comp_subsystem[comp]}")
        elif r["Disposition"] == "COMPONENT":
            err(f"traceability {rid}: COMPONENT disposition without component")
        for ref in [x for x in r["Interface_IDs"].split(";") if x.strip() and x.strip() != "-"]:
            if ref.strip() not in int_set:
                err(f"traceability {rid}: unknown interface {ref.strip()}")
        for ref in [x for x in r["ADR_IDs"].split(";") if x.strip() and x.strip() != "-"]:
            if ref.strip() not in adr_ids:
                err(f"traceability {rid}: unknown ADR {ref.strip()}")
        if rid in scope_of and r["Scope"].strip() != scope_of[rid]:
            err(f"traceability {rid}: scope {r['Scope']} != {scope_of[rid]}")
        if not r["Verification_Strategy"].strip() or not r["Evidence_Plan"].strip():
            err(f"traceability {rid}: missing verification or evidence plan")
    unused = cap_set - used_caps
    if unused:
        err(f"capabilities not referenced by any requirement: {sorted(unused)}")
    unused_c = comp_set - used_comps
    if unused_c:
        err(f"components not referenced by any requirement: {sorted(unused_c)}")

    clause_trace = read_csv(ARCH / "traceability" / "clause-traceability.csv")
    if len(clause_trace) != 46:
        err(f"clause-traceability.csv: expected 46 rows, found {len(clause_trace)}")
    ct_ids = [r["Clause_ID"] for r in clause_trace]
    if set(ct_ids) != set(clause_ids):
        err("clause-traceability.csv: clause IDs do not match clauses.csv")
    frozen_clauses = {r["Clause_ID"]: r for r in clause_rows}
    for r in clause_trace:
        frozen = frozen_clauses.get(r["Clause_ID"])
        if frozen is not None:
            if r["Parent_ID"] != frozen["Parent_ID"] or r["Scope"] != frozen["Scope"]:
                err(f"clause-traceability {r['Clause_ID']}: frozen parent or scope mismatch")
            if not r["Evidence_Plan"].startswith(f"Scope {frozen['Scope']}:"):
                err(f"clause-traceability {r['Clause_ID']}: evidence plan must preserve clause scope")
        if r["Capability_ID"].strip() not in cap_set:
            err(f"clause-traceability {r['Clause_ID']}: invalid capability")

    rules = read_csv(ARCH / "traceability" / "allocation-rules.csv")
    rule_ids = [r["Rule_ID"] for r in rules]
    if len(rule_ids) != len(set(rule_ids)):
        err("allocation-rules.csv: duplicate Rule_ID")
    for r in rules:
        if r["Capability_ID"].strip() not in cap_set:
            err(f"rule {r['Rule_ID']}: invalid capability")
        comp = r["Component_ID"].strip()
        if comp not in ("", "-") and comp not in comp_set:
            err(f"rule {r['Rule_ID']}: invalid component {comp}")
        try:
            int(r["Priority"])
        except ValueError:
            err(f"rule {r['Rule_ID']}: non-integer priority")

    # Cross-register checks: all explicitly named component endpoints and
    # capability memberships must be declared in both directions.
    component_by_id = {r["Component_ID"]: r for r in comps}
    for problem in relationship_errors(caps, comps, ints):
        err(problem)
    for rows, key in ((trace, "Requirement_ID"), (clause_trace, "Clause_ID")):
        for r in rows:
            cid = r["Component_ID"].strip()
            if cid in component_by_id:
                if r["Capability_ID"] not in refs(component_by_id[cid]["Capability_IDs"]):
                    err(f"{r[key]}: {cid} does not declare {r['Capability_ID']}")
                if r["Subsystem"] != component_by_id[cid]["Subsystem"]:
                    err(f"{r[key]}: component subsystem mismatch")
            elif cid not in ("", "-") or r["Disposition"] == "COMPONENT":
                err(f"{r[key]}: missing or invalid primary component")
            if not refs(r["Interface_IDs"]) <= int_set:
                err(f"{r[key]}: invalid interface reference")
            if not refs(r["ADR_IDs"]) <= adr_ids:
                err(f"{r[key]}: invalid ADR reference")
            if r["Disposition"] not in allowed_disp or not r["Verification_Strategy"].strip() or not r["Evidence_Plan"].strip():
                err(f"{r[key]}: incomplete disposition or evidence plan")

    # ---------- E. views ----------
    views = sorted((ARCH / "views").glob("VIEW-*.mmd"))
    svgs = sorted((ARCH / "views").glob("VIEW-*.svg"))
    if len(views) != 24:
        err(f"views/: expected 24 .mmd files, found {len(views)}")
    if len(svgs) != 24:
        err(f"views/: expected 24 .svg files, found {len(svgs)}")
    view_readme = read_text(ARCH / "views" / "README.md")
    for v in views:
        if v.name not in view_readme:
            err(f"views/README.md: {v.name} not registered")
        svg = v.with_suffix(".svg")
        if not svg.exists() or svg.stat().st_size < 1000:
            err(f"{svg.name}: missing or implausibly small")
        text = read_text(v)
        if svg.is_file():
            for difference in diagram_errors(text, read_text(svg)):
                err(f"{svg.name}: {difference}")
        for ref in set(re.findall(r"\bCMP-\d{3}\b", text)):
            if ref not in comp_set:
                err(f"{v.name}: unknown component {ref}")
        for ref in set(re.findall(r"\bCAP-\d{2}\b", text)):
            if ref not in cap_set:
                err(f"{v.name}: unknown capability {ref}")
        for ref in set(re.findall(r"\bINT-\d{3}\b", text)):
            if ref not in int_set:
                err(f"{v.name}: unknown interface {ref}")
        for ref in set(re.findall(r"\bADR-\d{4}\b", text)):
            if ref not in adr_ids:
                err(f"{v.name}: unknown ADR {ref}")

    # ---------- F. prose identifiers ----------
    all_docs = list(ARCH.rglob("*.md")) + list((ARCH / "views").glob("*.mmd"))
    req_set = set(req_ids)
    for doc in all_docs:
        text = read_text(doc)
        # A scoped clause is a complete identifier; checking only its parent
        # requirement would accept a clause that does not exist.
        for ref in set(CLAUSE.findall(text)):
            if ref not in clause_id_set:
                err(f"{doc.relative_to(ARCH)}: unknown clause {ref}")
        residual = CLAUSE.sub(" ", text)
        for ref in set(REQUIREMENT.findall(residual)):
            if ref not in req_set:
                err(f"{doc.relative_to(ARCH)}: unknown requirement {ref}")

    def check_range(name, ids, doc):
        nums = sorted(int(i.split("-")[1]) for i in ids)
        if nums != list(range(1, len(nums) + 1)):
            err(f"{name}: non-contiguous IDs in {doc.name}")

    nfr_text = read_text(ARCH / "20-nfr-allocation.md")
    nfr_ids = re.findall(r"^\| (NFR-\d{3}) \|", nfr_text, re.M)
    risk_ids = re.findall(r"^\| (RISK-\d{3}) \|", read_text(ARCH / "23-risks.md"), re.M)
    cr_ids = re.findall(r"^\| (CR-\d{3}) \|", read_text(ARCH / "24-change-requests.md"), re.M)
    dep_ids = re.findall(r"^\| (DEP-\d{3}) \|", read_text(ARCH / "25-dependencies-licensing.md"), re.M)
    rf_ids = re.findall(r"^\| (RF-\d{3}) \|", read_text(ARCH / "review-record.md"), re.M)
    for name, ids in (("NFR", nfr_ids), ("RISK", risk_ids), ("CR", cr_ids), ("DEP", dep_ids), ("RF", rf_ids)):
        if not ids:
            err(f"{name}: no definitions found")
        elif len(ids) != len(set(ids)):
            err(f"{name}: duplicate definitions")
        else:
            check_range(name, ids, ARCH)
    # Each registered risk and change request must have one candidate review row.
    # Completeness of these records does not establish owner or independent approval.
    for prefix, registered, rel in (
        ("RISK", risk_ids, "review/decision-risk-review.md"),
        ("CR", cr_ids, "review/README.md"),
    ):
        reviewed = re.findall(r"^\| (" + prefix + r"-\d{3}) \|", read_text(ARCH / rel), re.M)
        if len(reviewed) != len(set(reviewed)) or set(reviewed) != set(registered):
            err(f"{rel}: candidate review coverage differs from {prefix} register")

    defined = {"NFR": set(nfr_ids), "RISK": set(risk_ids), "CR": set(cr_ids), "DEP": set(dep_ids), "RF": set(rf_ids)}
    cite_pat = re.compile(r"\b(NFR|RISK|CR|DEP|RF)-(\d{3})\b")
    for doc in all_docs:
        for kind, num in set(cite_pat.findall(read_text(doc))):
            ref = f"{kind}-{num}"
            if ref not in defined[kind]:
                err(f"{doc.relative_to(ARCH)}: undefined {ref}")

    # ---------- G. hygiene ----------
    for doc in all_docs:
        text = read_text(doc)
        if re.search(r"\b(TODO|TBD|FIXME|lorem ipsum)\b", text, re.I):
            err(f"{doc.relative_to(ARCH)}: placeholder marker present")

    # ---------- H. finalization register ----------
    fin_path = ARCH / "28-architecture-finalization.md"
    if not fin_path.exists():
        err("28-architecture-finalization.md: missing")
    else:
        fin_text = read_text(fin_path)
        allowed_states = {"MET", "PARTIAL", "NOT MET", "BLOCKED"}
        af_rows = {}
        af_seen = Counter()
        for line in fin_text.splitlines():
            if not re.match(r"\|\s*AF-\d{2}\s*\|", line):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 7:
                err(f"28-architecture-finalization.md: {cells[0]} row has {len(cells)} columns, expected 7")
                continue
            # A repeated activity id would let a later row replace an earlier one.
            af_seen[cells[0]] += 1
            if af_seen[cells[0]] == 1:
                af_rows[cells[0]] = {"state": cells[5], "evidence": cells[3] + " " + cells[4]}
        for aid, count in sorted(af_seen.items()):
            if count > 1:
                err(f"28-architecture-finalization.md: {aid} is defined {count} times")
        expected_af = {f"AF-{i:02d}" for i in range(1, 16)}
        if set(af_rows) != expected_af:
            err(f"28-architecture-finalization.md: expected AF-01..AF-15, found {sorted(af_rows)}")
        for aid in sorted(af_rows):
            row = af_rows[aid]
            if row["state"] not in allowed_states:
                err(f"28-architecture-finalization.md: {aid} has invalid state {row['state']!r}")
            elif row["state"] == "MET" and not evidence_resolves(row["evidence"]):
                err(f"28-architecture-finalization.md: {aid} is MET but its evidence does not resolve to a repository path or tool")
        if "acceptance is not run" not in fin_text.lower():
            err("28-architecture-finalization.md: must state that acceptance is NOT RUN")
        if str(baseline.get("architecture_baseline", "")).startswith("5.0.0-draft"):
            if af_rows.get("AF-15", {}).get("state") == "MET":
                err("28-architecture-finalization.md: AF-15 cannot be MET while the architecture baseline is a draft")

    return errors


def write_register(errors, path):
    """The complete error register; console output is truncated, this is not."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": 1, "count": len(errors), "errors": errors},
                               indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--errors", type=Path, default=ERROR_REGISTER,
                        help="machine-readable error register (default: build/architecture-verification-errors.json)")
    args = parser.parse_args(argv)
    errors = verify()
    arc_docs = sorted(ARCH.glob("[0-9][0-9]-*.md"))
    print(f"Checked {len(arc_docs)} chapters, {len(read_csv(ARCH / 'capabilities.csv'))} capabilities, "
          f"{len(read_csv(ARCH / 'components.csv'))} components, "
          f"{len(read_csv(ARCH / 'interfaces.csv'))} interfaces, "
          f"{len(read_csv(ARCH / 'traceability' / 'requirements-traceability.csv'))} requirement allocations, "
          f"{len(read_csv(ARCH / 'traceability' / 'clause-traceability.csv'))} clauses, "
          f"{len(list((ARCH / 'views').glob('VIEW-*.mmd')))} views, "
          f"{len({p.name[:ADR_ID_LENGTH] for p in (ARCH / 'adr').glob('ADR-*.md')})} ADRs.")
    register = write_register(errors, args.errors)
    if errors:
        print(f"FAIL: {len(errors)} error(s); complete register: {register.relative_to(ROOT).as_posix()}")
        for message in errors[:60]:
            print(f"  - {message}")
        if len(errors) > 60:
            print(f"  ... {len(errors) - 60} more in the register")
        return 1
    print(f"PASS: architecture package is consistent. Error register: {register.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
