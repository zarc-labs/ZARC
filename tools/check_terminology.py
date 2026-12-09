"""Inventory and scan every tracked repository file for terminology and naming candidates."""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
POLICY = "docs/standards/terminology.json"
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# Console surface for unresolved dispositions; the retained JSON keeps all of them.
PRINT_UNRESOLVED = 50


def tracked_paths(root):
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return sorted(set(raw.decode("utf-8").split("\0")) - {""})


def glb_text(data):
    if len(data) < 20:
        raise ValueError("truncated GLB header")
    magic, version, length, size, kind = struct.unpack_from("<4sIII4s", data)
    if (magic, version, length, kind) != (b"glTF", 2, len(data), b"JSON") or size > length - 20:
        raise ValueError("invalid GLB 2.0 JSON chunk")
    document = json.loads(data[20:20 + size])
    return json.dumps(document, indent=2, ensure_ascii=False).splitlines()


def webp_text(data):
    if len(data) < 12:
        raise ValueError("truncated WebP header")
    magic, length, kind = struct.unpack_from("<4sI4s", data)
    if (magic, length + 8, kind) != (b"RIFF", len(data), b"WEBP"):
        raise ValueError("invalid WebP container")
    lines = []
    offset = 12
    has_image = False
    while offset + 8 <= len(data):
        kind, size = struct.unpack_from("<4sI", data, offset)
        start = offset + 8
        offset = start + size + size % 2
        if offset > len(data):
            raise ValueError("truncated WebP chunk")
        if kind == b"XMP ":
            lines.extend(data[start:start + size].decode("utf-8-sig").splitlines())
        elif kind in {b"VP8 ", b"VP8L"}:
            has_image = True
        elif kind not in {b"VP8X", b"ICCP", b"ALPH"}:
            raise ValueError(f"WebP chunk {kind!r} needs an explicit content extractor")
    if offset != len(data) or not has_image:
        raise ValueError("missing or incomplete WebP image")
    return lines


def extract(path):
    if path.suffix.lower() == ".docx":
        lines = []
        with ZipFile(path) as archive:
            for name in sorted(archive.namelist()):
                if name.startswith("word/") and name.endswith(".xml"):
                    root = ET.fromstring(archive.read(name))
                    for paragraph in root.iter(WORD_NS + "p"):
                        lines.append("".join(node.text or "" for node in paragraph.iter(WORD_NS + "t")))
        if not any(lines):
            raise ValueError("no Word text extracted")
        return "word-paragraphs", lines
    if path.suffix.lower() == ".pdf":
        result = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(path), "-"],
                                check=True, capture_output=True)
        lines = result.stdout.decode("utf-8").splitlines()
        if not any(line.strip() for line in lines):
            raise ValueError("no PDF text extracted")
        return "pdf-text-lines", lines
    data = path.read_bytes()
    if path.suffix.lower() == ".glb":
        return "gltf-json-lines", glb_text(data)
    if path.suffix.lower() == ".webp":
        return "webp-metadata-lines", webp_text(data)
    if b"\0" in data:
        raise ValueError("binary format needs an explicit content extractor")
    return "text-lines", data.decode("utf-8-sig").splitlines()


def normalized(text):
    # Also recognize identifiers such as PascalCase, snake_case and kebab-case.
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


# These are format conventions, not exemptions from content scanning.
ROOT_FILE_NAMES = {".gitattributes", ".gitignore", "AUTHORS.md", "CONTRIBUTING.md",
                   "LICENSE", "REUSE.toml", "README.md", "SECURITY.md",
                   "CHANGELOG.md", "CODE_OF_CONDUCT.md", "GOVERNANCE.md", "SUPPORT.md"}
TOOLCHAIN_NAMES = {"src/runtime/core/applications/p01-network/Kconfig",
                   "simulation/renode/nucleo_h743zi.repl", "LICENSES/MIT.txt",
                   ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE.md",
                   "simulation/os-profiles/freertos-mps2/FreeRTOSConfig.h",
                   "simulation/os-profiles/freertos-mps2/startup.S",
                   "simulation/vehicle/ros-service/zarc_service_fixture_interfaces/srv/Exchange.srv",
                   "src/runtime/core/bindings/commonapi/Fixture.fdepl",
                   "src/runtime/core/bindings/commonapi/Fixture.fidl",
                   "src/runtime/core/bindings/native-app/native_configuration.json"}
TOOLCHAIN_DIRECTORIES = {
    "simulation/vehicle/ros-service/zarc_micro_service_peer",
    "simulation/vehicle/ros-service/zarc_service_fixture_interfaces",
}


def valid_directory(root, rel):
    name = Path(rel).name
    if rel in {".github", "LICENSES"}:
        return True
    if rel in TOOLCHAIN_DIRECTORIES:
        # ROS package paths retain their declared package names.
        try:
            package = ET.parse(root / rel / "package.xml").getroot()
            return package.tag == "package" and package.findtext("name") == name
        except (OSError, ET.ParseError):
            return False
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", name):
        return True
    if re.fullmatch(r"[a-z][a-z0-9_]*", name) and (root / rel / "__init__.py").is_file():
        return True
    return re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) is not None


def valid_filename(rel):
    path = Path(rel)
    name = path.name
    if rel in ROOT_FILE_NAMES or rel in TOOLCHAIN_NAMES or name in {"README.md", "CMakeLists.txt"}:
        return True
    if path.suffix in {".py", ".c", ".cpp", ".h", ".hpp"}:
        return re.fullmatch(r"[a-z0-9_]+", path.stem) is not None
    if re.fullmatch(r"(?:ADR|DD|ICD|VIEW)-[A-Z0-9]+(?:-[a-z0-9]+)*\.(?:md|csv|json|mmd|svg)", name):
        return True
    if re.fullmatch(r"H[01]-[0-9]+\.json", name) and rel.startswith("tests/fixtures/"):
        return True
    return re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", name) is not None


def python_identifier_issues(source):
    """Check declared function and class names; allow actual framework overrides."""
    tree = ast.parse(source)
    overrides = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = {base.id if isinstance(base, ast.Name) else base.attr
                 for base in node.bases if isinstance(base, (ast.Name, ast.Attribute))}
        for member in node.body:
            if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if ("TestCase" in bases or "IsolatedAsyncioTestCase" in bases) and member.name in {
                "setUp", "tearDown", "setUpClass", "tearDownClass",
                "asyncSetUp", "asyncTearDown", "runTest"
            }:
                overrides.add(member)
            # These are Python unittest's fixed result callbacks, not project API names.
            if bases & {"TestResult", "TextTestResult"} and member.name in {
                "startTest", "stopTest", "startTestRun", "stopTestRun",
                "addSuccess", "addFailure", "addError", "addSkip",
                "addExpectedFailure", "addUnexpectedSuccess", "addSubTest",
            }:
                overrides.add(member)
            if "BaseHTTPRequestHandler" in bases and re.fullmatch(r"do_[A-Z]+", member.name):
                overrides.add(member)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node not in overrides and not re.fullmatch(r"[a-z_][a-z0-9_]*", node.name):
                yield node.lineno, node.name, "snake_case function"
        elif isinstance(node, ast.ClassDef):
            if not re.fullmatch(r"_*[A-Z][a-zA-Z0-9]*", node.name):
                yield node.lineno, node.name, "PascalCase class"


def schema_property_issues(document, location="$"):
    """Inspect property declarations in project-owned JSON Schemas."""
    if isinstance(document, dict):
        properties = document.get("properties")
        if isinstance(properties, dict):
            for name in properties:
                if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
                    yield location + ".properties." + name, name
        for key, value in document.items():
            yield from schema_property_issues(value, location + "." + key)
    elif isinstance(document, list):
        for index, value in enumerate(document):
            yield from schema_property_issues(value, f"{location}[{index}]")


def scan(root):
    policy = json.loads((root / POLICY).read_text(encoding="utf-8"))

    def phrase(word):
        return re.compile(r"(?<!\w)" + re.escape(normalized(word)) + r"(?:s|es)?(?!\w)")

    patterns = [(entry, phrase(entry["term"])) for entry in policy["terms"]]
    review = [(word, phrase(word)) for word in policy["review_words"]]
    files, findings, errors = [], [], []
    paths = tracked_paths(root)
    directories = sorted({str(parent).replace("\\", "/") for rel in paths
                          for parent in Path(rel).parents if str(parent) != "."})
    for rel in paths:
        path = root / rel
        try:
            if path.is_symlink() or not path.is_file():
                raise ValueError("not a regular tracked file")
            data = path.read_bytes()
            kind, lines = extract(path)
            record = {"path": rel, "sha256": hashlib.sha256(data).hexdigest(),
                      "content_kind": kind, "lines_scanned": len(lines),
                      "semantic_review": "PENDING",
                      "review_method": "Automated extraction and naming/terminology scan only",
                      "reviewer": None, "review_date": None,
                      "limitations": "Semantic and visual review not recorded"}
            files.append(record)
            if path.suffix == ".py":
                for number, name, preferred in python_identifier_issues("\n".join(lines)):
                    findings.append({"path": rel, "line": number, "term": name,
                                     "preferred": preferred, "action": "avoid"})
            if rel.startswith("interfaces/schemas/") and path.suffix == ".json":
                for location, name in schema_property_issues(json.loads("\n".join(lines))):
                    findings.append({"path": rel, "line": 0, "location": location,
                                     "term": name, "preferred": "snake_case schema property",
                                     "action": "avoid"})
            for number, line in enumerate([rel, *lines]):
                # The dictionary itself is scanned, but definitions of discouraged
                # terms are not instances of their use as project names.
                if rel == POLICY and number:
                    continue
                value = normalized(line)
                for entry, pattern in patterns:
                    if pattern.search(value):
                        findings.append({"path": rel, "line": number, "term": entry["term"],
                                         "preferred": entry["preferred"], "action": entry["action"]})
                for word, pattern in review:
                    if pattern.search(value):
                        findings.append({"path": rel, "line": number, "term": word,
                                         "action": "context-review", "text": line,
                                         "text_sha256": hashlib.sha256(line.encode("utf-8")).hexdigest()})
        except (OSError, ValueError, UnicodeError, SyntaxError, ET.ParseError,
                subprocess.SubprocessError) as error:
            errors.append({"path": rel, "error": str(error)})
    for rel in paths:
        if not valid_filename(rel):
            findings.append({"path": rel, "line": 0, "term": "filename convention",
                             "preferred": "standard descriptive filename", "action": "avoid"})
    for rel in directories:
        if not valid_directory(root, rel):
            findings.append({"path": rel, "line": 0, "term": "directory convention",
                             "preferred": "standard descriptive directory", "action": "avoid"})
    for rel in paths + directories:
        if re.search(r"(?:^|/)pages\d+\.py$", rel):
            findings.append({"path": rel, "line": 0, "term": "numbered page module",
                             "preferred": "descriptive module name", "action": "avoid"})
    by_path = {record["path"]: record for record in files}
    for finding in findings:
        record = by_path.get(finding["path"])
        if record:
            finding["file_sha256"] = record["sha256"]
        if finding["action"] == "context-review":
            finding.update(disposition="UNRESOLVED", rationale="Context requires accountable semantic review", reviewer=None, review_date=None)
    directory_records = []
    for rel in directories:
        descendants = [name for name in paths if name.startswith(rel + "/")]
        members = [(name, by_path[name]["sha256"]) for name in descendants if name in by_path]
        # A member that failed extraction is absent from the digest. Recording it keeps
        # member_count and sha256 from reading as a complete inventory.
        unrecorded = sorted(set(descendants) - set(name for name, _ in members))
        digest = hashlib.sha256(json.dumps(members, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        directory_records.append({"path": rel, "sha256": digest, "member_count": len(members),
                                  "unrecorded_members": unrecorded,
                                  "semantic_review": "PENDING", "reviewer": None, "review_date": None,
                                  "review_method": "Automated path and descendant inventory",
                                  "limitations": "Semantic organization not reviewed; members that "
                                                 "failed extraction are listed, not digested"})
    counts = {kind: sum(item["action"] == kind for item in findings)
              for kind in ("avoid", "review", "context-review")}
    unresolved = [item for item in findings if item.get("disposition") == "UNRESOLVED"]
    return {"schema": 1, "commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "tracked_files": len(paths), "tracked_directories": directories,
        "directory_records": directory_records,
        "directories_with_unrecorded_members": sum(1 for row in directory_records
                                                   if row["unrecorded_members"]),
        "unresolved_findings": len(unresolved),
        "scanned_files": len(files), "scanned_lines": sum(f["lines_scanned"] for f in files),
        "files": files, "findings": findings, "counts": counts, "errors": errors,
        "context_counts": dict(sorted(Counter(f["term"] for f in findings
                                            if f["action"] == "context-review").items())),
        "semantic_review_complete": False,
        "limitations": ["Automated line matching is not semantic or visual review.",
                        "Image pixels and raster text are not scanned by metadata or document text extraction.",
                        "Line 0 refers to a path or a structured record identified by location.",
                        "Identifier checks cover Python declarations and project JSON Schema properties; other source identifiers require review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("build/terminology-audit.json"))
    parser.add_argument("--enforce", action="store_true",
                        help="fail on naming violations, unresolved mapped terms, or incomplete extraction")
    args = parser.parse_args()
    report = scan(ROOT)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("commit", "tracked_files",
                     "scanned_files", "scanned_lines", "counts", "unresolved_findings",
                     "directories_with_unrecorded_members", "errors")}, indent=2))
    print("Semantic review is pending; automated scanning is not approval.")
    for finding in report["findings"]:
        if finding["action"] in {"avoid", "review"}:
            print(f"{finding['path']}:{finding['line']}: {finding['term']} -> {finding['preferred']}")
    # The UNRESOLVED dispositions assigned to context-review hits are part of the report;
    # withholding them would make the run look settled when it is not. The retained JSON
    # carries every one, so the console shows the roll-up plus a bounded sample.
    unresolved = [finding for finding in report["findings"]
                  if finding.get("disposition") == "UNRESOLVED"]
    for term, count in sorted(Counter(finding["term"] for finding in unresolved).items()):
        print(f"UNRESOLVED {term}: {count} dispositions awaiting accountable review")
    for finding in unresolved[:PRINT_UNRESOLVED]:
        print(f"UNRESOLVED {finding['path']}:{finding['line']}: {finding['term']} "
              f"(reviewer: {finding['reviewer'] or 'none recorded'})")
    if len(unresolved) > PRINT_UNRESOLVED:
        print(f"UNRESOLVED {len(unresolved) - PRINT_UNRESOLVED} further dispositions are "
              f"retained in {args.out}")
    return int(bool(report["errors"] or (args.enforce and (report["counts"]["avoid"] or report["counts"]["review"]))))


if __name__ == "__main__":
    raise SystemExit(main())
