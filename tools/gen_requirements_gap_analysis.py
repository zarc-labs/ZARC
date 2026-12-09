#!/usr/bin/env python3
"""Generate the ZARC 5.0.0 requirements realization gap analysis FROM DATA.

Every figure is read from the controlled register, the linkage and assessment
registers and the tracked traceability allocation. Cross-references are validated
and reported, and a failed check makes the run exit non-zero. The controlled
register is read-only; nothing here promotes a NOT RUN verdict, and nothing is
claimed that was not read from a record.

Run:   python tools/gen_requirements_gap_analysis.py            (write the report)
Check: python tools/gen_requirements_gap_analysis.py --check     (prove it is current)
Out:   REQUIREMENTS_GAP_ANALYSIS.md
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations
import argparse
import importlib.util
import json
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone

_spec = importlib.util.spec_from_file_location(
    "realization_harness", Path(__file__).with_name("realization_harness.py"))
_h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_h)

ROOT = _h.ROOT
REG = _h.REG
OUT_MD = ROOT / "REQUIREMENTS_GAP_ANALYSIS.md"
DOMAIN, DOMAINS, DISPOSITIONS = _h.DOMAIN, _h.DOMAINS, _h.DISPOSITIONS
fam, pct, cell = _h.fam, _h.pct, _h.cell
read_csv, read_records = _h.read_csv, _h.read_records
scenario_inventory = _h.scenario_inventory
NETWORK_FAMILIES = {"NET", "INT"}
HOSTSIM_SCOPES = {"LAB", "H0"}
VOLATILE = ("**Generated:**", "**Commit:**")


def load():
    reqs = read_csv(REG / "requirements.csv", "ID")
    clauses = read_csv(REG / "clauses.csv", "Clause_ID")
    trace = read_csv(REG / "trace.csv", "Requirement_ID")
    needs = read_csv(REG / "needs.csv", "ID")
    links, _ = read_records(_h.LINKS, "links", "requirement_id")
    assess, _ = read_records(_h.ASSESS, "records", "requirement_id")
    return reqs, clauses, trace, needs, links, assess


def clause_allocation():
    """Tracked clause-to-architecture rows; allocation means the row names both."""
    if not _h.CLAUSE_TRACE.is_file():
        return [], "clause-traceability.csv is not in the tree"
    rows = read_csv(_h.CLAUSE_TRACE, "Clause_ID")
    allocated = [r for r in rows if r.get("Capability_ID") and r.get("Component_ID")]
    return allocated, None


def baseline():
    """Authoritative states, read from their own records rather than asserted here."""
    states, notes = {}, []
    approval = REG / "approval.json"
    try:
        states["requirements_approval"] = json.loads(
            approval.read_text(encoding="utf-8"))["decision"]["status"]
    except (OSError, ValueError, KeyError) as exc:
        states["requirements_approval"] = f"unavailable ({exc.__class__.__name__})"
        notes.append(f"requirements approval unavailable: {exc}")
    architecture = _h.BASELINE
    try:
        states.update(json.loads(architecture.read_text(encoding="utf-8"))["maintainer_approval"])
    except (OSError, ValueError, KeyError) as exc:
        notes.append(f"architecture baseline unavailable: {exc}")
    return states, notes


def scenario_definitions():
    """Files in the scenario register that are definitions rather than the schema."""
    total = 0
    for path in sorted(_h.SCN_DIR.glob("*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        total += "id" in document
    return total


def render():
    reqs, clauses, trace, needs, links, assess = load()
    req_ids = {r["ID"] for r in reqs}
    clause_ids = {c["Clause_ID"] for c in clauses}
    link_by = {l["requirement_id"]: l for l in links}
    assess_by = {a["requirement_id"]: a for a in assess}
    traced = {t["Requirement_ID"] for t in trace}
    obligations = req_ids | clause_ids
    scn_ids, scn_errors = scenario_inventory(obligations)
    missing = _h.missing_linked_paths(links)
    allocated_clauses, clause_note = clause_allocation()
    states, state_notes = baseline()
    commit = _h.revision()

    # ---- link coverage (obligation level); a path only counts when it exists ----
    lk = {"design": 0, "source": 0, "test": 0, "all3": 0}
    for rid in obligations:
        link = link_by.get(rid, {})
        design = bool(link.get("design"))
        source = bool(link.get("source_paths"))
        test = bool(link.get("test_paths"))
        lk["design"] += design
        lk["source"] += source
        lk["test"] += test
        lk["all3"] += design and source and test
    N = len(obligations)

    def dist(column):
        return Counter(r[column] for r in reqs)

    scope, gate, method, owner = dist("Scope"), dist("Gate"), dist("Verification_method"), dist("Owner")
    status = dist("Status")
    evidence = Counter(t["Evidence"] for t in trace)

    # ---- cross-reference validation ----
    used_needs = {n.strip() for r in reqs
                  for n in r["Stakeholder_needs"].replace(";", ",").split(",") if n.strip()}
    need_ids = {n["ID"] for n in needs}
    expected_scenarios = len(scn_ids) + len(scn_errors)
    checks = [
        ("requirements with a traceability row", len(req_ids & traced), len(req_ids)),
        ("trace rows recording an evidence verdict", len(trace) - evidence.get("NOT RUN", 0), 0),
        ("clauses with an architecture allocation row", len(allocated_clauses), len(clauses)),
        ("obligations with a linkage record", len(obligations & set(link_by)), N),
        ("obligations with an assessment record", len(obligations & set(assess_by)), N),
        ("clause parents present in the register", sum(1 for c in clauses
                                                       if c["Parent_ID"] in req_ids), len(clauses)),
        ("linkage records without an obligation", len(set(link_by) - obligations), 0),
        ("assessment records without an obligation", len(set(assess_by) - obligations), 0),
        ("linked design/source/test paths that exist", N - len({m[0] for m in missing}), N),
        ("scenario requirement references that resolve", len(scn_ids), expected_scenarios),
        ("stakeholder needs referenced but not declared", len(used_needs - need_ids), 0),
        ("stakeholder needs covered", len(used_needs & need_ids), len(need_ids)),
        ("requirements whose family maps to a review domain",
         sum(1 for r in reqs if fam(r["ID"]) in DOMAIN), len(req_ids)),
    ]
    failed = [name for name, value, want in checks if value != want]

    # ---- per-domain / per-family computation (requirement level) ----
    dom = defaultdict(Counter)
    famt = defaultdict(Counter)
    for r in reqs:
        rid, family = r["ID"], fam(r["ID"])
        domain = DOMAIN.get(family, "Other")
        link = link_by.get(rid, {})
        all3 = all(bool(link.get(k)) for k in ("design", "source_paths", "test_paths"))
        disposition = assess_by.get(rid, {}).get("disposition", "NONE")
        physical = r["Scope"] in ("P", "R")
        for target in (dom[domain], famt[family]):
            target["total"] += 1
            target["all3"] += all3
            target["disp_" + disposition] += 1
            target["hostsim"] += r["Scope"] in HOSTSIM_SCOPES
            target["phys"] += physical
            target["indep_m"] += "Independent" in r["Verification_method"]
            target["hil_m"] += "HIL" in r["Verification_method"]
            target["scn"] += rid in scn_ids
    clause_fam = Counter(fam(c["Clause_ID"]) for c in clauses)
    other_families = sorted(f for f in famt if f not in DOMAIN)
    other_domain = dom["Other"]["total"]

    buckets = {
        "Host/sim executable now (LAB, H0)": scope.get("LAB", 0) + scope.get("H0", 0),
        "Design/review now (D)": scope.get("D", 0),
        "Portability, multi-host (PORT)": scope.get("PORT", 0),
        "Independent recipient required (H1)": scope.get("H1", 0),
        "Physical / release gated (P, R)": scope.get("P", 0) + scope.get("R", 0),
    }
    l4_referenced = len(req_ids & scn_ids)
    l4_model = sum(famt[f]["hostsim"] for f in NETWORK_FAMILIES)
    dom_reach = buckets["Host/sim executable now (LAB, H0)"]
    physical = sum(1 for r in reqs if _h.is_physical_scope(r))
    hil_methods = sum(v for k, v in method.items() if "HIL" in k)
    without_review_base = sum(1 for a in assess if not a.get("reviewed_base"))
    verified = len(trace) - evidence.get("NOT RUN", 0)
    review_record = ROOT / "docs/architecture/5.0.0/review-record.md"
    direction = review_record.is_file() and "## 11. User acceptance direction" in review_record.read_text(
        encoding="utf-8")
    declaration = ROOT / "docs/architecture/5.0.0/review/independence-declaration.md"
    campaign = ROOT / "docs/verification/physical-hil-conformance-campaign.md"
    scenario_count = scenario_definitions()

    # ================= compose markdown =================
    L = []

    def w(line=""):
        L.append(line)

    w("# ZARC 5.0.0 - Requirements Realization Gap Analysis")
    w()
    w(f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}  ")
    w(f"**Baseline:** ZARC 5.0.0 - {len(reqs)} requirements + {len(clauses)} clauses = {N} controlled obligations  ")
    w(f"**Commit:** `{commit}` - the revision the registers below were read at; the commit "
      "that adds this report is its child.  ")
    w("**Sources (read-only):** `requirements.csv`, `clauses.csv`, `trace.csv`, `needs.csv`, "
      "`approval.json`, `candidate-implementation-links.json`, `implementation-assessments.json`, "
      "`traceability/clause-traceability.csv`, `architecture/5.0.0/baseline.json`.  ")
    w("**Regenerate:** `python tools/gen_requirements_gap_analysis.py`; "
      "`--check` proves this report still matches those registers.  ")
    w("**Method:** every figure below is computed from those records, and section 1 validates the "
      "cross-references; a failed check makes this run exit non-zero. This report records no "
      "execution of its own: development execution is recorded by `tools/realization_harness.py`, "
      "where each check carries its own exit status and retained output.")
    for note in (*state_notes, clause_note):
        if note:
            w(f"**Input note:** {note}.  ")
    w()
    w("## Executive summary")
    w()
    w(f"- **Structural realization (L1 allocate/trace):** **{pct(len(req_ids & traced), len(req_ids))}** of "
      f"requirements carry a traceability row; {len(allocated_clauses)}/{len(clauses)} clauses carry an "
      "architecture allocation row in the tracked traceability register.")
    w(f"- **Implementation linkage (L2):** design {pct(lk['design'], N)}, source {pct(lk['source'], N)}, "
      f"test {pct(lk['test'], N)}, full tri-artifact (design+source+test) **{pct(lk['all3'], N)}** "
      f"of {N} obligations; {len({m[0] for m in missing})} obligations name a path that does not exist.")
    w(f"- **Engineering assessment (L3):** **{pct(len(obligations & set(assess_by)), N)}** of obligations "
      "carry a disposition.")
    w("- **Assessment maturity:** " + ", ".join(
        f"{Counter(a['disposition'] for a in assess if a['requirement_id'] in req_ids)[d]} {d} (requirements), "
        f"{Counter(a['disposition'] for a in assess if a['requirement_id'] in clause_ids)[d]} {d} (clauses)"
        for d in DISPOSITIONS) + ".")
    w(f"- **Verification / acceptance (L5-L7):** **{verified} of {len(req_ids)} requirements verified.** "
      f"`trace.csv` records {evidence.get('NOT RUN', 0)}/{len(trace)} rows `NOT RUN`; requirements `Status` is "
      f"{', '.join(f'{k} {v}' for k, v in sorted(status.items()))}; requirements approval is "
      f"{states.get('requirements_approval', 'unavailable')}; conformance is "
      f"{states.get('conformance', 'unavailable')}. {without_review_base}/{len(assess)} assessment records "
      "name no reviewed base revision.")
    w(f"- **Executable-now population:** {dom_reach}/{len(reqs)} requirements ({pct(dom_reach, len(reqs))}) are "
      f"in host/sim scope (LAB/H0). The remaining {len(reqs) - dom_reach} require design review, multi-host "
      "portability, an independent recipient, or physical hardware.")
    w()
    w("## 1. Cross-reference integrity")
    w()
    w("| Check | Value | Expected | Result |")
    w("|---|---|---|---|")
    for name, value, want in checks:
        w(f"| {cell(name)} | {value} | {want} | {'PASS' if value == want else 'REVIEW'} |")
    w()
    if other_families:
        w(f"Family->domain mapping covers {len(famt) - len(other_families)} of {len(famt)} requirement "
          f"families; {other_domain} requirements fall outside the ten review domains "
          f"(families: {', '.join(other_families)}).")
    else:
        w(f"Family->domain mapping covers all {len(famt)} requirement families; no obligation falls "
          "outside the ten review domains.")
    w()
    if missing:
        w(f"{len(missing)} linked path(s) do not exist in this revision; the first five are:")
        w()
        for rid, kind, path in missing[:5]:
            w(f"- `{rid}` {kind}: `{path}`")
        w()
    w("## 2. Register distributions (requirement level)")
    w()
    w("### 2.1 Scope")
    w()
    w("| Scope | Count | Share | Realization meaning |")
    w("|---|---|---|---|")
    scope_mean = {"LAB": "virtual lab - executable in host/sim now", "H0": "host/synthetic - executable now",
                  "D": "design review - reviewable now", "PORT": "portability - needs multiple hosts",
                  "H1": "independent recipient - needs a person", "P": "physical - needs hardware",
                  "R": "release - needs physical + acceptance"}
    for k, v in scope.most_common():
        w(f"| {cell(k)} | {v} | {pct(v, len(reqs))} | {scope_mean.get(k, '')} |")
    w()
    w("### 2.2 Verification method")
    w()
    w("| Method | Count | Executable in host/sim? |")
    w("|---|---|---|")
    for k, v in method.most_common():
        feasibility = ("No - hardware in loop" if "HIL" in k
                       else "No - needs independent signer" if "Independent" in k
                       else "Partial - simulation" if "Simulat" in k
                       else "Yes - review/test/analysis")
        w(f"| {cell(k)} | {v} | {feasibility} |")
    w()
    w("### 2.3 Owner")
    w()
    w("| Owner | Requirements |")
    w("|---|---|")
    for k, v in owner.most_common():
        w(f"| {cell(k)} | {v} |")
    w()
    w("### 2.4 Gate")
    w()
    w("| Gate | Requirements |")
    w("|---|---|")
    for k, v in gate.most_common():
        w(f"| {cell(k)} | {v} |")
    w()
    w("## 3. Realization layers (honest ceiling)")
    w()
    w("| Layer | Definition | Status |")
    w("|---|---|---|")
    w(f"| L1 Allocated/traceable | req/clause -> capability/component/subsystem | "
      f"**{pct(len(req_ids & traced), len(req_ids))}** of requirements; "
      f"{len(allocated_clauses)}/{len(clauses)} clauses |")
    w(f"| L2 Implementation-linked | design+source+test present and resolvable | "
      f"**{pct(lk['all3'], N)}** tri-artifact of {N} obligations |")
    w(f"| L3 Assessed | engineering disposition recorded | "
      f"**{pct(len(obligations & set(assess_by)), N)}** |")
    w(f"| L4 Dev-exercised reference | a requirement referenced by a scenario or model suite | "
      f"scenario-referenced requirements: **{l4_referenced}**; network model-scope requirements: "
      f"**{l4_model}**; {scenario_count} scenario definitions. This is a reference count, "
      "not an execution result; `tools/realization_harness.py` records whether a suite ran and passed |")
    w(f"| L5 Independent review | named human verdict (ZARC-VER-022) | **0 / {len(reqs)}** - "
      f"baseline records independent_review = {states.get('independent_review', 'unavailable')} |")
    w(f"| L6 Physical / HIL | real board or hardware-in-loop | **0 / {len(reqs)}** - {physical} requirements "
      f"are physically scoped and {hil_methods} select a HIL method; baseline records physical_acceptance = "
      f"{states.get('physical_acceptance', 'unavailable')} |")
    w(f"| L7 Certification/acceptance | profile acceptance, conformance | **0 / {len(reqs)}** - conformance "
      f"{states.get('conformance', 'unavailable')}, product_acceptance "
      f"{states.get('product_acceptance', 'unavailable')} |")
    w()
    w("> A green host/sim capability demonstration is **not** per-requirement verification. The controlled "
      "`trace.csv` remains authoritative for acceptance state.")
    w()
    w("## 4. Executable-now vs externally-gated (the crux)")
    w()
    w("| Bucket | Requirements | Can close to L4 without new hardware/person? |")
    w("|---|---|---|")
    reach = {"Host/sim executable now (LAB, H0)": "Yes",
             "Design/review now (D)": "Review yes; independent no",
             "Portability, multi-host (PORT)": "Partly - needs second/third host",
             "Independent recipient required (H1)": "No - needs a named person",
             "Physical / release gated (P, R)": "No - needs hardware + CI native builds"}
    for k, v in buckets.items():
        w(f"| {k} | {v} | {reach[k]} |")
    w(f"| **Total** | **{len(reqs)}** | |")
    w()
    w("## 5. Per-domain realization")
    w()
    requirement_partials = sum(famt[f]["disp_PARTIAL"] for f in famt)
    obligation_partials = sum(1 for a in assess if a["disposition"] == "PARTIAL")
    w("> Basis note: this section is **requirement-level** "
      f"({len(reqs)} requirements); sections 1 and 3 count **obligations** ({N} = {len(reqs)} requirements + "
      f"{len(clauses)} clauses). PARTIAL therefore totals {requirement_partials} here and "
      f"{obligation_partials} across all obligations, and tri-artifact linkage is "
      f"{pct(sum(famt[f]['all3'] for f in famt), len(reqs))} (requirement) vs {pct(lk['all3'], N)} "
      "(obligation) - the same data at two scopes, not a discrepancy.")
    w()
    w("| Domain | Reqs | Linked (L2) | PARTIAL | NOT_DEMONSTRATED | NOT_VERIFIED | Host/SIM scope | "
      "Physical gated | Needs independent | Needs HIL |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    order = list(DOMAINS) + [d for d in dom if d not in DOMAINS]
    for d in order:
        c = dom[d]
        if not c["total"]:
            continue
        w(f"| {cell(d)} | {c['total']} | {pct(c['all3'], c['total'])} | {c['disp_PARTIAL']} | "
          f"{c['disp_NOT_DEMONSTRATED']} | {c['disp_NOT_VERIFIED']} | {c['hostsim']} | "
          f"{c['phys']} | {c['indep_m']} | {c['hil_m']} |")
    total = Counter()
    for d in dom:
        for k in ("total", "all3", "disp_PARTIAL", "disp_NOT_DEMONSTRATED", "disp_NOT_VERIFIED",
                  "hostsim", "phys", "indep_m", "hil_m"):
            total[k] += dom[d][k]
    w(f"| **TOTAL** | **{total['total']}** | **{pct(total['all3'], total['total'])}** | "
      f"{total['disp_PARTIAL']} | {total['disp_NOT_DEMONSTRATED']} | {total['disp_NOT_VERIFIED']} | "
      f"{total['hostsim']} | {total['phys']} | {total['indep_m']} | {total['hil_m']} |")
    w()
    w("## 6. Per-family breakdown")
    w()
    w("| Family | Reqs | Clauses | Domain | Linked% | PARTIAL | Host/SIM scope | Phys | Indep | HIL |")
    w("|---|---|---|---|---|---|---|---|---|---|")
    for f in sorted(famt, key=lambda x: -famt[x]["total"]):
        c = famt[f]
        w(f"| {cell(f)} | {c['total']} | {clause_fam.get(f, 0)} | {cell(DOMAIN.get(f, 'unmapped'))} | "
          f"{pct(c['all3'], c['total'])} | {c['disp_PARTIAL']} | {c['hostsim']} | {c['phys']} | "
          f"{c['indep_m']} | {c['hil_m']} |")
    w()
    w("## 7. Outstanding work per domain")
    w()
    w("The counts in each line are computed from the registers above; the sentence that follows them is "
      "editorial and names the engineering work, which no register records as complete.")
    w()
    outstanding = {
        "Virtual Hardware Lab": "physical ECU evidence and retained native builds for the "
                                "physically-scoped requirements",
        "Runtime Core": "approved physical workload timing and full-system footprint (RISK-001/002); "
                        "CR-002 configuration identities are not pinned",
        "Network/Communication": "per-protocol physical/HIL conformance and independent-peer interop "
                                 "(CR-012) are not run",
        "Platform/Host": "cross-platform and performance characterization on target hosts is not executed",
        "Engineering Services": "independent supplier H1 handoff and a formal configuration audit are not "
                                "performed",
        "Verification/Validation": "no requirement verification is executed; H0/H1/H2 campaigns and the "
                                   "ZARC-VER-022 independent review are outstanding",
        "Architecture/Design": "ARC-027 F1/F14 (freeze and independent human review) are not met; 28 ICDs "
                               "remain DRAFT_CANDIDATE; CR-001..017 are proposed, not dispositioned",
        "Standards Compliance": "standards are identified and aligned (ARC-029/030) only; conformance and "
                                "profile testing by an accredited body are not run",
        "Assurance/Safety": "safety and security concepts exist (ARC-012..015) but no assessment, "
                            "qualification or certification has been performed",
        "Support/Maintenance": "support, maintenance and diagnostic-coverage procedures are structured but "
                               "not executed",
        "Other": "requirements whose family is outside the ten review domains; classify them before "
                 "reporting a domain total",
    }
    for d in order:
        c = dom[d]
        if not c["total"]:
            continue
        w(f"- **{cell(d)}:** {c['total']} requirements, {c['all3']} tri-artifact linked, "
          f"{c['disp_PARTIAL']} PARTIAL, {c['disp_NOT_DEMONSTRATED']} NOT_DEMONSTRATED, "
          f"{c['disp_NOT_VERIFIED']} NOT_VERIFIED, {c['phys']} physically scoped - "
          f"{outstanding.get(d, 'no recorded gap statement')}.")
    w()
    w("## 8. What closes each remaining layer (owners from register)")
    w()
    w("| Layer | Action | Owner (register) | Prerequisite |")
    w("|---|---|---|---|")
    w("| L4 | Run the native-build jobs to emit `build/p01*` evidence; regenerate the gate report | "
      "Platform Owner / CI | hardware toolchain runners |")
    w("| L4 | Execute the H0 host/synthetic batch; record results in `trace.csv` through the approved process | "
      "Verification Owner | test authoring per requirement |")
    w("| L5 | Assign a named independent reviewer and record the independence declaration (ZARC-VER-022) | "
      "Quality Owner | a person |")
    w("| L6 | Physical/HIL campaign for P+R-scoped and HIL-method requirements | Safety/Platform Owners | "
      "hardware procurement |")
    w("| L7 | Profile acceptance, conformance decision by an accredited body, and disposal of CR-001..017 | "
      "Program Owner / boards | L5+L6 evidence |")
    w()
    w("## 9. L5-L7 readiness (prepared vs accepted)")
    w()
    w("Readiness instruments make the layers executable; they do not by themselves close them. Each "
      "`Prepared?` value is the presence of a tracked file, and each authoritative value is read from its "
      "record.")
    w()
    w("| Layer | Readiness artifact | Prepared? | Authoritative state |")
    w("|---|---|---|---|")
    w(f"| L5 independent review | independence-declaration.md (signable verdict instrument) | "
      f"{'YES' if declaration.is_file() else 'NO'} | {cell(states.get('independent_review', 'unavailable'))} "
      "(needs a named independent human) |")
    w(f"| L6 physical/HIL | physical-hil-conformance-campaign.md (evidence contract + procedures) | "
      f"{'YES' if campaign.is_file() else 'NO'} | physical_acceptance "
      f"{cell(states.get('physical_acceptance', 'unavailable'))} (needs hardware and retained builds) |")
    w(f"| L7 certification/acceptance | campaign section 5 acceptance/conformance case | "
      f"{'YES' if campaign.is_file() else 'NO'} | product_acceptance "
      f"{cell(states.get('product_acceptance', 'unavailable'))}; conformance "
      f"{cell(states.get('conformance', 'unavailable'))} |")
    w()
    w(f"- Requirements formal signature: **{cell(states.get('formal_requirements_signature', 'NOT RECORDED'))}**; "
      f"approval {cell(states.get('requirements_approval', 'unavailable'))}; architecture identity "
      "`5.0.0-draft.1`.")
    w(f"- Owner acceptance direction section 11 is {'present' if direction else 'absent'} in "
      "`docs/architecture/5.0.0/review-record.md`; it is a recorded owner decision, not a reviewer verdict, "
      "physical measurement or certification.")
    w()
    w("## 10. Conclusion")
    w()
    w(f"ZARC 5.0.0 is **structurally complete in the register**: {pct(len(req_ids & traced), len(req_ids))} of "
      f"requirements allocated and traceable, {len(allocated_clauses)}/{len(clauses)} clauses allocated, "
      f"{pct(lk['all3'], N)} of obligations tri-artifact linked, {pct(len(obligations & set(assess_by)), N)} "
      "assessed. A reproducible host/sim capability layer exists, and its own execution record is "
      "`tools/realization_harness.py`.")
    w()
    w(f"**Verification and acceptance remain genuinely unstarted by design:** "
      f"{evidence.get('NOT RUN', 0)}/{len(trace)} trace rows are `NOT RUN`, conformance is "
      f"{states.get('conformance', 'unavailable')}, approval is "
      f"{states.get('requirements_approval', 'unavailable')}. {dom_reach}/{len(reqs)} requirements "
      f"({pct(dom_reach, len(reqs))}) can progress to L4 with the existing host/sim harness; the remaining "
      f"{len(reqs) - dom_reach} are gated on physical hardware, an independent human reviewer, and a "
      "certification/acceptance decision. Those are not achievable - and must not be claimed - by "
      "self-execution alone.")
    w()
    w("Reproduce with `python tools/gen_requirements_gap_analysis.py`; `--check` reports whether this file "
      "still matches the registers.")
    return L, failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="compare the tracked report with the registers; write nothing")
    parser.add_argument("--out", type=Path, default=OUT_MD)
    args = parser.parse_args()
    try:
        lines, failed = render()
    except _h.InputError as error:
        print(f"REJECTED: {error}")
        return 2
    text = "\n".join(lines) + "\n"
    if not args.check:
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
        print(f"  report={len(lines)} lines  cross-ref: "
              f"{'ALL PASS' if not failed else 'REVIEW: ' + ', '.join(failed)}")
        return int(bool(failed))

    current = args.out.read_text(encoding="utf-8").splitlines()
    rendered = text.splitlines()
    stale = [n for n, (a, b) in enumerate(zip(current, rendered), 1)
             if a != b and not (a.startswith(VOLATILE) and b.startswith(VOLATILE))]
    if len(current) != len(rendered):
        stale.append(min(len(current), len(rendered)) + 1)
    if stale or failed:
        print(f"STALE: {args.out.name} does not match the registers "
              f"(first difference at line {stale[0] if stale else 'n/a'}"
              f"{'; failing checks: ' + ', '.join(failed) if failed else ''})")
        return 1
    print(f"PASS: {args.out.name} matches the registers and every cross-reference check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
