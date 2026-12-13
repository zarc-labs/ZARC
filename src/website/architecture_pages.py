"""Architecture, decision, demonstration and transparency pages."""

from __future__ import annotations

from .data import ARCH, REPO, Site
from . import architecture_sections as atlas
from .layout import (
    badge,
    callout,
    e,
    hero,
    linkify,
    page,
    req_list,
    section,
    stat,
    status_tags,
    table,
)


def _nfr_rows():
    lines = (ARCH / "20-nfr-allocation.md").read_text(encoding="utf-8").splitlines()
    rows = []
    for line in lines:
        if not line.startswith("| NFR-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 6:
            rows.append(cells)
    return rows


def _chapters():
    chapters = []
    for path in sorted(ARCH.glob("*.md")):
        heading = path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        chapters.append((path.name, heading))
    return chapters


def _project_status(site: Site) -> str:
    decision = site.approval["decision"]
    rows = [
        ["Maintainer decision", badge(site.maintainer_status, "approved" if site.maintainer_decision_class == "FORMAL_APPROVAL" and site.maintainer_status == "APPROVED" else "neutral"), "Reviewed source snapshot; see architecture baseline record", "Owner direction in a distinct vocabulary; separate from formal signature, independent review and acceptance."],
        ["Requirements 5.0.0", badge(decision["status"], "approved" if decision["status"] == "APPROVED" else "draft"), f"{site.counts['requirements']} records, {site.counts['clauses']} clauses, approval record", ("Requirements-only revision; approved." if decision["status"] == "APPROVED" else "Formal requirements signature pending.") + " It is not product acceptance."],
        [site.architecture_baseline["architecture_baseline"], badge("DRAFT", "draft"), f"{site.counts['capabilities']} capabilities, {site.counts['components']} components, {site.counts['interfaces']} interfaces, {site.counts['views']} views, {site.counts['adrs']} ADRs", "Independent review and formal freeze remain separate from the maintainer decision."],
        ["Application implementation", badge("CANDIDATE", "draft"), "H0 host prototype, native runtime and virtual ECU fixtures", "No production release, physical validation or product acceptance."],
        ["Development verification", badge("REVISION-SPECIFIC", "draft"), f'<a href="{REPO}/blob/{site.checkout}/docs/verification/integration-status.md">Revision-bound development evidence</a> · <a href="{REPO}/commit/{site.checkout}/checks">Build revision checks</a>', "Check the linked revision for actual results; prior successful runs do not establish this build result."],
        ["Physical validation", badge("NOT RUN", "notrun"), "Physical correlation and qualification remain outstanding", "Virtual results apply to the configurations tested."],
        ["Independent acceptance", badge(decision["acceptance_evidence"], "notrun"), f"{site.counts['evidence_run']} of {site.counts['requirements']} evidence records run", "No profile, product or claim has been accepted."],
        ["Sponsors and partners", badge("NONE CONFIRMED", "neutral"), "No publication authorisation recorded", "Interest is not a confirmed contribution."],
    ]
    return table(["Area", "State", "What exists", "What it does not mean"], rows, caption="Project status and evidence sources at the build revision")


def architecture(site: Site) -> str:
    c = site.counts
    unassigned_components = sum(not row["Component_ID"].strip() for row in site.allocations)
    view_figures = []
    for view in site.views:
        view_figures.append(
            f'<figure class="view-card" id="{e(view.view_id)}">'
            f'<a class="view-frame" href="architecture/views/{e(view.svg)}" aria-label="Open {e(view.view_id)} at full size">'
            f'<img src="architecture/views/{e(view.svg)}" alt="{e(view.view_id)}: {e(view.name)} architecture view" loading="lazy" data-zoom></a>'
            f'<figcaption><strong>{e(view.view_id)} · {e(view.name)}</strong>'
            f'<span>Stakeholders {e(view.stakeholders)} · {e(view.concerns)}</span>'
            f'<span class="tiny"><a href="architecture/views/{e(view.svg)}">SVG</a> · <a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/views/{e(view.mmd)}">source</a></span>'
            f'</figcaption></figure>'
        )
    capability_rows = [
        [f'<span class="mono" id="{e(row["Capability_ID"])}">{e(row["Capability_ID"])}</span>', e(row["Name"]), f'<span class="mono">{e(row["Owner_Subsystem"])}</span>',
         atlas.component_links(site, row["Components"]), req_list(site, row["Primary_Requirements"])]
        for row in site.capabilities
    ]
    component_rows = [
        [atlas.component_links(site, row["Component_ID"]), e(row["Name"]), e(row["Subsystem"]), e(row["Type"]),
         e(row["Responsibility"]), f'<span class="mono">{e(row["Capability_IDs"])}</span>']
        for row in site.components
    ]
    interface_rows = [
        [atlas.interface_links(site, row["Interface_ID"]), e(row["Name"]), f'<span class="mono">{e(row["Provider"])}</span>',
         f'<span class="mono">{e(row["Consumer"])}</span>', e(row["Purpose"])]
        for row in site.interfaces
    ]
    nfr = _nfr_rows()
    fixed = [row for row in nfr if row[5] == "Fixed"]
    nfr_rows = [
        [f'<span class="mono">{e(row[0])}</span>', e(row[1]), req_list(site, row[2].replace("/", ";")), e(row[3]), e(row[4])]
        for row in fixed
    ]
    disposition_rows = [[e(name), str(count)] for name, count in sorted(site.disposition_counts.items())]
    chapter_rows = [[f'<span class="mono">{e(name)}</span>', e(title)] for name, title in _chapters()]
    body = hero(
        eyebrow="Architecture 5.0.0 · draft",
        title="Explore the ZARC system and software architecture.",
        lead="From offline engineering exchange to the contract-centric embedded reference: explore the automotive system, software, hardware, simulation and evidence boundaries. Every requirement has a draft allocation; process and outcome obligations need not have a component.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#architecture-explorer">Explore architecture topics</a><a class="btn ghost" href="architecture-software.html">Software stack</a><a class="btn ghost" href="#views">Controlled views</a>',
        visual="",
    )
    body += atlas.hub()
    body += section("From architecture to prototype", '<p>The H0 detailed design and local workflow exist as candidates. Laboratory acceptance depends on architecture approval and configuration-specific evidence.</p><p><a class="btn primary" href="prototype.html">Open the prototype plan</a></p>', anchor="prototype-plan", kicker="Next engineering phase")
    body += section(
        "What “draft” means",
        f"""
<div class="grid cols-3">
  {stat(c['capabilities'], 'capabilities', 'CAP-01..23')}
  {stat(c['components'], 'components', 'CMP-001..030')}
  {stat(c['interfaces'], 'interfaces', 'INT-001..028')}
</div>
{callout("warning", "No independent approval or product acceptance", f"<p>The draft allocates {c['allocated']}/{c['requirements']} requirements and records {c['clauses']} separately scoped clauses. Candidate implementation exists. Independent design review and profile acceptance remain outstanding.</p>")}
<p class="tiny muted">Recorded against commit <span class="mono">{e(site.merge_commit or 'see package')}</span>; merged in draft state{' as PR #' + e(site.merge_pr) if site.merge_pr else ''}. Merge is not approval.</p>""",
        anchor="draft",
        kicker="Status",
    )
    body += section("Architecture views", f'<div class="view-grid">{"".join(view_figures)}</div><p class="tiny muted">The Mermaid source is normative; the SVG is a rendered artifact. Views are draft and require human visual review.</p>', anchor="views", kicker=f"{c['views']} rendered views")
    body += section(
        "Cross-cutting concerns",
        f"""
<div class="grid cols-3">
  <article class="card" id="safety"><h3>Safety</h3><p>Hazard analysis, safety mechanisms and assurance evidence are allocated by the product or profile. ZARC structures exchange and traceability; it does not certify a safety function.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/12-safety.md">ARC-012</a> · <a href="requirements.html?family=SAF">SAF requirements</a></p></article>
  <article class="card" id="security"><h3>Security</h3><p>Trust boundaries, signing, authorization and threat assumptions are explicit at the exchange boundary. A verified digest is not a security certification.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/13-security.md">ARC-013</a> · <a href="requirements.html?family=SEC">SEC requirements</a></p></article>
  <article class="card" id="ai"><h3>AI boundary</h3><p>AI may propose; a deterministic policy gate decides. No AI model holds direct physical authority or grants an acceptance verdict.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/15-ai.md">ARC-015</a> · <a href="transparency.html#ai">Policy summary</a></p></article>
  <article class="card" id="vv"><h3>Verification and validation</h3><p>Each requirement reserves a verification identity, method and independence level. Simulated, HIL and physical evidence remain distinct and are never substituted silently.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/21-vv-strategy.md">ARC-021</a> · <a href="transparency.html#readiness">Readiness</a></p></article>
  <article class="card" id="twin"><h3>Simulation and twin</h3><p>A model or twin produces evidence only at its declared fidelity, with correlation and configuration identity recorded. It does not stand in for a physical result.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/14-simulation-twin.md">ARC-014</a> · <a href="demonstration.html">Conceptual walkthrough</a></p></article>
  <article class="card" id="update"><h3>Update and diagnostics</h3><p>Update and diagnostic evidence is scoped by configuration and authority. The architecture references SOVD and service interfaces; compatibility is not confirmed.</p><p class="tiny"><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/11-deployment-runtime.md">ARC-011</a> · <a href="ecosystem.html#technology">Technology evaluation</a></p></article>
</div>""",
        anchor="cross-cutting",
        kicker="Safety · security · AI · V&V",
    )
    body += section("Capabilities", table(["ID", "Capability", "Owner", "Components", "Primary requirements"], capability_rows, caption="Capability register from the draft architecture"), anchor="capabilities", kicker="What the architecture must do")
    body += section("Components", '<p><a class="btn primary" href="architecture-components.html">Open the full component explorer</a></p>' + table(["ID", "Component", "Subsystem", "Type", "Responsibility", "Capability"], component_rows, caption="Component register from the draft architecture"), anchor="components", kicker="Logical architecture")
    body += section("Interfaces", '<p><a class="btn primary" href="architecture-interfaces.html">Open the full interface explorer</a></p>' + table(["ID", "Interface", "Provider", "Consumer", "Purpose"], interface_rows, caption="Interface inventory; the ICD plan is in ARC-008"), anchor="interfaces", kicker="Contracts and interfaces")
    body += section(
        "Timing and resource budgets",
        table(["NFR", "Attribute", "Requirement", "Fixed allocation", "Measurement"], nfr_rows, caption="Only values fixed by the active requirements appear here; all other budgets are product-allocated")
        + f'<p class="tiny muted">{len(nfr) - len(fixed)} further NFRs are allocated by the product or profile and carry no invented threshold. <a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/20-nfr-allocation.md">Read ARC-020</a>.</p>',
        anchor="nfr",
        kicker="NFR allocation",
    )
    body += section(
        "Traceability result",
        f"""
<div class="stat-band">
  {stat(c['allocated'], 'of ' + str(c['requirements']) + ' allocated', 'requirements')}
  {stat(c['clauses'], 'scoped clauses', 'separate scope')}
  {stat(len(site.disposition_counts), 'disposition classes', 'component · process · document · outcome')}
</div>
{table(["Disposition", "Rows"], disposition_rows, caption="Allocation disposition classes in the draft traceability register")}
<p>The architecture generator validates the requirement allocations and clause scope records. {unassigned_components} rows have no component because they allocate to a process, document or outcome. <a href="downloads/architecture/traceability.csv">Download the register</a>.</p>""",
        anchor="traceability",
        kicker="ARC-019",
    )
    body += section("Decision records", f'<p>The draft records {c["adrs"]} accepted-in-draft decisions. Each names the primary requirements and the rejected alternatives.</p><p><a class="btn ghost" href="decisions.html">Open the decision register</a></p>', anchor="decisions", kicker="ADR-0001..0020")
    body += section("Registers and chapters", table(["File", "Title"], chapter_rows, caption="Draft architecture package at the build commit") + f'<p class="tiny muted"><a href="{REPO}/tree/{site.checkout}/docs/architecture/5.0.0">Open the package tree</a></p>', anchor="chapters", kicker="Source documents")
    body += section(
        "Downloads",
        """
<div class="link-row">
  <a class="btn ghost" href="downloads/architecture/capabilities.csv">capabilities.csv</a>
  <a class="btn ghost" href="downloads/architecture/components.csv">components.csv</a>
  <a class="btn ghost" href="downloads/architecture/interfaces.csv">interfaces.csv</a>
  <a class="btn ghost" href="downloads/architecture/traceability.csv">traceability.csv</a>
  <a class="btn ghost" href="downloads/architecture/baseline.json">baseline.json</a>
</div>""",
        anchor="registers",
        kicker="Data",
    )
    return page(
        site,
        title="Architecture",
        description="The draft ZARC 5.0.0 architecture: " + f"{site.counts['capabilities']} capabilities, {site.counts['components']} components, {site.counts['interfaces']} interfaces, {site.counts['views']} views, {site.counts['adrs']} ADRs" + ", timing budgets and machine-readable traceability. Formal independent review and freeze remain outstanding.",
        path="architecture.html",
        body=body,
        nav="architecture",
    )


def decisions(site: Site) -> str:
    rows = []
    for adr in site.adrs:
        rows.append([
            f'<span id="{e(adr.adr_id)}" class="mono">{e(adr.adr_id)}</span>',
            f'<a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/adr/{e(adr.filename)}">{e(adr.title)}</a>',
            e(adr.decision), e(adr.requirements), e(adr.rejected),
        ])
    body = hero(
        eyebrow="Decision register",
        title="Twenty decisions, recorded with their alternatives.",
        lead="Each architecture decision names the primary requirements it serves and the alternatives that were rejected. All are accepted in the draft architecture; none is approved.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#decisions">Open the register</a><a class="btn ghost" href="architecture.html">Back to architecture</a>',
        visual="",
    )
    body += section("Status", callout("warning", "Accepted in draft is still draft", "<p>The ADRs were recorded against the active requirements and merged with the draft architecture. An independent reviewer has not signed the package, and the merge is not an approval decision.</p>"), anchor="status", kicker="Claim boundary")
    body += section("ADRs", table(["ID", "Decision", "Summary", "Primary requirements", "Alternatives rejected"], rows, caption="Architecture decision records, draft architecture", cls="adr-table"), anchor="decisions", kicker="ADR-0001..0020")
    body += section(
        "How a decision can change",
        "<p>A decision is revisited through the architecture review process. A change that requires different requirement text is raised as a change request; the active requirements are not edited silently. The draft records 17 change requests proposed to the requirements owner.</p>"
        f'<p><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/24-change-requests.md">Read the change-request register</a> · <a href="transparency.html#risks">Risks</a></p>',
        anchor="change",
        kicker="Change control",
    )
    return page(
        site,
        title="Decision register",
        description=f"The {site.counts['adrs']} draft ZARC architecture decision records, with primary requirements, rejected alternatives and the explicit statement that merge is not approval.",
        path="decisions.html",
        body=body,
        nav="architecture",
    )


DEMO_STEPS = [
    ("01", "Keep the native tool", "The supplier exports from its existing authoring or test tool. The source stays read-only; permissions and identity are recorded separately from the facts.", ["ZARC-ENG-001", "ZARC-ENG-002"], "No supplier-tool adapter is admitted; H0 uses a synthetic read-only adapter."),
    ("02", "Map facts with provenance", "An adapter maps the export to exchange records, preserving units, authorship, revision and the exact source identity.", ["ZARC-ENG-010", "ZARC-ENG-020"], "H0 maps synthetic facts; the general adapter toolkit remains a draft component."),
    ("03", "Bind a scoped package", "The package carries identity, scope, content digests, decisions and the exit record. It does not carry authority to reuse.", ["ZARC-ENG-006", "ZARC-EVD-001"], "H0 has a candidate package format and offline verifier; no independent H1 exchange is demonstrated."),
    ("04", "Verify independently", "The recipient checks schema, digests, provenance, configuration binding and replay preconditions. The verifier checks integrity; the recipient still decides acceptance.", ["ZARC-VER-001", "ZARC-EVD-002"], "H0 runs a candidate verifier; no independent recipient verdict exists."),
    ("05", "Invalidate on change", "A controlled change marks affected evidence and leaves unaffected evidence usable under a declared scope. Unresolved claims stay open.", ["ZARC-VER-021", "ZARC-EVD-002"], "H0 synthetic change analysis passes; no cross-organisation invalidation is demonstrated."),
    ("06", "Exit without loss", "The supplier removes the integration and keeps access to its own records. The recipient retains the decision record within its authority.", ["ZARC-ENG-035", "ZARC-OUT-004"], "No exit has been demonstrated."),
]


def demonstration(site: Site) -> str:
    steps = "".join(
        f'<li class="demo-step" data-demo-step><div class="demo-step-head"><span class="demo-no">{e(no)}</span><h3>{e(title)}</h3></div>'
        f'<p>{e(text)}</p><p class="tiny">{req_list(site, " ".join(reqs))}</p>'
        f'<p class="tiny muted">Reality: {e(reality)}</p></li>'
        for no, title, text, reqs, reality in DEMO_STEPS
    )
    h0_rows = [
        ["H0-01", "Inspect a permitted local fixture with the source read-only and the network blocked. Match the independent inventory and confirm unchanged source bytes.", badge("Planned", "draft")],
        ["H0-02", "Exercise digest mismatch, missing data, incompatible schema, conflicting revisions and an unknown optional value. Confirm refusal or reporting.", badge("Planned", "draft")],
        ["H0-03", "Apply one controlled change. Identify affected, unaffected and unresolved evidence without changing source verdicts.", badge("Planned", "draft")],
        ["H0-04", "Exercise permitted and denied synthetic views. Confirm no protected fields are disclosed and the denial is recorded.", badge("Planned", "draft")],
    ]
    diagram = """
<svg class="demo-diagram" viewBox="0 0 900 360" role="img" aria-labelledby="dd-title dd-desc">
  <title id="dd-title">Conceptual handoff lanes</title>
  <desc id="dd-desc">Three lanes: supplier tools, scoped exchange package, recipient verification. The illustration is conceptual, not a live implementation view.</desc>
  <rect class="dg-frame" x="1" y="1" width="898" height="358" rx="18"/>
  <g class="dg-lane"><rect x="30" y="70" width="220" height="190" rx="14"/><text x="140" y="104" text-anchor="middle">Supplier</text><text class="dg-small" x="140" y="128" text-anchor="middle">native tool · licence</text><text class="dg-small" x="140" y="146" text-anchor="middle">read-only export</text></g>
  <g class="dg-lane dg-packet"><rect x="340" y="45" width="220" height="240" rx="14"/><text x="450" y="80" text-anchor="middle">Exchange package</text><text class="dg-small" x="450" y="106" text-anchor="middle">identity · scope</text><text class="dg-small" x="450" y="124" text-anchor="middle">digests · provenance</text><text class="dg-small" x="450" y="142" text-anchor="middle">decisions · exit</text></g>
  <g class="dg-lane"><rect x="650" y="70" width="220" height="190" rx="14"/><text x="760" y="104" text-anchor="middle">Recipient</text><text class="dg-small" x="760" y="128" text-anchor="middle">independent verification</text><text class="dg-small" x="760" y="146" text-anchor="middle">own acceptance decision</text></g>
  <path class="dg-arrow" d="M250 165 H340" marker-end="url(#darrow)"/>
  <path class="dg-arrow" d="M560 165 H650" marker-end="url(#darrow)"/>
  <g class="dg-note"><rect x="30" y="292" width="840" height="42" rx="9"/><text x="450" y="318" text-anchor="middle">Conceptual only · no live hardware, telemetry, test result or acceptance evidence</text></g>
  <defs><marker id="darrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z"/></marker></defs>
</svg>"""
    body = hero(
        eyebrow="Conceptual demonstration",
        title="A handoff you can follow—step by step, with the gaps shown.",
        lead="This walkthrough illustrates the intended H0/H1 exchange. It is not a running product, not a test result and not evidence. Every step names the requirement it would exercise and what is still missing.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#walkthrough">Walk the exchange</a><a class="btn ghost" href="requirements.html?scope=H0">Read the H0 requirements</a>',
        visual="",
    )
    body += section("Read the label first", callout("warning", "Illustration, not implementation", "<p>No telemetry is live. No live test is shown here. No hardware is connected. The architecture is draft and candidate implementation exists separately from this illustration. This page demonstrates intent so that reviewers can challenge it early.</p>"), anchor="label", kicker="Claim boundary")
    body += section("Three lanes, one boundary", f'<figure class="figure">{diagram}<figcaption>Conceptual H0/H1 exchange. The package carries evidence and decisions, not authority to reuse.</figcaption></figure>', anchor="lanes", kicker="Model")
    body += f"""
<section class="wrap section" id="walkthrough">
  <p class="kicker">Walkthrough</p>
  <h2>Six steps</h2>
  <div class="demo" data-demo>
    <div class="demo-controls"><button class="btn small" type="button" data-demo-prev>Previous</button>
    <button class="btn small primary" type="button" data-demo-next>Next step</button>
    <p class="tiny muted" data-demo-status aria-live="polite">All six steps are shown; use the buttons to highlight one.</p></div>
    <ol class="demo-steps">{steps}</ol>
  </div>
</section>"""
    body += section(
        "Scenarios the design must eventually support",
        """
<div class="grid cols-3">
  <div class="card"><h3>Provider substitution</h3><p>Replace a provider under an unchanged contract. The recipient re-verifies only the declared scope and records what remains valid.</p><p class="tiny muted">Conceptual · <a href="requirements.html?q=ZARC-R3-AD-03">ZARC-R3-AD-03</a></p></div>
  <div class="card"><h3>Configuration change</h3><p>Change one variant or supplier input. Affected, unaffected and unresolved evidence is identified without inventing a new verdict.</p><p class="tiny muted">Conceptual · <a href="requirements.html?family=PRF">PRF requirements</a></p></div>
  <div class="card"><h3>vECU to HIL to vehicle</h3><p>Carry evidence across simulation, HIL and physical targets while keeping each fidelity label and correlation result distinct.</p><p class="tiny muted">Conceptual · <a href="requirements.html?family=VER">VER requirements</a></p></div>
  <div class="card"><h3>Lab and in-vehicle buses</h3><p>Bind contracts to CAN FD or Automotive Ethernet transports with timestamps, capture identity and deterministic boundaries recorded.</p><p class="tiny muted">Conceptual · <a href="requirements.html?family=NET">NET requirements</a></p></div>
  <div class="card"><h3>Simulation and twin</h3><p>Use a model or twin at its declared fidelity. Correlation and configuration identity are evidence attributes, not assumptions.</p><p class="tiny muted">Conceptual · <a href="architecture.html#twin">ARC-014</a></p></div>
  <div class="card"><h3>Advisory AI</h3><p>An AI proposal is logged and checked by a deterministic policy gate. It cannot act on a physical resource or accept evidence.</p><p class="tiny muted">Conceptual · <a href="transparency.html#ai">AI policy</a></p></div>
</div>""",
        anchor="scenarios",
        kicker="Target scenarios; partial candidate demonstrations",
    )
    body += section(
        "What a real H0 acceptance run would require",
        table(["Case", "Planned acceptance", "State"], [[e(a), e(b), c] for a, b, c in h0_rows], caption="H0 acceptance criteria from the development plan; synthetic development evidence exists separately; no acceptance verdict")
        + f'<p><a href="{REPO}/blob/{site.checkout}/docs/overview/development-plan.md">Read the H0 development plan</a> · <a href="{REPO}/blob/{site.checkout}/docs/verification/local-engineering/README.md">H0 verification record</a> · <a href="transparency.html">Check the project status</a></p>',
        anchor="h0",
        kicker="Acceptance not run",
    )
    body += section(
        "What is deliberately absent",
        """
<div class="grid cols-3">
  <div class="card"><h3>No live telemetry</h3><p>The walkthrough illustrates a handoff. The laboratory explorer animates conceptual data flow.</p></div>
  <div class="card"><h3>No acceptance verdict</h3><p>Scoped development tests exist separately; acceptance cases are plans, not independent verdicts.</p></div>
  <div class="card"><h3>No hardware claim</h3><p>No board, bus, ECU or lab configuration is admitted.</p></div>
</div>""",
        anchor="absent",
        kicker="Non-claims",
    )
    return page(
        site,
        title="Conceptual demonstration",
        description="A labelled conceptual walkthrough of a ZARC supplier-to-recipient evidence handoff. This illustration is not live telemetry, a test result or acceptance evidence.",
        path="demonstration.html",
        body=body,
        nav="start",
    )


def transparency(site: Site) -> str:
    risk_rows = []
    for risk in site.risks:
        severity = "critical" if risk.probability == "H" and risk.impact == "H" else "high" if "H" in (risk.probability, risk.impact) else "medium"
        risk_rows.append([
            f'<span id="{e(risk.risk_id)}" class="mono">{e(risk.risk_id)}</span>',
            e(risk.title), badge(f"{risk.probability}/{risk.impact}", "notrun" if severity == "critical" else "draft"),
            e(risk.mitigation), e(risk.owner), linkify(site, risk.anchor),
        ])
    readiness_rows = []
    for row in site.readiness:
        state = row.get("State", "")
        kind = "approved" if state.startswith("Ready") and "Not" not in state else "draft"
        readiness_rows.append([e(row.get("Area", "")), badge(state, kind), e(row.get("Notes", ""))])
    freeze_rows = []
    for row in site.freeze:
        status = row["status"].replace("**", "")
        kind = "notrun" if "Not met" in status else "approved" if status.startswith("Met") else "draft"
        freeze_rows.append([e(row["id"]), e(row["criterion"]), badge(status, kind)])
    local_commands = """python docs/verify_requirements_5.py
python src/engineering/tooling/architecture/gen_architecture_traceability.py --check
python src/engineering/tooling/architecture/verify_architecture.py
python src/engineering/tooling/publication/check_terminology.py --enforce
python src/engineering/tooling/publication/build_requirements_site.py --output build/requirements-site
python src/engineering/tooling/publication/verify_site.py build/requirements-site"""
    body = hero(
        eyebrow="Engineering transparency",
        title="A record of what exists, what is draft and what has not run.",
        lead="ZARC distinguishes an internal document approval from a product acceptance decision. This page records the difference, the current risks and the evidence that does not exist.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#ledger">Read the project status</a><a class="btn ghost" href="#risks">Risks</a><a class="btn ghost" href="qa.html">Site QA</a>',
        visual="",
    )
    body += section("Project status", _project_status(site) + f'<p class="tiny muted">Approval record: <span class="mono">{e(site.approval["decision"]["approved_at"] or "Not recorded")}</span> · signer <span class="mono">{e(site.approval["decision"]["signer"] or "Not recorded")}</span> · scope: {e(site.approval["decision"]["approval_scope"])}</p>', anchor="ledger", kicker="What is true today")
    body += section(
        "Requirements approval and product acceptance",
        f"""
<div class="grid cols-2">
  <div class="card"><h3>Current requirements status</h3><ul class="checklist">
    <li>The active revision contains {site.counts["requirements"]} requirements and {site.counts["clauses"]} clauses. The revision is {site.requirements_status}. The previous signed tag is historical.</li>
    <li>The controlled files and publications are bound by digest</li>
    <li>A change requires a recorded change request and a new baseline</li>
    <li>The scope is explicitly requirements-only</li>
  </ul></div>
  <div class="card"><h3>What it does not mean</h3><ul class="crosslist">
    <li>No product, runtime, board or profile is accepted</li>
    <li>Candidate development tests cover declared scopes. Independent acceptance remains {e(site.approval["decision"]["acceptance_evidence"])}.</li>
    <li>No certification, conformity or market approval exists</li>
    <li>No sponsor, partner or customer endorsement is recorded for publication</li>
  </ul></div>
</div>""",
        anchor="approval",
        kicker="The central distinction",
    )
    body += section("Architecture readiness", table(["Area", "State", "Notes"], readiness_rows, caption="Readiness summary from ARC-027") if readiness_rows else "<p class=\"muted\">Readiness summary unavailable.</p>", anchor="readiness", kicker="ARC-027")
    body += section("Freeze criteria", table(["#", "Criterion", "Status"], freeze_rows, caption="Draft architecture freeze criteria; F14 independent review is not met") if freeze_rows else "<p class=\"muted\">Freeze table unavailable.</p>", anchor="freeze", kicker="F1–F15")
    body += section(
        "Risk register",
        table(["ID", "Risk", "P/I", "Mitigation", "Owner", "Anchor"], risk_rows, caption="Risk register from the draft architecture", cls="risk-table")
        + '<p class="tiny muted">Probability and impact are qualitative classes, not a numeric score. Closure requires evidence, not elapsed time.</p>',
        anchor="risks",
        kicker=f"{site.counts['risks']} draft risks",
    )
    body += section(
        "AI-assisted engineering policy",
        f"""
<div class="grid cols-2">
  <div class="card"><h3>Permitted with controls</h3><ul class="checklist">
    <li>AI may propose, rank, flag or estimate; it has no direct physical authority</li>
    <li>Model identity, inputs, confidence, validity and lineage are recorded</li>
    <li>AI-generated artifacts carry the same traceability and review as human work</li>
    <li>AI cannot grant an engineering acceptance verdict</li>
    <li>External tools need allocated data and confidentiality rules first</li>
  </ul></div>
  <div class="card"><h3>This portal</h3><p>Every count and list is generated from the controlled registers. Narrative pages were prepared with AI assistance under the same claim discipline; they are subject to repository review and do not claim independent acceptance.</p>
  <p><a href="participate.html#ai">Read the policy summary</a> · <a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/15-ai.md">ARC-015</a></p></div>
</div>""",
        anchor="ai",
        kicker="ARC-015",
    )
    body += section(
        "Automation and manual checks",
        f"""
<div class="grid cols-2">
  <div><p>No tracked workflow runs these commands, builds this portal or deploys it. They are maintainer commands against a clean checkout of the exact commit. The tracked workflows include smoke and native C/C++ PR checks, the Renode virtual prototype and the virtual target boot.</p>
  <pre><code>{e(local_commands)}</code></pre>
  <p class="tiny muted">A manual run is evidence only for the commit it ran against, and only where its output was retained. Nothing here establishes product acceptance.</p></div>
  <div class="card"><h3>Tracked workflows</h3>
    <p><a href="{REPO}/actions/workflows/smoke-test.yml" rel="external noopener">Smoke test</a></p>
    <p><a href="{REPO}/actions/workflows/verify-renode.yml" rel="external noopener">Verify Renode virtual prototype</a></p>
    <p><a href="{REPO}/actions/workflows/verify-vhl-target-boot.yml" rel="external noopener">Verify virtual target boot</a></p>
    <p class="tiny muted">Build commit <span class="mono">{e(site.checkout[:12])}</span> · requirements tag <span class="mono">{e(site.tag_commit[:12])}</span></p>
  </div>
</div>""",
        anchor="ci",
        kicker="Automation",
    )
    body += section(
        "Known limitations",
        """
<ul class="crosslist">
  <li>Candidate application source and runtime exist; no approved physical hardware or laboratory configuration</li>
  <li>Development verification results apply to the exact tested revision and configuration; physical correlation and independent acceptance remain open</li>
  <li>No independent human review of the architecture package</li>
  <li>No accepted profile, deployment, portfolio outcome or formal recognition</li>
  <li>No confirmed sponsor, partner, pilot, customer or production user is recorded for publication</li>
  <li>No measured cost, saving, return or market share</li>
</ul>""",
        anchor="limits",
        kicker="What is missing",
    )
    return page(
        site,
        title="Transparency",
        description=f"ZARC requirements are {site.requirements_status}. Review the draft architecture, candidate implementation, development tests, physical validation and independent acceptance status.",
        path="transparency.html",
        body=body,
        nav="transparency",
    )
