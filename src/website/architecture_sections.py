"""Architecture reading routes over the controlled 5.0.0 draft registers.

Explanatory diagrams are HTML/CSS or local SVGs; the published Mermaid sources
and architecture registers retain their authority. Nothing here is runtime evidence.
"""
from __future__ import annotations

import re

from .data import REPO, SCOPES, Site
from .layout import e, page, req_list, section, status_tags, table

TOPICS = [
    ("system", "01", "System architecture", "Actors, engineering exchange, specification, embedded reference and deployment boundaries.", (1, 2, 3, 4, 5, 8, 18, 20, 21, 23)),
    ("software", "02", "Software architecture", "Seven explanatory layers, component dependencies, real-time execution and service lifecycle.", (6, 7, 18, 19, 22)),
    ("hardware", "03", "Vehicle E/E and hardware", "ECUs, zonal networks, native peripherals, HPC and isolation.", (8, 9, 10, 23)),
    ("simulation", "04", "Simulation and digital twin", "Shared test scenarios, provider admission, SIL/HIL and attributable telemetry.", (15, 19)),
    ("ai", "05", "AI architecture", "Model lifecycle, input quality, bounded inference and policy-gated proposals.", (16, 24)),
    ("assurance", "06", "Safety, security and updates", "Allocated supervision, trust boundaries, staged updates and diagnostics.", (12, 13, 14)),
    ("evidence", "07", "Engineering evidence", "Independent handoff, traceability, provenance and separate acceptance.", (11, 17, 20, 21)),
    ("technology", "08", "Technology and deployment", "Provider selection, profile scope, implementation gates and open decisions.", (4, 8, 18, 20)),
    ("components", "09", "Component explorer", "All logical components, capabilities, interfaces, decisions and exact allocated requirements.", ()),
    ("interfaces", "10", "Interface explorer", "All interface contracts, providers, consumers, timing, errors and planned verification.", ()),
]
TOPIC_BY_KEY = {topic[0]: topic for topic in TOPICS}

def url(key):
    return f"architecture-{key}.html"

def source(site, file):
    return f'<a href="{REPO}/blob/{e(site.checkout)}/docs/architecture/5.0.0/{e(file)}">{e(file)}</a>'

def hub():
    cards = "".join(
        f'<a class="arc-route" href="{url(key)}"><span class="arc-index">{number} / DRAFT</span>'
        f'<strong>{e(title)}</strong><span>{e(desc)}</span><span class="arc-route-action">Explore view →</span></a>'
        for key, number, title, desc, _ in TOPICS
    )
    return section("Explore the architecture", f'<div class="arc-route-grid">{cards}</div>', anchor="architecture-explorer", kicker="Engineering atlas")

def links(values, prefix, destination, known):
    parts = re.split(r"([;,])", values or "")
    return "".join(
        f'<a class="mono" href="{destination}#{e(part.strip())}">{e(part.strip())}</a>'
        if part.strip().startswith(prefix) and part.strip() in known else e(part)
        for part in parts
    )

def component_links(site, values):
    return links(values, "CMP-", url("components"), site.component_by_id)

def interface_links(site, values):
    return links(values, "INT-", url("interfaces"), {r["Interface_ID"] for r in site.interfaces})

def capability_links(site, values):
    return links(values, "CAP-", "architecture.html", site.capability_by_id)

def nav(key):
    items = "".join(f'<a href="{url(k)}"' + (' aria-current="page"' if k == key else '') + f'>{e(title)}</a>' for k, _, title, _, _ in TOPICS)
    return f'<nav class="arc-subnav" aria-label="Architecture topics"><a href="architecture.html">Architecture index</a>{items}</nav>'

def frame(title, content, note="Explanatory view of the draft; not an implemented system."):
    return f'<figure class="arc-figure"><figcaption><strong>{e(title)}</strong></figcaption>{content}<p class="arc-figure-note">{e(note)}</p></figure>'

def node(title, desc, kind=""):
    return f'<div class="arc-node {e(kind)}"><strong>{e(title)}</strong><span>{e(desc)}</span></div>'

def chain(items, vertical=False):
    return '<ol class="arc-chain' + (' arc-vertical' if vertical else '') + '">' + "".join(f'<li>{node(title, desc)}</li>' for title,desc in items) + '</ol>'

def bullets(items):
    return '<ul class="arc-bullets">' + "".join(f'<li>{e(item)}</li>' for item in items) + '</ul>'

def facts(items):
    return '<dl class="arc-facts">' + "".join(f'<div><dt>{e(label)}</dt><dd>{value}</dd></div>' for label,value in items) + '</dl>'

def chapter(site, filenames):
    return '<p class="arc-source">Controlled sources: ' + " · ".join(source(site, f) for f in filenames) + '</p>'

def views(site, numbers):
    by_id = {v.view_id: v for v in site.views}
    figures = []
    for number in numbers:
        v = by_id[f"VIEW-{number:03}"]
        path = f"architecture/views/{e(v.svg)}"
        figures.append(f'<figure class="view-card"><a class="view-frame" href="{path}" aria-label="Open {e(v.view_id)} at full size"><img src="{path}" alt="{e(v.view_id)}: {e(v.name)}" loading="lazy" data-zoom></a><figcaption><strong>{e(v.view_id)} · {e(v.name)}</strong><span>{e(v.concerns)}</span><span><a href="{path}">Full-size SVG</a> · <a href="architecture/views/{e(v.mmd)}">Mermaid source</a> · <a href="architecture.html#{e(v.view_id)}">View register</a></span></figcaption></figure>')
    return section("Controlled architecture views", '<div class="view-grid">' + "".join(figures) + '</div><p class="note">These are the existing rendered draft views; their Mermaid sources retain authority.</p>', anchor="controlled-views", kicker="Architecture source")

def system(site):
    exchange = frame("H0 / H1 · offline engineering exchange", chain([
        ("Supplier native tools", "Authorized read-only export"),
        ("Adapter and validation", "Origin, version, units, conflicts and loss"),
        ("Scoped exchange package", "Identity, digests, validity and provenance"),
        ("Independent recipient", "Verify and make a separate decision"),
    ]), "No vehicle runtime or hosted account is needed for H0. H1 adds an independent recipient.")
    stack = frame("System boundary · specification and reference", '<div class="arc-twin-lanes"><div>' + node("Engineering specification", "Schema, profiles and conformance · D / R") + node("Offline tooling", "Adapters, verifier and governance · H0 / H1") + '</div><div>' + node("Embedded reference", "Portable services, typed runtime and resource ownership · LAB") + node("Selectable deployment profiles", "Zonal, host, safety, update, AI and virtual · P") + '</div></div>' + node("Shared contract and evidence model", "Explicit configuration identity, traceability and independent verification", "arc-wide") + node("External product responsibility", "Vehicle-level safety/security, native tool rights, independent acceptance and recognition", "arc-boundary"))
    return section("Two products, one evidence model", exchange+stack+bullets([
        "H0 is the first adoptable increment: a synthetic local input check with read-only access.",
        "The stable specification is independently implementable; the embedded reference demonstrates selected profiles.",
        "The product retains physical authority, regulatory decisions and vehicle-level safety/security responsibility.",
        "The native real-time reference uses Zephyr; ZARC is not another operating system.",
    ])+chapter(site, ["01-context-and-scope.md", "05-system-architecture.md"]), anchor="system-boundary")

def software(site):
    layers = [
        ("L7 · Product application", "Portable domain algorithms, product policy and typed service interfaces; examples are not fixed product functions."),
        ("L6 · Selectable profile services", "Safety, security, diagnostics, update, host and bounded AI behind allocated contracts."),
        ("L5 · Service infrastructure", "Lifecycle manager, ownership registry, manifest resolver and configuration validator."),
        ("L4 · Contract runtime", "Typed invocation and events, schema and version checks, session identity and explicit errors."),
        ("L3 · Execution and communication integration", "Real-time budgets, time API, timing monitor, transport abstraction, bindings and evidence recorder."),
        ("L2 · Native Zephyr", "Kernel scheduling, threads, work queues, synchronization, native drivers and supported isolation."),
        ("L1 · Board support and silicon", "Devicetree, Kconfig, clocks, interrupts, DMA, MPU/MMU and physical peripherals."),
    ]
    dep = [
        ("Portable domain", "Contract API only", "Zephyr or vendor headers, transport drivers"),
        ("Service infrastructure", "Contracts and manifest", "Board wiring"),
        ("Contract runtime", "Time API and resource registry", "Direct transport drivers"),
        ("Binding adapters", "Transport abstraction and native drivers", "Product algorithms"),
        ("Platform integration", "Zephyr and board configuration", "Product policy"),
        ("Evidence and observation", "Runtime observation interfaces", "Physical control authority"),
        ("Offline tooling", "Files and schemas", "Embedded runtime"),
    ]
    stack = frame("Seven explanatory software layers", chain(layers, vertical=True), "Layers summarize ARC-005/006; observation is cross-cutting rather than a control dependency.")
    execution = frame("Execution capacity and observation", node("Hardware events and interrupts", "Bounded ISR work; deferred processing") + '<div class="arc-twin-lanes"><div>' + node("Reserved critical capacity", "Allocated periodic local tasks, acquisition, output and timing") + '</div><div>' + node("Bounded non-critical work", "Diagnostics, telemetry, optional AI or bulk workloads") + '</div></div>' + node("Native Zephyr scheduling and synchronization", "Priorities, declared runnable contexts, bounded stacks and queues"))
    timing = '<div class="arc-metrics"><div><strong>10 ms</strong><span>Initial G1-C-LAB deadline · <a href="requirements/ZARC-RT-010.html">RT-010</a></span></div><div><strong>≥20%</strong><span>LAB flash/RAM headroom · <a href="requirements/ZARC-RT-012.html">RT-012</a></span></div><div><strong>&lt;80%</strong><span>Nominal queue occupancy · <a href="requirements/ZARC-RT-013.html">RT-013</a></span></div></div><p class="note">These are allocated constraints, not measured performance.</p>'
    lifecycle = frame("Service lifecycle", chain([(s,"") for s in ("REGISTERED","RESOLVING","STARTING","READY","QUIESCING","STOPPED")])+node("FAULTED","Reachable from active states; contain the fault and apply the declared bounded restart policy.","arc-boundary"))
    contract = frame("Transport-neutral contract", node("Portable service","Typed request, event or observation")+node("Semantic contract and runtime","Version, units, bounds, authority, freshness, timeout and typed result")+'<div class="arc-three-lanes">'+node("Vehicle buses","CAN / CAN FD / selected LIN")+node("Ethernet","Selected SOME/IP, DDS or MQTT binding")+node("Integrated links","UART, PCIe or mailbox / IPC")+'</div>')
    return (section("Software stack and dependency direction", stack+table(["Module","May depend on","Must not depend on"], [[e(x) for x in r] for r in dep], caption="Dependency boundaries")+chapter(site, ["05-system-architecture.md","06-software-design.md"]), anchor="software-stack")
        + section("Real-time execution",execution+timing+bullets(["Declare every runnable context and bound critical-path allocations.","Do not block an ISR on remote communication or persistence.","Protect reserved capacity; observe queue occupancy, timing and memory overhead."]), anchor="execution")
        + section("Lifecycle and error behavior",lifecycle+bullets(["Startup requires valid dependencies and resource claims; failure releases initialized resources in reverse order.","Quiescence refuses new work outside scope; reset invalidates prior sessions.","Admission failures fail closed; service faults are contained; unknown physical outcomes remain unknown."]), anchor="lifecycle")
        + section("Contract and communication", contract+bullets(["An acknowledgment is not confirmation of physical effect.","A link restart invalidates that link's observations and pending assumptions.","Each selected binding declares delivery, ordering, sizing, backpressure and failure mapping."])+chapter(site, ["08-interfaces.md","09-network.md","11-deployment-runtime.md"]), anchor="communication"))

def hardware(site):
    from .overview import VEHICLE
    topology = frame("Conceptual vehicle E/E topology", VEHICLE, "Illustrative two-zone example with optional host/broker; not a mandated physical layout or real telemetry.")
    ecu = frame("ECU platform kit · CMP-030", node("Power and hardware supervision","Declared voltage/current, wake, watchdog and allocated PMIC / thermal monitoring") + '<div class="arc-three-lanes">'+node("Sensor / local I/O","GPIO, ADC, PWM, SPI and I²C where supported")+node("MCU / SoC","CPU, RAM/flash, timers, interrupts, DMA and supported isolation")+node("Vehicle network","Selected transceivers and PHYs")+'</div>'+node("Native Zephyr board integration","Pinmux, devicetree, Kconfig, time, clocks and driver bindings")+node("Product-allocated I/O and feedback","Commands and measured effect remain separate"))
    rows = [
        ("Automotive MCU","Native Zephyr, supported memory protection and watchdog, declared network interfaces"),
        ("Resource-constrained MCU","Minimal Core composition and explicit resource budgets"),
        ("Heterogeneous SoC","Admitted real-time cores and accelerator contracts"),
        ("Zonal controller","Gateway bindings, traffic classes and end-to-end budgets"),
        ("HPC / hypervisor","Trusted broker and substantiated partition isolation"),
        ("SIL / HIL host","Versioned fixtures and controlled time"),
    ]
    return section("Vehicle architecture and physical platform", topology+ecu+table(["Platform class","Architecture responsibility"],[[e(a),e(b)] for a,b in rows],caption="Reference classes, not selected hardware")+bullets(["Declare silicon revision, errata, board identity, electrical constraints, peripheral ownership and memory/DMA configuration.","The product allocates power sequencing, independent feedback, safety assumptions and fallback.","A specific PCB, pinout, semiconductor selection and BOM remain detailed-design decisions."])+chapter(site,["07-hardware-architecture.md","09-network.md","11-deployment-runtime.md"]), anchor="vehicle")

def simulation(site):
    diagram=frame("One logical scenario; distinct execution evidence",node("Versioned scenario","Logical stimuli, expected outcomes, seed and controlled time")+node("Fixture API and provider boundary","Explicit timing and fidelity declaration")+'<div class="arc-twin-lanes"><div>'+node("Virtual execution","Admitted SIL / virtual ECU / co-simulation")+node("SIMULATED evidence","Model limits, deterministic replay and provenance")+'</div><div>'+node("Physical execution","Actual controller and HIL fixture")+node("PHYSICAL evidence","Exact target, calibration and timing observations")+'</div></div>'+node("Twin exchange boundary","VSS identifiers, units, validity, epoch and provenance"),"Simulation is never promoted to physical evidence without a physical run; twin inputs have no direct resource authority.")
    return section("Virtual execution and vehicle visualization",diagram+bullets(["A selected virtual provider must be replaceable without rewriting the logical scenario.","Logical time, seed, replay and provider fidelity are explicit.","Predefine physical correlation tolerances and conditions; simulated results remain labelled.","Export only approved telemetry with bounded buffering and freshness."])+chapter(site,["14-simulation-twin.md","21-vv-strategy.md"]), anchor="simulation")

def ai(site):
    diagram=frame("Model-to-proposal authority boundary",'<div class="arc-twin-lanes"><div>'+node("Model registry","Version, authenticity, schema and evaluation")+'</div><div>'+node("Approved inputs","Quality, age, units and provenance")+'</div></div>'+node("Inference provider","Bounded resources; advisory proposal with uncertainty")+node("Policy gate","Age, validity, confidence, domain and allowed influence","arc-wide")+'<div class="arc-twin-lanes"><div>'+node("Accepted proposal","Normal typed contract and product-allocated deterministic consumer")+'</div><div>'+node("Rejected / unavailable","Record reason; independent behavior continues","arc-boundary")+'</div></div>',"No AI model receives direct physical authority or independently grants acceptance.")
    return section("AI model lifecycle and policy",diagram+bullets(["Model identity, preprocessing version, authenticity and runtime compatibility are separate from firmware identity.","Model admission checks peak memory, deadline, energy and concurrency allocations.","Evaluation covers representative datasets, uncertainty, limitations, dataset rights and operating-domain boundaries.","Unapproved online learning is disabled in production AI configurations.","AI-generated engineering work follows the same provenance, traceability and accountable review controls."])+chapter(site,["15-ai.md"]), anchor="ai-boundary")

def assurance(site):
    lifecycle=frame("Controlled update and recovery",chain([("Artifact","Identity and version"),("Admission","Authenticity, target and compatibility"),("Staging","Selected deployment unit"),("Activation","Approved sequence"),("Health verification","Observed state and readiness")])+'<div class="arc-twin-lanes"><div>'+node("Accepted","Record verified activation")+'</div><div>'+node("Failed","Approved recovery path only","arc-boundary")+'</div></div>',"Installation completion is distinct from post-activation health acceptance.")
    return section("Allocated safety and security mechanisms",'<div class="arc-twin-lanes"><article class="card"><h3>Functional safety</h3>'+bullets(["Product-owned item assumptions, FTTI and safety allocation","Supervision, watchdog, plausibility and explicit safe-state interfaces","Freedom from interference, bounded fault reaction and allocated end-to-end protection","Work products, tool confidence and independent review"])+'</article><article class="card"><h3>Cybersecurity</h3>'+bullets(["Product threat allocation and approved identity / credential providers","Authentication, authorization, cryptographic agility and selected network protection","Verified boot and signed update admission where selected","SBOM, coordinated disclosure, vulnerability lifecycle and evidence"])+'</article></div>'+chapter(site,["12-safety.md","13-security.md"])+ '<p class="note">No ASIL rating, product safety assessment, security verdict or certification is claimed.</p>',anchor="assurance")+section("Updates, diagnostics and recovery",lifecycle+bullets(["Version, compatibility and anti-rollback state are distinct.","Diagnostics expose authorized fault records, health indicators and provenance under allocated retention and resource limits.","Recovery and replacement preserve only approved compatible state and authority."])+chapter(site,["11-deployment-runtime.md"]),anchor="update-recovery")

def evidence(site):
    c=site.counts
    diagram=frame("Bidirectional engineering trace",chain([
        ("Stakeholder needs",f"{c['needs']} reviewed needs"),("Active requirements",f"{c['requirements']} requirements / {c['clauses']} clauses"),
        ("Draft architecture",f"{c['capabilities']} capabilities / {c['components']} components / {c['interfaces']} interfaces"),
        ("Detailed design and implementation","Source, configuration and hardware identities"),
        ("Verification","Method, environment, raw observations and result"),
        ("Independent recipient acceptance","Separate accountable decision"),
    ],vertical=True),"Structural allocation is not approval; controlled requirement acceptance remains NOT RUN. Scoped development test results are recorded separately.")
    return section("Evidence and independent verification",diagram+bullets(["Bind every evidence item to producing organization, tool version, requirement and verification IDs.","Capture configuration digest, environment, raw observations, artifact digests and result state.","Record validity boundaries, invalidation triggers, disclosure scope and provenance.","Preserve skipped, failed, unavailable, partial and passed execution states independently from recipient acceptance."])+chapter(site,["10-data.md","21-vv-strategy.md","traceability/traceability-report.md"]),anchor="evidence-chain")

def technology(site):
    rows=[[e(t.group),e(t.name),e(t.role),e(t.verdict),e(t.status)] for t in site.technologies]
    scopes=[[e(k),e(name),str(site.scope_counts[k]),e(desc)] for k,(name,desc) in SCOPES.items()]
    return section("Deployment classes and requirement scope",table(["Scope","Meaning","Requirements","Boundary"],scopes,caption="Counts from the active register")+ '<p class="note">Scope counts do not measure progress. Gates G0–G5 apply to declared configurations; see <a href="roadmap.html">roadmap</a>.</p>',anchor="deployment-scopes")+section("Technology evaluation",table(["Group","Technology","Role","Draft decision","Source status"],rows,caption="From ARC-016; no integration or partnership is implied")+chapter(site,["16-technology-evaluation.md","17-alternatives.md","27-readiness.md","29-external-alignment.md","30-deployment-profiles.md"]),anchor="technology-evaluation")+'<p class="note">ARC-029 records structural alignment with public SDV and AI-defined vehicle descriptions; it is not a certification or endorsement. ARC-030 names deployment profiles; no profile is a pre-validated product configuration.</p>'

def explorer_filter(label, count):
    return f'<div class="arc-search"><label for="arc-query">Search {e(label)}</label><input id="arc-query" type="search" data-arc-search placeholder="Search ID, name, responsibility or contract"><p data-arc-count aria-live="polite">{count} {e(label)}</p><noscript><p>All records remain available; use browser find.</p></noscript></div>'

def components(site):
    cards=[]
    for row in site.components:
        ident=row["Component_ID"]
        allocated=[r["Requirement_ID"] for r in site.allocations if r["Component_ID"]==ident]
        details=facts([("Subsystem",e(row["Subsystem"])),("Type",e(row["Type"])),("Applicable profiles",e(row["Applicable_Profiles"])),("Capabilities",capability_links(site,row["Capability_IDs"])),("Interfaces",interface_links(site,row["Interface_IDs"])),("Draft decision",e(row["Decision"])),("Implementation status",e(row["Implementation_Status"])),("Delegation qualifier",e(row["Delegation_Qualifier"])),("Primary allocated requirements",req_list(site,";".join(allocated)) or "None")])
        cards.append(f'<article class="arc-record" id="{e(ident)}" data-arc-record><p class="arc-index">{e(ident)} / {e(row["Subsystem"])}</p><h3>{e(row["Name"])}</h3><p>{e(row["Responsibility"])}</p>{details}</article>')
    return section("Logical component register",explorer_filter("components",len(cards))+'<div class="arc-record-grid">'+''.join(cards)+'</div><p class="note">Logical components are not necessarily separate binaries. Requirement links are generated from the exact primary allocation rows; process, document and outcome rows remain in the traceability register. Implementation status and delegation qualifier are register claims about allocation, not verification results.</p>'+chapter(site,["components.csv","traceability/requirements-traceability.csv"]),anchor="component-register")

def interfaces(site):
    cards=[]
    for row in site.interfaces:
        ident=row["Interface_ID"]
        allocated=[r["Requirement_ID"] for r in site.allocations if ident in re.split(r"[;,]",r["Interface_IDs"])]
        details=facts([("Provider",component_links(site,row["Provider"])),("Consumer",component_links(site,row["Consumer"])),("Data content",e(row["Data_Content"])),("Protocol / binding",e(row["Protocol_Binding"])),("Interaction",e(row["Interaction_Pattern"])),("Timing",e(row["Timing"])),("Error behavior",e(row["Error_Behaviour"])),("Security",e(row["Security"])),("Compatibility",e(row["Compatibility"])),("Availability",e(row["Availability"])),("Planned verification",e(row["Verification"])),("ICD",e(row["ICD_Ref"])+" · planned"),("Register requirement references",req_list(site,row["Requirements"])),("Trace allocation references",req_list(site,";".join(allocated)))])
        cards.append(f'<article class="arc-record" id="{e(ident)}" data-arc-record><p class="arc-index">{e(ident)} / DRAFT</p><h3>{e(row["Name"])}</h3><p>{e(row["Purpose"])}</p>{details}</article>')
    return section("Interface contract register",explorer_filter("interfaces",len(cards))+'<div class="arc-record-grid">'+''.join(cards)+'</div><p class="note">Wire formats and exact API signatures belong to controlled ICDs at detailed design. Candidate interface tests exist for selected functions; complete ICD verification and independent acceptance remain outstanding.</p>'+chapter(site,["08-interfaces.md","interfaces.csv"]),anchor="interface-register")

RENDERERS = {"system":system,"software":software,"hardware":hardware,"simulation":simulation,"ai":ai,"assurance":assurance,"evidence":evidence,"technology":technology,"components":components,"interfaces":interfaces}

def topic_page(site: Site, key: str) -> str:
    _,number,title,desc,numbers=TOPIC_BY_KEY[key]
    header=f'<section class="arc-head"><div class="wrap"><p class="arc-index">ZARC 5.0.0 / ARCHITECTURE / {number}</p><h1>{e(title)}</h1><p class="lead">{e(desc)}</p><div class="status-row">{status_tags(site)}</div><p class="arc-figure-note">Draft architecture; candidate implementation exists. Independent acceptance NOT RUN.</p></div></section>'
    body=header+'<div class="wrap">'+nav(key)+'</div>'+RENDERERS[key](site)
    if numbers:
        body+=views(site,numbers)
    return page(site,title=title,description=desc+" Draft architecture; acceptance NOT RUN.",path=url(key),body=body,nav="architecture",body_class="architecture-atlas")

def routes():
    # Bind key in each closure; the builder and sitemap use this same route list.
    return [(url(key), lambda site, key=key: topic_page(site,key)) for key, *_ in TOPICS]
