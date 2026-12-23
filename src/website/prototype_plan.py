"""Proposed first prototype plan, not an approved design or executed test."""
from __future__ import annotations

from .data import REPO, Site, srs_edition
from .layout import e, page, section, status_tags, table, req_list
from .architecture_sections import frame, node, chain, bullets

DELIVERABLES = [
    ("DD-001", "Prototype scope and architecture", "Define H0, later LAB, exclusions, admitted configurations and gates."),
    ("DD-002", "H0 detailed software design", "Module responsibilities, dependencies, algorithms and error semantics."),
    ("DD-003", "Engineering contract and data model", "Versioned facts, provenance, decisions, configurations and evidence."),
    ("DD-004", "Applicable Interface Control Documents", "Specify selected H0 interfaces, bounds, compatibility and failure cases."),
    ("DD-005", "Synthetic supplier and recipient scenario", "Pin lawful synthetic inputs, permissions, fixture and independent expected inventory."),
    ("DD-006", "Requirement-to-code-to-test allocation", "Map every applicable H0 requirement and clause to design, test or accountable external obligation."),
    ("DD-007", "Verification specification", "Procedures, expected outcomes, negative cases, evidence and independent review."),
    ("DD-008", "Development environment and build specification", "Supported host, versions, pinned dependencies, offline reproduction and CI."),
    ("DD-009", "Future embedded prototype configuration", "Candidate board, workload, timing instrumentation, resource allocation and experiment plan."),
    ("DD-010", "Architecture review and implementation readiness", "Record independence, dispositions, approval identity and authorized start decision."),
]

MODULES = [
    ("Input adapter", "Read authorized native exports without modifying inputs."),
    ("Schema registry", "Versioned records; explicit format and compatibility boundaries."),
    ("Configuration validator", "Reject required-data, integrity, compatibility and revision conflicts."),
    ("Traceability engine", "Resolve requirement, design and verification identities."),
    ("Change-impact engine", "Classify affected, unaffected and unresolved evidence; no silent waiver."),
    ("Permission processor", "Enforce permitted disclosure and report denied views at permitted visibility."),
    ("Package generator", "Scoped portable artifacts, identity and digests."),
    ("Offline verifier", "Check package integrity, validity and provenance; no independent recipient claim."),
    ("Report generator", "Present actual findings, limitations and trace links."),
    ("Test framework", "Reproducible positive and negative tests with independent expected results."),
]

CASES = [
    ("H0-01", "Read-only inspection", "Block network access and mount the input read-only; compare with the independent expected inventory and confirm unchanged source bytes."),
    ("H0-02", "Refusal and reporting", "Exercise digest mismatch, missing required data, incompatible schema, conflicting revisions and unknown optional values."),
    ("H0-03", "Controlled change", "Identify affected, unaffected and unresolved evidence; preserve source verdicts and block unresolved acceptance."),
    ("H0-04", "Disclosure boundaries", "Exercise permitted and denied synthetic views; denied views disclose no protected fields and log denial only at permitted visibility."),
]

SCHEDULE = [
    ("Architecture review", 1, 2, "design"),
    ("H0 detailed design", 1, 3, "design"),
    ("H0 implementation", 3, 5, "h0"),
    ("H0 verification", 5, 6, "h0"),
    ("Embedded design", 6, 7, "lab"),
    ("Zephyr experiments", 7, 9, "lab"),
    ("Physical integration", 9, 10, "lab"),
    ("Evidence integration", 10, 12, "demo"),
    ("Prototype demo", 12, 12, "demo"),
]

def timeline():
    head = '<tr><th scope="col">Work package</th>' + "".join(f'<th scope="col">{w}</th>' for w in range(1,13)) + '</tr>'
    rows = []
    for label, start, end, phase in SCHEDULE:
        cells = "".join(f'<td class="proto-active proto-{phase}" aria-label="Planned week {w}"><span aria-hidden="true">●</span></td>' if start <= w <= end else '<td aria-label="Not scheduled"></td>' for w in range(1,13))
        rows.append(f'<tr><th scope="row">{e(label)}<small>W{start}–{end}</small></th>{cells}</tr>')
    return '<div class="proto-timeline"><table><caption>Indicative relative weeks, not a calendar commitment</caption><thead>'+head+'</thead><tbody>'+"".join(rows)+'</tbody></table></div>'

def prototype(site: Site) -> str:
    h0 = [r for r in site.requirements if r["Scope"] == "H0"]
    h0_rows = []
    for r in h0:
        alloc = site.allocation_by_id[r["ID"]]
        h0_rows.append([req_list(site,r["ID"]), e(r["Requirement"]), e(r["Verification_method"]), e(alloc["Component_ID"]), e(r["Evidence"])])
    base = f"{REPO}/blob/{e(site.checkout)}/docs/"
    body = f"""<section class="arc-head"><div class="wrap"><p class="arc-index">ZARC 3.0.0 / IMPLEMENTATION PLAN</p>
<h1>First prototype</h1><p class="lead">From the active requirements to one executable engineering workflow, then a bounded embedded laboratory reference. Start small, measure the result and retain independent authority.</p>
<div class="status-row">{status_tags(site)}</div>
<p class="arc-figure-note">Proposed preparation plan · DD-001–010 identify detailed-design work products; maintainer decision: {e(site.maintainer_status)}; independent review remains separate. The H0 candidate host workflow and virtual ECU fixtures exist; no physical validation or product acceptance is demonstrated.</p></div></section>
<div class="wrap"><nav class="arc-subnav" aria-label="Prototype plan sections">
<a href="#position">SDLC position</a><a href="#h0">H0 workflow</a><a href="#lab">Embedded lab</a><a href="#hardware">Hardware candidates</a><a href="#repository">Repository layout</a><a href="#deliverables">Detailed design</a><a href="#schedule">Schedule</a><a href="#next">Next decision</a></nav></div>"""
    steps = [
        ("Concept and feasibility", "Initial assessment completed; limited repository/tool experiments only."),
        # The terminology revision belongs to the SRS edition axis, not to the
        # zarc-engineering product release; the two numbers differ by design.
        ("System requirements", f"{srs_edition()} terminology revision {site.requirements_status}. Product acceptance {site.approval['decision']['acceptance_evidence']}."),
        ("System architecture", f"Maintainer decision: {site.maintainer_status}; independent review pending."),
        ("Software architecture", f"Maintainer decision: {site.maintainer_status}; independent review pending."),
        ("Detailed design", f"DD-001–010 are available; maintainer decision: {site.maintainer_status}; independent review pending."),
        ("Prototype", "H0 candidate implemented and tested with synthetic inputs; physical laboratory work has not started."),
        ("Software/hardware integration", "Virtual integration tests have run; physical hardware integration has not started."),
        ("System verification", "H0 synthetic tests pass; requirement acceptance is NOT RUN."),
        ("Independent validation", "Not started."),
    ]
    body += section("Where we are in the SDLC", '<ol class="proto-steps">'+"".join(f'<li class="{"proto-current" if i==4 else ""}"><span class="arc-index">{i+1:02}</span><div><strong>{e(t)}</strong><p>{e(s)}</p></div></li>' for i,(t,s) in enumerate(steps))+'</ol><p class="note">Independent architecture review is outstanding. Review findings and any blocking change requests must be dispositioned before the applicable implementation or laboratory gate. See <a href="roadmap.html#readiness">readiness criteria</a>.</p>',anchor="position",kicker="01 / readiness")
    roadmap = frame("Two prototype increments; later integration is conditional",chain([
        ("Phase A · H0", "Existing workstation · local read-only synthetic input check"),
        ("Phase B · LAB", "Single MCU · native Zephyr · benign I/O and evidence"),
        ("Later selected profiles", "Virtual execution, attributed telemetry and vehicle visualization"),
    ]), "Proposed path; H1 independent handoff and D/P/PORT/R obligations retain their separate gates. H0 does not require embedded hardware.")
    workflow = frame("Local H0 engineering workflow",chain([
        ("Synthetic supplier workspace", "Authorized fixture, source and schema identity"),
        ("Read-only adapter", "Extract scoped facts; no source writes"),
        ("Semantic validation", "Identity, provenance, compatibility and conflicts"),
        ("Impact analysis", "Affected, unaffected, unresolved evidence"),
        ("Exchange package", "Scoped records and digests"),
        ("Offline verification", "Check integrity and scope"),
        ("Engineering report", "Findings, limitations and traceability"),
    ],vertical=True),"No hosted account or network dependency during inspection. A local verifier is not an independent H1 recipient.")
    body += section("Phase A — local engineering prototype",roadmap+workflow+
        '<p>H0 candidate implementation: Python, versioned JSON schemas and a CLI; pin the actual host, schema format, versions and dependencies during detailed design. Existing verification tooling is not product implementation.</p>'+
        table(["Module","Proposed responsibility"],[[e(a),e(b)] for a,b in MODULES],caption="Initial module decomposition; subject to design review")+
        table(["Case","Focus","Expected outcome"],[[e(x) for x in row] for row in CASES],caption="Four starting acceptance cases; synthetic candidate results do not constitute acceptance")+
        f'<h3>All {len(h0)} H0 requirements</h3><p>Selection and applicability are decided in the configuration, including conditional requirements. Map the applicable clauses and all obligations, not only the four cases. <a href="requirements.html?scope=H0">Open H0 explorer</a>.</p>'+
        table(["Requirement","Normative statement","Method","Draft component","Evidence"],h0_rows,caption="Generated from the active register and draft allocations")+
        f'<p class="arc-source"><a href="{base}overview/development-plan.md">Controlled first delivery plan</a> · <a href="architecture-components.html">Component explorer</a> · <a href="architecture-interfaces.html">Interface explorer</a></p>',anchor="h0",kicker="02 / first implementation")
    lab = frame("Single-ECU laboratory demonstrator",node("Engineering workstation","Configuration, tests and evidence; candidate USB / UART link")+
        '<div class="arc-three-lanes">'+node("Benign sensor input","Low-voltage fixture")+node("MCU development board","Portable application · typed runtime · lifecycle/timing · native Zephyr")+node("Benign output","LED or equivalent with independent feedback")+'</div>'+
        node("Independent observation","Logic analyzer / suitable instrument; recorded configuration and uncertainty"),
        "Illustrative, low-voltage lab only. No real vehicle or safety-critical actuation.")
    experiments = [
        ("FE-004","Boot and deadline measurement","Selected target and approved workload; raw independent timing observations."),
        ("FE-005","Contract round trip and codec cost","Pinned schema and encoding; measure round-trip and resource overhead."),
        ("FE-006","Evidence and verifier","Configuration-bound observations; reproduce offline verification."),
    ]
    metrics = [
        ("ZARC-RT-010","10 ms","Initial G1-C-LAB deadline; independently observe every release and completion for 24 hours, zero observed misses; report uncertainty and separately accept response-time analysis. Not a WCET proof."),
        ("ZARC-RT-012","≥20%","Flash and RAM headroom separately, including reserved sections and allocated stacks/pools."),
        ("ZARC-RT-013","<80%","Each nominal queue's observed high-water occupancy / usable capacity; saturation tested separately."),
    ]
    body += section("Phase B — embedded automotive demonstrator",lab+
        '<p>Schedule FE-004–006 only after architecture approval and admission of the selected reference configuration. These are bounded feasibility experiments, not full LAB acceptance.</p>'+
        table(["Experiment","Objective","Required observations"],[[e(x) for x in r] for r in experiments],caption="ARC-022 planned laboratory experiments; NOT RUN")+
        '<div class="arc-metrics">'+"".join(f'<div><strong>{e(value)}</strong><span>{req_list(site,ident)} · {e(desc)}</span></div>' for ident,value,desc in metrics)+'</div><p class="note">Requirements targets, not measured performance. The final physical workload, measurement method, hardware and approval role must be recorded.</p>'+
        f'<p class="arc-source"><a href="{base}architecture/22-feasibility.md">ARC-022 feasibility</a> · <a href="architecture-software.html#execution">Execution architecture</a> · <a href="architecture-hardware.html">Hardware architecture</a></p>',anchor="lab",kicker="03 / conditional laboratory phase")
    hardware = [
        ("Zephyr-supported MCU development board","STM32 Nucleo H7 class or equivalent; candidate only.","LAB"),
        ("Logic analyzer / timing instrument","Independent timing and output measurement; validate uncertainty.","LAB"),
        ("Basic low-voltage electronics kit","Breadboard, jumper wires, sensor or potentiometer, LED, resistors and feedback.","LAB"),
        ("CAN / CAN FD adapter","Selected peer communication; not necessary for initial H0 or single-ECU boot.","Later"),
        ("Linux host / SBC","Optional host integration, telemetry and visualization (e.g. Raspberry Pi class).","Later"),
    ]
    body += section("Candidate hardware and purchasing boundary",table(["Candidate","Purpose","Scope"],[[e(x) for x in r] for r in hardware],caption="Not a selected or approved BOM")+'<p class="note">H0 requires no additional hardware beyond a supported computer. Defer purchasing until the board, toolchain, electrical constraints, measurement setup and budget are admitted. No prices or availability are asserted.</p>',anchor="hardware",kicker="04 / physical preparation")
    folders = [("docs/","Controlled documents: overview, requirements, architecture, design, interfaces, verification, validation, traceability, standards, diagrams and guides"),("src/","Product source, including the Python packages, services and runtime core"),("interfaces/","API, signal, message and schema definitions"),("simulation/","Virtual ECUs, models, simulators, adapters and scenarios"),("tests/","Unit, integration, system, regression, performance, security, SIL and HIL tests"),("config/","Configuration as required"),("examples/","Reference applications as required"),("src/engineering/tooling/","Canonical engineering utilities"),(".github/scripts/","CI provisioning scripts"),("deploy/","Deployment assets as required"),("reports/","Generated reports as required"),("website/","Website assets")]
    body += section("Target repository structure",'<div class="proto-tree"><strong class="mono">ZARC/</strong><dl>'+"".join(f'<div><dt class="mono">{e(name)}</dt><dd>{e(desc)}</dd></div>' for name,desc in folders)+f'</dl></div><p class="note">Target layout from the <a href="{base}standards/naming-conventions.md" rel="external noopener">naming conventions</a>. Adoption is incremental: create a folder only when actual artifacts exist, and keep the controlled baseline and website separate.</p>',anchor="repository",kicker="05 / implementation layout")
    body += section("Detailed design work packages",'<p>Ten proposed work products for review. Each requires a controlled identity, traceable content and a recorded disposition. No completion is implied by listing it here.</p>'+
        '<div class="arc-record-grid">'+"".join(f'<article class="arc-record" id="{ident}"><p class="arc-index">{ident} / PROPOSED</p><h3>{e(title)}</h3><p>{e(desc)}</p></article>' for ident,title,desc in DELIVERABLES)+'</div>'+
        '<h3>Readiness checklist</h3>'+bullets(["Assign an independent architecture reviewer and record the independence declaration and findings.","Keep the H0 requirement and clause allocations current; identify blocking CRs and named owners.","Pin the host, schema and test fixture and expected results, permission rules, interface details and verification specification.","Keep CI and traceability checks passing; record architecture approval and the authorized implementation start."]),anchor="deliverables",kicker="06 / immediate work")
    body += section("Indicative development schedule",timeline()+'<p class="note">An illustrative 12-week engineering scenario from the proposal, not a deadline or commitment. The H0 candidate slice exists for the synthetic scope; further H0 work and the LAB experiments require architecture approval, and H1 needs genuine independent participation and may take substantially longer. Replan whenever gates, availability or evidence dictate.</p>',anchor="schedule",kicker="07 / sequencing")
    body += section("Next action and definition of success",'<div class="card"><h3>Resolve the decisions recorded in DD-001 through DD-010</h3><p>The ten detailed-design documents are available for the recorded maintainer decision; formal independent review remains outstanding. The H0 candidate slice is implemented and passes its synthetic tests; this page does not approve the design or change that status.</p><p>Architecture review, schema language, supported host, applicable ICDs and physical lab admission remain outstanding. Record the accountable decisions before further H0 changes or laboratory work.</p></div>'+
        '<h3>What a meaningful prototype should demonstrate</h3>'+bullets(["Exchange authorized engineering artifacts without modifying the original workspace.","Detect incompatible configurations and conflicting engineering inputs.","Trace changes to affected verification evidence while preserving unresolved states.","Execute portable embedded software using native Zephyr at the admitted LAB scope.","Capture actual observations and enable independently reproducible verification.","Keep simulated and physical evidence distinguishable; recipient acceptance remains a separate decision."])+
        f'<p class="arc-source"><a href="{base}overview/development-plan.md">First delivery plan</a> · <a href="{base}architecture/27-readiness.md">ARC-027 readiness</a> · <a href="{base}architecture/24-change-requests.md">ARC-024 open decisions</a> · <a href="transparency.html">Project status</a></p>',anchor="next",kicker="08 / decision gate")
    body += section("Virtual Development Centre — Engineering Studio", '<p><a href="engineering-studio.html">Open the Engineering Studio project editor</a> for revision-bound native case selection and local project export.</p>', anchor="studio")
    return page(site,title="First prototype plan",description="Proposed ZARC 3.0.0 H0 detailed design, conditional embedded laboratory prototype, work packages and gate-driven schedule. Acceptance NOT RUN.",path="prototype.html",body=body,nav="prototype",body_class="architecture-atlas prototype-plan")
