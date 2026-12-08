"""Build the ZARC public portal into a fresh output tree."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from . import overview, overview_pages, architecture_pages, project_pages, architecture_sections, prototype_plan, engineering_evidence, studio_page
from .data import ARCH, BASELINE, ROOT, SITE, TAG, load

FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="ZARC">
<rect width="64" height="64" rx="14" fill="#0b1116"/>
<path d="M16 18h32L24 46h24" fill="none" stroke="#4fd1c5" stroke-width="5" stroke-linecap="square"/>
<circle cx="16" cy="18" r="4" fill="#f5b942"/><circle cx="48" cy="46" r="4" fill="#f5b942"/>
</svg>
"""

ROBOTS = """User-agent: *
Allow: /

Sitemap: {site}/sitemap.xml
""".format(site=SITE)

MAIN_PAGES = [
    ("index.html", overview_pages.home),
    ("start.html", overview_pages.start),
    ("industry.html", overview_pages.industry),
    ("ecosystem.html", overview_pages.ecosystem),
    ("evolution.html", overview_pages.evolution),
    ("roadmap.html", overview_pages.roadmap),
    ("prototype.html", prototype_plan.prototype),
    ("engineering-studio.html", studio_page.studio),
    ("requirements.html", overview_pages.requirements_index),
    ("needs.html", overview_pages.needs_index),
    ("clauses.html", overview_pages.clauses_index),
    ("glossary.html", overview_pages.glossary),
    ("architecture.html", architecture_pages.architecture),
    *architecture_sections.routes(),
    ("decisions.html", architecture_pages.decisions),
    ("demonstration.html", architecture_pages.demonstration),
    ("transparency.html", architecture_pages.transparency),
    ("commercial.html", project_pages.commercial),
    ("partners.html", project_pages.partners),
    ("participate.html", project_pages.participate),
    ("documentation.html", project_pages.documentation),
    ("design.html", project_pages.design),
    ("releases.html", project_pages.releases),
    ("de/index.html", project_pages.german),
    ("404.html", project_pages.not_found),
]

DOWNLOADS = [
    (BASELINE / "requirements.csv", "downloads/requirements.csv"),
    (BASELINE / "clauses.csv", "downloads/clauses.csv"),
    (BASELINE / "needs.csv", "downloads/needs.csv"),
    (BASELINE / "vocabulary.csv", "downloads/vocabulary.csv"),
    (BASELINE / "trace.csv", "downloads/trace.csv"),
    (BASELINE / "mapping-1.0.0-to-5.0.0.csv", "downloads/mapping-1.0.0-to-5.0.0.csv"),
    (BASELINE / "approval.json", "downloads/approval.json"),
    (BASELINE / "manifest.json", "downloads/manifest.json"),
    (ARCH / "capabilities.csv", "downloads/architecture/capabilities.csv"),
    (ARCH / "components.csv", "downloads/architecture/components.csv"),
    (ARCH / "interfaces.csv", "downloads/architecture/interfaces.csv"),
    (ARCH / "traceability/requirements-traceability.csv", "downloads/architecture/traceability.csv"),
    (ARCH / "baseline.json", "downloads/architecture/baseline.json"),
    (ROOT / "website/style.css", "style.css"),
    (ROOT / "website/app.js", "app.js"),
    (ROOT / "website/executive.css", "executive.css"),
    (ROOT / "website/executive.js", "executive.js"),
    (ROOT / "website/experience.js", "experience.js"),
    (ROOT / "website/lab.js", "lab.js"),
    (ROOT / "website/studio.js", "studio.js"),
    (ROOT / "website/studio-workspace.js", "studio-workspace.js"),
    (ROOT / "website/vendor/three.min.js", "vendor/three.min.js"),
    (ROOT / "website/vendor/gltf-loader.min.js", "vendor/gltf-loader.min.js"),
    (ROOT / "website/vendor/three-license.txt", "vendor/three-license.txt"),
]


def _write(out: Path, relative: str, text: str) -> None:
    path = out / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def _sitemap(site) -> str:
    urls = [path for path, _renderer in MAIN_PAGES if path != "404.html"]
    urls.extend(["qa.html", "engineering-evidence.html"])
    urls.extend(f"requirements/{row['ID']}.html" for row in site.requirements)
    seen = []
    for url in urls:
        if url not in seen:
            seen.append(url)
    rows = []
    for url in seen:
        alternates = ""
        if url == "index.html":
            location = f"{SITE}/"
        elif url.endswith("/index.html"):
            location = f"{SITE}/{url[: -len('index.html')]}"
        else:
            location = f"{SITE}/{url}"
        if url in {"index.html", "de/index.html"}:
            alternates = (
                f'<xhtml:link rel="alternate" hreflang="en" href="{SITE}/"/>'
                f'<xhtml:link rel="alternate" hreflang="de" href="{SITE}/de/"/>'
                f'<xhtml:link rel="alternate" hreflang="x-default" href="{SITE}/"/>'
            )
        rows.append(
            f"<url><loc>{location}</loc><lastmod>{site.commit_date}</lastmod>{alternates}</url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(rows)
        + "\n</urlset>\n"
    )


def build(output: Path) -> dict:
    output = Path(output).resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit(f"output directory is not empty: {output}")
    site = load()
    output.mkdir(parents=True, exist_ok=True)

    main = {path: renderer(site) for path, renderer in MAIN_PAGES}
    detail = {
        f"requirements/{row['ID']}.html": overview_pages.requirement_detail(site, row, index)
        for index, row in enumerate(site.requirements)
    }
    projection = engineering_evidence.project(site)
    main["engineering-evidence.html"] = engineering_evidence.evidence(site, projection)
    _write(output, "downloads/engineering-evidence.json", json.dumps(projection, sort_keys=True, indent=2) + "\n")
    page_count = len(main) + 1 + len(detail)
    main["qa.html"] = project_pages.qa(site, page_count)

    for path, html in main.items():
        _write(output, path, html)
    for path, html in detail.items():
        _write(output, path, html)

    for source, relative in DOWNLOADS:
        if not source.exists():
            raise SystemExit(f"missing source asset: {source}")
        _copy(source, output / relative)

    if (assets := overview.r35_assets()) is not None:
        for name in overview.R35_FILES:
            _copy(assets / name, output / "assets" / "r35" / name)

    for view in site.views:
        _copy(ARCH / "views" / view.svg, output / "architecture" / "views" / view.svg)
        _copy(ARCH / "views" / view.mmd, output / "architecture" / "views" / view.mmd)

    _write(output, "favicon.svg", FAVICON)
    _write(output, "sitemap.xml", _sitemap(site))
    _write(output, "robots.txt", ROBOTS)
    _write(output, ".nojekyll", "")

    if len(detail) != site.counts["requirements"]:
        raise SystemExit("requirement page count differs from the register")

    return {
        "output": output,
        "pages": page_count,
        "detail_pages": len(detail),
        "views": len(site.views),
        "site": site,
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="build/requirements-site", help="empty output directory")
    args = parser.parse_args(argv)
    result = build(Path(args.output))
    site = result["site"]
    c = site.counts
    print(f"Portal built at {result['output']}")
    print(f"  pages: {result['pages']} ({result['detail_pages']} requirement records)")
    print(f"  requirements: {c['requirements']} records; clauses: {c['clauses']}; needs: {c['needs']}")
    print(f"  architecture: {c['capabilities']} capabilities, {c['components']} components, {c['views']} views (draft)")
    print(f"  evidence: {c['evidence_run']} of {c['requirements']} RUN; acceptance: NOT RUN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
