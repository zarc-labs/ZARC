"""Build the ZARC public portal into a fresh output tree."""

from __future__ import annotations

from collections import Counter
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import overview, overview_pages, architecture_pages, project_pages, architecture_sections, prototype_plan, engineering_evidence, studio_page
from .locales import de as de_locale
from .data import ARCH, BASELINE, ROOT, SITE, load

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
    ("de/index.html", de_locale.landing),
    ("404.html", project_pages.not_found),
]

DOWNLOADS = [
    (BASELINE / "requirements.csv", "downloads/requirements.csv"),
    (BASELINE / "clauses.csv", "downloads/clauses.csv"),
    (BASELINE / "needs.csv", "downloads/needs.csv"),
    (BASELINE / "vocabulary.csv", "downloads/vocabulary.csv"),
    (BASELINE / "trace.csv", "downloads/trace.csv"),
    (BASELINE / "requirement-id-mapping.csv", "downloads/requirement-id-mapping.csv"),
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
    (ROOT / "website/assets/zarc-hero.webp", "assets/zarc-hero.webp"),
    (ROOT / "website/executive.js", "executive.js"),
    (ROOT / "website/experience.js", "experience.js"),
    (ROOT / "website/lab.js", "lab.js"),
    # The portal loads the ES-module build of the same r160 release: the UMD build's
    # first statement is its own deprecation console.warn, so every visitor of the
    # published page would otherwise see it. website/vendor/three.min.js stays in the
    # repository because src/engineering/simulation/reference_studio.py serves it to the
    # local reference-studio scene; it is no longer a portal asset.
    (ROOT / "website/vendor/three.module.min.js", "vendor/three.module.min.js"),
    (ROOT / "website/vendor/gltf-loader.min.js", "vendor/gltf-loader.min.js"),
    (ROOT / "website/vendor/three-license.txt", "vendor/three-license.txt"),
]


def verify_baseline() -> None:
    """The controlled-baseline gate; both published entry points go through it."""
    subprocess.run([sys.executable, str(ROOT / "docs/verify_requirements.py")],
                   cwd=ROOT, check=True)
    decision = json.loads((BASELINE / "approval.json").read_text(encoding="utf-8"))["decision"]
    if decision["status"] == "APPROVED":
        tag = subprocess.check_output(["git", "rev-parse", f"{decision['baseline']}^{{commit}}"],
                                      cwd=ROOT, text=True).strip()
        subprocess.run(["git", "diff", "--quiet", tag, "--", str(BASELINE.relative_to(ROOT))],
                       cwd=ROOT, check=True)


def routes(site) -> list[str]:
    """Every page the build must publish; a repeated route is a conflict, not a page."""
    paths = [path for path, _renderer in MAIN_PAGES]
    paths.extend(["engineering-evidence.html", "qa.html"])
    paths.extend(f"requirements/{row['ID']}.html" for row in site.requirements)
    repeated = sorted(name for name, count in Counter(paths).items() if count > 1)
    if repeated:
        raise SystemExit(f"duplicate page routes: {', '.join(repeated)}")
    return paths


def _write(out: Path, relative: str, text: str) -> None:
    path = out / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _copy(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def _sitemap(site) -> str:
    urls = [path for path in routes(site) if path != "404.html"]
    rows = []
    for url in urls:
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
    paths = routes(site)
    output.parent.mkdir(parents=True, exist_ok=True)
    # A failed build must not leave a half-written site behind, and a previous
    # tree must not be mixed with a new one, so the site is assembled aside and
    # moved into place only after every page and asset exists.
    staging = Path(tempfile.mkdtemp(dir=output.parent, prefix=f".{output.name}.build-"))
    try:
        counts = _populate(staging, site, paths)
        if output.exists():
            output.rmdir()
        staging.rename(output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    return {
        "output": output,
        "pages": counts["pages"],
        "detail_pages": counts["detail_pages"],
        "views": len(site.views),
        "site": site,
    }


def _populate(out: Path, site, paths: list[str]) -> dict:
    main = {path: renderer(site) for path, renderer in MAIN_PAGES}
    detail = {
        f"requirements/{row['ID']}.html": overview_pages.requirement_detail(site, row, index)
        for index, row in enumerate(site.requirements)
    }
    projection = engineering_evidence.project(site)
    main["engineering-evidence.html"] = engineering_evidence.evidence(site, projection)
    _write(out, "downloads/engineering-evidence.json", json.dumps(projection, sort_keys=True, indent=2) + "\n")
    page_count = len(paths)
    main["qa.html"] = project_pages.qa(site, page_count)

    for path, html in main.items():
        _write(out, path, html)
    for path, html in detail.items():
        _write(out, path, html)

    for source, relative in DOWNLOADS:
        if not source.exists():
            raise SystemExit(f"missing source asset: {source}")
        _copy(source, out / relative)

    if (assets := overview.r35_assets()) is not None:
        for name in overview.R35_FILES:
            _copy(assets / name, out / "assets" / "r35" / name)

    for view in site.views:
        _copy(ARCH / "views" / view.svg, out / "architecture" / "views" / view.svg)
        _copy(ARCH / "views" / view.mmd, out / "architecture" / "views" / view.mmd)

    _write(out, "favicon.svg", FAVICON)
    _write(out, "sitemap.xml", _sitemap(site))
    _write(out, "robots.txt", ROBOTS)
    _write(out, ".nojekyll", "")

    if len(detail) != site.counts["requirements"]:
        raise SystemExit("requirement page count differs from the register")
    produced = set(main) | set(detail)
    if produced != set(paths):
        raise SystemExit(
            "published pages differ from the declared routes: "
            f"missing {sorted(set(paths) - produced)}, unexpected {sorted(produced - set(paths))}"
        )
    return {"pages": page_count, "detail_pages": len(detail)}


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="build/requirements-site", help="empty output directory")
    args = parser.parse_args(argv)
    try:
        # Direct use must not publish a portal that skipped the controlled-baseline
        # verification, so this entry point runs the same gate as the tool.
        verify_baseline()
        result = build(Path(args.output))
    except (OSError, ValueError, SystemExit, subprocess.CalledProcessError) as error:
        print(f"portal: {error}", file=sys.stderr)
        return 1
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
