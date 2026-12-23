#!/usr/bin/env python3
"""Validate the ZARC architecture package.

Checks structure, registers, traceability, views, identifier references,
document links, defined-ID ranges and status labels. Exit 0 on PASS, 1 on errors.
"""
import argparse
import csv
import hashlib
import json
import re
try:
    import tomllib
except ImportError:  # tomllib is 3.11+; pyproject.toml declares a lower floor
    tomllib = None
from pathlib import Path

from engineering.services.configuration_applicability import CLAUSE_ROWS, REGISTER_ROWS
from engineering.tooling.architecture.verify_architecture_views import diagram_errors

ROOT = Path(__file__).resolve().parents[4]
ARCH = ROOT / "docs" / "architecture"
REQ_DIR = ROOT / "docs" / "requirements"

if tomllib is None:  # licensing_inventory.py refuses rather than guessing a revision
    raise RuntimeError("verify_architecture needs the tomllib stdlib module, which requires "
                       "Python 3.11; on a lower interpreter the version authority cannot be read")
# The single version authority for this repository. Every revision check below
# compares against this value rather than against a version written into prose.
with (ROOT / "pyproject.toml").open("rb") as _pyproject:
    PRODUCT_VERSION = tomllib.load(_pyproject)["project"]["version"]

# The requirements revision and the architecture baseline name the SRS edition,
# which is a different axis from the product release: README.md says so outright
# ("The software version ... is independent of the requirements revision") and
# tests/test_version_authority_reconciliation.py::test_product_namespace_is_independent
# refuses a collision. Comparing either of them to PRODUCT_VERSION above made the
# two guards unsatisfiable at any version number.
NATIVE_EDITION_RE = re.compile(r"project\(\s*ZarcNative\s+VERSION\s+(\d+\.\d+\.\d+)")
RELEASE_STEM_RE = re.compile(r"\d+\.\d+\.\d+")


def srs_edition() -> str:
    """The SRS edition named by the native project version; "" when unreadable."""
    text = (ROOT / "src" / "runtime" / "core" / "CMakeLists.txt").read_text(encoding="utf-8")
    match = NATIVE_EDITION_RE.search(text)
    return match.group(1) if match else ""


def names_edition(value: object, edition: str) -> bool:
    """True when a version string's release stem is the edition, qualifier ignored."""
    match = RELEASE_STEM_RE.match(str(value))
    return bool(match) and edition != "" and match.group(0) == edition


REGISTER_ROW = re.compile(r"^\| (ARC-\d{3}) \| (.*?) \| (.*?) \| (.*?) \|$", re.M)

# Markdown inline link destination, ignoring any #anchor. Same shape as the
# README check in verify(), hoisted so the .github/ sweep can share it.
MD_LINK = re.compile(r"\]\(([^)#\s]+)\)")
# Destinations that are not repository paths and so cannot be stat-ed here.
EXTERNAL_PREFIXES = ("http://", "https://", "mailto:", "tel:")


def unresolved_relative_links(directory, root=ROOT):
    """Return (path, destination) for every relative markdown link that does not resolve.

    A relative link in a markdown file renders against that file's own directory,
    which is how GitHub resolves it too. Repository-root-relative destinations
    written inside a subdirectory (the `docs/...` form that survives a repo-wide
    grep but 404s on the rendered page) therefore resolve to nothing here.
    `root` bounds the walk: a link may climb out of the scanned directory, so the
    containment test runs against the repository root rather than the directory
    under scan, and only destinations escaping the repository are rejected.
    """
    directory = Path(directory)
    root = Path(root).resolve()
    problems = []
    for doc in sorted(directory.rglob("*.md")):
        text = doc.read_text(encoding="utf-8")
        for target in MD_LINK.findall(text):
            if target.startswith(EXTERNAL_PREFIXES):
                continue
            resolved = (doc.parent / target).resolve()
            if not resolved.exists() or not resolved.is_relative_to(root):
                problems.append((doc, target))
    return problems


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, strict=True)
        fields = reader.fieldnames or []
        if not fields or len(set(fields)) != len(fields):
            raise ValueError(f"{path}: missing or duplicate CSV header")
        rows = list(reader)
        if any(None in row or any(value is None for value in row.values()) for row in rows):
            raise ValueError(f"{path}: invalid CSV row width")
        return rows


def read_text(path):
    return Path(path).read_text(encoding="utf-8")


def verify():
    """Return all consistency errors; module import has no side effects."""
    errors = []
    warnings = []
    def err(msg):
        errors.append(msg)
    def warn(msg):
        warnings.append(msg)

    # ---------- A. baseline ----------
    baseline = json.loads(read_text(ARCH / "baseline.json"))
    rb = baseline.get("requirements_baseline", {})
    for key in ("version", "tag", "tag_commit", "approval_decision", "acceptance_evidence", "counts"):
        if key not in rb:
            err(f"baseline.json: requirements_baseline missing {key}")
    approval = json.loads(read_text(REQ_DIR / "approval.json"))["decision"]
    if rb.get("approval_decision") != approval.get("status") or rb.get("approval_decision") not in {"APPROVED", "PENDING"}:
        err("baseline.json: approval state differs from the active requirements")
    if not names_edition(rb.get("version"), srs_edition()):
        err(f"baseline.json: active requirements revision does not name the SRS edition "
            f"{srs_edition()!r} taken from src/runtime/core/CMakeLists.txt")
    if rb.get("approval_decision") == "PENDING" and (rb.get("tag") is not None or rb.get("tag_commit") is not None):
        err("baseline.json: pending revision cannot claim a published tag")
    if rb.get("acceptance_evidence") != "NOT RUN":
        err("baseline.json: acceptance_evidence is not NOT RUN")
    if rb.get("counts", {}).get("requirements") != REGISTER_ROWS or rb.get("counts", {}).get("clauses") != CLAUSE_ROWS:
        err(f"baseline.json: recorded counts are not {REGISTER_ROWS}/{CLAUSE_ROWS}")
    manifest_counts = json.loads(read_text(REQ_DIR / "manifest.json"))["counts"]
    for recorded, manifest_key in (("requirements", "requirements"), ("clauses", "clauses"),
                                   ("stakeholder_needs", "needs"), ("activation_conditions", "activation_conditions"),
                                   ("scope_qualifiers", "scope_qualifiers"), ("trace_rows", "trace_rows"),
                                   ("historical_mapping_rows", "historical_mapping_rows")):
        if rb.get("counts", {}).get(recorded) != manifest_counts.get(manifest_key):
            err(f"baseline.json: {recorded} count differs from manifest")
    if not re.fullmatch(r"[0-9a-f]{40}", baseline.get("recorded_commit", "")):
        err("baseline.json: recorded_commit is not a full commit hash")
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
    if len(req_rows) != REGISTER_ROWS:
        err(f"requirements.csv: expected {REGISTER_ROWS} rows, found {len(req_rows)}")
    if len(clause_rows) != CLAUSE_ROWS:
        err(f"clauses.csv: expected {CLAUSE_ROWS} rows, found {len(clause_rows)}")
    req_ids = [r["ID"].strip() for r in req_rows]
    if len(set(req_ids)) != len(req_ids):
        err("requirements.csv: duplicate IDs")
    clause_ids = [r["Clause_ID"].strip() for r in clause_rows]
    if len(clause_ids) != len(set(clause_ids)):
        err("clauses.csv: duplicate IDs")

    # ---------- B. deliverable register and links ----------
    readme = read_text(ARCH / "README.md")
    registered = REGISTER_ROW.findall(readme)
    if [row[0] for row in registered] != [f"ARC-{i:03d}" for i in range(1, 31)]:
        err("README.md: deliverable register is not exactly ARC-001..ARC-030")
    if any(row[3].strip() != "Draft" for row in registered):
        err("README.md: non-draft deliverable status")
    link_pat = re.compile(r"\]\(([^)#\s]+)\)")
    for target in link_pat.findall(readme):
        if target.startswith("http"):
            continue
        if not (ARCH / target).exists():
            err(f"README.md: broken link {target}")

    # Repository metadata under .github/ is rendered on the same host as the docs, but
    # no gate swept it: the README check above covers only docs/architecture and the
    # site verifier only sees built HTML. Three issue-template links had quietly become
    # repo-root-relative paths that 404 on the rendered form. Extend the same relative
    # link discipline to .github/ so the class cannot return.
    for doc, target in unresolved_relative_links(ROOT / ".github"):
        err(f"{doc.relative_to(ROOT).as_posix()}: broken link {target}")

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
    for r in ints:
        if not r["ICD_Ref"].strip():
            err(f"interfaces.csv {r['Interface_ID']}: missing ICD_Ref")

    adr_ids = {p.name[:8] for p in (ARCH / "adr").glob("ADR-*.md")}
    if len(adr_ids) != 20:
        err(f"adr/: expected 20 ADRs, found {len(adr_ids)}")

    # ---------- D. traceability ----------
    trace = read_csv(ARCH / "traceability" / "requirements-traceability.csv")
    if len(trace) != REGISTER_ROWS:
        err(f"traceability.csv: expected {REGISTER_ROWS} rows, found {len(trace)}")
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
    def refs(value):
        return {x.strip() for x in value.split(";") if x.strip() and x.strip() != "-"}

    component_by_id = {r["Component_ID"]: r for r in comps}
    from engineering.tooling.architecture.architecture_relationships import relationship_errors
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
    zarc_pat = re.compile(r"\bZARC-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3}\b")
    req_set = set(req_ids)
    for doc in all_docs:
        for ref in set(zarc_pat.findall(read_text(doc))):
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
        for line in fin_text.splitlines():
            if not re.match(r"\|\s*AF-\d{2}\s*\|", line):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 7:
                err(f"28-architecture-finalization.md: {cells[0]} row has {len(cells)} columns, expected 7")
                continue
            if cells[0] in af_rows:
                err(f"28-architecture-finalization.md: duplicate row {cells[0]}")
            af_rows[cells[0]] = {"state": cells[5], "evidence": cells[3] + " " + cells[4]}
        expected_af = {f"AF-{i:02d}" for i in range(1, 16)}
        if set(af_rows) != expected_af:
            err(f"28-architecture-finalization.md: expected AF-01..AF-15, found {sorted(af_rows)}")
        for aid in sorted(af_rows):
            row = af_rows[aid]
            if row["state"] not in allowed_states:
                err(f"28-architecture-finalization.md: {aid} has invalid state {row['state']!r}")
            elif row["state"] == "MET" and not re.search(r"\]\(|`", row["evidence"]):
                err(f"28-architecture-finalization.md: {aid} is MET without a link or reproduce command")
        if "acceptance is not run" not in fin_text.lower():
            err("28-architecture-finalization.md: must state that acceptance is NOT RUN")
        if not names_edition(baseline.get("architecture_baseline", ""), srs_edition()):
            if af_rows.get("AF-15", {}).get("state") == "MET":
                err("28-architecture-finalization.md: AF-15 cannot be MET while the "
                    f"architecture baseline does not name the SRS edition {srs_edition()!r}")


    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="optional new error register under build/")
    args = parser.parse_args()
    errors = verify()
    if args.out is not None:
        out = args.out.resolve()
        if not out.is_relative_to((ROOT / "build").resolve()):
            parser.error("output must be under build/")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as handle:
            json.dump({"count": len(errors), "errors": errors, "acceptance": "NOT RUN"}, handle, indent=2)
            handle.write("\n")
    if errors:
        print(f"FAIL: {len(errors)} error(s)")
        for error in errors:
            print("  - " + error)
        return 1
    print("PASS: architecture package is consistent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
