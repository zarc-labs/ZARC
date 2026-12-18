"""German (de) page resources for the ZARC portal.

Every German string the generator emits lives in this module; the page
builders in ``layout`` and ``project_pages`` carry no locale literals
(enforced by ``tests/test_website_i18n.py``). English is the source locale:
the builders keep the English strings as fallbacks, and the language
endonyms (English/Deutsch) in the language switch are locale-independent
identifiers that stay in the shell.

The landing-page builder ``landing(site)`` renders the same markup as the
pre-extraction ``project_pages.german`` did; the hreflang alternates and the
x-default target are unchanged.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from ..data import Site

# Site-relative routes that exist in German. Every entry must have an English
# counterpart route (the entry with the ``de/`` prefix removed); the test
# suite enforces it against the declared page routes in ``website/build.py``.
ROUTES = ("de/index.html",)

# Navigation labels, keyed by the navigation key used in ``layout.NAV``.
NAV = {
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

# Page-chrome strings: skip link, brand label, menu button, navigation label
# and the theme controls. ``layout.page`` resolves these through
# ``locales.chrome``.
CHROME = {
    "skip-to-content": "Zum Inhalt springen",
    "home": "Startseite",
    "menu": "Menü",
    "primary-navigation": "Hauptnavigation",
    "colour-theme": "Farbschema wechseln",
    "theme": "Farbe",
}

# Requirements-approval labels shared by the footer and the landing page.
APPROVAL = {
    "approved": "Genehmigt",
    "pending": "Genehmigung ausstehend",
}

# Footer fragments. The interpolated line keeps its placeholders so the
# builder supplies the measured, escaped site values, never baked literals.
FOOTER = {
    "tagline": "Herstellerneutraler Austausch von Engineering-Nachweisen unter Beibehaltung der vorhandenen Werkzeuge.",
    "project-line": "Projektleitung: {maintainer_status} · Formale Anforderungsgenehmigung: {requirements_state} · Architektur {architecture_baseline} · Kandidatenumsetzung · Abnahme nicht durchgeführt.",
    "verify-title": "Prüfen",
    "requirements": "Anforderungen",
    "architecture": "Architektur",
    "transparency": "Transparenz",
    "project-title": "Projekt",
    "source": "Quellcode",
    "historical-release": "Historische signierte Version",
    "licence": "Lizenz (Apache-2.0 · MIT)",
    "language-title": "Sprache",
    "base-claim": "Keine Zertifizierungs-, Konformitäts- oder Produktaussage.",
    "base-summary": "Diese Seite ist eine Zusammenfassung; verbindlich sind die englischen Dokumente.",
}

# German landing-page (de/index.html) strings. Templates carry named
# placeholders; the builder fills them with the measured site values.
LANDING = {
    "approval-chip": "Anforderungen: {approval}",
    "architecture-chip": "Architektur Entwurf",
    "implementation-chip": "Kandidatenumsetzung",
    "acceptance-chip": "Abnahme nicht durchgeführt",
    "eyebrow": "ZARC 5.0.0 · Überblick auf Deutsch",
    "title": "Engineering-Nachweise, die mitreisen.",
    "lead": "ZARC ist eine herstellerneutrale Spezifikation für den Austausch von Engineering-Nachweisen. Ein Zulieferer behält seine bestehenden Werkzeuge, prüft einen autorisierten Export lokal, tauscht geprüfte Nachweise mit einem Empfänger aus, misst den Nutzen und kann die Integration wieder entfernen, ohne den Zugriff auf seine Aufzeichnungen zu verlieren.",
    "action-requirements": "Anforderungen durchsuchen",
    "action-architecture": "Architektur lesen",
    "action-transparency": "Transparenz",
    "binding-title": "Verbindlichkeit",
    "binding-kicker": "Hinweis",
    "binding-callout-title": "Die englischen Dokumente sind maßgeblich",
    "binding-callout-body": "<p>Diese Seite ist eine Zusammenfassung, keine Übersetzung des Registers. Die englischen Register und Entscheidungsnachweise dokumentieren den jeweiligen Stand.</p>",
    "status-title": "Status",
    "status-kicker": "Heute",
    "stat-requirements": "Anforderungen",
    "stat-clauses": "Klauseln",
    "stat-clauses-note": "eigene Abnahmekriterien",
    "stat-needs": "Stakeholder-Bedarfe",
    "stat-needs-note": "geprüfte Grundlage",
    "status-paragraph": "<p>Anforderungsrevision: {approval}. Die Architektur ist ein Entwurf. Eine Kandidatenumsetzung und Entwicklungsverifikation liegen vor; die unabhängige Produktabnahme ist <strong>nicht durchgeführt</strong>. Es gibt keine Zertifizierung, Konformitätsaussage, Produktfreigabe oder bestätigten Sponsor.</p>",
    "why-title": "Warum ZARC",
    "why-kicker": "Einordnung",
    "problem-heading": "Das Problem",
    "problem-body": "Engineering-Fakten, Einheiten, Revisionen und Entscheidungen werden zwischen Werkzeugen und Organisationen erneut erfasst. Herkunft, Berechtigungen und Anwendbarkeit gehen an der Grenze verloren. Dadurch werden Prüfungen wiederholt und Varianten teuer.",
    "approach-heading": "Der Ansatz",
    "approach-body": "Typisierte, herstellerneutrale Verträge getrennt von Transporten; scoped Nachweise mit Herkunft und Methode; unabhängige Prüfung; ein erster lokaler Schritt auf vorhandenen Rechnern.",
    "disclaim-heading": "Was ausdrücklich nicht behauptet wird",
    "disclaim-items": (
        "Kein neues Betriebssystem",
        "Keine Ablösung vorhandener Werkzeuge oder Lizenzen",
        "Keine Fahrzeug-, Sicherheits- oder Zertifizierungsfreigabe",
        "Keine erfundenen Einsparungen oder Marktanteile",
        "Keine bestätigten Sponsoren oder Partner",
    ),
    "steps-title": "Die ersten Schritte",
    "steps-kicker": "Reihenfolge",
    "step-items": (
        ("H0 — lokale Eingabeprüfung.", "Ein synthetischer, lokaler, schreibgeschützter Ablauf auf einem deklarierten Host."),
        ("H1 — unabhängige Übergabe.", "Ein autorisierter Export, ein unabhängiger Empfänger, eine kontrollierte Änderung, ein Vergleich und ein nachgewiesener Ausstieg."),
        ("D — stabile Spezifikation.", "Unabhängig implementierbare Regeln, Profile und Konformitätsmittel."),
        ("LAB, P, PORT, R.", "Eingebettete Referenz, Einsatzprofile, Portfolio-Ergebnisse und formale Anerkennung — jeweils mit eigener Abnahme."),
    ),
    "steps-links": '<p><a href="../roadmap.html">Fahrplan und Gates</a> · <a href="../evolution.html">Entwicklung zu 5.0.0</a></p>',
    "more-title": "Weiterlesen",
    "more-kicker": "Vertiefen",
    "more-requirements-title": "Anforderungen",
    "more-requirements-body": "{requirements} Datensätze, {clauses} Klauseln, {needs} Bedarfe.",
    "more-architecture-title": "Architektur",
    "more-architecture-body": "{views} Ansichten, {capabilities} Fähigkeiten, {components} Komponenten.",
    "more-transparency-title": "Transparenz",
    "more-transparency-body": "Was existiert, was Entwurf ist und was fehlt.",
    "more-industry-title": "Umfeld",
    "more-industry-body": "Quellen zu Software, Sicherheit und Updates.",
    "more-participate-title": "Mitwirken",
    "more-participate-body": "Review, Änderungsvorschlag und Prüfdesign.",
    "more-partners-title": "Partner",
    "more-partners-body": "Beitragswege und Veröffentlichungsregeln.",
    "page-title": "Überblick auf Deutsch",
    "page-description": "Deutschsprachige Zusammenfassung von ZARC 5.0.0: herstellerneutraler Austausch von Engineering-Nachweisen. Anforderungen: {approval}. Architekturentwurf. Abnahme nicht durchgeführt.",
}


def status_label(status: str) -> str:
    """The German label for a requirements-decision status token."""
    return APPROVAL["approved"] if status == "APPROVED" else APPROVAL["pending"]


def landing(site: Site) -> str:
    """The German landing page (de/index.html).

    The markup is the pre-extraction ``project_pages.german`` output: the
    English documents remain authoritative and the page states so, the
    hreflang alternates are supplied by ``layout.page`` through ``alt_path``,
    and every interpolated value is measured from the site registers.
    """
    # Imported here because ``layout`` resolves its chrome and navigation
    # strings through this package at call time; a module-level import would
    # be circular.
    from ..layout import callout, hero, page, section, stat

    approval = site.approval["decision"]["status"]
    approval_label = status_label(approval)
    tags = (
        f'<span class="status-chip status-{"approved" if approval == "APPROVED" else "draft"}">{LANDING["approval-chip"].format(approval=approval_label)}</span>'
        f'<span class="status-chip status-draft">{LANDING["architecture-chip"]}</span>'
        f'<span class="status-chip status-draft">{LANDING["implementation-chip"]}</span>'
        f'<span class="status-chip status-notrun">{LANDING["acceptance-chip"]}</span>'
    )
    body = hero(
        eyebrow=LANDING["eyebrow"],
        title=LANDING["title"],
        lead=LANDING["lead"],
        tags=tags,
        actions=(
            f'<a class="btn primary" href="../requirements.html">{LANDING["action-requirements"]}</a>'
            f'<a class="btn ghost" href="../architecture.html">{LANDING["action-architecture"]}</a>'
            f'<a class="btn ghost" href="../transparency.html">{LANDING["action-transparency"]}</a>'
        ),
        visual="",
    )
    body += section(
        LANDING["binding-title"],
        callout("warning", LANDING["binding-callout-title"], LANDING["binding-callout-body"]),
        anchor="verbindlich",
        kicker=LANDING["binding-kicker"],
    )
    body += section(
        LANDING["status-title"],
        f"""
<div class="grid cols-3">
  {stat(site.counts['requirements'], LANDING['stat-requirements'], approval_label)}
  {stat(site.counts['clauses'], LANDING['stat-clauses'], LANDING['stat-clauses-note'])}
  {stat(site.counts['needs'], LANDING['stat-needs'], LANDING['stat-needs-note'])}
</div>
{LANDING['status-paragraph'].format(approval=approval_label)}""",
        anchor="status",
        kicker=LANDING["status-kicker"],
    )
    crosslist = "\n".join(f"    <li>{item}</li>" for item in LANDING["disclaim-items"])
    body += section(
        LANDING["why-title"],
        f"""
<div class="grid cols-2">
  <div><h3>{LANDING['problem-heading']}</h3><p>{LANDING['problem-body']}</p>
  <h3>{LANDING['approach-heading']}</h3><p>{LANDING['approach-body']}</p></div>
  <div class="card"><h3>{LANDING['disclaim-heading']}</h3><ul class="crosslist">
{crosslist}
  </ul></div>
</div>""",
        anchor="warum",
        kicker=LANDING["why-kicker"],
    )
    steps = "\n".join(
        f"  <li><strong>{heading}</strong> {text}</li>"
        for heading, text in LANDING["step-items"]
    )
    body += section(
        LANDING["steps-title"],
        f"""
<ol class="steps-list">
{steps}
</ol>
{LANDING['steps-links']}""",
        anchor="schritte",
        kicker=LANDING["steps-kicker"],
    )
    counts = site.counts
    more = "\n".join((
        f'  <a class="card card-link" href="../requirements.html"><h3>{LANDING["more-requirements-title"]}</h3><p>{LANDING["more-requirements-body"].format(requirements=counts["requirements"], clauses=counts["clauses"], needs=counts["needs"])}</p></a>',
        f'  <a class="card card-link" href="../architecture.html"><h3>{LANDING["more-architecture-title"]}</h3><p>{LANDING["more-architecture-body"].format(views=counts["views"], capabilities=counts["capabilities"], components=counts["components"])}</p></a>',
        f'  <a class="card card-link" href="../transparency.html"><h3>{LANDING["more-transparency-title"]}</h3><p>{LANDING["more-transparency-body"]}</p></a>',
        f'  <a class="card card-link" href="../industry.html"><h3>{LANDING["more-industry-title"]}</h3><p>{LANDING["more-industry-body"]}</p></a>',
        f'  <a class="card card-link" href="../participate.html"><h3>{LANDING["more-participate-title"]}</h3><p>{LANDING["more-participate-body"]}</p></a>',
        f'  <a class="card card-link" href="../partners.html"><h3>{LANDING["more-partners-title"]}</h3><p>{LANDING["more-partners-body"]}</p></a>',
    ))
    body += section(
        LANDING["more-title"],
        f"""
<div class="grid cols-3">
{more}
</div>""",
        anchor="weiter",
        kicker=LANDING["more-kicker"],
    )
    return page(
        site,
        title=LANDING["page-title"],
        description=LANDING["page-description"].format(approval=approval_label),
        path=ROUTES[0],
        body=body,
        nav="home",
        root="../",
        lang="de",
        alt_path="index.html",
    )