"""Validate the generated ZARC portal before publication."""

from __future__ import annotations

import argparse
import csv
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://zarc-labs.github.io/ZARC"
SKIP = {"http", "https", "mailto", "tel", "data"}

FORBIDDEN = [
    (re.compile(r"\bno requirement has been verified\b", re.I), "stale development verification claim"),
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
        self.controls: list[tuple[str, str, str]] = []
        self.labels: set[str] = set()
        self.buttons: list[tuple[bool, str]] = []
        self.svgs: list[tuple[str, str, str]] = []
        self.title = ""
        self.description = ""
        self.canonical = ""
        self.csp = ""
        self.viewport = ""
        self.charset = ""
        self.h1 = 0
        self.has_main = False
        self.has_skip = False
        self._in_title = False
        self._in_script = 0
        self._button_text = False
        self._button_has_text = False
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        if tag == "html":
            self.lang = attributes.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag in {"script", "style"}:
            self._in_script += 1
        elif tag == "h1":
            self.h1 += 1
        elif tag == "main":
            self.has_main = True
        elif tag == "meta":
            name = attributes.get("name", "").lower()
            if name == "description":
                self.description = attributes.get("content", "")
            if name == "viewport":
                self.viewport = attributes.get("content", "")
            if "charset" in attributes:
                self.charset = attributes.get("charset", "")
            if attributes.get("http-equiv", "").lower() == "content-security-policy":
                self.csp = attributes.get("content", "")
        elif tag == "link":
            if attributes.get("rel", "").lower() == "canonical":
                self.canonical = attributes.get("href", "")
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
                self.controls.append((tag, attributes.get("id", ""), attributes.get("aria-label", "")))
        elif tag == "label":
            target = attributes.get("for", "")
            if target:
                self.labels.add(target)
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
        if tag == "title":
            self._in_title = False
        elif tag in {"script", "style"} and self._in_script:
            self._in_script -= 1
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
            if self._button_text and data.strip():
                self._button_has_text = True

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


def verify(output: Path) -> list[str]:
    errors: list[str] = []
    pages: dict[str, Page] = {}
    for path in sorted(output.rglob("*.html")):
        relative = path.relative_to(output).as_posix()
        page = Page(path, relative)
        try:
            page.feed(path.read_text(encoding="utf-8"))
            page.close()
        except Exception as error:  # noqa: BLE001 - report the file, do not abort the scan
            errors.append(f"{relative}: cannot parse HTML: {error}")
            continue
        pages[relative] = page

        if not page.lang:
            errors.append(f"{relative}: missing html lang")
        if not page.title.strip():
            errors.append(f"{relative}: missing title")
        if not page.description.strip():
            errors.append(f"{relative}: missing meta description")
        if not page.canonical.startswith(SITE):
            errors.append(f"{relative}: canonical is not under {SITE}")
        if not page.csp:
            errors.append(f"{relative}: missing content security policy")
        if not page.viewport:
            errors.append(f"{relative}: missing viewport meta")
        if page.charset.lower() != "utf-8":
            errors.append(f"{relative}: missing UTF-8 charset declaration")
        if page.h1 != 1:
            errors.append(f"{relative}: expected exactly one h1, found {page.h1}")
        if not page.has_main:
            errors.append(f"{relative}: missing main landmark")
        if not page.has_skip:
            errors.append(f"{relative}: missing skip link to #main")

        duplicates = sorted({item for item in page.ids if page.ids.count(item) > 1})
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

        for tag, identifier, aria in page.controls:
            if not identifier and not aria:
                errors.append(f"{relative}: {tag} without id or aria-label")
            elif identifier and identifier not in page.labels and not aria:
                errors.append(f"{relative}: {tag}#{identifier} has no label")

        for has_text, _unused in page.buttons:
            if not has_text:
                errors.append(f"{relative}: button without text or aria-label")

        for role, label, labelledby in page.svgs:
            if role == "img" and not (label.strip() or labelledby.strip()):
                errors.append(f"{relative}: svg role=img without an accessible name")

        lowered = page.text.lower()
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
    if not sitemap.exists():
        errors.append("sitemap.xml is missing")
    else:
        locations = re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text(encoding="utf-8"))
        listed = set()
        for location in locations:
            location = location.strip()
            if location == SITE:
                listed.add("index.html")
            elif location.startswith(SITE + "/"):
                relative = location[len(SITE) + 1:]
                if not relative:
                    listed.add("index.html")
                else:
                    listed.add(relative + "index.html" if relative.endswith("/") else relative)
            else:
                errors.append(f"sitemap entry outside the site origin: {location}")
        expected = {path for path in pages if path != "404.html"}
        for missing in sorted(expected - listed):
            errors.append(f"sitemap: missing {missing}")
        for extra in sorted(listed - expected):
            errors.append(f"sitemap: unknown page {extra}")

    register = ROOT / "docs/requirements/5.0.0/requirements.csv"
    with register.open(encoding="utf-8-sig", newline="") as stream:
        count = sum(1 for _row in csv.DictReader(stream))
    detail = list((output / "requirements").glob("*.html"))
    if len(detail) != count:
        errors.append(f"requirement pages: {len(detail)} generated for {count} records")
    explorer = pages.get("requirements.html")
    if explorer and f"{count} requirements" not in explorer.text:
        errors.append("requirements.html does not state the generated requirement count")

    for relative in ("transparency.html", "architecture.html", "partners.html"):
        page = pages.get(relative)
        if page and "not run" not in page.text.lower():
            errors.append(f"{relative}: missing an explicit NOT RUN boundary")

    # Architecture explorers must expose every registered identity and every topic.
    from website.architecture_sections import TOPICS, url
    for key, *_ in TOPICS:
        if url(key) not in pages:
            errors.append(f"architecture atlas: missing {url(key)}")
    for filename, field, key in (("components.csv", "Component_ID", "components"), ("interfaces.csv", "Interface_ID", "interfaces")):
        source = ROOT / "docs/architecture/5.0.0" / filename
        with source.open(encoding="utf-8-sig", newline="") as stream:
            expected_ids = {row[field] for row in csv.DictReader(stream)}
        explorer_page = pages.get(url(key))
        if explorer_page:
            missing = expected_ids - set(explorer_page.ids)
            if missing:
                errors.append(f"architecture atlas: {url(key)} missing {sorted(missing)}")
            if "not run" not in explorer_page.text.lower():
                errors.append(f"architecture atlas: {url(key)} missing NOT RUN boundary")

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
        with register.open(encoding="utf-8-sig", newline="") as stream:
            h0_links = {f"requirements/{row['ID']}.html" for row in csv.DictReader(stream) if row["Scope"] == "H0"}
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
