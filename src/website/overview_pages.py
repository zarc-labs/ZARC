"""Page renderers. The controlled registers supply every published count."""

from __future__ import annotations

import re

from .data import (
    GATES,
    REPO,
    SCOPES,
    SOURCES,
    TAG,
    Site,
    srs_edition,
)
from .layout import badge, breadcrumb, callout, e, hero, page, req_list, section, stat, status_tags, table


def _name(site: Site, need_id: str) -> str:
    return site.need_by_id.get(need_id, {}).get("Need", need_id)


def _need_links(site: Site, text: str) -> str:
    ids = [part.strip() for part in re.split(r"[;,]", text or "") if part.strip()]
    return " · ".join(
        f'<a href="needs.html#{e(need_id)}">{e(need_id)} {e(_name(site, need_id))}</a>'
        for need_id in ids
    )


def _scope_badge(scope: str) -> str:
    labels = {"H0": "H0", "H1": "H1", "D": "D", "LAB": "LAB", "P": "P", "PORT": "PORT", "R": "R"}
    return badge(labels.get(scope, scope), "scope")


def _journey(site: Site, current: str) -> str:
    steps = [
        ("needs", "Stakeholder needs", f"{site.counts['needs']} recorded needs"),
        ("requirements", "Requirements", f"{site.counts['requirements']} · {site.approval['decision']['status'].lower()}"),
        ("architecture", "Architecture", "draft 3.0.0-draft.1"),
        ("design", "Detailed design", "draft"),
        ("implementation", "Implementation", "candidate"),
        ("verification", "Development verification", "revision-specific results"),
        ("acceptance", "Independent acceptance", site.approval["decision"]["acceptance_evidence"]),
        ("pilots", "Pilots", "none"),
        ("ecosystem", "Ecosystem adoption", "none"),
    ]
    items = []
    for key, label, note in steps:
        state = "is-current" if key == current else "is-future" if steps.index((key, label, note)) > [s[0] for s in steps].index(current) else "is-done"
        marker = '<span class="journey-flag">You are here</span>' if key == current else ""
        items.append(
            f'<li class="journey-step {state}"><span class="journey-dot" aria-hidden="true"></span>'
            f'<span class="journey-label">{e(label)}</span>'
            f'<span class="journey-note">{e(note)}</span>{marker}</li>'
        )
    return f'<ol class="journey">{"".join(items)}</ol>'


def _audience_label(href: str) -> str:
    path, _, fragment = href.partition("#")
    if path.startswith("requirements.html?"):
        parameter, _, value = path.partition("?")[2].partition("=")
        return f"{value} {'scope' if parameter == 'scope' else 'requirements'}"
    name = path.removesuffix(".html")
    label = "Home" if name == "index" else name.replace("-", " ").title()
    fragment_label = {"ai": "AI", "nfr": "NFR", "vv": "V&V"}.get(fragment, fragment).replace("-", " ")
    return f"{label} · {fragment_label}" if fragment else label


def _audience_cards() -> str:
    audiences = [
        ("General public", "What ZARC is, why it exists, and what is not claimed.", ["index.html#position", "industry.html", "transparency.html"]),
        ("Students", "Learn the architecture principles, contract model and evidence lifecycle.", ["architecture.html", "glossary.html", "decisions.html"]),
        ("Software engineers", "Contracts, interfaces, runtime boundaries and decision records.", ["architecture.html#interfaces", "decisions.html", "requirements.html?family=CON"]),
        ("Hardware engineers", "Targets, timing budgets, platform profiles and lab boundaries.", ["architecture.html#nfr", "requirements.html?family=RT", "requirements.html?family=PL"]),
        ("Automotive OEMs", "Integration value, evidence independence and exit.", ["industry.html#supplier-interoperability", "roadmap.html", "transparency.html"]),
        ("Tier-1 and Tier-2 suppliers", "Read-only adapters, native tools and scoped handoff.", ["start.html", "requirements.html?scope=H0", "partners.html"]),
        ("Executives", "Scope, gates, risks and the difference between approval and acceptance.", ["roadmap.html", "transparency.html", "commercial.html"]),
        ("Sponsors", "Contribution routes and publication rules.", ["partners.html", "roadmap.html", "transparency.html"]),
        ("Investors and funders", "Feasibility, hypotheses, falsifiers and measured outcomes.", ["commercial.html", "roadmap.html", "transparency.html#risks"]),
        ("Researchers", "Evidence model, reproducibility, verification strategy and sources.", ["architecture.html#vv", "industry.html#sources", "glossary.html"]),
        ("Safety and security specialists", "Allocated mechanisms, assumptions and explicit non-claims.", ["architecture.html#safety", "decisions.html", "transparency.html#risks"]),
        ("Open-source contributors", "Governance, licensing, checks and the change process.", ["participate.html", "documentation.html", "requirements.html?family=GOV"]),
        ("Government and regulators", "Standards alignment, traceability and claim discipline.", ["industry.html", "roadmap.html#recognition", "transparency.html"]),
    ]
    cards = []
    for name, text, links in audiences:
        anchors = "".join(f'<a href="{href}">{e(_audience_label(href))}</a>' for href in links)
        cards.append(
            f'<article class="card role-card"><h3>{e(name)}</h3><p>{e(text)}</p>'
            f'<div class="link-row">{anchors}</div></article>'
        )
    return f'<div class="grid cols-3">{"".join(cards)}</div>'


def home(site: Site) -> str:
    """An automotive-first overview; the engineering portal remains the authority."""
    from .overview import automotive_home

    return automotive_home(site)


def start(site: Site) -> str:
    body = hero(
        eyebrow="Start here",
        title="Pick the path that matches your question.",
        lead="Every path begins with what is actually approved, what is still draft, and what has not been run. Nothing on this site asks you to accept a claim without evidence.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="transparency.html">Read the project status first</a><a class="btn ghost" href="#roles">Browse roles</a>',
        visual="",
    )
    body += section(
        "One rule for every audience",
        callout(
            "warning",
            "Status before story",
            f"<p>The current requirements revision is {site.requirements_status}. The architecture is a draft. Candidate implementation and development verification exist. Product acceptance is <strong>NOT RUN</strong>. This portal never upgrades a plan into a result.</p>",
        ),
        anchor="rule",
        kicker="Orientation",
    )
    body += section("Role-based paths", _audience_cards(), anchor="roles", kicker="13 perspectives")
    body += section(
        "Common next steps",
        """
<div class="grid cols-3">
  <a class="card card-link" href="requirements.html"><h3>Search the register</h3><p>Filter by scope, profile, family or need. Open any record for its verification and allocation.</p></a>
  <a class="card card-link" href="architecture.html"><h3>Read the draft architecture</h3><p>Start with the context view, then use the component and interface registers.</p></a>
  <a class="card card-link" href="transparency.html"><h3>Check what is not claimed</h3><p>Risks, readiness gates, limitations and the approval-versus-acceptance distinction.</p></a>
</div>""",
        anchor="next",
        kicker="Next",
    )
    return page(
        site,
        title="Start by role",
        description="Audience-specific paths into the ZARC requirements, draft architecture, transparency ledger and participation process.",
        path="start.html",
        body=body,
        nav="start",
    )


CHALLENGES = [
    {
        "id": "software-complexity",
        "title": "Software complexity and integration effort",
        "body": "Vehicles integrate more software across more compute nodes and organisations. Integration defects and late discovery dominate effort when interfaces are implicit and configuration identity is not shared.",
        "needs": "N03;N06;N07",
        "queries": ["ZARC-ENG", "ZARC-CON", "ZARC-PL"],
        "sources": ["VDA25", "SDV", "SPICE"],
    },
    {
        "id": "tool-fragmentation",
        "title": "Fragmented engineering tools and trace loss",
        "body": "Authoring, calibration, diagnostics and verification tools hold different models of the same fact. Exporting between them loses units, revision identity, permissions and the link to a decision.",
        "needs": "N11;N44;N38",
        "queries": ["ZARC-ENG", "ZARC-TEC", "ZARC-DX"],
        "sources": ["SPICE", "VDA25", "ASAM"],
    },
    {
        "id": "hardware-coupling",
        "title": "Hardware coupling and silicon migration",
        "body": "Software tied to a specific kernel, board or vendor API forces re-integration when silicon or suppliers change. Portability requires an explicit boundary and measured resource budgets.",
        "needs": "N02;N18;N27",
        "queries": ["ZARC-PL", "ZARC-RT", "ZARC-HOST"],
        "sources": ["SDV", "SOAFEE"],
    },
    {
        "id": "repeated-validation",
        "title": "Repeated validation and assurance cost",
        "body": "Recipients repeat verification because an author's result cannot be bound to the exact configuration, method and evidence identity. The cost is paid again for every programme and change.",
        "needs": "N09;N20;N49",
        "queries": ["ZARC-VER", "ZARC-EVD", "ZARC-ASR"],
        "sources": ["UNECE21", "ISO26262", "ISO21434"],
    },
    {
        "id": "supplier-interoperability",
        "title": "Supplier interoperability and substitution",
        "body": "Supplier handoffs depend on bilateral formats and tacit knowledge. Substitution becomes expensive because IP boundaries, licences, responsibilities and evidence applicability are not explicit.",
        "needs": "N29;N30;N37",
        "queries": ["ZARC-SUP", "ZARC-ENG", "ZARC-OUT"],
        "sources": ["COVESA", "AUTOSAR", "SOVD"],
    },
    {
        "id": "vendor-lock-in",
        "title": "Vendor lock-in and switching cost",
        "body": "Proprietary interfaces and programme-specific integrations make providers expensive to replace. Even where tools are licensed, engineering work and its evidence do not transfer to a new supplier or platform.",
        "needs": "N32;N44;N29",
        "queries": ["ZARC-R3-AD-03", "ZARC-SUP-016", "ZARC-R3-EC-01"],
        "sources": ["EC", "VDA25", "SOAFEE"],
    },
    {
        "id": "evidence-portability",
        "title": "Evidence portability and independent acceptance",
        "body": "Evidence often travels as a report without machine-checkable provenance, scope or replay conditions. A recipient cannot separate what was observed from what the author concluded.",
        "needs": "N39;N43;N49",
        "queries": ["ZARC-EVD", "ZARC-VER", "ZARC-GOV"],
        "sources": ["UNECE21", "ISO21434", "SPICE"],
    },
    {
        "id": "variant-explosion",
        "title": "Variant explosion and configuration drift",
        "body": "Customer variants, feature combinations and regional configurations multiply the validation matrix. Forks hide differences and make change impact unaffordable.",
        "needs": "N05;N10;N53",
        "queries": ["ZARC-PRF", "ZARC-PL", "ZARC-ADOPT"],
        "sources": ["AUTOSAR", "VDA25"],
    },
    {
        "id": "safety-cost",
        "title": "Safety assurance and change impact",
        "body": "Functional-safety work is sensitive to item definition, freedom from interference and the validity of prior evidence after a change. Ambiguous boundaries make every change expensive.",
        "needs": "N20;N52",
        "queries": ["ZARC-SAF", "ZARC-ASR", "ZARC-RT"],
        "sources": ["ISO26262", "UNECE"],
    },
    {
        "id": "security-updates",
        "title": "Cybersecurity, updates and recovery",
        "body": "Type approval now expects managed cybersecurity and software-update processes. Identity, update integrity and recovery must be demonstrable across the lifecycle.",
        "needs": "N19;N21;N24",
        "queries": ["ZARC-SEC", "ZARC-ASR", "ZARC-TEC"],
        "sources": ["UNECE21", "ISO21434"],
    },
    {
        "id": "lifecycle-obsolescence",
        "title": "Long lifecycles and obsolescence",
        "body": "Vehicle programmes outlive tool vendors, silicon revisions and open-source releases. Without an exit path and maintained provenance, engineering records become unreadable or unusable.",
        "needs": "N22;N48;N33",
        "queries": ["ZARC-GOV", "ZARC-SUP", "ZARC-ADOPT"],
        "sources": ["SDV", "SCORE", "SOAFEE"],
    },
    {
        "id": "ai-governance",
        "title": "AI governance and engineering provenance",
        "body": "AI can assist engineering, but unaudited model output cannot grant an acceptance verdict or hold direct physical authority. Data rights, model identity and review must be explicit.",
        "needs": "N31;N46;N52",
        "queries": ["ZARC-ADP", "ZARC-ADOPT", "ZARC-ENG"],
        "sources": ["AIACT", "ISO26262"],
    },
    {
        "id": "regional-regulation",
        "title": "Regional regulatory differences",
        "body": "Safety, cybersecurity, AI and software-update expectations differ by market. A neutral evidence model must map to local obligations without pretending that one approval covers all regions.",
        "needs": "N34;N35",
        "queries": ["ZARC-STD", "ZARC-GOV", "ZARC-R3"],
        "sources": ["UNECE", "EC", "JAMA", "MIIT", "NHTSA"],
    },
    {
        "id": "cost-time",
        "title": "Cost and time-to-market pressure",
        "body": "Repeated integration, variant validation and assurance work consume budgets that do not differentiate the product. The value of reuse must be measured against a matched incumbent workflow, not asserted.",
        "needs": "N01;N50;N32",
        "queries": ["ZARC-R3", "ZARC-OUT", "ZARC-ADP"],
        "sources": ["VDA25", "EC"],
    },
]


def _cite(key: str, prefix: str = "") -> str:
    return f'<a class="cite" href="{prefix}#source-{e(key)}">[{e(key)}]</a>'


def industry(site: Site) -> str:
    cards = []
    for item in CHALLENGES:
        needs = "".join(
            f'<a href="needs.html#{e(n)}">{e(n)}</a> '
            for n in item["needs"].split(";")
        )
        queries = " ".join(
            f'<a class="mono" href="requirements.html?q={e(q)}">{e(q)}*</a>' for q in item["queries"]
        )
        cites = " ".join(_cite(key) for key in item["sources"])
        cards.append(
            f'<article class="card challenge" id="{e(item["id"])}">'
            f'<h3>{e(item["title"])}</h3><p>{item["body"]}</p>'
            f'<p class="tiny muted">Stakeholder needs: {needs} · Requirements: {queries}</p>'
            f'<p class="tiny">Sources: {cites}</p></article>'
        )
    source_rows = [
        [f'<span id="source-{e(s.key)}" class="mono">{e(s.key)}</span>', e(s.publisher), f'<cite>{e(s.title)}</cite>', e(s.date),
         f'<a href="{e(s.url)}" rel="external noopener">Open source</a>', e(s.scope)]
        for s in SOURCES
    ]
    body = hero(
        eyebrow="Industry context",
        title="The gap is evidence, not another runtime.",
        lead="Public standards and open projects already address many platform problems. ZARC focuses on a narrower, persistent gap: scoped engineering evidence that a recipient can verify without trusting the author's tools or verdict.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#challenges">Read the challenges</a><a class="btn ghost" href="#sources">Inspect the sources</a>',
        visual="",
    )
    body += section(
        "How to read this page",
        callout(
            "info",
            "Sources are context; requirements are authority",
            "<p>External sources describe the industry environment. They do not endorse ZARC, and no citation establishes compatibility or compliance. The governing scope is the active 3.0.0 register. Each challenge links to the stakeholder needs and requirement families that address it.</p>",
        ),
        anchor="method",
        kicker="Method",
    )
    body += section(f"{len(CHALLENGES)} persistent challenges", f'<div class="grid cols-2">{"".join(cards)}</div>', anchor="challenges", kicker="Challenges")
    body += section(
        "Source register",
        table(["Key", "Publisher", "Title", "Date", "Link", "Used for"], source_rows, caption="Sources cited on this page; access dates are stated where the publisher gives no publication date")
        + callout(
            "warning",
            "What these sources do not mean",
            "<p>No cited organisation endorses ZARC. No citation is a conformity, certification, market-size or customer claim. Regional sources are starting points for tracking, not assertions about a specific programme.</p>",
        ),
        anchor="sources",
        kicker="Primary sources",
    )
    body += section(
        "What ZARC does with the gap",
        """
<div class="grid cols-3">
  <div class="card"><h3>Bound the first task</h3><p>H0 is a synthetic, local, read-only input check on existing hosts. It does not require vehicle control or a hosted service.</p></div>
  <div class="card"><h3>Keep authority local</h3><p>Suppliers retain native tools and licences. Recipients make their own acceptance decision. ZARC supplies the exchange, not the verdict.</p></div>
  <div class="card"><h3>Measure before claiming</h3><p>Value hypotheses have tests and falsifiers. No saving, return or market figure is published without a measured basis.</p></div>
</div>
<p><a class="btn ghost" href="evolution.html">Why the direction became 3.0.0</a> <a class="btn ghost" href="roadmap.html">See the scope ladder</a></p>""",
        anchor="response",
        kicker="Response",
    )
    return page(
        site,
        title="Industry context",
        description="Sourced automotive software challenges and the recorded ZARC needs and requirement families that respond to them. Citations are context, not endorsement or compliance.",
        path="industry.html",
        body=body,
        nav="industry",
    )


def _tech_badge(status: str) -> str:
    normalized = status.lower()
    if normalized.startswith("verified"):
        return badge("Source verified", "approved")
    if normalized.startswith("cited"):
        return badge("Cited", "cited")
    if normalized.startswith("assumption"):
        return badge("Assumption", "hypothesis")
    return badge(status or "Unclassified", "neutral")


def ecosystem(site: Site) -> str:
    grouped = []
    seen = set()
    for tech in site.technologies:
        if tech.group not in seen:
            seen.add(tech.group)
            grouped.append(tech.group)
    groups_html = []
    for group in grouped:
        cards = []
        for tech in [row for row in site.technologies if row.group == group]:
            source = (
                f'<a href="{e(tech.source)}" rel="external noopener">{e(tech.source)}</a>'
                if tech.source
                else f'<span class="muted">{e(tech.source or "no public link recorded")}</span>'
            )
            cards.append(
                f'<article class="card tech-card"><div class="card-top"><h3>{e(tech.name)}</h3>{_tech_badge(tech.status)}</div>'
                f'<p>{e(tech.role)}</p>'
                f'<dl class="facts"><div><dt>Verdict</dt><dd>{e(tech.verdict)}</dd></div>'
                f'<div><dt>Licence</dt><dd>{e(tech.licence)}</dd></div>'
                f'<div><dt>Evidence</dt><dd>{e(tech.evidence)}</dd></div>'
                f'<div><dt>Source</dt><dd>{source}</dd></div></dl></article>'
            )
        groups_html.append(f'<h3 class="group-title">{e(group)}</h3><div class="grid cols-2">{"".join(cards)}</div>')

    relation_rows = [
        ["Uses", "Zephyr as the native reference real-time core; west/CMake tooling; MIT-licensed project material."],
        ["Complements", "AUTOSAR, Eclipse SDV/S-CORE, SOAFEE and COVESA by staying at the evidence and contract boundary rather than replacing their runtime or platform scope."],
        ["Interoperates with", "CAN/CAN FD, Automotive Ethernet, SOME/IP, DDS and MQTT through selectable bindings; ASAM, FMI/FMU and diagnostic descriptions as engineering interfaces."],
        ["Intends to improve", "Traceability, scoped evidence reuse, independent verification, configuration identity and exit."],
        ["Does not replace", "Native tools, licences, operating-system platforms, vehicle safety/security authority, certification bodies or commercial verification suites."],
        ["Does not duplicate", "Another general-purpose operating system, a mandatory middleware, a hosted evidence service in H0/H1, or a certification scheme."],
    ]
    adjacent = [
        ("Eclipse SDV", "Open collaboration on software-defined vehicle building blocks. ZARC is a peer activity at the evidence boundary; no dependency or compatibility claim is made.", "SDV"),
        ("Eclipse S-CORE", "An open vehicle-core project. Relevant context for host and platform direction; ZARC does not gate the core on it.", "SCORE"),
        ("Eclipse OpenSOVD", "An open implementation of service-oriented vehicle diagnostics. A potential diagnostic interop reference, not an admitted dependency.", "SOVD"),
        ("AUTOSAR Classic", "Peer ECU standard. An interoperability target; rejected as the core implementation base in the draft architecture.", "AUTOSAR"),
        ("AUTOSAR Adaptive", "HPC service platform. An interop target for host bindings; not a required runtime.", "AUTOSAR"),
        ("Commercial engineering tools", "Connected read-only through versioned adapters. ZARC does not replace or relicense them.", "ASAM"),
    ]
    body = hero(
        eyebrow="Ecosystem position",
        title="A boundary between platforms, not a platform to replace them.",
        lead="ZARC uses established building blocks and defines what crosses the organisational boundary: typed contracts, scoped evidence and the decisions that bind them.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#relationships">See the relationship model</a><a class="btn ghost" href="#technology">Technology evaluation</a>',
        visual="",
    )
    body += section(
        "Read this before the table",
        callout(
            "warning",
            "No compatibility is confirmed",
            "<p>The architecture is a draft. “Source verified” means the licence or source was checked in the architecture phase—not that an integration works. No external platform is certified, admitted for a product, or confirmed interoperable by this site.</p>",
        ),
        anchor="status",
        kicker="Claim boundary",
    )
    body += section(
        "Relationship model",
        table(["Relationship", "Meaning in ZARC"], relation_rows, caption="ZARC's intended relationship to the surrounding ecosystem"),
        anchor="relationships",
        kicker="Uses · complements · interoperates",
    )
    body += section("Technology evaluation", "".join(groups_html), anchor="technology", kicker="Draft architecture · ARC-016")
    body += section(
        "Adjacent programmes and standards",
        f'<div class="grid cols-2">{"".join(f"""<article class="card"><h3>{e(name)}</h3><p>{e(text)}</p><p class="tiny">{_cite(src, "industry.html")}</p></article>""" for name, text, src in adjacent)}</div>',
        anchor="adjacent",
        kicker="Context",
    )
    body += section(
        "What would change this page",
        """
<div class="grid cols-2">
  <div class="card"><h3>Before a compatibility claim</h3><ul class="checklist">
    <li>An admitted version, licence review and support statement</li>
    <li>A conformance or integration result with exact configuration</li>
    <li>An independent review of the evidence</li>
    <li>A recorded decision for the claimed profile</li>
  </ul></div>
  <div class="card"><h3>Before a replacement claim</h3><p>ZARC does not intend to replace an operating system, middleware, native tool or certification route. Any future claim would need an active requirements change and evidence.</p>
  <p><a href="decisions.html">Read ADR-0002, ADR-0003 and ADR-0007</a></p></div>
</div>""",
        anchor="change",
        kicker="Evidence required",
    )
    return page(
        site,
        title="Ecosystem",
        description="How ZARC relates to AUTOSAR, Eclipse SDV, Zephyr, SOAFEE, COVESA, ASAM, simulation tools and commercial engineering tools. Draft evaluation; no compatibility confirmed.",
        path="ecosystem.html",
        body=body,
        nav="ecosystem",
    )


def evolution(site: Site) -> str:
    mapping = site.manifest.get("counts", {})
    shifts = [
        ["Another platform scope", "Vendor-neutral engineering interoperability and evidence exchange", "SRS §2.1; ZARC-ENG-*"],
        ["Feature accumulation", "Requirements-first allocation and explicit scope gates", "ZARC-R3-GV-04..07"],
        ["Implicit tool integration", "Read-only adapters, scoped packages and a documented exit", "ADR-0015; ZARC-ENG-001/035"],
        ["Author-owned verdicts", "Independently verifiable evidence and separate acceptance", "ADR-0008; ZARC-EVD-002"],
        ["One runtime assumption", "A native reference core with optional, admitted profiles", "ADR-0002; ZARC-TEC-010"],
        ["Unbounded AI authority", "Advisory proposals behind a deterministic policy gate", "ADR-0014; ZARC-ADOPT-054"],
        ["Document-only traceability", "Machine-checked allocation and impact assessment", "ADR-0001; ARC-019"],
        ["Unstated limits", "Explicit non-claims, risks and falsifiers", "ARC-023, ARC-026, ARC-027"],
    ]
    body = hero(
        eyebrow="Evolution to 3.0.0",
        title="A narrower scope, held to a stricter standard.",
        lead="The 3.0.0 direction concentrates on evidence exchange at the boundary. It keeps established platforms, removes unsupported implementation claims and separates requirements approval from product acceptance.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#shifts">See what changed</a><a class="btn ghost" href="requirements.html">Read the requirements register</a>',
        visual="",
    )
    body += section(
        "Version history",
        f"""
<ol class="timeline">
  <li><p class="kicker">requirements-v1.0.0</p><h3>{mapping.get('historical_mapping_rows', 267)} requirements</h3><p>Historical baseline. Its verifier passes at its own commit. It is not the active scope.</p></li>
  <li><p class="kicker">requirements-v1.1.0</p><h3>Maintenance baseline</h3><p>A separate historical baseline. Its verifier and realization evidence are retained at that commit, not migrated into 3.0.0.</p></li>
  <li class="is-previous"><p class="kicker">{e(site.historical_baseline)} · {e(site.tag_commit[:12])}</p><h3>{site.historical_counts['requirements']} requirements · {site.historical_counts['clauses']} clauses</h3><p>Historical signed requirements-only baseline on 4 December 2026. The active terminology revision is {site.requirements_status}. Acceptance remains NOT RUN.</p></li>
</ol>
<p class="tiny muted">The <a href="{REPO}/commit/{site.tag_commit}" rel="external noopener">signed baseline</a> is historical; the <a href="documentation.html#requirements">active register</a> is {site.requirements_status}. Historical baselines are addressed by immutable commit.</p>""",
        anchor="history",
        kicker="Baselines",
    )
    body += section(
        "What the mapping accounts for",
        f"""
<div class="stat-band">
  {stat(mapping.get('historical_mapping_rows', 267), 'historical rows', 'v1.0.0 → 3.0.0')}
  {stat(site.counts['requirements'], 'active requirements', srs_edition())}
  {stat(site.counts['needs'], 'needs', 'reviewed')}
  {stat(site.counts['activation'], 'activation conditions', 'selectable')}
</div>
<p>The mapping accounts for every v1.0.0 requirement. Two obligations consolidate into existing successors. Remaining identifiers are preserved even where statement, scope, acceptance or verification changed. Secondary successors preserve allocation links; they do not claim independent equivalence. Review marks record pending semantic disposition.</p>
<p class="tiny muted">Source: <a href="{REPO}/blob/{site.checkout}/docs/requirements/requirement-id-mapping.csv">requirement-id-mapping.csv</a> · <a href="{REPO}/issues/303" rel="external noopener">review issue #303</a></p>""",
        anchor="mapping",
        kicker="Trace history",
    )
    body += section(
        "The shifts that define 3.0.0",
        table(["From", "To", "Anchor"], [[e(a), e(b), e(c)] for a, b, c in shifts], caption="Direction changes recorded in the requirements and draft architecture"),
        anchor="shifts",
        kicker="Direction",
    )
    body += section(
        "Why ZARC does not build another operating system",
        f"""
<div class="grid cols-2">
  <div><p>An operating system is not the missing piece. Zephyr, Linux, QNX, AUTOSAR platforms and open SDV projects already serve their domains. The persistent gap is the exchange of scoped engineering evidence across organisational and tool boundaries.</p>
  <p>ZARC therefore treats the runtime as a reference implementation with explicit profiles, and concentrates normative force on contracts, evidence identity, configuration and independent verification.</p>
  <p><a href="decisions.html#ADR-0002">ADR-0002</a> records the native Zephyr decision. <a href="decisions.html#ADR-0015">ADR-0015</a> records the read-only adapter and exchange-package decision.</p></div>
  <div class="callout callout-info"><p class="callout-title">Current requirements status</p><p>The current requirements revision is {site.requirements_status}. The architecture, profile acceptance, and market claims have separate evidence and decision requirements.</p></div>
</div>""",
        anchor="not-an-os",
        kicker="Boundary",
    )
    body += section(
        "Historical material stays historical",
        table(
            ["Material", "State", "Use"],
            [
                ["requirements-v1.0.0 / v1.1.0", badge("Historical", "neutral"), "Immutable commits; own verification; not the active scope"],
                # Both rows name the requirements/architecture edition, which is the
                # SRS edition axis held by the native project version. The product
                # release of the tooling is a separate number and never a label here.
                [f"{srs_edition()} mapping", badge("Active record", "approved"), "Accounts for legacy IDs and dispositions"],
                [f"Architecture {srs_edition()}", badge("Draft", "draft"), "Design context; maintainer decision shown separately from formal freeze"],
                ["This portal", badge("Generated", "cited"), "Derived from the controlled files at the build commit"],
            ],
            caption="Active versus historical material",
        ),
        anchor="separation",
        kicker="Discipline",
    )
    return page(
        site,
        title="Evolution to 3.0.0",
        description="How the ZARC requirements evolved from the historical v1.0.0 baseline to the current 3.0.0 direction: evidence exchange, explicit boundaries and requirements-first development.",
        path="evolution.html",
        body=body,
        nav="roadmap",
    )


def roadmap(site: Site) -> str:
    scope_cards = []
    for key, (label, description) in SCOPES.items():
        count = site.scope_counts.get(key, 0)
        scope_cards.append(
            f'<article class="card scope-card"><div class="card-top">{badge(key, "scope")}<span class="mono muted">{count} req.</span></div>'
            f'<h3>{e(label)}</h3><p>{e(description)}</p></article>'
        )
    freeze_rows = []
    for row in site.freeze:
        status = row["status"]
        kind = "approved" if "Met" in status and "Not met" not in status else "notrun" if "Not met" in status else "draft"
        freeze_rows.append([e(row["id"]), e(row["criterion"]), e(row["evidence"]), badge(status.replace("**", ""), kind)])
    risk_rows = [
        [e(r.risk_id), e(r.title), badge(f"{r.probability}/{r.impact}", "notrun" if r.probability == "H" and r.impact == "H" else "draft"), e(r.owner)]
        for r in site.risks[:8]
    ]
    body = hero(
        eyebrow="Vision, mission and roadmap",
        title="A gated path from one handoff to an ecosystem.",
        lead="The vision is evidence that crosses organisational and tool boundaries without surrendering authority. The mission starts with one bounded, local input check. Progress is measured by gates and evidence, never by a promised date.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#scopes">Follow the scope ladder</a><a class="btn ghost" href="prototype.html">Prototype plan</a><a class="btn ghost" href="transparency.html">Check readiness</a>',
        visual="",
    )
    body += section(
        "Vision and mission",
        """
<div class="grid cols-2">
  <div class="card card-strong"><p class="kicker">Vision</p><h3>Evidence travels; authority stays</h3><p>Suppliers and recipients exchange verifiable engineering evidence across tools and organisations without losing provenance, permissions, applicability or the right to exit.</p></div>
  <div class="card"><p class="kicker">Mission</p><h3>Start with one local handoff</h3><p>A small supplier keeps its native tools, inspects an authorized export locally, exchanges scoped evidence with a recipient, measures the value and removes the integration without losing access to its records.</p></div>
</div>
<p class="tiny muted">Mission text is drawn from SRS §2.1. It is a requirements statement, not a claim that the workflow exists.</p>""",
        anchor="vision",
        kicker="Direction",
    )
    body += section("Seven scopes, seven decisions", f'<div class="grid cols-2">{"".join(scope_cards)}</div>', anchor="scopes", kicker="Scope ladder")
    body += section(
        "Evidence milestones G0–G5",
        table(["Gate", "Decision"], [[e(g), e(text)] for g, text in GATES], caption="Lifecycle gates from the SRS; none has been completed for a product"),
        anchor="gates",
        kicker="Gates",
    )
    body += section("Current position", _journey(site, "architecture") + f'<p class="note">The current requirements revision is {site.requirements_status}. Architecture is draft. Candidate detailed design and implementation exist. Product acceptance has not run.</p>', anchor="position", kicker="Where we are")
    body += section(
        "Readiness and freeze criteria",
        table(["#", "Criterion", "Evidence required", "Status"], freeze_rows, caption="Architecture readiness from ARC-027; merge is not approval") if freeze_rows else "<p>Readiness table unavailable.</p>",
        anchor="readiness",
        kicker="ARC-027",
    )
    body += section("Principal risks and obstacles", table(["Risk", "Description", "P/I", "Owner"], risk_rows, caption="First eight risks from the draft architecture register") + '<p><a href="transparency.html#risks">See all risks and open change requests</a></p>', anchor="obstacles", kicker="Risk")
    body += section(
        "What success would have to look like",
        """
<div class="grid cols-2">
  <div><h3>Measured outcomes</h3><ul class="checklist">
    <li>H0 cases pass with a read-only source and an independent oracle</li>
    <li>An H1 recipient records its own decision on a scoped package</li>
    <li>Evidence reuse is measured against a matched incumbent workflow</li>
    <li>Provider substitution under an unchanged contract is demonstrated</li>
    <li>An independent reviewer accepts the evidence at the claimed scope</li>
  </ul></div>
  <div><h3>Falsifiers</h3><ul class="crosslist">
    <li>No measurable advantage after equal verification obligations</li>
    <li>Measured cost exceeds the matched workflow at the agreed horizon</li>
    <li>A stakeholder group carries more work than ZARC removes</li>
    <li>Evidence cannot be reproduced or independently accepted</li>
    <li>Safety, security or AI obligations cannot be allocated credibly</li>
  </ul></div>
</div>
<p class="tiny muted">Falsifiers follow the commercial assessment in ARC-026. They are tests, not forecasts.</p>""",
        anchor="success",
        kicker="Success and failure",
    )
    body += section(
        "Recognition is a separate route",
        "<p>The R scope prepares evidence for an external assessment route. ZARC does not certify, approve or recognise anything. The route’s rules, funding and maintenance conditions are selected by the responsible organisation.</p>"
        '<p><a href="industry.html#regional-regulation">Regional context</a> · <a href="transparency.html">Project status</a></p>',
        anchor="recognition",
        kicker="Formal recognition",
    )
    return page(
        site,
        title="Roadmap",
        description="The ZARC vision, mission, scopes H0–R, gates G0–G5, readiness criteria, risks and success measures. No invented dates or completion percentages.",
        path="roadmap.html",
        body=body,
        nav="roadmap",
    )


def _search_text(site: Site, row: dict) -> str:
    needs = " ".join(_name(site, n) for n in re.split(r"[;,]", row["Stakeholder_needs"]) if n.strip())
    clauses = " ".join(c["Clause_ID"] for c in site.clauses_by_parent.get(row["ID"], []))
    allocation = site.allocation_by_id.get(row["ID"], {})
    return " ".join([
        row["ID"], row["Requirement"], row["Acceptance"], row["Profile"], row["Scope"],
        row["Verification_method"], row["Owner"], row["Stakeholder_needs"], needs, clauses,
        allocation.get("Capability_ID", ""), allocation.get("Component_ID", ""),
    ]).lower()


def _requirement_card(site: Site, row: dict) -> str:
    clauses = site.clauses_by_parent.get(row["ID"], [])
    clause_note = f'<span>{len(clauses)} clause{"s" if len(clauses) != 1 else ""}</span>' if clauses else ""
    needs = row["Stakeholder_needs"].replace(";", " · ")
    return (
        f'<article class="req-card" id="{e(row["ID"])}" data-filter-item '
        f'data-scope="{e(row["Scope"])}" data-profile="{e(row["Profile"])}" '
        f'data-family="{e(row["ID"].split("-")[1])}" '
        f'data-needs="{e(row["Stakeholder_needs"])}" data-search="{e(_search_text(site, row))}">'
        f'<header class="req-head"><a class="mono req-id" href="requirements/{e(row["ID"])}.html">{e(row["ID"])}</a>'
        f'{_scope_badge(row["Scope"])}<span class="tag tag-neutral">{e(row["ID"].split("-")[1])}</span></header>'
        f'<p class="req-text">{e(row["Requirement"])}</p>'
        f'<p class="tiny muted">Verification: <span class="mono">{e(site.trace_by_id[row["ID"]]["Verification_ID"])}</span> · {e(row["Verification_method"])}'
        f' · Needs {e(needs)}</p>'
        f'<footer class="req-foot"><a href="requirements/{e(row["ID"])}.html">Open record</a>{clause_note}'
        f'<span class="tag tag-notrun">{e(row["Evidence"])}</span></footer></article>'
    )


def requirements_index(site: Site) -> str:
    scopes = "".join(
        f'<option value="{e(key)}">{e(key)} · {e(label)} ({site.scope_counts.get(key, 0)})</option>'
        for key, (label, _) in SCOPES.items()
    )
    profiles = sorted(site.profile_counts.items(), key=lambda item: (-item[1], item[0]))
    profile_options = "".join(f'<option value="{e(name)}">{e(name)} ({count})</option>' for name, count in profiles)
    families = sorted(site.family_counts.items(), key=lambda item: (-item[1], item[0]))
    family_options = "".join(f'<option value="{e(name)}">{e(name)} ({count})</option>' for name, count in families)
    cards = "\n".join(_requirement_card(site, row) for row in site.requirements)
    body = hero(
        eyebrow="Requirements explorer",
        title=f"{site.counts['requirements']} requirements. {site.counts['evidence_run']} evidence runs.",
        lead="Search the internal requirements-only baseline, inspect scoped clauses, verification methods and stakeholder needs, then follow each record into the draft architecture allocation.",
        tags=status_tags(site),
        actions=(
            '<a class="btn primary" href="#filters">Filter the register</a>'
            f'<a class="btn ghost" href="clauses.html">Browse {site.counts["clauses"]} clauses</a>'
            f'<a class="btn ghost" href="needs.html">Map {site.counts["needs"]} needs</a>'
        ),
        visual="",
    )
    body += section(
        "How to read a record",
        f"""
<div class="grid cols-3">
  <div class="card"><h3>Controlled text</h3><p>Requirement and acceptance text come verbatim from the active register. See the approval record for its current status.</p></div>
  <div class="card"><h3>Controlled evidence</h3><p>Each row records a verification ID and method. Controlled run evidence exists for {site.counts['evidence_run']} of {site.counts['requirements']} requirements. Scoped candidate tests are linked separately where recorded.</p></div>
  <div class="card"><h3>Allocation is draft</h3><p>Capability, component and interface links come from the draft architecture package. They do not change the requirement.</p></div>
</div>""",
        anchor="read",
        kicker="Legend",
    )
    body += f"""
<section class="wrap section" id="filters">
  <h2>Search and filter</h2>
  <form class="filters" data-filter data-count-label="requirements">
    <label for="q">Search <input id="q" name="q" type="search" placeholder="ID, keyword, need, component or method" autocomplete="off"></label>
    <label for="scope">Scope <select id="scope" name="scope"><option value="">All scopes</option>{scopes}</select></label>
    <label for="profile">Profile <select id="profile" name="profile"><option value="">All profiles</option>{profile_options}</select></label>
    <label for="family">Family <select id="family" name="family"><option value="">All families</option>{family_options}</select></label>
    <label for="need">Need <input id="need" name="need" type="search" placeholder="e.g. N39" autocomplete="off"></label>
    <div class="filter-actions"><button class="btn ghost" type="reset">Reset</button></div>
  </form>
  <p id="count" class="count" aria-live="polite">{site.counts['requirements']} requirements</p>
  <div class="req-list" data-filter-list>{cards}</div>
</section>"""
    body += section(
        "Downloads and traceability",
        f"""
<div class="link-row">
  <a class="btn ghost" href="downloads/requirements.csv">requirements.csv</a>
  <a class="btn ghost" href="downloads/clauses.csv">clauses.csv</a>
  <a class="btn ghost" href="downloads/trace.csv">trace.csv</a>
  <a class="btn ghost" href="downloads/needs.csv">needs.csv</a>
  <a class="btn ghost" href="downloads/vocabulary.csv">vocabulary.csv</a>
  <a class="btn ghost" href="{REPO}/blob/{site.checkout}/docs/requirements/software-requirements.pdf" rel="external noopener">SRS (PDF)</a>
</div>
<p class="tiny muted">The signed release, approval record and manifest are on the <a href="releases.html">release page</a>.</p>""",
        anchor="downloads",
        kicker="Data",
    )
    return page(
        site,
        title="Requirements explorer",
        description="Search the active ZARC 3.0.0 requirements by scope, profile, family, need, verification method or architecture allocation. Controlled evidence states come from the active records.",
        path="requirements.html",
        body=body,
        nav="requirements",
    )


def requirement_detail(site: Site, row: dict, index: int) -> str:
    from . import architecture_sections as atlas
    allocation = site.allocation_by_id[row["ID"]]
    trace = site.trace_by_id[row["ID"]]
    clauses = site.clauses_by_parent.get(row["ID"], [])
    capability = site.capability_by_id.get(allocation["Capability_ID"], {})
    component = site.component_by_id.get(allocation["Component_ID"], {})
    needs = [
        (n, _name(site, n)) for n in re.split(r"[;,]", row["Stakeholder_needs"]) if n.strip()
    ]
    clause_html = "".join(
        f'<article class="clause"><h3><span class="mono">{e(c["Clause_ID"])}</span> {_scope_badge(c["Scope"])}</h3>'
        f'<p>{e(c["Requirement"])}</p><p><strong>Acceptance</strong> {e(c["Acceptance"])}</p></article>'
        for c in clauses
    ) or '<p class="muted">No scoped clause is attached to this record.</p>'
    need_html = "".join(
        f'<li><a class="mono" href="../needs.html#{e(need_id)}">{e(need_id)}</a> {e(name)}</li>'
        for need_id, name in needs
    ) or "<li>No stakeholder need recorded.</li>"
    family = row["ID"].split("-")[1]
    siblings = [item["ID"] for item in site.requirements if item["ID"].split("-")[1] == family]
    position = siblings.index(row["ID"])
    prev_id = siblings[position - 1] if position > 0 else ""
    next_id = siblings[position + 1] if position + 1 < len(siblings) else ""
    pager = (
        (f'<a class="btn ghost" href="{e(prev_id)}.html">← {e(prev_id)}</a>' if prev_id else "<span></span>")
        + (f'<a class="btn ghost" href="{e(next_id)}.html">{e(next_id)} →</a>' if next_id else "<span></span>")
    )
    candidate = site.candidate_links_by_id.get(row["ID"])
    candidate_html = ""
    if candidate:
        paths = [candidate["design"], *candidate["source_paths"], *candidate["test_paths"]]
        if candidate.get("workflow"):
            paths.append(candidate["workflow"])
        workflow_note = ('<p>Current workflow reference remains open; historical references are not current execution evidence.</p>'
                         if not candidate.get("workflow") else "")
        source_links = "".join(
            f'<li><a href="{REPO}/blob/{site.checkout}/{e(path)}">{e(path)}</a></li>'
            for path in dict.fromkeys(paths)
        )
        candidate_html = (
            '<h3>Scoped development references</h3>'
            f'<p>{e(candidate["scope"])}</p>'
            '<p>These links identify candidate code and tests. The controlled evidence state remains the register value shown above.</p>'
            + workflow_note + f'<ul class="link-list">{source_links}</ul>'
        )
    body = f"""
<section class="page-head">
  <div class="wrap">
    {breadcrumb("../", [("Requirements", "requirements.html")], row["ID"])}
    <p class="eyebrow">Requirement record · {e(family)} family</p>
    <h1 class="detail-title"><span class="mono">{e(row["ID"])}</span> {_scope_badge(row["Scope"])}</h1>
    <div class="status-row">{badge(row["Status"], "approved" if row["Status"] == "BASELINED" else "draft")}{badge("Evidence " + row["Evidence"], "notrun")}{badge("Architecture allocation", "draft")}</div>
    <p class="lead">{e(row["Requirement"])}</p>
  </div>
</section>
<section class="wrap section">
  <div class="detail-grid">
    <div class="detail-main">
      <h2>Requirement and acceptance</h2>
      <p class="card requirement-text">{e(row["Requirement"])}</p>
      <h3>Acceptance</h3>
      <p class="card">{e(row["Acceptance"])}</p>
      <h2 id="verification">Verification</h2>
      {table(
          ["Verification ID", "Method", "Evidence state"],
          [[f'<span class="mono">{e(trace["Verification_ID"])}</span>', e(row["Verification_method"]), badge(row["Evidence"], "notrun")]],
          caption="Stable verification identity reserved by the active register",
      )}
      <p>The method, acceptance criterion and controlled evidence state come from the active register.</p>
      {candidate_html}
      <h2 id="clauses">Scoped clauses</h2>
      {clause_html}
      <h2 id="needs">Stakeholder needs</h2>
      <ul class="link-list">{need_html}</ul>
      <h2 id="allocation">Draft architecture allocation</h2>
      <div class="grid cols-2">
        <div class="card"><h3>Capability</h3><p>{atlas.capability_links(site, allocation["Capability_ID"]).replace('href="', 'href="../')} {e(capability.get("Name", ""))}</p><p class="tiny muted">{e(capability.get("Description", ""))}</p></div>
        <div class="card"><h3>Component</h3><p>{atlas.component_links(site, allocation["Component_ID"]).replace('href="', 'href="../')} {e(component.get("Name", ""))}</p><p class="tiny muted">{e(component.get("Responsibility", ""))}</p></div>
      </div>
      {table(
          ["Attribute", "Allocated value"],
          [
              ["Subsystem", f'<span class="mono">{e(allocation["Subsystem"])}</span>'],
              ["Interfaces", atlas.interface_links(site, allocation["Interface_IDs"]).replace('href="', 'href="../')],
              ["Decision records", req_list(site, allocation["ADR_IDs"], "../")],
              ["Disposition", e(allocation["Disposition"])],
              ["Verification strategy", e(allocation["Verification_Strategy"])],
              ["Evidence plan", e(allocation["Evidence_Plan"])],
              ["Allocation note", e(allocation["Review_Note"])],
          ],
          caption="Allocation from the draft architecture; it does not modify the requirement",
      )}
      <h2 id="trace">Trace chain</h2>
      <ol class="trace-chain">
        <li><span>Need</span>{e(row["Stakeholder_needs"])}</li>
        <li><span>Requirement</span>{e(row["ID"])} <em>{e(row["Status"])}</em></li>
        <li><span>Allocation</span>{e(allocation["Component_ID"])} <em>draft</em></li>
        <li><span>Evidence</span>{e(trace["Verification_ID"])} <em>{e(row["Evidence"])}</em></li>
        <li><span>Acceptance</span>none <em>NOT RUN</em></li>
      </ol>
      {callout("warning", "What this record does not mean", "<p>The recorded requirements status applies to the requirement text. It is not a design verdict, a test result, a compliance statement or an acceptance decision. The architecture allocation remains draft.</p>")}
      <nav class="pager" aria-label="Adjacent records">{pager}</nav>
    </div>
    <aside class="detail-side">
      <div class="card"><h3>Register facts</h3>
        <dl class="facts">
          <div><dt>Scope</dt><dd>{e(row["Scope"])} · {e(SCOPES[row["Scope"]][0])}</dd></div>
          <div><dt>Gate</dt><dd>{e(row["Gate"])}</dd></div>
          <div><dt>Profile</dt><dd>{e(row["Profile"])}</dd></div>
          <div><dt>Owner</dt><dd>{e(row["Owner"])}</dd></div>
          <div><dt>Applicability</dt><dd>{e(row["Applicability"])}</dd></div>
          <div><dt>Claim scope</dt><dd>{e(row["Claim_scope"])}</dd></div>
          <div><dt>Status</dt><dd>{e(row["Status"])}</dd></div>
          <div><dt>Evidence</dt><dd>{e(row["Evidence"])}</dd></div>
        </dl>
      </div>
      <div class="card"><h3>Source files</h3>
        <p class="small"><a href="../downloads/requirements.csv">requirements.csv</a> · <a href="../downloads/trace.csv">trace.csv</a></p>
        <p class="small"><a href="{REPO}/blob/{site.checkout}/docs/requirements/requirements.csv">Register at the build commit</a></p>
        <p class="small"><a href="{REPO}/commit/{site.tag_commit}" rel="external noopener">Historical signed release {TAG}</a></p>
        <p class="small"><a href="{REPO}/blob/{site.checkout}/docs/requirements/software-requirements.pdf" rel="external noopener">SRS publication</a></p>
      </div>
      <div class="card"><h3>Nearby</h3><p class="small"><a href="../architecture.html">Architecture package</a> · <a href="../decisions.html">Decisions</a> · <a href="../glossary.html">Glossary</a></p></div>
    </aside>
  </div>
</section>"""
    return page(
        site,
        title=row["ID"],
        description=f"{row['ID']} in the active ZARC 3.0.0 requirements: {row['Requirement'][:150]}",
        path=f"requirements/{row['ID']}.html",
        body=body,
        nav="requirements",
        root="../",
    )


def needs_index(site: Site) -> str:
    cards = []
    for need in site.needs:
        ids = site.need_requirements.get(need["ID"], [])
        links = " ".join(f'<a class="mono" href="requirements/{e(rid)}.html">{e(rid)}</a>' for rid in ids[:10])
        more = f'<span class="muted"> +{len(ids) - 10} more</span>' if len(ids) > 10 else ""
        cards.append(
            f'<article class="card need-card" id="{e(need["ID"])}" data-filter-item data-search="{e((need["ID"] + " " + need["Need"] + " " + " ".join(ids)).lower())}">'
            f'<div class="card-top"><span class="mono">{e(need["ID"])}</span><span class="tag tag-neutral">{len(ids)} req.</span></div>'
            f'<h3>{e(need["Need"])}</h3><p class="tiny">{links}{more}</p></article>'
        )
    body = hero(
        eyebrow="Stakeholder needs",
        title=f"{site.counts['needs']} stakeholder needs, mapped to requirements.",
        lead="The needs are the reviewed starting point for the register. A need is not a claim that a capability exists; it identifies the problem a requirement must address.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#needs">Browse needs</a><a class="btn ghost" href="requirements.html">Open the register</a>',
        visual="",
    )
    body += f"""
<section class="wrap section" id="needs">
  <form class="filters filters-single" data-filter data-count-label="needs">
    <label for="q">Search needs <input id="q" name="q" type="search" placeholder="Need ID, wording or requirement ID" autocomplete="off"></label>
    <div class="filter-actions"><button class="btn ghost" type="reset">Reset</button></div>
  </form>
  <p id="count" class="count" aria-live="polite">{site.counts['needs']} needs</p>
  <div class="grid cols-2" data-filter-list>{"".join(cards)}</div>
</section>"""
    return page(
        site,
        title="Stakeholder needs",
        description=f"The {site.counts['needs']} reviewed stakeholder needs behind the ZARC 3.0.0 requirements, with links to the requirement records that address each need.",
        path="needs.html",
        body=body,
        nav="requirements",
    )


def clauses_index(site: Site) -> str:
    cards = []
    for clause in site.clauses:
        parent = clause["Parent_ID"]
        cards.append(
            f'<article class="card clause-card" id="{e(clause["Clause_ID"])}" data-filter-item data-scope="{e(clause["Scope"])}" data-search="{e((clause["Clause_ID"] + " " + parent + " " + clause["Requirement"] + " " + clause["Acceptance"]).lower())}">'
            f'<div class="card-top"><span class="mono">{e(clause["Clause_ID"])}</span>{_scope_badge(clause["Scope"])}</div>'
            f'<p>{e(clause["Requirement"])}</p><p class="small"><strong>Acceptance</strong> {e(clause["Acceptance"])}</p>'
            f'<p class="tiny"><a href="requirements/{e(parent)}.html">Parent record {e(parent)}</a></p></article>'
        )
    scopes = "".join(f'<option value="{e(k)}">{e(k)} · {e(v[0])}</option>' for k, v in SCOPES.items())
    body = hero(
        eyebrow="Scoped clauses",
        title=f"{site.counts['clauses']} clauses with their own acceptance.",
        lead="A clause has a separate activation condition and acceptance criterion. Satisfying a clause gives no verdict for the parent record or a sibling clause.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#clauses">Browse clauses</a><a class="btn ghost" href="requirements.html">All requirements</a>',
        visual="",
    )
    body += f"""
<section class="wrap section" id="clauses">
  <form class="filters" data-filter data-count-label="clauses">
    <label for="q">Search <input id="q" name="q" type="search" placeholder="Clause ID, parent or keyword" autocomplete="off"></label>
    <label for="scope">Scope <select id="scope" name="scope"><option value="">All scopes</option>{scopes}</select></label>
    <div class="filter-actions"><button class="btn ghost" type="reset">Reset</button></div>
  </form>
  <p id="count" class="count" aria-live="polite">{site.counts['clauses']} clauses</p>
  <div class="grid cols-2" data-filter-list>{"".join(cards)}</div>
</section>"""
    return page(
        site,
        title="Scoped clauses",
        description=f"The {site.counts['clauses']} scoped ZARC 3.0.0 clauses, each with a separate activation condition, acceptance criterion and parent requirement.",
        path="clauses.html",
        body=body,
        nav="requirements",
    )


def glossary(site: Site) -> str:
    rows = [
        [f'<span id="{e(row["Condition"])}" class="mono">{e(row["Condition"])}</span>', e(row["Meaning"]), badge(row["Kind"], "neutral")]
        for row in site.vocabulary
    ]
    body = hero(
        eyebrow="Vocabulary",
        title=f"{site.counts['activation']} activation conditions and {site.counts['qualifiers']} qualifiers.",
        lead="Applicability is selected by controlled vocabulary, not by manual toggles. A condition states when a requirement applies; a qualifier states the assessment scope.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#glossary">Open the vocabulary</a><a class="btn ghost" href="documentation.html#requirements">Download the CSV</a>',
        visual="",
    )
    body += f"""
<section class="wrap section" id="glossary">
  <form class="filters filters-single" data-table-filter>
    <label for="q">Filter terms <input id="q" type="search" placeholder="Condition or meaning" autocomplete="off"></label>
  </form>
  <p id="count" class="count" aria-live="polite">{len(site.vocabulary)} terms</p>
  <div data-table-filter-list>
    {table(["Condition", "Meaning", "Kind"], rows, caption="Vocabulary from the active register", cls="glossary-table")}
  </div>
</section>"""
    return page(
        site,
        title="Glossary",
        description="The activation conditions and scope qualifiers used by the ZARC 3.0.0 requirements register.",
        path="glossary.html",
        body=body,
        nav="requirements",
    )
