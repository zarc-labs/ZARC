"""Commercial, participation, documentation, design, QA and release pages."""

from __future__ import annotations

from .data import REPO, TAG, Site
from .layout import (
    badge,
    callout,
    e,
    hero,
    page,
    section,
    stat,
    status_tags,
    table,
)
from .architecture_pages import _chapters


def commercial(site: Site) -> str:
    hypotheses = [
        ["Contract-first design lowers re-verification when a transport or RTOS changes", "Tier-1 integrators, OEM platform teams", "Substitute a provider under an unchanged contract and measure re-verification", "ZARC-R3-SU-02, ZARC-ENG-011"],
        ["A small minimal core reduces per-ECU footprint and BOM pressure", "Cost-sensitive body/zonal ECUs", "Compare flash/RAM and unit cost on a matched target", "ZARC-PRF-002, ZARC-RT-012"],
        ["Independent evidence cuts audit effort", "Quality and safety organisations", "Measure evidence preparation and review effort", "ZARC-VER-001, ZARC-EVD-002"],
        ["Offline-first tooling helps suppliers in restricted networks", "Suppliers in controlled environments", "Timed offline build experiment", "ZARC-TEC-011, ZARC-ADOPT-035"],
    ]
    body = hero(
        eyebrow="Commercial feasibility",
        title="Hypotheses with tests—not a business case.",
        lead="ZARC has no paying customer, production user or measured deployment cost. Value claims remain hypotheses until a matched workflow produces a measurement and an independent decision.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#hypotheses">See the hypotheses</a><a class="btn ghost" href="#falsify">How the case can fail</a>',
        visual="",
    )
    body += section(
        "Honest position",
        callout("warning", "No revenue, price or market-share figure", "<p>This page contains no forecast, saving, return-on-investment figure, market share or customer testimonial. The active requirements forbid unsupported benefit claims and require measured cost against a matched incumbent workflow.</p>"),
        anchor="position",
        kicker="Claim boundary",
    )
    body += section("Reproducible local demonstration",
                    '<p><a href="engineering-evidence.html">Inspect the exact-checkout synthetic campaign evidence</a>. '
                    'This page reports measured computation counts and limitations, not industrial savings.</p>',
                    anchor="engineering-evidence", kicker="Development results")
    body += section("Value hypotheses", table(["Hypothesis", "Who benefits", "Test", "Requirement"], [[e(a), e(b), e(c), e(d)] for a, b, c, d in hypotheses], caption="Four hypotheses from ARC-026; none has a result"), anchor="hypotheses", kicker="To be tested")
    body += section(
        "Cost drivers: known categories, unknown magnitudes",
        """
<div class="grid cols-2">
  <div><h3>Where cost will come from</h3><ul class="checklist">
    <li>Core runtime, bindings, tooling and verification kits</li>
    <li>HIL fixtures, correlation campaigns and independent reviewers</li>
    <li>Licences, regional compliance and patent review</li>
    <li>CI capacity, vulnerability response and long-term maintenance</li>
    <li>Pilots, migration, training and developer support</li>
  </ul></div>
  <div class="card"><h3>What is missing</h3><p>Magnitudes must come from pilot measurements. Publishing a total cost of ownership before then would violate the requirement's own evidence standard.</p>
  <p><a href="roadmap.html#success">Success and falsifiers</a></p></div>
</div>""",
        anchor="cost",
        kicker="Economics",
    )
    body += section(
        "Three paid pilots before an adoption claim",
        "<p>Vehicle, industrial and zonal/HPC pilots are mandatory before an adoption claim. Each requires agreed scope, approved budget, a named owner, measured outcomes and published results including negatives. A failed pilot is published; a negative result is evidence, not a marketing problem.</p>",
        anchor="pilots",
        kicker="ZARC-ADP-001",
    )
    body += section(
        "Differentiation that can be checked",
        """
<div class="grid cols-3">
  <div class="card"><h3>Contract / transport separation</h3><p>Measured by substituting a provider under an unchanged contract.</p></div>
  <div class="card"><h3>Independent evidence acceptance</h3><p>The producer cannot self-accept; the recipient records the verdict.</p></div>
  <div class="card"><h3>Profile composition</h3><p>Non-core code stays outside the core image; budgets are measurable.</p></div>
  <div class="card"><h3>Explicit AI boundary</h3><p>AI cannot act directly on physical resources.</p></div>
  <div class="card"><h3>Honest support matrix</h3><p>Claims are generated from maturity records, not sales copy.</p></div>
  <div class="card"><h3>Exit</h3><p>The supplier can remove the integration and keep its records.</p></div>
</div>""",
        anchor="differentiation",
        kicker="Architectural, not aspirational",
    )
    body += section(
        "What would falsify the commercial case",
        """
<ul class="crosslist">
  <li>Pilots show no measurable advantage after equal verification obligations</li>
  <li>Measured total cost exceeds the matched workflow at the agreed horizon</li>
  <li>The adoption-readiness review finds a stakeholder group carrying more work</li>
  <li>Paid pilots do not materialise, so the case remains unproven by definition</li>
</ul>
<p><a href="partners.html">Pilot and partnership routes</a></p>""",
        anchor="falsify",
        kicker="Falsifiers",
    )
    return page(
        site,
        title="Commercial value",
        description="ZARC commercial hypotheses, cost drivers, pilot requirements and falsifiers. No invented savings, ROI, market share or customer claims.",
        path="commercial.html",
        body=body,
        nav="roadmap",
    )


def partners(site: Site) -> str:
    pathways = [
        ("Hardware and equipment", "Boards, silicon, interfaces, instruments or laboratory time under an agreed loan or donation."),
        ("Software and cloud", "CI capacity, simulation, tooling or hosting support within the project's offline and privacy constraints."),
        ("Engineering expertise", "Contracted integration, verification, safety, security or usability work with attributable results."),
        ("Independent review", "Named reviewers with competence, organisation and a conflict-of-interest declaration."),
        ("Research collaboration", "Joint questions, experiments and reproducibility studies with publication rules agreed first."),
        ("Pilot participation", "A bounded vehicle, industrial or zonal/HPC pilot with scope, budget, owner and measured outcomes."),
        ("Funding", "Unrestricted or milestone-bound support with disclosed terms and no influence over evidence verdicts."),
    ]
    cards = "".join(f'<article class="card"><h3>{e(title)}</h3><p>{e(text)}</p></article>' for title, text in pathways)
    body = hero(
        eyebrow="Sponsorship and partnerships",
        title="No logo without a recorded permission.",
        lead="ZARC is in architecture phase. No sponsor, partner, equipment loan or contribution is confirmed for public listing. This page explains what can be contributed and what will be published.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#paths">Contribution routes</a><a class="btn ghost" href="#rules">Publication rules</a>',
        visual="",
    )
    body += section(
        "Current sponsorship state",
        callout("info", "No confirmed sponsors are listed", "<p>No publication authorisation is recorded in this repository. Organisations that have expressed interest, requested information or discussed a contribution are not presented as sponsors. If that changes, a contribution entry will name the organisation, contribution, status, impact, related requirements and disclosure—only with permission.</p>"),
        anchor="state",
        kicker="Status",
    )
    body += section("Contribution routes", f'<div class="grid cols-2">{cards}</div>', anchor="paths", kicker="What can be contributed")
    body += section(
        "Publication rules",
        """
<div class="grid cols-2">
  <div class="card"><h3>Published with permission</h3><ul class="checklist">
    <li>Organisation name and approved logo</li>
    <li>Contribution description and partnership status</li>
    <li>Impact and associated engineering activities</li>
    <li>Related ZARC requirements and integration reports</li>
    <li>Official website link and sponsorship disclosure</li>
  </ul></div>
  <div class="card"><h3>Never published</h3><ul class="crosslist">
    <li>Confidential correspondence or draft contracts</li>
    <li>Personal contact details or discount codes</li>
    <li>Unauthorised logos or trademarks</li>
    <li>Interest presented as a confirmed contribution</li>
    <li>Any implication that a sponsor endorses a technical claim</li>
  </ul></div>
</div>""",
        anchor="rules",
        kicker="Disclosure",
    )
    body += section(
        "How to start",
        f"""
<div class="grid cols-2">
  <div><h3>Non-confidential enquiries</h3><p>Open an issue in the public repository describing the contribution route and the engineering activity it would support. Do not include confidential terms, personal data or supplier material.</p>
  <p><a class="btn primary" href="{REPO}/issues/new" rel="external noopener">Open a public issue</a></p></div>
  <div><h3>Sensitive reporting</h3><p>Security or evidence-scope concerns use private vulnerability reporting, not a public issue.</p>
  <p><a class="btn ghost" href="{REPO}/security/advisories/new" rel="external noopener">Private reporting</a> · <a href="participate.html">Contribution rules</a></p></div>
</div>
<p class="tiny muted">A contribution does not purchase influence over requirements, evidence verdicts or publication language. Independence is a precondition for acceptance evidence.</p>""",
        anchor="start",
        kicker="Next step",
    )
    return page(
        site,
        title="Partners",
        description="ZARC sponsorship and partnership routes, publication rules and the current state: no confirmed sponsor is listed without recorded authorisation.",
        path="partners.html",
        body=body,
        nav="partners",
    )


def participate(site: Site) -> str:
    body = hero(
        eyebrow="Participate",
        title="Challenge the requirements. Strengthen the evidence.",
        lead="ZARC is in architecture phase. The most useful contributions now are rigorous review, independent verification design, accessibility and translation, and pilot scoping—not product claims.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#ways">Ways to contribute</a><a class="btn ghost" href="documentation.html">Read the documentation</a>',
        visual="",
    )
    body += section(
        "Ways to contribute",
        """
<div class="grid cols-2">
  <div class="card"><h3>Review a requirement</h3><p>Test the wording, acceptance criterion, applicability and verification method against a real workflow. Record the configuration and the unresolved question.</p></div>
  <div class="card"><h3>Propose a change</h3><p>Discuss the change before editing the active register. Record impact, the owner decision and a new immutable baseline if approved.</p></div>
  <div class="card"><h3>Design verification</h3><p>Contribute fixtures, independently derived expected results and negative cases. Keep simulated, HIL and physical evidence distinct.</p></div>
  <div class="card"><h3>Review the architecture</h3><p>Challenge allocations, interfaces, timing budgets, safety/security boundaries and the rejected alternatives.</p></div>
  <div class="card"><h3>Improve access</h3><p>Accessibility, translation and beginner explanations are engineering work. German is the priority secondary language.</p></div>
  <div class="card"><h3>Scope a pilot</h3><p>Agree a bounded task, owner, budget, measured outcome and publication rule. A negative result is still evidence.</p></div>
</div>""",
        anchor="ways",
        kicker="Contribution",
    )
    body += section(
        "Governance and change control",
        f"""
<ol class="steps-list">
  <li><strong>Requirements first.</strong> New work starts from the active 5.0.0 requirements revision. Changes require controlled review and a new approval when applicable.</li>
  <li><strong>Recorded decisions.</strong> A proposed change names the requirement and clause IDs, target configuration, design allocation and deciding acceptance criterion.</li>
  <li><strong>Immutable baselines.</strong> An approved amendment is published as a new tagged baseline. Historical tags are never moved.</li>
  <li><strong>Evidence discipline.</strong> Unresolved applicability and unexecuted tests stay visible. A result is never copied across configurations.</li>
  <li><strong>Machine checks.</strong> Requirements, traceability, architecture and site checks run before review.</li>
</ol>
<p><a href="{REPO}/blob/{site.checkout}/CONTRIBUTING.md">Read the contributing guide</a> · <a href="{REPO}/issues/303" rel="external noopener">Review issue #303</a></p>""",
        anchor="governance",
        kicker="Rules",
    )
    body += section(
        "AI-assisted engineering",
        f"""
<div class="grid cols-2">
  <div><p>AI assistance is permitted for engineering work only under provenance, confidentiality, review and verification controls. AI-generated software, tests and text carry the same traceability as human work, and AI cannot grant an acceptance verdict.</p>
  <p>For external AI tools, permissible data, processing location and confidentiality must be allocated before controlled artifacts are used.</p>
  <p><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/15-ai.md">ARC-015</a> · <a href="transparency.html#ai">Policy summary</a></p></div>
  <div class="card"><h3>This site</h3><p>Counts and lists are generated from controlled files. Narrative pages were prepared with AI assistance under the same claim rules. They are reviewable in the repository and do not assert independent acceptance.</p></div>
</div>""",
        anchor="ai",
        kicker="ARC-015",
    )
    body += section(
        "Licensing and security",
        f"""
<div class="grid cols-2">
  <div class="card"><h3>Licence</h3><p>ZARC is distributed under the MIT licence. Third-party dependencies carry their own terms; the draft architecture records a copyleft boundary and open licence items.</p>
  <p><a href="{REPO}/blob/main/LICENSE">LICENSE</a> · <a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/25-dependencies-licensing.md">Dependency register</a></p></div>
  <div class="card"><h3>Security</h3><p>Report suspected vulnerabilities through private reporting. Keep credentials, supplier exports and vehicle data out of public issues.</p>
  <p><a href="{REPO}/blob/{site.checkout}/SECURITY.md">Security policy</a> · <a href="{REPO}/security/advisories/new" rel="external noopener">Private report</a></p></div>
</div>""",
        anchor="license",
        kicker="Legal and security",
    )
    body += section(
        "Run the checks",
        """<pre><code>python docs/verify_requirements_5.py
python src/engineering/tooling/architecture/gen_architecture_traceability.py --check
python src/engineering/tooling/architecture/verify_architecture.py
python src/engineering/tooling/publication/build_requirements_site.py --output build/requirements-site
python src/engineering/tooling/publication/verify_site.py build/requirements-site</code></pre>
<p class="tiny muted">Use a full checkout with the published tags, Python 3.10+ and OpenSSH.</p>""",
        anchor="checks",
        kicker="Before a pull request",
    )
    return page(
        site,
        title="Participate",
        description="How to review ZARC, propose a requirements change, design verification, improve accessibility or scope a pilot—with governance, AI policy, licensing and security rules.",
        path="participate.html",
        body=body,
        nav="start",
    )


def documentation(site: Site) -> str:
    requirement_rows = [
        ["5.0.0 register README", "Authority, scope, change and verification", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/README.md', "documentation.html"],
        ["requirements.csv", "Canonical requirement records", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/requirements.csv', "downloads/requirements.csv"],
        ["clauses.csv", f"{site.counts['clauses']} independently scoped clauses", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/clauses.csv', "downloads/clauses.csv"],
        ["needs.csv", f"{site.counts['needs']} reviewed stakeholder needs", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/needs.csv', "downloads/needs.csv"],
        ["vocabulary.csv", f"{site.counts['activation']} activation conditions, {site.counts['qualifiers']} qualifiers", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/vocabulary.csv', "downloads/vocabulary.csv"],
        ["trace.csv", "One stable verification identity per requirement", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/trace.csv', "downloads/trace.csv"],
        ["mapping-1.0.0-to-5.0.0.csv", "Historical mapping of every v1.0.0 requirement", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/mapping-1.0.0-to-5.0.0.csv', "downloads/mapping-1.0.0-to-5.0.0.csv"],
        ["approval.json", "Approval decision and scope", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/approval.json', "downloads/approval.json"],
        ["manifest.json", "Controlled file blobs and publication digests", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/manifest.json', "downloads/manifest.json"],
        ["software-requirements.pdf", "Reviewed prose and figures", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.pdf', f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.pdf'],
        ["software-requirements.docx", "Word publication", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.docx', f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.docx'],
    ]
    req_table = table(["Document", "Purpose", "Source", "Portal copy"], [[e(a), e(b), f'<a href="{c}" rel="external noopener">Open</a>', f'<a href="{d}">Open</a>'] for a, b, c, d in requirement_rows], caption="Controlled requirements documents")
    architecture_rows = [[f'<span class="mono">{e(name)}</span>', e(title), f'<a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/{e(name)}" rel="external noopener">Open</a>'] for name, title in _chapters()]
    site_map = [
        ["Home", "index.html", "Purpose, position, journey, audience chooser"],
        ["Start by role", "start.html", "Thirteen audience paths"],
        ["Industry", "industry.html", "Sourced challenges and source register"],
        ["Ecosystem", "ecosystem.html", "Technology relationships and non-claims"],
        ["Evolution", "evolution.html", "Historical baseline to 5.0.0"],
        ["Roadmap", "roadmap.html", "Scopes, gates, readiness, risks"],
        ["Prototype plan", "prototype.html", "Proposed design and prototype scope"],
        ["Engineering studio", "engineering-studio.html", "Candidate engineering workspace"],
        ["Engineering evidence", "engineering-evidence.html", "Exact-checkout candidate evidence and limitations"],
        ["Requirements", "requirements.html", f"Search and filter {site.counts['requirements']} records"],
        ["Requirement records", "requirements.html", "Open individual records from the searchable explorer"],
        ["Needs", "needs.html", f"{site.counts['needs']} needs mapped to requirements"],
        ["Clauses", "clauses.html", f"{site.counts['clauses']} scoped clauses"],
        ["Glossary", "glossary.html", "Applicability vocabulary"],
        ["Architecture", "architecture.html", f"{site.counts['views']} views and registers"],
        ["Decisions", "decisions.html", f"{site.counts['adrs']} ADRs"],
        ["Demonstration", "demonstration.html", "Labelled conceptual walkthrough"],
        ["Transparency", "transparency.html", "Project status, risks, AI policy"],
        ["Commercial", "commercial.html", "Hypotheses and falsifiers"],
        ["Partners", "partners.html", "Contribution routes and rules"],
        ["Participate", "participate.html", "Contribution and governance"],
        ["Documentation", "documentation.html", "This page"],
        ["Design system", "design.html", "Tokens and components"],
        ["Site QA", "qa.html", "Build checks and limits"],
        ["Release", "releases.html", "Historical requirements release"],
        ["Deutsch", "de/index.html", "German summary"],
    ]
    body = hero(
        eyebrow="Documentation",
        title="Every authoritative file, and the site that derives from it.",
        lead="The portal is generated from the controlled registers. This documentation page links the source documents, architecture chapters, downloads and the public site map.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#requirements">Requirements documents</a><a class="btn ghost" href="#architecture">Architecture package</a><a class="btn ghost" href="#map">Site map</a>',
        visual="",
    )
    body += section("Requirements documents", req_table, anchor="requirements", kicker="Controlled register")
    body += section("Architecture package", table(["File", "Title", "Source"], architecture_rows, caption="Draft architecture chapters and records at the build commit"), anchor="architecture", kicker="Draft 5.0.0")
    body += section(
        "Engineering and project",
        f"""
<div class="grid cols-2">
  <div class="card"><h3>First delivery plan</h3><p>H0 local input check, H1 independent handoff and later profiles.</p><p><a href="{REPO}/blob/{site.checkout}/docs/overview/development-plan.md">Open</a></p></div>
  <div class="card"><h3>Contributing</h3><p>Change control, evidence discipline and workspace checks.</p><p><a href="{REPO}/blob/{site.checkout}/CONTRIBUTING.md">Open</a></p></div>
  <div class="card"><h3>Security</h3><p>Private vulnerability reporting and data-handling rules.</p><p><a href="{REPO}/blob/{site.checkout}/SECURITY.md">Open</a></p></div>
  <div class="card"><h3>Obligation traceability</h3><p>Controlled allocations, candidate test links and outstanding verification gaps.</p><p><a href="{REPO}/blob/{site.checkout}/src/engineering/tooling/pipeline/deep_obligation_trace.py">Trace generator</a> · <a href="{REPO}/issues/378">Traceability tracker</a></p></div>
  <div class="card"><h3>Approval and finalization</h3><p>Separate development authorization, formal review and freeze criteria.</p><p><a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/28-architecture-finalization.md">Finalization register</a> · <a href="{REPO}/blob/{site.checkout}/docs/architecture/5.0.0/review-record.md">Review record</a></p></div>
  <div class="card"><h3>Website operations</h3><p>Generator, checks, deployment and authoring rules.</p><p><a href="{REPO}/blob/{site.checkout}/docs/guides/website-guide.md">Open</a></p></div>
</div>""",
        anchor="engineering",
        kicker="Project",
    )
    body += section("Site map", table(["Page", "Path", "Purpose"], [[f'<a href="{e(b)}">{e(a)}</a>', f'<span class="mono">{e(b)}</span>', e(c)] for a, b, c in site_map], caption="Public information architecture"), anchor="map", kicker="Information architecture")
    body += section(
        "How the site is generated",
        f"""
<ul class="checklist">
  <li>Counts, lists and record pages are read from the active register and the draft architecture files.</li>
  <li>Requirement pages are generated one per record; the explorer remains a single searchable page.</li>
  <li>The build refuses to run if the active register fails integrity or approval-state verification.</li>
  <li>No external fonts, analytics, trackers or third-party scripts are used.</li>
  <li>Content security policy, canonical URLs, sitemap and robots file are generated with the pages.</li>
</ul>
<p><a href="design.html">Design system</a> · <a href="qa.html">Site QA</a> · <a href="{REPO}/blob/{site.checkout}/src/engineering/tooling/publication/build_requirements_site.py">Generator source</a></p>""",
        anchor="generation",
        kicker="Reproducibility",
    )
    return page(
        site,
        title="Documentation",
        description="ZARC controlled requirements documents, draft architecture chapters, engineering documents, downloads and the public site map.",
        path="documentation.html",
        body=body,
        nav="library",
    )


def design(site: Site) -> str:
    tokens = [
        ["Background", "<span class=\"swatch swatch-bg\"></span>", "Page ground"],
        ["Surface", "<span class=\"swatch swatch-surface\"></span>", "Cards and panels"],
        ["Text", "<span class=\"swatch swatch-text\"></span>", "Primary copy"],
        ["Muted", "<span class=\"swatch swatch-muted\"></span>", "Secondary copy"],
        ["Accent", "<span class=\"swatch swatch-accent\"></span>", "Primary action and focus"],
        ["Amber", "<span class=\"swatch swatch-amber\"></span>", "Draft and caution"],
        ["Red", "<span class=\"swatch swatch-red\"></span>", "Not run and critical"],
    ]
    body = hero(
        eyebrow="Design system",
        title="Premium restraint, engineering clarity.",
        lead="The visual language is automotive-editorial rather than product-marketing: dark and light themes, high-contrast typography, quiet gradients and diagrams that carry meaning. No glow for its own sake.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#tokens">Tokens</a><a class="btn ghost" href="#components">Components</a><a class="btn ghost" href="qa.html">QA</a>',
        visual="",
    )
    body += section("Colour and contrast", table(["Token", "Swatch", "Use"], tokens, caption="Semantic colours; light and dark themes share roles, not values"), anchor="tokens", kicker="Palette")
    body += section(
        "Type scale",
        """
<div class="type-specimen">
  <p class="specimen-h1">Engineering evidence that travels.</p>
  <p class="specimen-h2">A contract-centric platform</p>
  <p class="specimen-h3">Traceability result</p>
  <p class="specimen-body">Body copy uses a system sans stack for speed and privacy. Identifiers use a monospace stack. No external fonts are loaded.</p>
  <p class="specimen-mono">ZARC-ENG-001 · V-ZARC-ENG-001 · CAP-02 · CMP-024</p>
</div>
<p class="tiny muted">Display sizes use fluid clamps. Body line length is capped for readability. Focus rings are visible on every interactive element.</p>""",
        anchor="type",
        kicker="Typography",
    )
    body += section(
        "Components",
        """
<div class="grid cols-2">
  <div class="card"><h3>Status tags</h3><div class="status-row"><span class="tag tag-approved">Approved</span><span class="tag tag-draft">Draft</span><span class="tag tag-notrun">Not run</span><span class="tag tag-cited">Cited</span><span class="tag tag-hypothesis">Hypothesis</span><span class="tag tag-neutral">Neutral</span></div><p class="small">Status is never encoded by colour alone; the label carries the meaning.</p></div>
  <div class="card"><h3>Actions</h3><p><a class="btn primary" href="#components">Primary action</a> <a class="btn ghost" href="#components">Secondary action</a></p><p class="small">Buttons and links share visible focus and target sizes.</p></div>
  <div class="card"><h3>Callout</h3><div class="callout callout-warning"><p class="callout-title">Claim boundary</p><p>A callout marks a distinction the reader must not miss.</p></div></div>
  <div class="card"><h3>Data table</h3><p class="small">Tables scroll horizontally on narrow screens, keep a caption and use header scope.</p></div>
</div>""",
        anchor="components",
        kicker="Patterns",
    )
    body += section(
        "Accessibility commitments",
        """
<div class="grid cols-2">
  <div><h3>Implemented</h3><ul class="checklist">
    <li>Skip link, landmarks, one H1 per page and logical heading order</li>
    <li>Keyboard-operable navigation, filters, theme switch and demonstration</li>
    <li>Visible focus, reduced-motion support and no colour-only status</li>
    <li>Text alternatives for diagrams and labelled form controls</li>
    <li>Fluid layouts for mobile, tablet and desktop</li>
    <li>WCAG 2.2 AA is the design objective</li>
  </ul></div>
  <div><h3>Not yet proven</h3><ul class="crosslist">
    <li>No full assistive-technology audit has been performed</li>
    <li>No formal contrast measurement across every theme state</li>
    <li>No independent accessibility sign-off exists</li>
    <li>German coverage is a summary, not a full translation</li>
  </ul></div>
</div>""",
        anchor="accessibility",
        kicker="WCAG 2.2 AA objective",
    )
    return page(
        site,
        title="Design system",
        description="The ZARC portal design system: semantic colour, fluid type, status components, accessibility commitments and explicit unproven areas.",
        path="design.html",
        body=body,
        nav="library",
    )


def qa(site: Site, page_count: int) -> str:
    facts = [
        ["Build commit", f'<span class="mono">{e(site.checkout)}</span>'],
        ["Commit date", e(site.commit_date)],
        ["Requirements tag", f'<span class="mono">{e(TAG)}</span> at <span class="mono">{e(site.tag_commit)}</span>'],
        ["Requirements", f"{site.counts['requirements']} records, {site.counts['clauses']} clauses, {site.counts['needs']} needs"],
        ["Architecture", f"{site.counts['capabilities']} capabilities, {site.counts['components']} components, {site.counts['interfaces']} interfaces, {site.counts['views']} views, {site.counts['adrs']} ADRs"],
        ["Pages generated", str(page_count)],
        ["Evidence runs", f"{site.counts['evidence_run']} of {site.counts['requirements']}"],
        ["Acceptance", badge("NOT RUN", "notrun")],
    ]
    body = hero(
        eyebrow="Site quality",
        title="What the build checks—and what it cannot prove.",
        lead="The portal is validated for internal links, anchors, unique identifiers, metadata, sitemap consistency and claim discipline. Those checks do not replace browser, assistive-technology or independent review.",
        tags=status_tags(site),
        actions='<a class="btn primary" href="#checks">See the checks</a><a class="btn ghost" href="#limits">See the limits</a>',
        visual="",
    )
    body += section("Build facts", table(["Fact", "Value"], facts, caption="Deterministic build facts; no build clock is embedded"), anchor="facts", kicker="Reproducibility")
    body += section(
        "Checks",
        f"""
<div class="grid cols-2">
  <div class="card"><h3>Build gates</h3><ul class="checklist">
    <li>Active requirements integrity and approval-state verification</li>
    <li>Exact tag comparison for an approved release; pending revision explicitly labelled</li>
    <li>Register and architecture file parsing with count assertions</li>
    <li>One requirement page generated per requirement record</li>
    <li>All {site.counts["views"]} rendered architecture views copied</li>
  </ul></div>
  <div class="card"><h3>Site verifier</h3><ul class="checklist">
    <li>Internal links and fragment anchors resolve</li>
    <li>Unique IDs on every page</li>
    <li>Language, title, description, canonical and skip link present</li>
    <li>Images have alternatives; controls have labels</li>
    <li>Sitemap matches the generated pages</li>
    <li>No unfinished marker or positive certification claim</li>
  </ul></div>
</div>
<p class="tiny muted">The verifier runs in CI after the build. A green run means the site's structure is internally consistent; it does not mean the architecture or product is accepted.</p>""",
        anchor="checks",
        kicker="Automated",
    )
    body += section(
        "What this does not prove",
        """
<ul class="crosslist">
  <li>No full WCAG 2.2 AA audit or assistive-technology test</li>
  <li>No cross-browser visual regression suite</li>
  <li>No live check of external links; sources can move</li>
  <li>No independent human review of the site content</li>
  <li>No product, architecture, safety, security or compliance acceptance</li>
  <li>No sponsor, partner or customer validation</li>
</ul>""",
        anchor="limits",
        kicker="Limits",
    )
    body += section(
        "Reproduce",
        f"""<pre><code>python docs/verify_requirements_5.py
python src/engineering/tooling/architecture/gen_architecture_traceability.py --check
python src/engineering/tooling/architecture/verify_architecture.py
python src/engineering/tooling/publication/build_requirements_site.py --output build/requirements-site
python src/engineering/tooling/publication/verify_site.py build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site</code></pre>
<p class="tiny muted">Generated pages contain no build timestamp; the same commit and registers produce the same content. Hosting adds no server-side logic.</p>
<p class="tiny muted">These are maintainer commands; no tracked workflow runs them, builds or publishes the portal.</p>
<p><a href="{REPO}/actions/workflows/smoke-test.yml" rel="external noopener">Smoke test workflow</a> · <a href="transparency.html">Project status</a></p>""",
        anchor="reproduce",
        kicker="Commands",
    )
    return page(
        site,
        title="Site QA",
        description="What the ZARC portal build and site verifier check, and the accessibility, browser and independent-review limits that remain.",
        path="qa.html",
        body=body,
        nav="library",
    )


def releases(site: Site) -> str:
    decision = site.approval["decision"]
    artifacts = [
        ["software-requirements.pdf", decision["artifact_sha256"]["software-requirements.pdf"], f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.pdf'],
        ["software-requirements.docx", decision["artifact_sha256"]["software-requirements.docx"], f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/software-requirements.docx'],
        ["approval.json", "approval decision record", f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/approval.json'],
        ["manifest.json", f'sha256 {decision["manifest_sha256"][:16]}…', f'{REPO}/blob/{site.checkout}/docs/requirements/5.0.0/manifest.json'],
    ]
    history = [
        ["requirements-v1.0.0", f'<span class="mono">{e(site.manifest["historical_baselines"]["requirements-v1.0.0"][:12])}</span>', "Historical requirements baseline", f'{REPO}/releases/tag/requirements-v1.0.0'],
        ["requirements-v1.1.0", f'<span class="mono">{e(site.manifest["historical_baselines"]["requirements-v1.1.0"][:12])}</span>', "Historical maintenance baseline", f'{REPO}/releases/tag/requirements-v1.1.0'],
        [TAG, f'<span class="mono">{e(site.tag_commit[:12])}</span>', "Previous signed requirements-only baseline", f'{REPO}/releases/tag/{TAG}'],
    ]
    body = hero(
        eyebrow="Release",
        title="The active requirements revision and its records.",
        lead=f"The active requirements revision is {site.requirements_status}. Its decision record binds the register and publications. The previous signed release is historical. Candidate implementation and development tests remain separate from product acceptance.",
        tags=status_tags(site),
        actions=f'<a class="btn primary" href="{REPO}/releases/tag/{TAG}" rel="external noopener">Open the previous signed release</a><a class="btn ghost" href="#approval">Approval record</a>',
        visual="",
    )
    body += section(
        "Approval record",
        f"""
<div class="grid cols-3">
  {stat(decision["status"], "decision", (decision["signer"] or "Not recorded"))}
  {stat((decision["approved_at"] or "Not recorded")[:10], "approved on", "UTC record")}
  {stat(decision["acceptance_evidence"], "acceptance evidence", "no product verdict")}
</div>
<p><strong>Scope.</strong> {e(decision["approval_scope"])}</p>
<p><strong>Selected scope.</strong> {e(decision["selected_scope"] or "Not recorded")}</p>
<p class="tiny muted">A future valid signature must cover the exact decision object. The public verification key is recorded separately in the repository; the private key is never published.</p>""",
        anchor="approval",
        kicker="Approval decision",
    )
    body += section("Artifacts", table(["Artifact", "Identity", "Source"], [[e(a), f'<span class="mono">{e(b)}</span>', f'<a href="{c}" rel="external noopener">Open</a>'] for a, b, c in artifacts], caption="Controlled publications and records"), anchor="artifacts", kicker="Bindings")
    body += section("Version history", table(["Tag", "Commit", "Meaning", "Release"], [[f'<span class="mono">{e(a)}</span>', b, e(c), f'<a href="{d}" rel="external noopener">Open</a>'] for a, b, c, d in history], caption="Requirements tags; historical tags are never moved or rewritten"), anchor="history", kicker="Tags")
    body += section(
        "No product release exists",
        callout("warning", "Requirements approval is not a product", "<p>There is no application release, deployment package, hardware qualification or accepted profile. The architecture package is a draft. Review the <a href=\"transparency.html\">project status</a> before describing the project externally.</p>"),
        anchor="product",
        kicker="Claim boundary",
    )
    return page(
        site,
        title="Release",
        description=f"The active ZARC requirements revision is {site.requirements_status}. See the bound publications and historical tags.",
        path="releases.html",
        body=body,
        nav="library",
    )


def german(site: Site) -> str:
    approval = site.approval["decision"]["status"]
    approval_label = "Genehmigt" if approval == "APPROVED" else "Genehmigung ausstehend"
    tags = (
        f'<span class="status-chip status-{"approved" if approval == "APPROVED" else "draft"}">Anforderungen: {approval_label}</span>'
        '<span class="status-chip status-draft">Architektur Entwurf</span>'
        '<span class="status-chip status-draft">Kandidatenumsetzung</span>'
        '<span class="status-chip status-notrun">Abnahme nicht durchgeführt</span>'
    )
    body = hero(
        eyebrow="ZARC 5.0.0 · Überblick auf Deutsch",
        title="Engineering-Nachweise, die mitreisen.",
        lead="ZARC ist eine herstellerneutrale Spezifikation für den Austausch von Engineering-Nachweisen. Ein Zulieferer behält seine bestehenden Werkzeuge, prüft einen autorisierten Export lokal, tauscht geprüfte Nachweise mit einem Empfänger aus, misst den Nutzen und kann die Integration wieder entfernen, ohne den Zugriff auf seine Aufzeichnungen zu verlieren.",
        tags=tags,
        actions='<a class="btn primary" href="../requirements.html">Anforderungen durchsuchen</a><a class="btn ghost" href="../architecture.html">Architektur lesen</a><a class="btn ghost" href="../transparency.html">Transparenz</a>',
        visual="",
    )
    body += section(
        "Verbindlichkeit",
        callout("warning", "Die englischen Dokumente sind maßgeblich", "<p>Diese Seite ist eine Zusammenfassung, keine Übersetzung des Registers. Die englischen Register und Entscheidungsnachweise dokumentieren den jeweiligen Stand.</p>"),
        anchor="verbindlich",
        kicker="Hinweis",
    )
    body += section(
        "Status",
        f"""
<div class="grid cols-3">
  {stat(site.counts['requirements'], 'Anforderungen', approval_label)}
  {stat(site.counts['clauses'], 'Klauseln', 'eigene Abnahmekriterien')}
  {stat(site.counts['needs'], 'Stakeholder-Bedarfe', 'geprüfte Grundlage')}
</div>
<p>Anforderungsrevision: {approval_label}. Die Architektur ist ein Entwurf. Eine Kandidatenumsetzung und Entwicklungsverifikation liegen vor; die unabhängige Produktabnahme ist <strong>nicht durchgeführt</strong>. Es gibt keine Zertifizierung, Konformitätsaussage, Produktfreigabe oder bestätigten Sponsor.</p>""",
        anchor="status",
        kicker="Heute",
    )
    body += section(
        "Warum ZARC",
        """
<div class="grid cols-2">
  <div><h3>Das Problem</h3><p>Engineering-Fakten, Einheiten, Revisionen und Entscheidungen werden zwischen Werkzeugen und Organisationen erneut erfasst. Herkunft, Berechtigungen und Anwendbarkeit gehen an der Grenze verloren. Dadurch werden Prüfungen wiederholt und Varianten teuer.</p>
  <h3>Der Ansatz</h3><p>Typisierte, herstellerneutrale Verträge getrennt von Transporten; scoped Nachweise mit Herkunft und Methode; unabhängige Prüfung; ein erster lokaler Schritt auf vorhandenen Rechnern.</p></div>
  <div class="card"><h3>Was ausdrücklich nicht behauptet wird</h3><ul class="crosslist">
    <li>Kein neues Betriebssystem</li>
    <li>Keine Ablösung vorhandener Werkzeuge oder Lizenzen</li>
    <li>Keine Fahrzeug-, Sicherheits- oder Zertifizierungsfreigabe</li>
    <li>Keine erfundenen Einsparungen oder Marktanteile</li>
    <li>Keine bestätigten Sponsoren oder Partner</li>
  </ul></div>
</div>""",
        anchor="warum",
        kicker="Einordnung",
    )
    body += section(
        "Die ersten Schritte",
        """
<ol class="steps-list">
  <li><strong>H0 — lokale Eingabeprüfung.</strong> Ein synthetischer, lokaler, schreibgeschützter Ablauf auf einem deklarierten Host.</li>
  <li><strong>H1 — unabhängige Übergabe.</strong> Ein autorisierter Export, ein unabhängiger Empfänger, eine kontrollierte Änderung, ein Vergleich und ein nachgewiesener Ausstieg.</li>
  <li><strong>D — stabile Spezifikation.</strong> Unabhängig implementierbare Regeln, Profile und Konformitätsmittel.</li>
  <li><strong>LAB, P, PORT, R.</strong> Eingebettete Referenz, Einsatzprofile, Portfolio-Ergebnisse und formale Anerkennung — jeweils mit eigener Abnahme.</li>
</ol>
<p><a href="../roadmap.html">Fahrplan und Gates</a> · <a href="../evolution.html">Entwicklung zu 5.0.0</a></p>""",
        anchor="schritte",
        kicker="Reihenfolge",
    )
    body += section(
        "Weiterlesen",
        f"""
<div class="grid cols-3">
  <a class="card card-link" href="../requirements.html"><h3>Anforderungen</h3><p>{site.counts["requirements"]} Datensätze, {site.counts["clauses"]} Klauseln, {site.counts["needs"]} Bedarfe.</p></a>
  <a class="card card-link" href="../architecture.html"><h3>Architektur</h3><p>{site.counts["views"]} Ansichten, {site.counts["capabilities"]} Fähigkeiten, {site.counts["components"]} Komponenten.</p></a>
  <a class="card card-link" href="../transparency.html"><h3>Transparenz</h3><p>Was existiert, was Entwurf ist und was fehlt.</p></a>
  <a class="card card-link" href="../industry.html"><h3>Umfeld</h3><p>Quellen zu Software, Sicherheit und Updates.</p></a>
  <a class="card card-link" href="../participate.html"><h3>Mitwirken</h3><p>Review, Änderungsvorschlag und Prüfdesign.</p></a>
  <a class="card card-link" href="../partners.html"><h3>Partner</h3><p>Beitragswege und Veröffentlichungsregeln.</p></a>
</div>""",
        anchor="weiter",
        kicker="Vertiefen",
    )
    return page(
        site,
        title="Überblick auf Deutsch",
        description=f"Deutschsprachige Zusammenfassung von ZARC 5.0.0: herstellerneutraler Austausch von Engineering-Nachweisen. Anforderungen: {approval_label}. Architekturentwurf. Abnahme nicht durchgeführt.",
        path="de/index.html",
        body=body,
        nav="home",
        root="../",
        lang="de",
        alt_path="index.html",
    )


def not_found(site: Site) -> str:
    body = """
<section class="page-head"><div class="wrap">
  <p class="eyebrow">404</p><h1>That page is not in the register.</h1>
  <p class="lead">The link may be outdated, or the page may never have existed. The controlled content is still reachable.</p>
  <div class="actions"><a class="btn primary" href="/ZARC/">Home</a><a class="btn ghost" href="/ZARC/requirements.html">Requirements</a><a class="btn ghost" href="/ZARC/architecture.html">Architecture</a></div>
</div></section>"""
    return page(
        site,
        title="Page not found",
        description="The requested ZARC page was not found.",
        path="404.html",
        body=body,
        nav="",
        root="/ZARC/",
        extra_head='<meta name="robots" content="noindex">',
    )
