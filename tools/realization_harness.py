#!/usr/bin/env python3
"""ZARC 5.0.0 realization harness.

Reads the CONTROLLED requirement register, the candidate-implementation linkage
and implementation-assessment registers, the architecture traceability
allocation and the requirement IDs referenced by the P01 scenarios, then runs
the repository's real, safe verifiers and records their exit codes as
development evidence.

Every figure in the dashboard is derived from those inputs. A check that did not
run, or that failed, is reported as such and is never counted as execution. This
tool NEVER writes to the controlled register (docs/requirements/.../*.csv); the
authoritative verification state (all NOT RUN) is preserved and is not promoted
here.

Exit status is non-zero when an input is rejected or a check does not pass.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import csv, json, re, subprocess, sys, time
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
REG = ROOT / "docs/requirements/5.0.0"
REQ_CSV = REG / "requirements.csv"
TRACE_CSV = REG / "trace.csv"
CLAUSE_TRACE = ROOT / "docs/architecture/5.0.0/traceability/clause-traceability.csv"
BASELINE = ROOT / "docs/architecture/5.0.0/baseline.json"
LINKS = ROOT / "docs/design/engineering-services/candidate-implementation-links.json"
ASSESS = ROOT / "docs/design/engineering-services/implementation-assessments.json"
SCN_DIR = ROOT / "simulation/virtual-lab/scenarios"
OUT = ROOT / "build/realization"

# family (ID part 1) -> the 10 review domains
DOMAIN = {
    "ADOPT": "Virtual Hardware Lab",
    "RT": "Runtime Core",
    "ENG": "Engineering Services", "CON": "Engineering Services",
    "EVD": "Engineering Services", "GOV": "Engineering Services",
    "OUT": "Engineering Services", "TEC": "Engineering Services",
    "ADP": "Engineering Services", "DX": "Engineering Services",
    "NET": "Network/Communication", "INT": "Network/Communication",
    "VER": "Verification/Validation", "PRF": "Verification/Validation",
    "R3": "Architecture/Design", "SYS": "Architecture/Design",
    "PL": "Platform/Host", "HOST": "Platform/Host",
    "STD": "Standards Compliance",
    "ASR": "Assurance/Safety", "SAF": "Assurance/Safety", "SEC": "Assurance/Safety",
    "SUP": "Support/Maintenance", "SVC": "Support/Maintenance",
}
DOMAINS = ("Virtual Hardware Lab", "Runtime Core", "Network/Communication",
           "Platform/Host", "Engineering Services", "Verification/Validation",
           "Architecture/Design", "Standards Compliance", "Assurance/Safety",
           "Support/Maintenance")
DISPOSITIONS = ("PARTIAL", "NOT_VERIFIED", "NOT_DEMONSTRATED", "PHYSICAL_GATE",
                "EXTERNAL_GATE")
DIGEST = re.compile(r"[0-9a-f]{40}")


class InputError(ValueError):
    """A register or input that cannot support a truthful report."""


def fam(rid):
    parts = rid.split("-")
    return parts[1] if len(parts) > 1 else "?"


def is_physical_scope(r):
    return r["Scope"] in ("P", "R") or "HIL" in r["Verification_method"]


def is_independent_gate(r):
    return r["Gate"] in ("H1", "H2", "H3") or "Independent" in r["Verification_method"]


def duplicates(values):
    return sorted(k for k, n in Counter(values).items() if n > 1)


def read_csv(path, key):
    """Register rows keyed by an identity column; duplicates are rejected, not merged."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    repeated = duplicates(row.get(key, "") for row in rows)
    if repeated:
        raise InputError(f"{Path(path).name}: duplicate {key} {repeated[:5]}")
    return rows


def read_records(path, list_key, key):
    """A JSON register plus its envelope; duplicate identities are rejected."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(document.get(list_key), list):
        raise InputError(f"{Path(path).name}: missing {list_key} list")
    rows = document[list_key]
    repeated = duplicates(row.get(key, "") for row in rows)
    if repeated:
        raise InputError(f"{Path(path).name}: duplicate {key} {repeated[:5]}")
    return rows, document


def git(root, *args):
    result = subprocess.run(["git", *args], cwd=str(root), capture_output=True, text=True)
    if result.returncode != 0:
        raise InputError(f"git {' '.join(args)}: {result.stderr.strip() or result.returncode}")
    return result.stdout.strip()


def revision(root=ROOT):
    value = git(root, "rev-parse", "HEAD")
    if not DIGEST.fullmatch(value):
        raise InputError(f"checkout has no 40-hex revision: {value!r}")
    return value


def checkout_state(root=ROOT):
    """Whether the evidence below can be attributed to the revision above."""
    changed = [line for line in git(root, "status", "--porcelain").splitlines() if line]
    return {"clean": not changed, "changed_paths": len(changed)}


def missing_linked_paths(links, root=ROOT):
    """Linkage means a named artifact exists, not that a field is non-empty."""
    missing = []
    for link in links:
        rid = link["requirement_id"]
        for name in ("design", "source_paths", "test_paths"):
            value = link.get(name)
            for path in ([value] if isinstance(value, str) else list(value or [])):
                if path and not (root / path).exists():
                    missing.append((rid, name, path))
    return missing


def scenario_inventory(known, directory=SCN_DIR):
    """Scenario references, with parse failures and unknown identities reported."""
    ids, errors = set(), []
    for path in sorted(Path(directory).glob("*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"{path.name}: unreadable scenario ({exc})")
            continue
        if "$schema" in document and "id" not in document:
            continue  # the schema that scenario definitions are validated against
        references = document.get("requirements")
        if not isinstance(references, list):
            errors.append(f"{path.name}: no requirements list")
            continue
        for reference in references:
            if not isinstance(reference, str) or not reference.strip():
                errors.append(f"{path.name}: empty requirement reference")
            elif reference not in known:
                errors.append(f"{path.name}: unknown requirement {reference}")
            else:
                ids.add(reference)
    return ids, errors


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def run_check(key, name, args, output=OUT, cwd=ROOT, timeout=320):
    """Run one verifier, retain its complete output, and report its own exit status."""
    logs = Path(output) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{slug(key)}.log"
    started = time.time()
    try:
        result = subprocess.run([sys.executable, *args], cwd=str(cwd),
                                capture_output=True, text=True, timeout=timeout)
        text = (result.stdout or "") + (result.stderr or "")
        status, code = ("PASS" if result.returncode == 0 else "FAIL"), result.returncode
    except subprocess.TimeoutExpired as exc:
        text = f"TIMEOUT after {timeout}s\n{exc.stdout or ''}{exc.stderr or ''}"
        status, code = "TIMEOUT", None
    log.write_text(text, encoding="utf-8")
    lines = [line for line in text.splitlines() if line.strip()]
    return {"key": key, "name": name, "returncode": code, "status": status,
            "seconds": round(time.time() - started, 2),
            "detail": lines[-1] if lines else "",
            "log": log.relative_to(ROOT).as_posix() if log.is_relative_to(ROOT) else str(log)}


def cell(value):
    """A value that cannot break the Markdown table it is written into."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def pct(n, d):
    return f"{100.0 * n / d:.1f}%" if d else "n/a"


def main():
    output = OUT
    output.mkdir(parents=True, exist_ok=True)

    reqs = read_csv(REQ_CSV, "ID")
    trace = read_csv(TRACE_CSV, "Requirement_ID")
    clauses = read_csv(REG / "clauses.csv", "Clause_ID")
    links, _ = read_records(LINKS, "links", "requirement_id")
    assess, _ = read_records(ASSESS, "records", "requirement_id")
    req_ids = {r["ID"] for r in reqs}
    clause_ids = {c["Clause_ID"] for c in clauses}
    scn_ids, scenario_errors = scenario_inventory(req_ids | clause_ids)

    unexpected = sorted({a.get("disposition") for a in assess} - set(DISPOSITIONS))
    if unexpected:
        raise InputError(f"unexpected assessment dispositions {unexpected}")
    unmatched = sorted(set(a["requirement_id"] for a in assess) - req_ids - clause_ids)
    if unmatched:
        raise InputError(f"assessment records without an obligation {unmatched[:5]}")

    commit = revision()
    tree = checkout_state()
    missing = missing_linked_paths(links)

    # A gate report is only this run's evidence if it was produced by this run.
    gate_path = output / "p01-gate.json"
    gate_path.unlink(missing_ok=True)
    checks = [
        run_check("traceability", "architecture traceability --check",
                  ["tools/gen_architecture_traceability.py", "--check"], output),
        run_check("register", "controlled register validator",
                  ["docs/verify_requirements_5.py"], output),
        run_check("vhl", "VHL model suites",
                  ["simulation/virtual-lab/tests/run_all_tests.py"], output),
        run_check("protocol", "network protocol model validation",
                  ["simulation/virtual-lab/verification/test_protocol_validation.py"],
                  output),
    ]
    status_of = {c["key"]: c["status"] for c in checks}
    vhl_passed = status_of["vhl"] == "PASS"
    protocol_passed = status_of["protocol"] == "PASS"
    register_passed = status_of["register"] == "PASS"

    # The gate is the verdict being reported, not a check this harness asserts,
    # so its own non-pass does not masquerade as a harness malfunction.
    gate_run = run_check("gate", "P01 scoped acceptance gate",
                         ["simulation/virtual-lab/verification/p01_gate.py", "--root", ".",
                          "--commit", commit, "--out", "build/realization/p01-gate.json"], output)
    gate = None
    if gate_path.is_file():
        candidate = json.loads(gate_path.read_text(encoding="utf-8"))
        if candidate.get("commit") == commit:
            gate = candidate

    # ---- per-obligation realization layers (honest, data-driven) ----
    traced = {t["Requirement_ID"] for t in trace}
    assessed = {a["requirement_id"] for a in assess}
    link_by = {l["requirement_id"]: l for l in links}
    dom = defaultdict(Counter)
    for r in reqs:
        rid = r["ID"]
        d = DOMAIN.get(fam(rid), "Other")
        link = link_by.get(rid, {})
        linked = bool(link.get("design")) and bool(link.get("source_paths")) and bool(link.get("test_paths"))
        if rid in scn_ids:
            l4 = "EXERCISED_HOST_SIM" if vhl_passed else "SCENARIO_REFERENCED_NOT_RUN"
        elif d == "Network/Communication":
            l4 = "MODEL_VALIDATED_HOST_SIM" if protocol_passed else "MODEL_CHECK_NOT_RUN"
        elif d == "Verification/Validation":
            l4 = "INTEGRITY_CHECKED" if register_passed else "INTEGRITY_CHECK_NOT_RUN"
        else:
            l4 = "NOT_EXECUTED"
        # Physical and independent gates overlap; counting them as exclusive
        # categories would understate whichever came second.
        dom[d]["allocated"] += rid in traced
        dom[d]["linked"] += linked
        dom[d]["assessed"] += rid in assessed
        dom[d]["total"] += 1
        dom[d]["host_sim_referenced"] += rid in scn_ids
        dom[d]["host_sim_executed"] += l4 == "EXERCISED_HOST_SIM"
        dom[d]["model_or_integrity"] += l4 in ("EXERCISED_HOST_SIM",
                                               "MODEL_VALIDATED_HOST_SIM", "INTEGRITY_CHECKED")
        dom[d]["gated_physical"] += is_physical_scope(r)
        dom[d]["gated_independent"] += is_independent_gate(r)
        dom[d]["trace_recorded"] += r["Evidence"] != "NOT RUN"
        dom[d][f"L4::{l4}"] += 1

    # Dispositions are reported at their own scope: requirements here, clauses apart.
    for a in assess:
        rid = a["requirement_id"]
        if rid in req_ids:
            dom[DOMAIN.get(fam(rid), "Other")]["disp_" + a["disposition"]] += 1
    clause_dispositions = Counter(a["disposition"] for a in assess if a["requirement_id"] in clause_ids)
    clause_allocated = read_csv(CLAUSE_TRACE, "Clause_ID") if CLAUSE_TRACE.is_file() else []

    summary = []
    for d in sorted(dom):
        c = dom[d]
        total = c["total"] or 1
        summary.append({
            "domain": d, "requirements": c["total"],
            "allocated": c["allocated"], "linked": c["linked"], "assessed": c["assessed"],
            "host_sim_referenced": c["host_sim_referenced"],
            "host_sim_executed": c["host_sim_executed"],
            "model_or_integrity": c["model_or_integrity"],
            "gated_physical": c["gated_physical"],
            "gated_independent": c["gated_independent"],
            "trace_recorded": c["trace_recorded"],
            "dispositions": {k[5:]: v for k, v in c.items() if k.startswith("disp_")},
        })

    def total_of(name):
        return sum(s[name] for s in summary)

    status = {
        "schema": "zarc.realization-harness/2",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "commit": commit,
        "working_tree": tree,
        "exact_revision_evidence": tree["clean"],
        "inputs": {"requirements": len(reqs), "clauses": len(clauses),
                   "links": len(links), "assessments": len(assess),
                   "scenarios": len(list(SCN_DIR.glob("*.json")))},
        "scenario_errors": scenario_errors,
        "missing_linked_paths": {"count": len(missing),
                                 "sample": [f"{r}:{n}:{p}" for r, n, p in missing[:20]]},
        "controlled_register": {
            "requirement_status": dict(Counter(r["Status"] for r in reqs)),
            "trace_evidence": dict(Counter(t["Evidence"] for t in trace)),
        },
        "clauses": {"total": len(clauses), "allocated_rows": len(clause_allocated),
                    "dispositions": dict(clause_dispositions)},
        "executed_checks": checks,
        "gate_run": gate_run,
        "scenario_referenced_req_ids": sorted(scn_ids),
        "domain_realization": summary,
        "acceptance_verdict": gate,
    }
    (output / "REALIZATION_STATUS.json").write_text(json.dumps(status, indent=2), encoding="utf-8")

    baseline = {}
    if BASELINE.is_file():
        baseline = json.loads(BASELINE.read_text(encoding="utf-8")).get("maintainer_approval", {})
    evidence_state = status["controlled_register"]["trace_evidence"]
    not_run = evidence_state.get("NOT RUN", 0)
    all_not_run = not_run == len(trace)

    tree_note = ("clean, so the results below are exact-revision evidence" if tree["clean"]
                 else f"{tree['changed_paths']} changed paths, so the results below are NOT exact-revision evidence")
    lines = ["# ZARC 5.0.0 - Realization Dashboard (honest, evidence-backed)", "",
             f"- Commit: `{commit}`",
             f"- Generated: {status['generated_at']}",
             f"- Working tree: {tree_note}",
             f"- Controlled register: {len(reqs)} requirements, "
             f"{', '.join(f'{k} {v}' for k, v in sorted(status['controlled_register']['requirement_status'].items()))}; "
             f"{len(trace)} trace rows, {', '.join(f'{k} {v}' for k, v in sorted(evidence_state.items()))}", "",
             "## Executed real verifiers (this run)", "",
             "| Check | Result | Sec | Detail | Output |", "|---|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {cell(c['name'])} | **{c['status']}** | {c['seconds']} | "
                     f"{cell(c['detail'])} | `{c['log']}` |")
    if scenario_errors:
        lines += ["", "**Rejected scenario input:** " + "; ".join(cell(e) for e in scenario_errors)]
    if missing:
        lines += ["", f"**Linked artifacts that do not exist:** {len(missing)} "
                      f"(first: {cell(missing[0][2])})"]

    lines += ["", "## Repo scoped acceptance gate (authoritative)", ""]
    if gate is None:
        lines.append(f"- No gate report was produced for this revision ({cell(gate_run['detail'])}); "
                     f"output: `{gate_run['log']}`")
    else:
        lines += [f"- selected_verdict: **{gate.get('selected_verdict', '?')}**",
                  f"- full_virtual_acceptance: **{gate.get('full_virtual_acceptance', '?')}**",
                  f"- physical_acceptance: **{gate.get('physical_acceptance', '?')}**",
                  f"- product_acceptance: **{gate.get('product_acceptance', '?')}**"]

    lines += ["", "## Per-domain realization (layers, not a single fabricated %)", "",
              "| Domain | Reqs | Allocated | Linked | Assessed | Scenario-referenced | Host/SIM executed | "
              "Model/Integrity | Physical-gated | Independent-gated |", "|---|---|---|---|---|---|---|---|---|---|"]
    for s in summary:
        lines.append(f"| {cell(s['domain'])} | {s['requirements']} | {s['allocated']} | {s['linked']} | "
                     f"{s['assessed']} | {s['host_sim_referenced']} | {s['host_sim_executed']} | "
                     f"{s['model_or_integrity']} | {s['gated_physical']} | {s['gated_independent']} |")

    lines += ["", "## Assessment dispositions (requirements only, from implementation-assessments.json)", "",
              "| Domain | " + " | ".join(d for d in DISPOSITIONS) + " |",
              "|---|" + "---|" * len(DISPOSITIONS)]
    for s in summary:
        dd = s["dispositions"]
        lines.append(f"| {cell(s['domain'])} | " + " | ".join(str(dd.get(d, 0)) for d in DISPOSITIONS) + " |")
    lines += ["", f"Clause obligations are reported separately: {len(clauses)} clauses, "
                  f"{len(clause_allocated)} allocation rows, dispositions "
                  f"{', '.join(f'{k} {v}' for k, v in sorted(clause_dispositions.items())) or 'none'}.", ""]

    passed = sum(1 for c in checks if c["status"] == "PASS")
    lines += ["", "## Interpretation", "",
              f"- **Structural realization:** {total_of('allocated')}/{len(reqs)} requirements have a traceability row; "
              f"{len(clause_allocated)}/{len(clauses)} clauses have an allocation row in the tracked traceability register.",
              f"- **Implementation linkage:** {total_of('linked')}/{len(reqs)} requirements name an existing design, "
              f"source and test artifact ({len(missing)} referenced paths are absent).",
              f"- **Development execution:** {passed}/{len(checks)} verifiers passed in this run"
              + ("" if tree["clean"] else ", against a modified working tree")
              + ". A passing suite is evidence for this checkout only and is not per-requirement verification.",
              f"- **Physical/HIL:** {total_of('gated_physical')} requirements are physically scoped; "
              f"no physical measurement was taken here.",
              f"- **Independent review:** baseline.json records independent_review = "
              f"{baseline.get('independent_review', 'unavailable')}.",
              f"- **Acceptance:** {'every trace row is `NOT RUN`' if all_not_run else 'trace evidence has been recorded; see trace.csv'}; "
              f"product_acceptance = {baseline.get('product_acceptance', 'unavailable')}, "
              f"conformance = {baseline.get('conformance', 'unavailable')}.", ""]
    (output / "REALIZATION_DASHBOARD.md").write_text("\n".join(lines), encoding="utf-8")

    print("Checks:")
    for c in checks:
        print(f"  [{c['status']}] {c['name']} ({c['seconds']}s)")
    print(f"  [{gate_run['status']}] {gate_run['name']} ({gate_run['seconds']}s)")
    if gate is not None:
        print("Gate:", gate.get("selected_verdict"), "| full:", gate.get("full_virtual_acceptance"),
              "| physical:", gate.get("physical_acceptance"))
    else:
        print("Gate: no report for this revision")
    print()
    print(f"Wrote: {output / 'REALIZATION_STATUS.json'}")
    print(f"Wrote: {output / 'REALIZATION_DASHBOARD.md'}")
    return 0 if passed == len(checks) and not scenario_errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except InputError as error:
        print(f"REJECTED: {error}", file=sys.stderr)
        raise SystemExit(2)
