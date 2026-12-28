"""Executive-facing automotive experience; controlled engineering routes stay intact."""
from __future__ import annotations

import re
from .data import ARCH, REPO, Site
from .landing import glance_section, plain_words_section, start_here_links
from .layout import e, publication_meta, status_tags, CSP, public_url

R35_FILES = ("gt-r-r35.glb", "gt-r-r35.webp")


def r35_assets():
    # Do not publish supplied third-party model or derived poster until the
    # rights disposition in issue #372 is independently approved. The generic
    # procedural vehicle remains available without those assets.
    return None


# Labels and summaries are editorial, not new profile definitions.
PROFILES = (
    ("Vehicle & compute", (
        ("P-PLATFORM", "Platform", "Contracts, lifecycle and evidence core", "Selected embedded reference core", "Existing MCU stack with declared interfaces"),
        ("P-SDV", "SDV", "Service-oriented vehicle functions", "Typed contracts and selected transport binding", "Existing service middleware via adapter"),
        ("P-BROKER", "Broker", "Service mediation", "Host adapter and transport abstraction", "External broker with pinned binding"),
        ("P-ZONAL", "Zonal", "Local I/O and zone control", "Native reference core and selected network bindings", "Existing zone controller behind declared gateway"),
        ("P-HPC", "HPC", "Central compute and guests", "Selected host integration and partitioned services", "Existing host or hypervisor with isolation evidence"),
        ("P-AAOS", "Android Automotive", "HMI and application lifecycle", "Host adapter and broker mapping; no real-time authority", "Existing AAOS guest through declared broker"),
        ("P-COMPANION", "Companion", "Contract-linked companion device", "Semantic contract and timeout rules", "Existing companion with declared link capability"),
        ("P-ACCEL", "Accelerators", "CPU, GPU, NPU and DSP workloads", "Resource admission and bounded job contracts", "External silicon runtime and drivers"),
    )),
    ("Lifecycle", (
        ("P-FLEET", "Fleet", "Telemetry and campaign handoff", "Evidence export and disclosure controls", "External fleet backend and data policy"),
        ("P-MANUFACTURING", "Manufacturing", "Provisioning and end-of-line evidence", "Identity and configuration binding", "Existing line equipment and MES"),
        ("P-UPDATE", "Update", "Verify, activate and roll back", "Selected update and health services", "Existing product boot and recovery chain"),
        ("P-DIAG", "Diagnostics", "Fault records and health", "Selected diagnostic services and evidence", "Existing service-tool integration"),
    )),
    ("Engineering", (
        ("P-MIGRATION", "Migration", "Read-only engineering description import", "Offline adapters and unsupported-construct reporting", "Existing DBC, LDF, ARXML and diagnostic tools"),
        ("P-LEGACY", "Legacy", "Coexistence with existing ECUs", "Declared adapter or gateway mapping", "Existing ECU behaviour remains unchanged"),
        ("P-INTEROP", "Interoperability", "Independent-peer evidence", "Conformance kit and pinned binding", "Independent peer and configuration-specific test"),
        ("P-VIRTUAL", "Virtual", "SIL/HIL and digital-twin exchange", "Virtual backend and twin mapping", "External simulator or fixture; evidence classified by source"),
        ("P-TOOLING", "Tooling", "Offline engineering exchange", "Adapters, packages and verification tools; no vehicle runtime", "Existing native authoring and verification tools"),
    )),
    ("Cross-cutting & industrial", (
        ("P-AI", "Advisory AI", "Policy-gated inference", "Model registry and typed proposals; no direct physical authority", "External inference or local model provider"),
        ("P-SAFETY", "Safety", "Supervision and safe-state reactions", "Selected mechanisms and reaction evidence", "Product-owned safety analysis and authority"),
        ("P-SECURITY", "Security", "Identity, access and update integrity", "Selected provider-backed controls", "Product-owned security provider and audit"),
        ("P-INDUSTRIAL", "Industrial", "Off-highway and industrial systems", "Selected core, diagnostics and network services", "Existing industrial stack and product-specific standards"),
    )),
)


def profile_icon(code: str) -> str:
    """Small original line icons; names remain visible and accessible."""
    paths = {
        "P-PLATFORM": "M8 8h16v16H8z M12 12h8v8h-8z M4 11h4m-4 5h4m-4 5h4m16-10h4m-4 5h4m-4 5h4M11 4v4m5-4v4m5-4v4M11 24v4m5-4v4m5-4v4",
        "P-SDV": "M4 20l3-9h18l3 9v5H4z M8 20h3m10 0h3M10 11l3-5h6l3 5",
        "P-BROKER": "M12 12h8v8h-8z M16 12V5m-4 11H5m15 0h7m-11 4v7",
        "P-ZONAL": "M4 4h8v8H4z M20 4h8v8h-8z M4 20h8v8H4z M20 20h8v8h-8z M12 8h8M8 12v8m16-8v8m-12 4h8",
        "P-HPC": "M5 5h22v9H5z M5 18h22v9H5z M9 9h1m-1 13h1m6-13h7m-7 13h7",
        "P-AAOS": "M4 6h24v18H4z M11 28h10m-5-4v4M10 12h12m-12 5h8",
        "P-COMPANION": "M4 8h9v16H4z M19 8h9v16h-9z M13 13h6m-6 6h6",
        "P-ACCEL": "M18 3L6 18h9l-1 11 12-15h-9z",
        "P-FLEET": "M8 23h17a5 5 0 0 0 0-10 9 9 0 0 0-17-2 6 6 0 0 0 0 12z",
        "P-MANUFACTURING": "M4 28V12l8 5V9l8 5V4h7v24z M8 23h3m4 0h3m4 0h3",
        "P-UPDATE": "M25 11a11 11 0 0 0-19 2m0-7v7h7m-6 8a11 11 0 0 0 19-2m0 7v-7h-7",
        "P-DIAG": "M3 16h6l4-9 5 18 4-9h7",
        "P-MIGRATION": "M4 10h23m-6-6 6 6-6 6M28 22H5m6-6-6 6 6 6",
        "P-LEGACY": "M4 7h24v18H4z M8 11h7v10H8z M19 12h5m-5 5h5",
        "P-INTEROP": "M13 11l4-4a6 6 0 0 1 9 9l-4 4m-3 1-4 4a6 6 0 0 1-9-9l4-4m1 9 10-10",
        "P-VIRTUAL": "M16 3 28 10v12l-12 7-12-7V10z M4 10l12 7 12-7m-12 7v12",
        "P-TOOLING": "M5 7h22v16H5z M10 12l4 4-4 4m7 0h5",
        "P-AI": "M16 5v22M16 9c-9-9-15 4-8 7-7 6 1 15 8 8m0-15c9-9 15 4 8 7 7 6-1 15-8 8",
        "P-SAFETY": "M16 3 27 8v8c0 6-5 10-11 13C10 26 5 22 5 16V8z M10 16l4 4 8-8",
        "P-SECURITY": "M7 14h18v14H7z M11 14V9a5 5 0 0 1 10 0v5m-5 5v4",
        "P-INDUSTRIAL": "M4 24h24v4H4z M8 24V10h7l4 8h9v6M11 10V5h8l6 8",
    }
    return f'<svg viewBox="0 0 32 32" aria-hidden="true"><path d="{paths[code]}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def profile_cards() -> str:
    catalogue = (ARCH / "30-deployment-profiles.md").read_text(encoding="utf-8")
    expected = set(re.findall(r"^\| (P-[A-Z]+) \|", catalogue, re.M))
    actual = {row[0] for _, rows in PROFILES for row in rows}
    if expected != actual:
        raise ValueError(f"Executive profile catalogue drift: {expected ^ actual}")
    groups = []
    for group_index, (group, rows) in enumerate(PROFILES):
        cards = []
        for code, name, summary, native, coexist in rows:
            cards.append(
                f'<details class="profile"><summary><span class="profile-icon" aria-hidden="true">{profile_icon(code)}</span>'
                f'<strong>{e(name)}</strong><span class="profile-code">{e(code)}</span><span class="optional">ZARC optional +</span></summary>'
                f'<div class="profile-detail"><p>{e(summary)}</p><div class="profile-path"><span>Existing stack</span><span aria-hidden="true">↔</span><b>Optional ZARC</b></div>'
                f'<p><b>Reference option</b>{e(native)}</p>'
                f'<p><b>Coexistence option</b>{e(coexist)}</p>'
                '<p><b>Exchange-only option</b>Scoped evidence exchange with native tools, where applicable.</p></div></details>'
            )
        groups.append(f'<section class="profile-group" data-profile-group="{group_index}"><h3>{e(group)} <span>{len(rows):02}</span></h3><div class="profile-grid">{"".join(cards)}</div></section>')
    filters = '<div class="profile-filters" role="group" aria-label="Profile category"><button type="button" data-profile-filter="all" aria-pressed="true">All profiles</button>' + "".join(
        f'<button type="button" data-profile-filter="{index}" aria-pressed="false">{e(group)}</button>'
        for index, (group, _) in enumerate(PROFILES)
    ) + '</div>'
    return filters + "".join(groups)


# Static schematic retained for the architecture atlas.
VEHICLE = """
<svg class="auto-vehicle" viewBox="0 0 640 346" role="img" aria-labelledby="car-title car-desc">
  <title id="car-title">Illustrative zonal automotive reference topology</title>
  <desc id="car-desc">Top view of a conceptual vehicle. Two zone controllers connect through a gateway. A selected high-performance host connects through a trusted broker; the vehicle remains responsible for product safety and security. This is a draft deployment example, not a real vehicle or live telemetry.</desc>
  <defs>
    <pattern id="car-grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="#24384b" stroke-width=".7"/></pattern>
    <linearGradient id="car-shell" x1="0" x2="1"><stop stop-color="#153a4c"/><stop offset=".52" stop-color="#112736"/><stop offset="1" stop-color="#173d4a"/></linearGradient>
  </defs>
  <rect x="1" y="1" width="638" height="344" rx="18" fill="#091522" stroke="#314458"/>
  <rect x="14" y="14" width="612" height="318" rx="12" fill="url(#car-grid)" opacity=".75"/>
  <g fill="#25394b" stroke="#53677a" stroke-width="1.5">
    <rect x="116" y="68" width="80" height="30" rx="9"/><rect x="116" y="248" width="80" height="30" rx="9"/>
    <rect x="444" y="68" width="80" height="30" rx="9"/><rect x="444" y="248" width="80" height="30" rx="9"/>
  </g>
  <path d="M88 173 Q87 110 126 95 L216 80 Q245 64 294 64 H353 Q401 64 431 80 L523 95 Q554 111 555 173 Q554 235 523 251 L431 266 Q401 282 353 282 H294 Q245 282 216 266 L126 251 Q87 236 88 173Z" fill="url(#car-shell)" stroke="#77b5c8" stroke-width="2.3"/>
  <path d="M216 91 199 126V220L216 255M431 91 448 126V220L431 255M253 86H394L415 118H233ZM253 260H394L415 228H233Z" fill="none" stroke="#45667a" stroke-width="1.5"/>
  <path d="M105 126 127 111 161 108M105 220 127 235 161 238M540 126 519 111 485 108M540 220 519 235 485 238" fill="none" stroke="#bceff2" stroke-width="4" stroke-linecap="round"/>
  <g fill="none" stroke="#5fe4df" stroke-width="2.5" stroke-linejoin="round"><path d="M182 173H265M375 173H458"/><path d="M320 148V119" stroke-dasharray="5 5"/></g>
  <g fill="#5fe4df"><circle cx="182" cy="173" r="4"/><circle cx="265" cy="173" r="4"/><circle cx="375" cy="173" r="4"/><circle cx="458" cy="173" r="4"/></g>
  <g fill="#0c1b2b" stroke="#5fe4df" stroke-width="1.5">
    <rect x="120" y="144" width="100" height="58" rx="9"/><rect x="420" y="144" width="100" height="58" rx="9"/>
    <rect x="265" y="148" width="110" height="50" rx="9"/>
  </g>
  <g fill="#e9f9ff" font-family="system-ui,sans-serif" font-size="15" font-weight="650" text-anchor="middle">
    <text x="170" y="167">ZONE A</text><text x="470" y="167">ZONE B</text><text x="320" y="179">GATEWAY</text>
  </g>
  <g fill="#a2c6d9" font-family="system-ui,sans-serif" font-size="12" text-anchor="middle"><text x="170" y="185">RT core</text><text x="470" y="185">RT core</text></g>
  <rect x="250" y="84" width="140" height="35" rx="7" fill="#1e2939" stroke="#ffbf69"/>
  <text x="320" y="106" fill="#ffda9d" font-family="system-ui,sans-serif" font-size="12" font-weight="650" text-anchor="middle">Optional host / broker</text>
  <g fill="#a2c6d9" font-family="system-ui,sans-serif" font-size="11.5" text-anchor="middle"><text x="320" y="225">SELECTED VEHICLE NETWORK BINDINGS</text><text x="320" y="242">CAN / Ethernet · illustrative topology</text></g>
  <g font-family="system-ui,sans-serif" font-size="11" fill="#c1d9e7"><text x="26" y="39">P-ZONAL / P-HPC · CONCEPT</text><text x="614" y="39" text-anchor="end">NOT LIVE</text><text x="320" y="316" text-anchor="middle">Product owns vehicle-level safety and security decisions</text></g>
</svg>"""

def automotive_home(site: Site, lang: str = "en") -> str:
    count = site.counts
    profile_count = sum(len(rows) for _, rows in PROFILES)
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<title>ZARC | Software-defined vehicle engineering and verification</title>
{publication_meta(site)}
<meta name="description" content="Explore ZARC, an open-source automotive engineering project for software-defined vehicles, supplier interoperability, portable runtime development and verification.">
<meta property="og:site_name" content="ZARC Labs">
<meta property="og:type" content="website">
<meta property="og:title" content="ZARC | Software-defined vehicle engineering and verification">
<meta property="og:description" content="Vendor-neutral automotive engineering requirements, architecture and candidate verification software.">
<meta property="og:url" content="{public_url('')}">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="ZARC | Software-defined vehicle engineering and verification">
<meta name="twitter:description" content="Explore automotive engineering requirements, architecture and candidate verification software.">
<link rel="canonical" href="{public_url('')}"><link rel="alternate" hreflang="de" href="{public_url('de/index.html')}"><link rel="icon" href="favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#080f1b"><link rel="stylesheet" href="executive.css"><script defer src="executive.js"></script><script defer src="experience.js"></script><script defer src="vendor/three.min.js"></script><script defer src="lab.js"></script></head>
<body class="executive"><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="frame nav"><a class="brand" href="#position"><span class="mark">Z</span>ZARC</a>
<nav aria-label="Primary"><a href="start.html">Start here</a><a href="#glance">Diagrams</a><a href="architecture.html">Architecture</a><a href="#plain-words">Plain words</a><a href="engineering-studio.html">Studio</a><a href="#ecosystem">Profiles</a><a href="#value">Business value</a><a href="#journey">Evidence</a></nav>
<a class="button small outline" href="{REPO}">GitHub ↗</a></div></header>
<main id="main">
<section class="hero frame lab-hero" id="position"><div class="hero-copy"><p class="eyebrow"><span class="dot"></span> OPEN ENGINEERING / CAR SOFTWARE</p>
<h1><em>ZARC</em> &mdash; car software that shows its work.</h1>
<p class="lead">ZARC is a free, open rulebook for car software. Today every maker writes its own rules, so the same part gets tested again at each handover. ZARC writes the rules once and keeps the proof beside them. Nothing here is signed off yet: read the plain tour, look at the drawings, or take the code.</p>
</div>
<figure class="project-poster"><img src="assets/zarc-hero.webp" alt="ZARC concept artwork: connected software-defined vehicle, engineering tools, traceability and verification" width="1672" height="941" decoding="async" fetchpriority="high"><figcaption>Concept artwork illustrating the ZARC vision; not a product screenshot or acceptance claim.</figcaption></figure>
<figure class="hero-art lab-art" id="vehicle-scene" data-topology="zonal" data-zarc="on" data-lab-mode="architecture">
<div class="lab-header"><div><p class="eyebrow"><span class="dot"></span> ZARC INNOVATION LAB</p><h2>SDV architecture explorer</h2></div><div class="lab-status"><span>CONCEPT SIMULATION</span><strong>NOT LIVE</strong></div></div>
<div class="lab-toolbar scene-controls" id="lab-mode-controls" role="group" aria-label="Vehicle exploration mode">
<button type="button" data-lab-mode="architecture" aria-pressed="true">Architecture</button><button type="button" data-lab-mode="buses" aria-pressed="false">Bus topology</button><button type="button" data-lab-mode="flow" aria-pressed="false">Data flow</button><button type="button" data-lab-mode="zones" aria-pressed="false">Zones</button><button type="button" data-lab-mode="services" aria-pressed="false">Services</button></div>
<div class="lab-scene-layout"><div class="vehicle-viewport lab-viewport" id="vehicle-viewport"><canvas id="vehicle-canvas" hidden role="img" aria-label="Interactive three-dimensional sedan on a laboratory display platform. Rotate and zoom using the provided controls. Conceptual component placements and simulated bus activity."></canvas><div id="lab-fallback" class="lab-fallback"><strong role="status" aria-live="polite">Loading 3D architecture...</strong><p>The interactive architecture model is starting.</p><noscript><p>JavaScript is disabled; the 3D view cannot start. Use the architecture links below.</p></noscript><a href="#architecture-overview">Explore the complete stack ↓</a></div><div id="lab-hotspots" class="lab-hotspots" hidden></div><div id="lab-overlay" class="lab-overlay" hidden><span id="lab-zarc-state">OPTIONAL ZARC · ON</span><span id="lab-view-label">TRANSPARENT VIEW</span></div></div>
<aside class="lab-side"><h3>Communication</h3><div class="bus-legend" role="group" aria-label="Illustrative communication layer filters"><button type="button" data-bus="ethernet" aria-pressed="true"><i class="swatch ethernet"></i><span>Automotive Ethernet<small>Backbone</small></span></button><button type="button" data-bus="service" aria-pressed="true"><i class="swatch service"></i><span>SOME/IP<small>Candidate service overlay</small></span></button><button type="button" data-bus="can" aria-pressed="true"><i class="swatch can"></i><span>CAN / CAN FD<small>Local control network</small></span></button><button type="button" data-bus="lin" aria-pressed="true"><i class="swatch lin"></i><span>LIN<small>External illustrative link</small></span></button><button type="button" data-bus="ipc" aria-pressed="true"><i class="swatch ipc"></i><span>IPC<small>Local processor boundary</small></span></button></div><div class="lab-boundary"><h3>Authority boundary</h3><p>Local control remains product-owned. Host and cloud are optional. AI proposals are advisory.</p></div><div class="lab-selection"><p class="overline">SELECTED COMPONENT</p><strong id="lab-selected">Zone controllers</strong><p id="component-info" aria-live="polite">Select a component or network to inspect the conceptual placement.</p></div><p class="lab-note">Illustrative routes and packets only; no physical wiring or timing claim.</p></aside></div>
<div class="lab-control-dock"><div class="scene-controls model-controls" id="model-controls" hidden role="group" aria-label="3D camera and vehicle material controls"><button type="button" data-view="left" aria-label="Rotate left">↶</button><button type="button" data-view="right" aria-label="Rotate right">↷</button><button type="button" data-view="up" aria-label="Raise camera">↑</button><button type="button" data-view="down" aria-label="Lower camera">↓</button><button type="button" data-view="zoom-in" aria-label="Zoom in">＋</button><button type="button" data-view="zoom-out" aria-label="Zoom out">−</button><button type="button" data-view="front" hidden>Front</button><button type="button" data-view="rear" hidden>Rear</button><button type="button" data-view="cutaway" aria-pressed="true">Cutaway</button><button type="button" data-view="reset">Reset</button></div>
<div class="scene-controls" role="group" aria-label="Illustrative vehicle topology"><button type="button" data-topology-button="distributed" aria-pressed="false">Distributed</button><button type="button" data-topology-button="zonal" aria-pressed="true">Zonal</button><button type="button" data-topology-button="central" aria-pressed="false">Central + AI</button></div><div class="scene-meta"><button type="button" id="zarc-toggle" aria-pressed="true">ZARC option: on</button><button type="button" id="motion-toggle" aria-pressed="false">Pause animation</button></div></div>
<div id="component-controls" class="scene-controls component-controls" hidden role="group" aria-label="Vehicle components"></div>
<figcaption id="topology-caption">Zone controllers and optional host. ZARC adoption is conceptual; no live telemetry.</figcaption></figure><div class="lab-after"><div class="actions"><a class="button" href="start.html">Start here &darr;</a><a class="button outline" href="#glance">See the drawings</a><a class="button outline" href="#plain-words">Plain words</a><a class="button outline" href="engineering-studio.html">Open Engineering Studio</a></div>
<div class="status">{status_tags(site)}</div></div></section>
<div class="frame metrics"><div><strong>{profile_count}</strong><span>Draft deployment profiles</span></div><div><strong>{count['requirements']}</strong><span>Controlled requirements</span></div><div><strong>{count['components']}</strong><span>Draft architecture components</span></div><div><strong>Apache-2.0</strong><span>Default licence · MIT grant preserved</span></div></div>
{start_here_links()}
{glance_section()}
{plain_words_section(site.checkout)}
<section class="frame section" id="architecture-overview"><div class="section-head"><p class="eyebrow">01 / THE ARCHITECTURE</p><h2>One specification.<br>Three ways in.</h2><p>Three adoption paths. No mandatory platform replacement.</p></div>
<div class="ecosystem"><div class="ecosystem-top"><span>OEMs</span><span>Tier 1 / Tier 2</span><span>Tool &amp; silicon providers</span><span>Independent assessors</span></div><div class="spec"><strong>ZARC open specification</strong><span>Versioned contracts · profiles · governance · evidence</span></div>
<div class="stack-grid visual-stack"><article class="panel"><div class="overline">H0 / H1 / D · OFFLINE</div><h3>Engineering exchange</h3><ol class="layers"><li>Existing engineering tools</li><li>Read-only adapters &amp; semantic mapping</li><li>Scoped exchange packages &amp; provenance</li><li>Independent verification &amp; decision</li><li>Specification and conformance tooling</li></ol></article>
<article class="panel"><div class="overline">LAB / P · EMBEDDED REFERENCE</div><h3>Complete ZARC stack</h3><ol class="layers"><li>Portable application logic</li><li>Lifecycle &amp; optional profile services</li><li>Contract runtime · transport · evidence</li><li>Native Zephyr kernel &amp; drivers</li><li>MCU / SoC · board support</li></ol></article>
<article class="panel external"><div class="overline">EXTERNAL / PRODUCT OWNED</div><h3>Existing ecosystems</h3><ol class="layers"><li>OEM &amp; proprietary platforms</li><li>AUTOSAR-based stacks</li><li>Linux / Android Automotive</li><li>External cloud, broker &amp; silicon runtime</li><li>Declared adapters and contracts</li></ol></article></div>
<div class="spec bottom"><strong>Shared evidence model</strong><span>Identity · applicability · traceability · independent recipient decision</span></div></div>
<div class="adoption-explorer" id="adoption-explorer" data-mode="selective"><div class="scene-controls" role="group" aria-label="Illustrative adoption path"><button type="button" data-adoption="reference" aria-pressed="false">Reference stack</button><button type="button" data-adoption="selective" aria-pressed="true">Selective integration</button><button type="button" data-adoption="exchange" aria-pressed="false">Exchange only</button></div><div class="adoption-map" aria-live="polite"><div class="adoption-node existing"><span>EXISTING</span><strong>Product stack</strong></div><div class="adoption-connector" aria-hidden="true">↔</div><div class="adoption-node selected"><span>OPTIONAL</span><strong id="adoption-label">ZARC components</strong></div><div class="adoption-connector" aria-hidden="true">↔</div><div class="adoption-node"><span>SHARED</span><strong>Contracts &amp; evidence</strong></div></div><p id="adoption-caption" class="fine">Compose selected ZARC components alongside the existing stack; admission is configuration-specific.</p><noscript><p>Other options: evaluate the applicable reference stack, or retain native tools and exchange evidence offline.</p></noscript></div>
<p class="fine">Candidate integration paths, not validated compatibility. Runtime authority remains product-owned. New to the terms here? <a href="#plain-words">Plain words for H0, H1, SIL, HIL and evidence</a>. <a href="{REPO}/tree/{site.checkout}/docs/architecture">Architecture on GitHub ↗</a></p>
<div id="why" class="exchange"><h3>Keep the tools. Connect the evidence.</h3><ol><li>Native export</li><li>Read-only mapping</li><li>Scoped package</li><li>Recipient verification</li><li>Independent decision</li></ol><p class="fine">Local H0 checks do not substitute for independent H1 acceptance.</p></div></section>
<section class="section band" id="ecosystem"><div class="frame"><div class="section-head"><p class="eyebrow">02 / ADOPTION PROFILES</p><h2>Fit the vehicle.<br>Not the other way around.</h2><p>{profile_count} draft profiles. Select a domain or component to explore optional ZARC integration.</p></div>{profile_cards()}<p class="fine">Profiles select applicable components; they are not validated configurations. AI is advisory and Android Automotive has no real-time or safety authority. <a href="#plain-words">What do SOME/IP, CAN, LIN, DBC, LDF and ARXML mean?</a> <a href="{REPO}/blob/{site.checkout}/docs/architecture/30-deployment-profiles.md">Controlled profile catalogue ↗</a></p></div></section>
<section class="frame section" id="future"><div class="section-head"><p class="eyebrow">03 / FUTURE MOBILITY</p><h2>Designed for coexistence<br>and evolution.</h2><p>Coexistence, not forced migration.</p></div>
<div class="era-grid"><article class="panel"><div class="overline">EXISTING</div><div class="topology distributed"><i></i><i></i><i></i><i></i><i></i><i></i></div><h3>Distributed ECUs</h3><p>Existing controllers and networks.</p><span class="optional">Optional adapters &amp; evidence</span></article>
<article class="panel"><div class="overline">TRANSITION</div><div class="topology zonal"><i></i><i></i><b>HPC</b><i></i><i></i></div><h3>Zonal &amp; domain</h3><p>Local control and central services.</p><span class="optional">Optional runtime &amp; contracts</span></article>
<article class="panel"><div class="overline">EMERGING</div><div class="topology central"><b>HPC</b><i>CPU</i><i>GPU</i><i>NPU</i><i>DSP</i></div><h3>AI-enabled SDV</h3><p>Heterogeneous compute and advisory AI.</p><span class="optional">Optional policy &amp; interoperability</span></article></div>
<div class="lifecycle" aria-label="Conceptual vehicle lifecycle"><div><span aria-hidden="true">◇</span><b>Design</b></div><div><span aria-hidden="true">◎</span><b>Simulate</b></div><div><span aria-hidden="true">▦</span><b>Manufacture</b></div><div><span aria-hidden="true">↗</span><b>Deploy</b></div><div><span aria-hidden="true">↻</span><b>Update</b></div><div><span aria-hidden="true">＋</span><b>Service</b></div></div><div class="lifecycle-rail">Optional ZARC contracts · exchange · evidence across lifecycle</div><div class="feature-grid"><article><span class="symbol">◎</span><h3>Virtual engineering</h3><p>Digital twins and SIL/HIL exchange; simulated results remain distinct.</p></article><article><span class="symbol">↻</span><h3>Connected lifecycle</h3><p>External cloud, fleet, update and diagnostic integration.</p></article><article><span class="symbol">◇</span><h3>Assurance</h3><p>Safety and security mechanisms with product-owned decisions.</p></article><article><span class="symbol">⊞</span><h3>Beyond passenger cars</h3><p>Off-highway, manufacturing and industrial profiles.</p></article></div><p class="fine"><a href="{REPO}/blob/{site.checkout}/docs/architecture/29-external-alignment.md">Industry alignment and open gaps ↗</a></p></section>
<section class="section band" id="value"><div class="frame"><div class="section-head"><p class="eyebrow">04 / BUSINESS VALUE</p><h2>Less repeated effort.<br>More reusable evidence.</h2><p>Explore hypothetical cost drivers. No measured ZARC savings.</p></div>
<div class="cost-grid"><div class="panel calculator"><h3>Explore your own scenario</h3><p class="fine">Illustrative inputs over the same lifecycle horizon. No forecast.</p><label for="baseline-cost">Existing workflow cost (€)</label><input id="baseline-cost" type="number" min="0" max="1000000000000" step="10000" value="1000000"><label for="reduction">Assumed gross reduction (%) <output id="reduction-label" for="reduction">20%</output></label><input id="reduction" type="range" min="0" max="60" step="1" value="20"><label for="adoption-cost">Additional adoption and migration cost (€)</label><input id="adoption-cost" type="number" min="0" max="1000000000000" step="10000" value="100000"></div>
<div class="panel result" aria-live="polite"><div class="overline">HYPOTHETICAL NET DIFFERENCE</div><strong class="cost-number" id="net-cost">€100,000</strong><span id="net-percent">10.0% of baseline</span><svg id="cost-waterfall" viewBox="0 0 400 220" role="img" aria-labelledby="waterfall-title"><title id="waterfall-title">Illustrative cost waterfall: baseline 1 million euros, gross benefit 200,000, adoption 100,000, assisted cost 900,000</title><path d="M12 176H388" stroke="#698394" stroke-width="1"/><g stroke="#3b5567" stroke-dasharray="4 4"><path id="wf-link-1" d="M78 26H116"/><path id="wf-link-2" d="M178 56H216"/><path id="wf-link-3" d="M278 41H316"/></g><rect id="wf-base" x="16" y="26" width="62" height="150" rx="4" fill="#8095a8"/><rect id="wf-gross" x="116" y="26" width="62" height="30" rx="4" fill="#4dd9b9"/><rect id="wf-adopt" x="216" y="41" width="62" height="15" rx="4" fill="#f3b66b"/><rect id="wf-net" x="316" y="41" width="62" height="135" rx="4" fill="#56bfe3"/><g fill="#dbeaf2" font-size="12" text-anchor="middle"><text x="47" y="195">Baseline</text><text x="147" y="195">Gross benefit</text><text x="247" y="195">Adoption</text><text x="347" y="195">Assisted</text></g></svg><div class="waterfall-values"><div><span>Baseline</span><b id="baseline-label">€1,000,000</b></div><div><span>Gross benefit</span><b id="gross-label">€200,000</b></div><div><span>Adoption</span><b id="adopt-label">€100,000</b></div><div><span>Assisted</span><b id="assisted-label">€900,000</b></div></div><p class="fine">Assisted cost = baseline × (1 − assumed reduction) + adoption cost. Negative difference means extra cost.</p><noscript><p>Enable JavaScript to change this example.</p></noscript></div></div>
<div class="drivers"><span>Integration</span><span>Porting</span><span>Verification</span><span>Maintenance</span><span>Migration &amp; exit</span></div><p class="fine">Matched trials · equivalent assurance · participant-specific costs required. <a href="{REPO}/blob/{site.checkout}/docs/architecture/26-commercial.md">Measurement plan ↗</a></p></div></section>
<section class="frame section" id="journey"><div class="section-head"><p class="eyebrow">05 / ROADMAP &amp; EVIDENCE</p><h2>Evidence before claims.</h2><p>Gated progression. No calendar promises.</p><p>Maintainer decision: {e(site.maintainer_status)}. Formal signing and independent review are separate gates.</p></div>
<ol class="timeline"><li><span>01</span><strong>Requirements</strong><small>{e(site.approval['decision']['status'])}</small></li><li><span>02</span><strong>Architecture</strong><small>{e(site.architecture_baseline["architecture_baseline"])}</small></li><li><span>03</span><strong>Local H0</strong><small>Candidate prototype</small></li><li><span>04</span><strong>Independent H1</strong><small>Acceptance NOT RUN</small></li><li><span>05</span><strong>LAB / profiles</strong><small>Configuration-specific evidence required</small></li><li><span>06</span><strong>Pilots / recognition</strong><small>Not demonstrated</small></li></ol>
<div class="evidence panel"><div><div class="overline">CONTROLLED REQUIREMENT VERIFICATION</div><strong>{count['evidence_run']} / {count['requirements']}</strong><progress aria-label="Requirements with run evidence" value="{count['evidence_run']}" max="{count['requirements']}"></progress></div><div><div class="overline">PRODUCT ACCEPTANCE</div><strong>{e(site.approval["decision"]["acceptance_evidence"])}</strong><p>No product qualification or certification claim.</p></div></div><p class="fine">Current register and architecture at the build commit. <a href="{REPO}/tree/{site.checkout}/docs/requirements">Inspect requirements and evidence ↗</a></p></section>
<section class="frame contact" id="inspect"><div id="participate"><p class="eyebrow">OPEN COLLABORATION</p><h2>Build the next chapter with evidence.</h2><p>For OEMs, suppliers, researchers and engineering teams.</p></div><a class="button" href="{REPO}">Explore GitHub ↗</a></section></main>
<footer class="frame footer"><a class="brand" href="#position"><span class="mark">Z</span>ZARC</a><span>Open architecture · Apache-2.0 default · Draft · Acceptance NOT RUN</span><a href="start.html">Start here</a><a href="architecture.html">Architecture</a><a href="glossary.html">Register vocabulary</a><a href="transparency.html">Transparency</a><a href="{REPO}/issues">Discuss ↗</a><a href="{REPO}/blob/{site.checkout}/LICENSE">Licence ↗</a><a href="{REPO}/releases">Releases ↗</a><a href="https://github.com/zarc-labs/ZARC-Studio">ZARC Studio</a><a href="https://github.com/zarc-labs">ZARC Labs</a><a href="de/index.html" lang="de">Deutsch</a></footer>
</body></html>"""
