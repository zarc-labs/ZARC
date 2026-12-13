"""Shared HTML shell and presentation helpers."""

from __future__ import annotations

from html import escape
import re

from .data import REPO, SITE, TAG, Site, Source


NAV = [
    ("start.html", "Getting Started", "start"),
    ("industry.html", "Industry", "industry"),
    ("ecosystem.html", "Ecosystem", "ecosystem"),
    ("requirements.html", "Requirements", "requirements"),
    ("architecture.html", "Architecture", "architecture"),
    ("roadmap.html", "Roadmap", "roadmap"),
    ("prototype.html", "Prototype", "prototype"),
    ("transparency.html", "Transparency", "transparency"),
    ("partners.html", "Partners", "partners"),
    ("documentation.html", "Documentation", "library"),
]

NAV_DE = {
    "start": "Einstieg",
    "industry": "Umfeld",
    "ecosystem": "Ökosystem",
    "requirements": "Anforderungen",
    "architecture": "Architektur",
    "roadmap": "Fahrplan",
    "prototype": "Prototyp",
    "transparency": "Transparenz",
    "partners": "Partner",
    "library": "Dokumentation",
}

# Only the landing page exists in German. Every other navigation target is an
# English page, so a German label there must say which language it opens.
GERMAN_PAGES = {"de/index.html"}

CSP = (
    "default-src 'self'; base-uri 'none'; object-src 'none'; "
    "img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "font-src 'self'; form-action 'none'"
)

REQ_TOKEN = re.compile(r"ZARC-[A-Z0-9][A-Z0-9-]*")


def public_url(path: str) -> str:
    if path.endswith("index.html"):
        path = path[: -len("index.html")]
    return f"{SITE}/{path}" if path else f"{SITE}/"


def e(value: str) -> str:
    return escape(str(value), quote=True)


def badge(text: str, kind: str = "neutral") -> str:
    return f'<span class="tag tag-{kind}">{e(text)}</span>'


def publication_meta(site: Site) -> str:
    return "\n".join(
        f'<meta name="{e(name)}" content="{e(value)}">'
        for name, value in site.publication_metadata.items()
    )


def status_tags(site: Site) -> str:
    decision = site.approval["decision"]
    owner_status = (
        f'<span class="status-chip">Maintainer decision: {e(site.maintainer_status)}</span>'
        if site.maintainer_decision_class == "OWNER_DIRECTION" else ""
    )
    return (
        owner_status
        + f'<span class="status-chip status-{"approved" if decision["status"] == "APPROVED" else "draft"}">Requirements {e(decision["status"].title())}</span>'
        f'<span class="status-chip status-draft">Architecture {e(site.architecture_baseline["architecture_baseline"])}</span>'
        '<span class="status-chip status-draft">Candidate implementation</span>'
        f'<span class="status-chip status-notrun">Acceptance {e(decision["acceptance_evidence"])}</span>'
    )


def linkify(site: Site, text: str, root: str = "") -> str:
    """Escape text and turn known requirement IDs into detail-page links."""
    parts = []
    last = 0
    for match in REQ_TOKEN.finditer(text):
        raw = match.group(0)
        identifier = raw.rstrip("-")
        if identifier not in site.requirement_by_id:
            continue
        parts.append(e(text[last:match.start()]))
        parts.append(f'<a href="{root}requirements/{e(identifier)}.html">{e(identifier)}</a>')
        last = match.start() + len(identifier)
    parts.append(e(text[last:]))
    return "".join(parts)


def req_list(site: Site, text: str, root: str = "") -> str:
    seen = []
    unresolved = []
    for match in REQ_TOKEN.finditer(text or ""):
        identifier = match.group(0).rstrip("-")
        if identifier in site.requirement_by_id:
            if identifier not in seen:
                seen.append(identifier)
        elif identifier not in unresolved:
            unresolved.append(identifier)
    if not seen:
        return f'<span class="muted">{e(text or "—")}</span>'
    parts = [
        f'<a class="mono" href="{root}requirements/{e(identifier)}.html">{e(identifier)}</a>'
        for identifier in seen
    ]
    # A reference the register does not resolve must stay visible: dropping it
    # would present a partial list as the complete one.
    parts.extend(
        f'<span class="muted" title="no controlled requirement record">{e(identifier)}</span>'
        for identifier in unresolved
    )
    return " · ".join(parts)


def source_link(source: Source) -> str:
    return (
        f'<a href="{e(source.url)}" rel="external noopener">{e(source.publisher)} — '
        f'<cite>{e(source.title)}</cite></a> <span class="tiny muted">{e(source.date)}</span>'
    )


def callout(kind: str, title: str, body: str) -> str:
    return (
        f'<aside class="callout callout-{kind}">'
        f'<p class="callout-title">{e(title)}</p><div>{body}</div></aside>'
    )


def stat(value: object, label: str, note: str = "") -> str:
    note_html = f'<span class="stat-note">{e(note)}</span>' if note else ""
    return (
        f'<div class="stat"><span class="stat-value">{e(value)}</span>'
        f'<span class="stat-label">{e(label)}</span>{note_html}</div>'
    )


def table(headers: list[str], rows: list[list[str]], caption: str = "", cls: str = "") -> str:
    """A table whose every row spans the header; a short row is a defect."""
    for index, row in enumerate(rows):
        if len(row) != len(headers):
            raise ValueError(f"table row {index} has {len(row)} cells, header has {len(headers)}")
    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    caption_html = f"<caption>{e(caption)}</caption>" if caption else ""
    return (
        f'<div class="table-wrap"><table class="{e(cls)}">{caption_html}'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def breadcrumb(root: str, trail: list[tuple[str, str]], current: str) -> str:
    items = "".join(f'<li><a href="{root}{href}">{e(label)}</a></li>' for label, href in trail)
    return (
        f'<nav class="breadcrumb" aria-label="Breadcrumb"><ol>{items}'
        f'<li aria-current="page">{e(current)}</li></ol></nav>'
    )


def _nav_html(root: str, active: str, lang: str) -> str:
    links = []
    # The landing page uses a compact navigation; the engineering pages retain all routes.
    entries = [entry for entry in NAV if entry[2] in {"requirements", "architecture", "roadmap", "prototype", "transparency", "library"}] if active == "home" else NAV
    for href, label, key in entries:
        english_only = lang == "de" and href not in GERMAN_PAGES
        text = NAV_DE.get(key, label) if lang == "de" else label
        if english_only:
            text = f"{text} (EN)"
        current = ' aria-current="page"' if key == active else ""
        language = ' lang="en" hreflang="en"' if english_only else ""
        links.append(f'<a href="{root}{href}"{current}{language}>{e(text)}</a>')
    return "".join(links)


def _footer(site: Site, lang: str, root: str) -> str:
    decision = site.approval["decision"]
    requirements_state = "Genehmigt" if decision["status"] == "APPROVED" else "Genehmigung ausstehend"
    if lang == "de":
        return f"""
<footer class="site-footer">
  <div class="wrap footer-grid">
    <div>
      <p class="brand-line"><span class="brand-mark" aria-hidden="true">Z</span> ZARC</p>
      <p class="muted small">Herstellerneutraler Austausch von Engineering-Nachweisen unter Beibehaltung der vorhandenen Werkzeuge.</p>
      <p class="tiny muted">Projektleitung: {e(site.maintainer_status)} · Formale Anforderungsgenehmigung: {requirements_state} · Architektur {e(site.architecture_baseline['architecture_baseline'])} · Kandidatenumsetzung · Abnahme nicht durchgeführt.</p>
    </div>
    <div><p class="footer-title">Prüfen</p><a href="{root}requirements.html">Anforderungen</a><a href="{root}architecture.html">Architektur</a><a href="{root}transparency.html">Transparenz</a></div>
    <div><p class="footer-title">Projekt</p><a href="{REPO}" rel="external noopener">Quellcode</a><a href="{REPO}/releases/tag/{TAG}" rel="external noopener">Historische signierte Version</a><a href="{e(site.licence_url)}" rel="external noopener">MIT-Lizenz</a></div>
    <div><p class="footer-title">Sprache</p><a href="{root}index.html" lang="en" hreflang="en">English</a><a href="{root}de/index.html" lang="de" hreflang="de">Deutsch</a></div>
  </div>
  <div class="wrap footer-base">
    <span>Keine Zertifizierungs-, Konformitäts- oder Produktaussage.</span>
    <span>Diese Seite ist eine Zusammenfassung; verbindlich sind die englischen Dokumente.</span>
  </div>
</footer>"""
    return f"""
<footer class="site-footer">
  <div class="wrap footer-grid">
    <div>
      <p class="brand-line"><span class="brand-mark" aria-hidden="true">Z</span> ZARC</p>
      <p class="muted small">A vendor-neutral way to exchange engineering evidence while keeping existing tools.</p>
      <p class="tiny muted">Maintainer decision {e(site.maintainer_status)} · Formal requirements decision {e(decision['status'].lower())} · Architecture {e(site.architecture_baseline['architecture_baseline'])} · Candidate implementation · Acceptance {e(decision['acceptance_evidence'].lower())}.</p>
    </div>
    <div><p class="footer-title">Inspect</p><a href="{root}requirements.html">Requirements</a><a href="{root}architecture.html">Architecture</a><a href="{root}transparency.html">Transparency</a><a href="{root}qa.html">Site QA</a></div>
    <div><p class="footer-title">Project</p><a href="{REPO}" rel="external noopener">Repository</a><a href="{REPO}/releases/tag/{TAG}" rel="external noopener">Historical signed release</a><a href="{e(site.licence_url)}" rel="external noopener">MIT licence</a><a href="{root}participate.html">Contribute</a></div>
    <div><p class="footer-title">Language</p><a href="{root}index.html" lang="en" hreflang="en">English</a><a href="{root}de/index.html" lang="de" hreflang="de">Deutsch</a></div>
  </div>
  <div class="wrap footer-base">
    <span>No certification, conformity, sponsorship or product-acceptance claim.</span>
    <span>Generated from the controlled registers at the build commit.</span>
  </div>
</footer>"""


def page(
    site: Site,
    *,
    title: str,
    description: str,
    path: str,
    body: str,
    nav: str = "",
    root: str = "",
    lang: str = "en",
    alt_path: str = "",
    extra_head: str = "",
    body_class: str = "",
) -> str:
    full_title = "ZARC — Requirements and engineering evidence" if not title else f"{title} — ZARC"
    canonical = public_url(path)
    alt = ""
    if alt_path:
        alt = (
            f'<link rel="alternate" hreflang="de" href="{public_url(alt_path if lang == "en" else path)}">'
            f'<link rel="alternate" hreflang="en" href="{public_url(path if lang == "en" else alt_path)}">'
            f'<link rel="alternate" hreflang="x-default" href="{public_url(path if lang == "en" else alt_path)}">'
        )
    lang_switch = (
        f'<a class="tool" href="{root}{alt_path}" lang="de" hreflang="de">DE</a>'
        if lang == "en" and alt_path
        else f'<a class="tool" href="{root}{alt_path}" lang="en" hreflang="en">EN</a>'
        if lang == "de" and alt_path
        else ""
    )
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="{CSP}">
  <title>{e(full_title)}</title>
  <meta name="description" content="{e(description)}">
  {publication_meta(site)}
  <link rel="canonical" href="{e(canonical)}">
  <meta property="og:site_name" content="ZARC">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{e(full_title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(canonical)}">
  <meta name="theme-color" content="#070b0f" media="(prefers-color-scheme: dark)">
  <meta name="theme-color" content="#f4f7f5" media="(prefers-color-scheme: light)">
  {alt}
  {extra_head}
  <link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="{root}style.css">
  <script defer src="{root}app.js"></script>
</head>
<body class="{e(body_class)}">
  <a class="skip" href="#main">{'Zum Inhalt springen' if lang == 'de' else 'Skip to content'}</a>
  <header class="site-header">
    <div class="wrap header-inner">
      <a class="brand" href="{root}index.html" aria-label="ZARC {'Startseite' if lang == 'de' else 'home'}">
        <span class="brand-mark" aria-hidden="true">Z</span><span>ZARC</span>
      </a>
      <button class="nav-toggle" type="button" aria-expanded="false" aria-controls="site-nav" data-nav-toggle>
        {'Menü' if lang == 'de' else 'Menu'}
      </button>
      <nav id="site-nav" class="site-nav" aria-label="{'Hauptnavigation' if lang == 'de' else 'Primary'}">
        {_nav_html(root, nav, lang)}
      </nav>
      <div class="header-tools">
        {lang_switch}
        <a class="tool" href="{REPO}" rel="external noopener" aria-label="ZARC on GitHub">GitHub</a>
        <button class="tool" type="button" data-theme-toggle aria-label="{'Farbschema wechseln' if lang == 'de' else 'Switch colour theme'}">{'Farbe' if lang == 'de' else 'Theme'}</button>
      </div>
    </div>
  </header>
  <main id="main">
{body}
  </main>
  {_footer(site, lang, root)}
</body>
</html>
"""


def page_head(title: str, lead: str, meta: str = "", root: str = "", kicker: str = "") -> str:
    kicker_html = f'<p class="eyebrow">{e(kicker)}</p>' if kicker else ""
    meta_html = f'<div class="status-row">{meta}</div>' if meta else ""
    return (
        f'<section class="page-head"><div class="wrap">{kicker_html}'
        f'<h1>{e(title)}</h1><p class="lead">{e(lead)}</p>{meta_html}</div></section>'
    )


def hero(
    *,
    eyebrow: str,
    title: str,
    lead: str,
    tags: str,
    actions: str,
    visual: str = "",
    extra: str = "",
) -> str:
    visual_html = f'<div class="hero-visual">{visual}</div>' if visual else ""
    return f"""
<section class="hero">
  <div class="wrap hero-grid">
    <div class="hero-copy">
      <p class="eyebrow">{e(eyebrow)}</p>
      <h1>{e(title)}</h1>
      <p class="lead">{e(lead)}</p>
      <div class="status-row">{tags}</div>
      <div class="actions">{actions}</div>
      {extra}
    </div>
    {visual_html}
  </div>
</section>"""


def section(title: str, body: str, anchor: str = "", kicker: str = "", narrow: bool = False) -> str:
    anchor_html = f' id="{e(anchor)}"' if anchor else ""
    kicker_html = f'<p class="kicker">{e(kicker)}</p>' if kicker else ""
    cls = "wrap section section-narrow" if narrow else "wrap section"
    return f'<section class="{cls}"{anchor_html}>{kicker_html}<h2>{e(title)}</h2>{body}</section>'
