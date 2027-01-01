# SPDX-License-Identifier: Apache-2.0
"""Plain-language landing surfaces: entry points, the diagram gallery, and the word list.

The executive landing page is authored in :mod:`website.overview`; this module holds the
new reader-facing copy so ``overview.py`` keeps its structure and the prose stays reviewable
in one place. Every claim here restates a governance state the page already publishes; no
pending, draft or NOT RUN state is upgraded, and no capability is asserted that the registers
do not record.
"""
from __future__ import annotations

from .data import REPO

# Pre-rendered architecture views the build publishes under ``architecture/views/``.
# Widths and heights are the ``viewBox`` of each committed SVG, so the gallery reserves the
# right space before the image decodes. Captions describe the committed ``.mmd`` content.
GLANCE_VIEWS = (
    {
        "view": "VIEW-001-context",
        "title": "Who deals with whom",
        "width": 1091, "height": 591,
        "caption": "A car maker, its suppliers, its tools and an outside reviewer each hand "
                   "something to ZARC. The vehicle keeps its own safety case.",
        "alt": "Draft context diagram. A ZARC platform boundary sits between OEM engineering, "
               "tier suppliers, engineering tools, an HPC host, fleet services, standards bodies "
               "and an independent assessor, and hands contracts and evidence to the vehicle "
               "product, which owns its own safety and security case.",
    },
    {
        "view": "VIEW-023-zonal-hpc-topology",
        "title": "Inside the car",
        "width": 925, "height": 890,
        "caption": "Two small controllers handle the wires near the doors and wheels. One bigger "
                   "computer handles the heavy jobs. An older unit keeps working through a bridge.",
        "alt": "Draft zonal topology. A central compute node links to zone A and zone B over "
               "automotive Ethernet, zone A links to a legacy controller over CAN, the zones read "
               "sensors and drive an actuator safe-state path, and all three record evidence.",
    },
    {
        "view": "VIEW-011-evidence-lifecycle",
        "title": "How a proof is made and kept",
        "width": 1527, "height": 194,
        "caption": "One result is recorded, packed, checked by someone outside the team, then kept "
                   "or deleted. A check can never vote acceptance for the receiver.",
        "alt": "Draft evidence lifecycle. Capture leads to an evidence record, a package, "
               "independent verification, a reuse contract and a recipient acceptance decision by "
               "a named reviewer, ending in retention and deletion.",
    },
    {
        "view": "VIEW-017-traceability",
        "title": "The paper trail",
        "width": 1072, "height": 378,
        "caption": "A customer need, the rule it became, the part that meets it, the test that "
                   "would prove it, and the reviewer who decides. A rejected result goes back.",
        "alt": "Draft traceability chain. A stakeholder need leads to a requirement, a capability, "
               "a component and an interface or decision, with a verification strategy, an evidence "
               "record and independent acceptance feeding back to the requirement.",
    },
)

# Terms the landing page uses and a reader has no other way to look up on that page.
# Deliberately not a claim that ``glossary.html`` defines these: that page publishes the
# controlled activation conditions and qualifiers of the requirements register.
WORDS = (
    ("Software-defined vehicle", "A car whose features come from software you can change, "
     "not from a fixed box that only does one job."),
    ("OEM, Tier 1, Tier 2", "The brand that sells the car, the companies that supply it, "
     "and the companies that supply them."),
    ("ECU, controller", "A small computer in the car that runs one job, such as a window "
     "or a brake."),
    ("Zonal", "Wiring grouped by the area of the car it sits in, instead of by the part it drives."),
    ("HPC", "The one powerful computer in the middle that takes the heavy jobs the small ones cannot."),
    ("CAN, LIN, Ethernet, SOME/IP", "Names for how parts talk to each other. CAN and LIN are slow "
     "and cheap; Ethernet is fast; SOME/IP is one common way to send requests over it."),
    ("DBC, LDF, ARXML", "Description files existing engineering tools already produce. ZARC reads "
     "them; it does not ask you to replace your tools."),
    ("SIL, HIL", "Testing in a simulator (SIL), or testing on real hardware on a bench (HIL). "
     "Neither one is a car on a road."),
    ("H0, H1", "H0 means we checked it here. H1 means someone outside checked it too. "
     "The two are never mixed on this site."),
    ("Evidence", "A record that says a check ran, on exactly what, and what it returned."),
    ("Draft, candidate", "Work in the open for review. Not a finished part, and not for use in a car."),
    ("NOT RUN", "Nobody has run this yet. The page says so out loud instead of staying quiet."),
)


def glance_cards() -> str:
    """The four committed diagrams, as ``<img>`` with plain captions."""
    cards = []
    for item in GLANCE_VIEWS:
        source = "architecture/views/" + item["view"] + ".svg"
        cards.append(
            '<figure class="glance-card"><a href="' + source + '">'
            '<img src="' + source + '" alt="' + item["alt"] + '" '
            'width="' + str(item["width"]) + '" height="' + str(item["height"]) + '" '
            'loading="lazy" decoding="async"></a>'
            '<figcaption><b>' + item["title"] + "</b><span>" + item["caption"] + "</span>"
            "<em>" + item["view"] + "</em></figcaption></figure>"
        )
    return "".join(cards)


def glance_section() -> str:
    return (
        '<section class="frame section" id="glance"><div class="section-head">'
        '<p class="eyebrow">THE PICTURES</p>'
        "<h2>See it before you read it.</h2>"
        "<p>Four drawings of the same system, each with one plain caption. They are draft views "
        "of a proposed design, not a built product.</p></div>"
        '<div class="glance-grid">' + glance_cards() + "</div>"
        '<p class="fine">Pick any drawing to open it full size. Twenty more views, and the text '
        'source of each, are on the architecture page. '
        '<a href="architecture.html">Open the architecture views &#8599;</a></p></section>'
    )


OAIF_PLAIN = (
    "OAIF &mdash; Open Automotive Interface Framework &mdash; is the separate, upstream rulebook "
    "for the interfaces themselves, so a team can use those interfaces without taking our runtime "
    "or our tools."
)


def oaif_note(checkout: str) -> str:
    """One accurate OAIF sentence, its real status, and revision-pinned sources."""
    return (
        '<div class="oaif-note"><h3>One more name: OAIF</h3><p>' + OAIF_PLAIN + "</p>"
        '<p class="fine">OAIF 7.0.0 is the normative interface baseline here: one exact upstream '
        "commit, which the authority and contract commands in this repository resolve against. The "
        "pinned historical declaration authority and the separate edition 6 candidate path for the "
        "virtual Genesis campaign are superseded candidate and vendored surfaces kept as evidence, "
        "not alternate execution paths, and their disposition is an open owner decision. "
        "Cross-implementation checks and that campaign are NOT RUN at this revision; no candidate "
        'check authorizes a product cutover, conformance or independent qualification. '
        '<a href="https://github.com/zarc-labs/OAIF" rel="external '
        'noopener">OAIF on GitHub &#8599;</a> &middot; <a href="' + REPO + "/blob/" + checkout +
        '/docs/oaif-consumption.md" rel="external noopener">How ZARC consumes it &#8599;</a></p></div>'
    )


def plain_words_section(checkout: str) -> str:
    rows = "".join(
        "<div><dt>" + term + "</dt><dd>" + meaning + "</dd></div>" for term, meaning in WORDS
    )
    return (
        '<section class="frame section" id="plain-words"><div class="section-head">'
        '<p class="eyebrow">PLAIN WORDS</p>'
        "<h2>The words this page cannot avoid.</h2>"
        "<p>Short answers first, so the rest of the page makes sense. These are editor's notes, "
        "not controlled definitions.</p></div>"
        '<dl class="words-grid">' + rows + "</dl>"
        '<p class="fine">The site also keeps a controlled word list of the activation conditions '
        'and scope qualifiers the requirements register actually uses. '
        '<a href="glossary.html">Open the register vocabulary &#8599;</a></p>'
        + oaif_note(checkout) + "</section>"
    )


# Real pages the executive landing did not link. Every target is a route the build publishes
# (``website.build.MAIN_PAGES``), so each one resolves; nothing here points at a planned page.
PATHS = (
    ("start.html", "I am new to this", "Pick a role and get a short route through the site, "
     "starting from what is approved and what is not."),
    ("architecture.html", "I want to see the design", "Twenty-four drawings of the proposed "
     "system, each with its text source and its review state."),
    ("requirements.html", "I need the rules", "Search the controlled requirements register, "
     "filter it, and open a single rule with its evidence state."),
    ("transparency.html", "I want to know what is not claimed", "Risks, open gates, limits, and "
     "the difference between a maintainer decision and product acceptance."),
    ("engineering-studio.html", "I want the tooling", "The separate desktop application for "
     "engineering exchange, plus what it does and does not do."),
)


def start_here_links() -> str:
    """The entry-point band: plain questions, each answered by a page that already exists."""
    cards = "".join(
        '<a class="start-card" href="' + href + '"><span>' + question + "</span><small>" + detail
        + "</small><em>&#8594;</em></a>"
        for href, question, detail in PATHS
    )
    return (
        '<section class="frame section section-tight" id="paths"><div class="section-head">'
        '<p class="eyebrow">CHOOSE A PATH</p><h2>Where do you want to start?</h2>'
        "<p>Each of these pages already exists. Until now this front page did not link to them.</p>"
        "</div>"
        '<div class="start-grid">' + cards + "</div>"
        '<p class="fine">Prefer the source? <a href="' + REPO + '">The repository &#8599;</a> and '
        '<a href="documentation.html">the document library</a> are open. Nothing published here is '
        "an approval.</p></section>"
    )
