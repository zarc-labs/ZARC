"""Validate the generated ZARC portal before publication."""

from __future__ import annotations

import argparse
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[4]

# Support the documented direct script invocation and the canonical module route.
# The guard is what keeps the import side-effect free: ROOT is derived from the
# source layout, so inside an installed wheel it names a path that does not exist
# and inserting it on every import would rewrite the consumer's import path.
if not __package__:
    sys.path.insert(0, str(ROOT / "src"))

from website.architecture_sections import TOPICS, url  # late import: the path is prepared above
from website.build import DOWNLOADS, routes  # late import: the path is prepared above
from website.data import ROOT as REPOSITORY, load  # late import: the path is prepared above
from website.layout import CSP, public_url  # late import: the path is prepared above

SITE = "https://zarc-labs.github.io/ZARC"
SKIP = {"http", "https", "mailto", "tel", "data"}
CURRENT_APPROVAL_WHILE_PENDING = re.compile(
    r"\b(?:"
    r"(?:active|current) (?:requirements|register|baseline)(?: (?:revision|baseline|register))? "
    r"(?:is |are )?(?:signed|approved|frozen)"
    r"|start from (?:the |a )?signed (?:requirements|register|baseline)"
    r"|intern genehmigt"
    r"|Anforderungen\s*:\s*genehmigt"
    r")\b", re.I,
)

FORBIDDEN = [
    (re.compile(r"\bno requirement has been verified\b", re.I), "stale development verification claim"),
    (re.compile(r"\b(?:development verification|virtual integration) (?:has not (?:started|run)|not run)\b", re.I),
     "stale development verification claim"),
    (re.compile(r"\bno (?:runtime(?: source)?|candidate implementation) exists\b", re.I), "stale implementation claim"),
    (re.compile(r"\b(?:iso|iso/sae)\s*26262[^.]{0,40}\b(?:certified|compliant|conformant)\b", re.I),
     "ISO 26262 certification or conformity claim"),
    (re.compile(r"\b(?:asil[- ]?[a-d]|autosar)[^.]{0,40}\b(?:certified|compliant|conformant)\b", re.I),
     "automotive certification or conformity claim"),
    (re.compile(r"\bwe (?:certify|guarantee|ensure compliance)\b", re.I), "certification or guarantee claim"),
    (re.compile(r"\bproduction[- ]ready\b", re.I), "production-readiness claim"),
    (re.compile(r"\bfully (?:certified|compliant|qualified)\b", re.I), "full qualification claim"),
    (re.compile(r"\bguaranteed (?:savings|roi|reduction|benefit)\b", re.I), "guaranteed benefit claim"),
    (re.compile(r"\b\d+(?:\.\d+)?%\s+(?:savings|reduction|faster|cheaper)\b", re.I), "unmeasured percentage claim"),
    (re.compile(r"\b(?:todo|tbd)\b", re.I), "unfinished marker"),
    (re.compile(r"\blorem ipsum\b", re.I), "placeholder prose"),
    (re.compile(r"\bcoming soon\b", re.I), "deferred placeholder"),
]


class Page(HTMLParser):
    def __init__(self, path: Path, relative: str) -> None:
        super().__init__(convert_charrefs=True)
        self.path = path
        self.relative = relative
        self.lang = ""
        self.ids: list[str] = []
        self.links: list[str] = []
        self.images: list[tuple[str, str | None]] = []
        self.controls: list[tuple[str, str, str, str, bool]] = []
        self.labels: set[str] = set()
        self.assets: list[str] = []
        self.buttons: list[tuple[bool, str]] = []
        self.svgs: list[tuple[str, str, str]] = []
        self.title = ""
        self.description = ""
        self.publication_metadata: dict[str, list[str]] = {}
        self.canonical = ""
        self.csp = ""
        self.viewport = ""
        self.charset = ""
        self.h1 = 0
        self.mains = 0
        self.has_skip = False
        self._in_title = False
        self._in_script = 0
        self._label_depth = 0
        self._button_text = False
        self._button_has_text = False
        self._text: list[str] = []
        self._atlas_records: dict[str, list[str]] = {}
        self._atlas_article_stack: list[str | None] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        if tag == "article":
            record = attributes.get("id") if "data-arc-record" in attributes else None
            self._atlas_article_stack.append(record)
            if record:
                self._atlas_records.setdefault(record, [])
        if tag == "html":
            self.lang = attributes.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag in {"script", "style"}:
            self._in_script += 1
            if tag == "script" and attributes.get("src", ""):
                self.assets.append(attributes["src"])
        elif tag == "h1":
            self.h1 += 1
        elif tag == "main":
            self.mains += 1
        elif tag == "meta":
            name = attributes.get("name", "").lower()
            if name == "description":
                self.description = attributes.get("content", "")
            if name.startswith("zarc-"):
                self.publication_metadata.setdefault(name, []).append(attributes.get("content", ""))
            if name == "viewport":
                self.viewport = attributes.get("content", "")
            if "charset" in attributes:
                self.charset = attributes.get("charset", "")
            if attributes.get("http-equiv", "").lower() == "content-security-policy":
                self.csp = attributes.get("content", "")
        elif tag == "link":
            if attributes.get("rel", "").lower() == "canonical":
                self.canonical = attributes.get("href", "")
            if "stylesheet" in attributes.get("rel", "").lower().split():
                self.assets.append(attributes.get("href", ""))
        elif tag == "a":
            href = attributes.get("href", "")
            if href:
                self.links.append(href)
            if "skip" in attributes.get("class", "").split() and href == "#main":
                self.has_skip = True
        elif tag == "img":
            self.images.append((attributes.get("src", ""), attributes.get("alt") if "alt" in attributes else None))
        elif tag in {"input", "select", "textarea"}:
            if attributes.get("type", "").lower() not in {"hidden", "submit", "button"}:
                self.controls.append((tag, attributes.get("id", ""), attributes.get("aria-label", ""),
                                      attributes.get("aria-labelledby", ""), self._label_depth > 0))
        elif tag == "label":
            target = attributes.get("for", "")
            if target:
                self.labels.add(target)
            else:
                self._label_depth += 1
        elif tag == "button":
            self._button_text = True
            self._button_has_text = bool(attributes.get("aria-label", "").strip())
        elif tag == "svg":
            self.svgs.append((attributes.get("role", ""), attributes.get("aria-label", ""), attributes.get("aria-labelledby", "")))
        identifier = attributes.get("id", "")
        if identifier:
            self.ids.append(identifier)

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag: str) -> None:
        if tag == "article" and self._atlas_article_stack:
            self._atlas_article_stack.pop()
        if tag == "title":
            self._in_title = False
        elif tag in {"script", "style"} and self._in_script:
            self._in_script -= 1
        elif tag == "label" and self._label_depth:
            self._label_depth -= 1
        elif tag == "button" and self._button_text:
            self.buttons.append((self._button_has_text, ""))
            self._button_text = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif self._in_script:
            return
        else:
            self._text.append(data)
            for record in self._atlas_article_stack:
                if record:
                    self._atlas_records[record].append(data)
            if self._button_text and data.strip():
                self._button_has_text = True

    def atlas_record_text(self, identifier: str) -> str | None:
        fragments = self._atlas_records.get(identifier)
        return None if fragments is None else " ".join(" ".join(fragments).split())

    @property
    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._text)).strip()


def _target(output: Path, current: Path, path: str) -> Path:
    if path.startswith("/ZARC/"):
        relative = path[len("/ZARC/"):]
    elif path in {"/ZARC", "/ZARC/"}:
        relative = ""
    elif path.startswith("/"):
        relative = path.lstrip("/")
    else:
        relative = str((current.parent / path).relative_to(output)) if path else str(current.relative_to(output))
    if not relative or relative.endswith("/"):
        relative += "index.html"
    return (output / relative).resolve()


def publication_claim_errors(page: Page, expected: dict[str, str]) -> list[str]:
    errors = [
        f"{page.relative}: incorrect or missing publication metadata {name}"
        for name, value in expected.items() if page.publication_metadata.get(name) != [value]
    ]
    if expected["zarc-requirements-approval"] == "PENDING":
        if CURRENT_APPROVAL_WHILE_PENDING.search(f"{page.text} {page.description}"):
            errors.append(f"{page.relative}: active requirements approval claim conflicts with the decision")
    return errors


SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"


def sitemap_locations(text: str) -> tuple[Counter, list[str]]:
    """The page each sitemap entry names, counted, and entries outside the origin."""
    try:
        document = ElementTree.fromstring(text)
    except ElementTree.ParseError as error:
        return Counter(), [f"sitemap.xml is not well-formed XML: {error}"]
    listed, errors = Counter(), []
    for element in document.iter(f"{{{SITEMAP_NAMESPACE}}}loc"):
        location = (element.text or "").strip()
        if location == SITE:
            listed["index.html"] += 1
        elif location.startswith(SITE + "/"):
            relative = location[len(SITE) + 1:]
            listed[relative + "index.html" if relative.endswith("/") else relative or "index.html"] += 1
        else:
            errors.append(f"sitemap entry outside the site origin: {location}")
    return listed, errors


def _renders(value: str, content: str) -> bool:
    """Whether a register cell is published, treating `;` cells as lists of identities."""
    value = " ".join(value.split())
    parts = [part.strip() for part in value.split(";") if part.strip()]
    if len(parts) > 1:
        return all(part in content for part in parts)
    return value in content


def _omitted_atlas_cells(rows, identity_field, page):
    """Check each register row inside its own rendered article, never the whole page."""
    omitted = []
    for row in rows:
        identity = row[identity_field]
        content = page.atlas_record_text(identity)
        if content is None:
            omitted.append(f"{identity}.{identity_field}")
            continue
        omitted.extend(f"{identity}.{column}" for column, value in row.items()
                       if not _renders(value, content))
    return sorted(omitted)


def verify(output: Path) -> list[str]:
    site = load()
    expected_metadata = site.publication_metadata
    errors: list[str] = []
    pages: dict[str, Page] = {}
    for path in sorted(output.rglob("*.html")):
        relative = path.relative_to(output).as_posix()
        page = Page(path, relative)
        try:
            page.feed(path.read_text(encoding="utf-8"))
            page.close()
        except Exception as error:  # broad by design: report the file, do not abort the scan
            errors.append(f"{relative}: cannot parse HTML: {error}")
            continue
        pages[relative] = page

        if not page.lang:
            errors.append(f"{relative}: missing html lang")
        if not page.title.strip():
            errors.append(f"{relative}: missing title")
        if not page.description.strip():
            errors.append(f"{relative}: missing meta description")
        if page.canonical != public_url(relative):
            errors.append(f"{relative}: canonical is not {public_url(relative)}")
        if page.csp != CSP:
            errors.append(f"{relative}: content security policy differs from the published policy")
        if not page.viewport:
            errors.append(f"{relative}: missing viewport meta")
        if page.charset.lower() != "utf-8":
            errors.append(f"{relative}: missing UTF-8 charset declaration")
        if page.h1 != 1:
            errors.append(f"{relative}: expected exactly one h1, found {page.h1}")
        if page.mains != 1:
            errors.append(f"{relative}: expected exactly one main landmark, found {page.mains}")
        if not page.has_skip:
            errors.append(f"{relative}: missing skip link to #main")

        duplicates = sorted(name for name, count in Counter(page.ids).items() if count > 1)
        if duplicates:
            errors.append(f"{relative}: duplicate ids: {', '.join(duplicates)}")

        for src, alt in page.images:
            if alt is None:
                errors.append(f"{relative}: image without alt attribute: {src}")
            if not src:
                errors.append(f"{relative}: image without src")
                continue
            target = _target(output, path, src)
            if not target.exists():
                errors.append(f"{relative}: missing image {src}")

        for tag, identifier, aria, labelledby, wrapped in page.controls:
            # A control is named by aria-label, by aria-labelledby, by a label that
            # names its id, or by a label that wraps it.
            named = bool(aria.strip() or labelledby.strip() or wrapped
                         or (identifier and identifier in page.labels))
            if not identifier and not named:
                errors.append(f"{relative}: {tag} without id or source container")
            elif identifier and not named:
                errors.append(f"{relative}: {tag}#{identifier} has no label")

        for has_text, _unused in page.buttons:
            if not has_text:
                errors.append(f"{relative}: button without text or aria-label")

        for role, label, labelledby in page.svgs:
            if role == "img" and not (label.strip() or labelledby.strip()):
                errors.append(f"{relative}: svg role=img without an accessible name")
            for reference in labelledby.split():
                if reference not in page.ids:
                    errors.append(f"{relative}: svg aria-labelledby references missing id {reference}")

        errors.extend(publication_claim_errors(page, expected_metadata))

        lowered = f"{page.text} {page.description}".lower()
        for pattern, description in FORBIDDEN:
            if pattern.search(lowered):
                errors.append(f"{relative}: forbidden {description}")

    for relative, page in pages.items():
        for href in page.links:
            parts = urlsplit(href)
            scheme = parts.scheme.lower()
            if scheme == "http":
                errors.append(f"{relative}: insecure external link {href}")
            if scheme == "https" and "." not in parts.netloc:
                errors.append(f"{relative}: malformed external link {href}")
            if scheme in SKIP or parts.netloc:
                continue
            if not parts.path and not parts.fragment:
                continue
            target = _target(output, page.path, parts.path)
            try:
                target_relative = target.relative_to(output).as_posix()
            except ValueError:
                errors.append(f"{relative}: link escapes the site root: {href}")
                continue
            if not target.exists() or not target.is_file():
                errors.append(f"{relative}: broken link {href}")
                continue
            if parts.fragment and target_relative.endswith(".html"):
                destination = pages.get(target_relative)
                if destination and parts.fragment not in destination.ids:
                    errors.append(f"{relative}: missing anchor #{parts.fragment} in {target_relative}")

    sitemap = output / "sitemap.xml"
    declared = {path for path in routes(site) if path != "404.html"}
    if sitemap.exists():
        listed, sitemap_errors = sitemap_locations(sitemap.read_text(encoding="utf-8"))
        errors.extend(sitemap_errors)
        repeated = sorted(name for name, count in listed.items() if count > 1)
        if repeated:
            errors.append(f"sitemap: duplicate entries {repeated}")
        # Completeness is measured against the declared page inventory, not
        # against whatever the build happened to emit.
        for missing in sorted(declared - set(listed)):
            errors.append(f"sitemap: missing {missing}")
        for extra in sorted(set(listed) - declared):
            errors.append(f"sitemap: unknown page {extra}")
    else:
        errors.append("sitemap.xml is missing")

    for missing in sorted(declared - set(pages)):
        errors.append(f"declared page was not generated: {missing}")
    for extra in sorted(set(pages) - declared - {"404.html"}):
        errors.append(f"page is not part of the declared inventory: {extra}")

    counts = site.counts
    detail = {path.stem for path in (output / "requirements").glob("*.html")}
    expected_details = set(site.requirement_by_id)
    if detail != expected_details:
        errors.append(
            f"requirement pages differ from the register: missing {sorted(expected_details - detail)}, "
            f"unexpected {sorted(detail - expected_details)}"
        )

    # A page that merely shares an identity with the register can still omit or
    # contradict the normative text, so every normative field is read back.
    normative = ("ID", "Scope", "Requirement", "Acceptance", "Verification_method", "Evidence")
    for row in site.requirements:
        page = pages.get(f"requirements/{row['ID']}.html")
        if page is None:
            continue                      # already reported by the inventory comparison
        content = f"{page.title} {page.text} {page.description}"
        for field in normative:
            value = " ".join(row[field].split())
            if value and value not in content:
                errors.append(f"requirements/{row['ID']}.html: {field} text is not published")

    for source, relative in DOWNLOADS:
        published = output / relative
        if not published.is_file():
            errors.append(f"downloads: missing {relative}")
        elif published.read_bytes() != source.read_bytes():
            errors.append(f"downloads: {relative} differs from {source.relative_to(REPOSITORY)}")

    public_counts = {
        "requirements.html": [f"{counts['requirements']} requirements", f"Browse {counts['clauses']} clauses"],
        "architecture.html": [f"{counts['views']} rendered views", f"{counts['capabilities']} capabilities"],
        "decisions.html": [f"{counts['adrs']} draft ZARC architecture decision records"],
        "de/index.html": [f"{counts['requirements']} Datensätze, {counts['clauses']} Klauseln, {counts['needs']} Bedarfe."],
    }
    for relative, expected_counts in public_counts.items():
        page = pages.get(relative)
        if page is None:
            errors.append(f"{relative}: expected public page is missing")
            continue
        content = f"{page.text} {page.description}"
        for expected in expected_counts:
            if expected not in content:
                errors.append(f"{relative}: missing register-derived count: {expected}")

    for relative in ("transparency.html", "architecture.html", "partners.html"):
        page = pages.get(relative)
        if page is None:
            errors.append(f"{relative}: expected public page is missing")
        elif "not run" not in page.text.lower():
            errors.append(f"{relative}: missing an explicit NOT RUN boundary")

    # Architecture explorers must expose every registered identity and every
    # registered field, not only the identifier.
    for key, *_ in TOPICS:
        if url(key) not in pages:
            errors.append(f"architecture atlas: missing {url(key)}")
    for rows, field, key in ((site.components, "Component_ID", "components"),
                             (site.interfaces, "Interface_ID", "interfaces")):
        explorer_page = pages.get(url(key))
        if explorer_page is None:
            continue                      # reported by the atlas route check above
        omitted = _omitted_atlas_cells(rows, field, explorer_page)
        if omitted:
            errors.append(f"architecture atlas: {url(key)} does not publish {omitted[:10]}")
        if "not run" not in explorer_page.text.lower():
            errors.append(f"architecture atlas: {url(key)} missing NOT RUN boundary")

    # Every published script and stylesheet is an asset of the site: it must
    # exist, and every shipped script or stylesheet must actually be referenced.
    referenced = set()
    scripts = ""
    shipped = [output / relative for _source, relative in DOWNLOADS
               if relative.endswith((".js", ".css"))]
    for path in shipped:
        if path.suffix == ".js":
            scripts += path.read_text(encoding="utf-8", errors="replace")
    for relative, page in pages.items():
        for asset in page.assets:
            target = _target(output, page.path, urlsplit(asset).path)
            referenced.add(target)
            if not target.is_file():
                errors.append(f"{relative}: missing asset {asset}")
    for path in shipped:
        relative = path.relative_to(output).as_posix()
        if path.resolve() in referenced:
            continue
        if relative in scripts:
            continue                      # named from another script, e.g. a dynamic import
        errors.append(f"asset inventory: {relative} is published but no page or script references it")

    # Proposed prototype plan must remain reachable and complete.
    plan = pages.get("prototype.html")
    if not plan:
        errors.append("prototype plan: page missing")
    else:
        expected = {f"DD-{i:03}" for i in range(1, 11)} | {"position", "h0", "lab", "hardware", "repository", "deliverables", "schedule", "next"}
        missing = expected - set(plan.ids)
        if missing:
            errors.append(f"prototype plan: missing anchors {sorted(missing)}")
        if "not run" not in plan.text.lower():
            errors.append("prototype plan: missing NOT RUN boundary")
        h0_links = {f"requirements/{row['ID']}.html" for row in site.requirements if row["Scope"] == "H0"}
        if h0_links - set(plan.links):
            errors.append("prototype plan: missing H0 requirement links")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("build/requirements-site"))
    args = parser.parse_args(argv)
    output = args.output.resolve()
    if not output.is_dir():
        parser.exit(1, f"site verification: not a directory: {output}\n")
    errors = verify(output)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        parser.exit(1, f"site verification: {len(errors)} problem(s)\n")
    pages = len(list(output.rglob("*.html")))
    print(f"PASS: {pages} pages, internal links, anchors, ids, metadata, sitemap and claim checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
