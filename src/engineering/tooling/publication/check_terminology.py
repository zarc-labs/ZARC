"""Inventory and scan every file at a pinned revision for terminology and naming candidates."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from engineering.output_policy import add_read_only_option, dry_run_notice, resolve_report_path
from engineering.tooling.publication.terminology_retentions import (
    NATIVE_PACKAGE, NATIVE_CASES_DIGEST, NATIVE_CASE, native_refusal_reference,
    native_refusal_occurrence as _native_refusal_occurrence, citation_blob as _citation_blob,
)

ROOT = Path(__file__).resolve().parents[4]
POLICY = "docs/standards/terminology.json"
EXCEPTIONS = "docs/standards/naming-exceptions.json"
REGISTER_ARCHIVE = "docs/governance/audit-snapshots/2026-12-16-consolidated-jira-task-register.zip"
REGISTER_ARCHIVE_BLOB = "6e1fbe04debcd00299f6115f1cfc4e8a6e5a5216"
REGISTER_CURRENT = "docs/governance/master-task-register.csv"
REGISTER_QUOTE_KEY = "ZL-ZR-GH-1208-C14"
# Mirrors of third-party bytes carry an index that records each imported file's git blob.
# A mapped term inside bytes that still match that index is inherited text rather than a
# ZARC style choice, so it is retained with the same blob-bound treatment as a verbatim
# quotation. Editing an imported file changes its blob, voids the retention and gates.
VENDOR_MANIFEST_SCHEMA = "zarc.oaif-vendor-subset/2.0.0"
# The pinned OAIF 6.0.0 vendoring carries its own index over both surfaces it writes: the
# executed bytes under `src/engineering/integration/oaif/contract/` and the normative prose
# mirror under `docs/upstream/oaif-6.0.0/`. Each is emitted by
# `engineering.tooling.verification.oaif6_vendor`, which refuses a dirty source checkout, so an
# index is only as trustworthy as that generator and the authority record beside it.
CANDIDATE_VENDOR_SCHEMA = "zarc.oaif-upstream-vendor-manifest/1"
# Each index is read only under the schema it declares; an index that restates another
# tool's shape is ignored rather than trusted.
VENDOR_INDEXES = {
    "docs/upstream/oaif-2.0.0/VENDOR-MANIFEST.json": VENDOR_MANIFEST_SCHEMA,
    "docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json": CANDIDATE_VENDOR_SCHEMA,
}
# The single OAIF authority record and the corpus it binds, read as a second index shape.
# The three identity values below are the release axes `authority.py` refuses anything else
# against, so a record for another release contributes no coverage here either.
AUTHORITY_RECORD = "src/engineering/integration/oaif/authority.json"
AUTHORITY_CORPUS = "src/engineering/integration/oaif/contract"
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
GLB_CHUNKS = {b"JSON", b"BIN\0"}
# Console surface for unresolved dispositions; the retained JSON keeps all of them.
PRINT_UNRESOLVED = 50
PDF_TIMEOUT_SECONDS = 120
# The committed PDF is read through `pdftotext`, and the front-ends of that command name
# are not interchangeable. Only Poppler accepts the `- -` stdin form used below; Xpdf and
# mupdf-tools reject it outright, and even where all three extract, they disagree at
# wrapped table cells, which changes the scanned bytes and therefore the findings. The
# environment that populates PATH decides the verdict silently, so the census records
# which front-end actually ran and refuses a non-Poppler one by name instead of reporting
# an unexplained extraction error. The validated build is the one CI installs, read from
# its own digest lock rather than duplicated here.
FRONT_END_LOCK = ".github/dependencies/verification-poppler-lock.txt"
FRONT_END_TIMEOUT_SECONDS = 20
FRONT_END_REFUSAL = "PDFTOTEXT_FRONT_END_NOT_POPPLER"
FRONT_END_BANNER = re.compile(r"pdftotext version (\S+)", re.I)
_frontend_cache = {}
OBJECT_ID = re.compile(r"[0-9a-f]{40,64}")
# Actions that make `--enforce` fail. The remaining actions are candidates that
# only an accountable reviewer can settle, so they are counted and retained
# without being presented as a passed review.
GATING_ACTIONS = ("avoid", "review")
ACTIONS = ("avoid", "review", "context-review", "predicate-review", "identifier-review", "acronym-review")
# A corrupt archive or a failed extractor must be recorded for that path instead of
# aborting the whole scan; the same tuple lets a verifier re-derive extraction.
EXTRACTION_ERRORS = (OSError, ValueError, UnicodeError, SyntaxError, ET.ParseError, KeyError,
                     BadZipFile, EOFError, struct.error, subprocess.SubprocessError)
SUMMARY_KEYS = (
    "schema", "requested_revision", "commit", "worktree", "policy", "pdftotext",
    "naming_exceptions",
    "tracked_files", "tracked_directories", "directory_records",
    "directories_with_unrecorded_members", "unresolved_findings", "scanned_files",
    "scanned_lines", "coverage", "files", "findings", "counts", "context_counts",
    "acronym_counts", "review_status", "enforcement", "errors",
    "semantic_review_complete", "limitations",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON field: " + key)
        result[key] = value
    return result


def git(root, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=root, stderr=subprocess.PIPE)


def resolve_commit(root, revision="HEAD"):
    """Resolve a revision to the exact commit whose bytes this scan describes."""
    text = git(root, "rev-parse", "--verify", "--end-of-options", str(revision) + "^{commit}").decode("ascii").strip()
    require(OBJECT_ID.fullmatch(text) is not None, "revision does not resolve to a commit")
    return text


def commit_tree(root, revision="HEAD"):
    """Resolve a revision once and walk its committed tree once.

    Returns ``(commit, paths, modes)`` for the exact commit, where ``paths`` is the
    tracked-path list and ``modes`` maps each path to its committed mode bytes.

    A single scan needs all three for exactly one commit, and the values cannot
    differ per consumer because they are all pinned to that commit. Resolving and
    walking per consumer was the redundancy: `scan` fired four `rev-parse` and
    three `ls-tree` for the same commit. One `ls-tree --full-tree` also yields the
    same path set the separate `--name-only` listing did, so nothing is lost here.
    """
    commit = resolve_commit(root, revision)
    modes = {}
    for entry in git(root, "ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if entry:
            metadata, name = entry.split(b"\t", 1)
            modes[name.decode("utf-8")] = metadata.split()[0]
    return commit, sorted(set(modes) - {""}), modes


def tracked_paths(root, commit="HEAD"):
    """Tracked paths at the requested revision, not at whatever the index holds now."""
    return commit_tree(root, commit)[1]


class Revision:
    """Read one blob per path from the scanned commit through a single git process.

    Reading the object store rather than the working tree means the digest and the
    scanned lines are the same bytes even when the checkout has since changed.
    """

    def __init__(self, root, revision="HEAD", tree=None):
        # `tree` is the (commit, paths, modes) triple a caller already measured with
        # `commit_tree`, so a scan that lists the commit up front does not re-resolve
        # and re-walk it for every Revision it opens. It is all three values or none,
        # which is why it is shared as one object rather than as a bare commit id.
        self.root = Path(root)
        if tree is None:
            tree = commit_tree(self.root, revision)
        self.commit, _, self.modes = tree
        self._process = subprocess.Popen(["git", "cat-file", "--batch"], cwd=self.root,
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL)

    def read(self, rel):
        require(self.modes.get(rel) in {b"100644", b"100755"}, "not a regular committed file")
        require("\n" not in rel and "\r" not in rel, "unsupported newline in path")
        self._process.stdin.write(f"{self.commit}:{rel}\n".encode("utf-8"))
        self._process.stdin.flush()
        header = self._process.stdout.readline().split()
        if header and header[-1] == b"missing":
            raise ValueError("path is not present at the scanned revision")
        require(len(header) == 3 and header[1] == b"blob", "path is not a file at the scanned revision")
        blob, size = header[0].decode("ascii"), int(header[2])
        data = self._process.stdout.read(size)
        self._process.stdout.read(1)
        require(len(data) == size, "truncated object read for " + rel)
        return blob, data

    def __enter__(self):
        return self

    def __exit__(self, *_exception):
        for stream in (self._process.stdin, self._process.stdout):
            try:
                stream.close()
            except OSError:
                pass
        self._process.wait()


def glb_text(data):
    """Validate the complete GLB container, then return its JSON document."""
    if len(data) < 20:
        raise ValueError("truncated GLB header")
    magic, version, length = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2:
        raise ValueError("invalid GLB 2.0 header")
    if length != len(data):
        raise ValueError("GLB declared length does not match the container")
    document, chunks, offset = None, [], 12
    while offset < length:
        if offset + 8 > length:
            raise ValueError("truncated GLB chunk header")
        size, kind = struct.unpack_from("<I4s", data, offset)
        start = offset + 8
        if start + size > length:
            raise ValueError("truncated GLB chunk")
        if kind not in GLB_CHUNKS:
            raise ValueError(f"GLB chunk {kind!r} needs an explicit content extractor")
        if kind == b"JSON":
            if document is not None or chunks:
                raise ValueError("GLB JSON chunk must be first and unique")
            document = json.loads(data[start:start + size])
        chunks.append(kind)
        offset = start + size
    if document is None:
        raise ValueError("missing GLB JSON chunk")
    asset = document.get("asset") if isinstance(document, dict) else None
    if not isinstance(asset, dict) or asset.get("version") != "2.0":
        raise ValueError("GLB asset version is not 2.0")
    if any("uri" not in buffer for buffer in document.get("buffers") or []) and b"BIN\0" not in chunks:
        raise ValueError("GLB declares an embedded buffer without a binary chunk")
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


def docx_text(data):
    lines = []
    with ZipFile(io.BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith("word/") and name.endswith(".xml"):
                root = ET.fromstring(archive.read(name))
                for paragraph in root.iter(WORD_NS + "p"):
                    lines.append("".join(node.text or "" for node in paragraph.iter(WORD_NS + "t")))
    if not any(lines):
        raise ValueError("no Word text extracted")
    return lines


def locked_poppler_version(root=None):
    """The poppler-utils version the CI lock pins, or None when the lock is unreadable.

    Read from `.github/dependencies/verification-poppler-lock.txt`, which names the exact
    package whose sha256 the provisioning step verifies, so the validated version is not a
    second copy that can drift away from the lock.
    """
    path = (Path(root) if root is not None else ROOT) / FRONT_END_LOCK
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"(?:^|/)poppler-utils_([0-9][^_/\s]*)_", text, re.M)
    return match.group(1) if match else None


def classify_frontend(banner):
    """Front-end family from a `pdftotext -v` banner. Poppler's own banner credits
    Glyph & Cog too, so the families are keyed on their distinct markers, not on that."""
    text = (banner or "").lower()
    if "poppler" in text or "poppler.freedesktop.org" in text:
        return "poppler"
    if "mupdf" in text:
        return "mupdf"
    if "xpdfreader.com" in text or "glyph & cog" in text:
        return "xpdf"
    return "unknown" if text.strip() else "absent"


def pdftotext_frontend(executable="pdftotext", refresh=False):
    """Which pdftotext is on PATH, its reported version, and the validated lock version.

    Memoised per process: the census extracts more than one PDF and the answer cannot
    change mid-run. The probe is bounded by a timeout like every other external call, and
    a stall is recorded as a named status rather than hanging the gate.
    """
    if _frontend_cache and not refresh:
        return dict(_frontend_cache, validated_version=locked_poppler_version())
    record = {"program": executable, "front_end": "absent", "version": None,
              "banner": None, "probe": "OK"}
    try:
        result = subprocess.run([executable, "-v"], check=False, capture_output=True,
                                timeout=FRONT_END_TIMEOUT_SECONDS)
        banner = (result.stderr or b"").decode("utf-8", "replace").strip()
        if not banner:
            banner = (result.stdout or b"").decode("utf-8", "replace").strip()
        record["banner"] = banner.splitlines()[0] if banner else None
        record["front_end"] = classify_frontend(banner)
        match = FRONT_END_BANNER.search(banner or "")
        record["version"] = match.group(1) if match else None
    except FileNotFoundError:
        record.update(probe="NOT INSTALLED", front_end="absent")
    except subprocess.TimeoutExpired:
        record.update(probe="TIMEOUT", front_end="unknown")
    except OSError as error:
        record.update(probe=f"UNREADABLE: {type(error).__name__}", front_end="unknown")
    _frontend_cache.clear()
    _frontend_cache.update(record)
    return dict(record, validated_version=locked_poppler_version())


def frontend_limitations(record=None):
    """Extraction limits the census states whenever a PDF was read through a front-end.

    A front-end other than the locked Poppler is a stated limitation, not a silent
    substitution: the verdict then belongs to that implementation, not to the
    qualified environment.
    """
    record = record or pdftotext_frontend()
    lines = [f"PDF text extracted by the {record['front_end']} front-end"
             + (f" version {record['version']}" if record.get("version") else "")
             + (f"; the locked CI build is Poppler {record['validated_version']}"
                if record.get("validated_version") else "; the CI lock version was unreadable")]
    if record["front_end"] not in ("poppler", "absent"):
        lines.append(f"NOT THE VALIDATED FRONT-END: {record['front_end']} "
                     f"{record.get('version')} was used instead of the locked Poppler; "
                     "cell-boundary text and therefore findings may differ from the "
                     "qualified environment")
    if record.get("probe") not in ("OK",):
        lines.append(f"FRONT-END PROBE {record.get('probe')}: the identity above is not established")
    return tuple(lines)


def pdf_text(data):
    frontend = pdftotext_frontend()
    if frontend["front_end"] not in ("poppler", "unknown", "absent"):
        raise ValueError(f"{FRONT_END_REFUSAL}: the gate was validated against Poppler "
                         f"{frontend['validated_version']} but PATH carries "
                         f"{frontend['front_end']} {frontend['version']} "
                         f"({frontend['banner']}); the stdin form, the wrapped-cell text and "
                         "so the findings are front-end dependent")
    if frontend["front_end"] == "absent":
        raise ValueError("pdftotext is not installed; the PDF cannot be extracted")
    try:
        result = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", "-", "-"],
                                input=data, check=True, capture_output=True,
                                timeout=PDF_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError(f"pdftotext exceeded {PDF_TIMEOUT_SECONDS} s")
    lines = result.stdout.decode("utf-8").splitlines()
    if not any(line.strip() for line in lines):
        raise ValueError("no PDF text extracted")
    return lines


def register_archive_text(data):
    """Read the single documented historical register member, never extract to disk."""
    member = "ZARC-Labs-Consolidated-Jira-Task-Register-2026-12-16.csv"
    with ZipFile(io.BytesIO(data)) as archive:
        require(archive.namelist() == [member], "unexpected historical register archive members")
        info = archive.getinfo(member)
        require(not info.is_dir() and info.file_size <= 10_000_000,
                "historical register CSV exceeds supported bounds")
        raw = archive.read(info)
        require(len(raw) == info.file_size, "historical register CSV size mismatch")
        return raw.decode("utf-8-sig").splitlines()


def extract(rel, data):
    """Return the extracted lines and the limits of that extraction for one blob."""
    suffix = Path(rel).suffix.lower()
    if rel == REGISTER_ARCHIVE:
        return "historical-register-csv-lines", register_archive_text(data), (
            "Single named historical CSV member; source terminology is not approved by extraction",)
    if suffix == ".docx":
        return "word-paragraphs", docx_text(data), (
            "WordprocessingML paragraph text only; visual elements and embedded image text are not established",)
    if suffix == ".pdf":
        return "pdf-text-lines", pdf_text(data), ("Extracted text only; scanned glyphs and visual layout are not verified",) + frontend_limitations()
    if suffix == ".glb":
        return "gltf-json-lines", glb_text(data), (
            "JSON document and container structure only; binary geometry is not decoded",)
    if suffix == ".webp":
        return "webp-metadata-lines", webp_text(data), (
            "Container chunks and XMP text only; image decoding and visual correctness "
            "are not established",)
    if b"\0" in data:
        raise ValueError("binary format needs an explicit content extractor")
    return "text-lines", data.decode("utf-8-sig").splitlines(), ()


def normalized(text, *, preserve_commas=False):
    """Fold identifiers and acronym runs into a comparable phrase form."""
    # Separate a trailing acronym from a following capitalised word: "SDVStack".
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    separator = (lambda match: "|" if "," in match.group() else " ") if preserve_commas else " "
    return re.sub(r"[^a-z0-9]+", separator, text.casefold()).strip(" |")


def load_policy(raw):
    """Validate the controlled terminology policy before any line is matched."""
    document = json.loads(raw, object_pairs_hook=strict_object)
    require(isinstance(document, dict) and set(document) == {"schema", "terms", "review_words", "acronyms"},
            "invalid terminology policy fields")
    require(document["schema"] == 1, "unknown terminology policy schema")
    terms, seen = [], set()
    require(isinstance(document["terms"], list) and document["terms"], "terms must be a non-empty list")
    for entry in document["terms"]:
        require(isinstance(entry, dict) and set(entry) == {"term", "preferred", "action"},
                "invalid term entry")
        for field in ("term", "preferred"):
            require(isinstance(entry[field], str) and entry[field].strip(), "empty term field")
        require(entry["action"] in {"avoid", "review"}, "invalid term action")
        key = normalized(entry["term"])
        require(key and key not in seen, "duplicate or empty term: " + entry["term"])
        seen.add(key)
        terms.append(entry)
    words = []
    require(isinstance(document["review_words"], list), "review_words must be a list")
    for word in document["review_words"]:
        require(isinstance(word, str) and word.strip(), "empty review word")
        key = normalized(word)
        require(key and key not in seen, "duplicate or empty review word: " + word)
        seen.add(key)
        words.append(word)
    acronyms, seen_acronyms = [], set()
    require(isinstance(document["acronyms"], list), "acronyms must be a list")
    for entry in document["acronyms"]:
        require(isinstance(entry, dict) and set(entry) == {"acronym", "expansion"},
                "invalid acronym entry")
        for field in ("acronym", "expansion"):
            require(isinstance(entry[field], str) and entry[field].strip(), "empty acronym field")
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?: [A-Za-z][A-Za-z0-9]*)*", entry["acronym"])
                is not None, "invalid acronym spelling")
        key = entry["acronym"].casefold()
        require(key not in seen_acronyms, "duplicate acronym: " + entry["acronym"])
        seen_acronyms.add(key)
        acronyms.append(entry)
    return {"schema": 1, "terms": terms, "review_words": words, "acronyms": acronyms}


def load_exceptions(root, raw=None):
    """Every exact-path naming exception must carry its reason and owner."""
    document = json.loads((Path(root) / EXCEPTIONS).read_bytes() if raw is None else raw,
                          object_pairs_hook=strict_object)
    require(isinstance(document, dict) and set(document) == {"schema", "files", "directories"},
            "invalid naming exception register")
    require(document["schema"] == 1, "unknown naming exception schema")
    register = {"files": {}, "directories": {}}
    for section in ("files", "directories"):
        require(isinstance(document[section], list), section + " must be a list")
        for entry in document[section]:
            require(isinstance(entry, dict) and set(entry) == {"path", "reason", "owner", "requirement"},
                    "invalid naming exception entry")
            for field in ("path", "reason", "owner"):
                require(isinstance(entry[field], str) and entry[field].strip(),
                        "exception without a recorded reason and owner")
            require(entry["path"] not in register[section],
                    "duplicate naming exception: " + entry["path"])
            require(entry["requirement"] in {"exact", "package-name", "git-metadata", "license-metadata"},
                    "invalid naming exception requirement")
            register[section][entry["path"]] = entry
    return register


_REGISTER = None


def exceptions():
    global _REGISTER
    if _REGISTER is None:
        _REGISTER = load_exceptions(ROOT)
    return _REGISTER


def valid_directory(root, rel, register=None, revision=None, paths=None):
    register = exceptions() if register is None else register
    name = Path(rel).name
    recorded = register.get("directories", {}).get(rel)
    if recorded is not None:
        if recorded["requirement"] != "package-name":
            return True
        # ROS package paths retain their declared package names.
        try:
            package = (ET.fromstring(git(root, "show", revision + ":" + rel + "/package.xml"))
                       if revision is not None else ET.parse(Path(root) / rel / "package.xml").getroot())
            return package.tag == "package" and package.findtext("name") == name
        except (OSError, ET.ParseError, subprocess.CalledProcessError):
            return False
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", name):
        return True
    package_marker = rel + "/__init__.py"
    if re.fullmatch(r"[a-z][a-z0-9_]*", name) and (package_marker in paths if paths is not None else (Path(root) / package_marker).is_file()):
        return True
    return re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) is not None


def valid_filename(rel, register=None):
    register = exceptions() if register is None else register
    path = Path(rel)
    name = path.name
    if rel in register.get("files", {}) or name in {"README.md", "CMakeLists.txt"}:
        return True
    if path.suffix in {".py", ".c", ".cpp", ".h", ".hpp"}:
        return re.fullmatch(r"[a-z0-9_]+", path.stem) is not None
    if re.fullmatch(r"(?:ADR|DD|ICD|VIEW)-[A-Z0-9]+(?:-[a-z0-9]+)*\.(?:md|csv|json|mmd|svg)", name):
        return True
    if re.fullmatch(r"H[01]-[0-9]+\.json", name) and rel.startswith("tests/fixtures/"):
        return True
    return re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", name) is not None


FRAMEWORK_METHODS = {
    "TestCase": {"setUp", "tearDown", "setUpClass", "tearDownClass",
                 "asyncSetUp", "asyncTearDown", "runTest"},
    "IsolatedAsyncioTestCase": {"setUp", "tearDown", "setUpClass", "tearDownClass",
                                "asyncSetUp", "asyncTearDown", "runTest"},
    # Python unittest's fixed result callbacks, not project API names.
    "TestResult": {"startTest", "stopTest", "startTestRun", "stopTestRun", "addSuccess",
                   "addFailure", "addError", "addSkip", "addExpectedFailure",
                   "addUnexpectedSuccess", "addSubTest"},
    # HTTP handlers use verb-specific framework callbacks (see declaration check).
    "BaseHTTPRequestHandler": set(),
    "TextTestResult": {"startTest", "stopTest", "startTestRun", "stopTestRun", "addSuccess",
                       "addFailure", "addError", "addSkip", "addExpectedFailure",
                       "addUnexpectedSuccess", "addSubTest"},
}
PREDICATE_PREFIXES = ("is_", "has_", "can_", "should_", "needs_", "need_", "allows_", "accepts_",
                      "supports_", "permits_", "valid", "exists", "contains", "matches")
BOOLEAN_CALLS = {"isinstance", "all", "any", "bool", "startswith", "endswith",
                 "fullmatch", "match", "search", "isdigit", "isalpha", "isspace"}


def import_aliases(tree):
    """Map local names back to the framework name they import."""
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                aliases[alias.asname or alias.name.split(".")[-1]] = alias.name.split(".")[-1]
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                aliases[alias.asname or alias.name] = alias.name
    return aliases


def base_name(node, aliases):
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return aliases.get(node.attr, node.attr)
    return None


def class_ancestors(tree, aliases):
    """Resolve inheritance inside the module so an inherited override is recognised."""
    classes = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)}
    resolved = {}

    def ancestors(name, seen):
        if name in resolved:
            return resolved[name]
        if name in seen or name not in classes:
            return {name} if name in FRAMEWORK_METHODS else set()
        found = set()
        for base in classes[name].bases:
            target = base_name(base, aliases)
            if target is None:
                continue
            found |= {target} if target in FRAMEWORK_METHODS else set()
            found |= ancestors(target, seen | {name})
        resolved[name] = found
        return found

    return {name: ancestors(name, frozenset()) for name in classes}


def _returns(node):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(child, ast.Return):
            yield child.value
        yield from _returns(child)


def returns_boolean(node):
    """A heuristic: every return is a comparison, a boolean constant or a flag test."""
    values = [value for value in _returns(node) if value is not None]
    if not values:
        return False
    for value in values:
        if isinstance(value, (ast.Compare, ast.BoolOp)):
            continue
        if isinstance(value, ast.Constant) and isinstance(value.value, bool):
            continue
        if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not):
            continue
        if isinstance(value, ast.Call):
            function = value.func
            if isinstance(function, ast.Name) and function.id in BOOLEAN_CALLS:
                continue
            if isinstance(function, ast.Attribute) and function.attr in BOOLEAN_CALLS:
                continue
        return False
    return True


def name_targets(target, line):
    if isinstance(target, ast.Name):
        yield line, target.id
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            yield from name_targets(element, line)


def constant_issues(tree):
    """Module and class level bindings that read as constants must be UPPER_SNAKE_CASE."""
    holders = [tree] + [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
    for holder in holders:
        for node in holder.body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            if not isinstance(value, (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Set,
                                      ast.JoinedStr, ast.BinOp, ast.UnaryOp, ast.Call,
                                      ast.Subscript, ast.Attribute, ast.Name)):
                continue
            for target in targets:
                for line, name in name_targets(target, node.lineno):
                    if re.search(r"[A-Z]", name) and not re.fullmatch(r"_?[A-Z][A-Z0-9_]*", name):
                        yield line, name, "UPPER_SNAKE_CASE constant"


def variable_issues(tree):
    """Assignment, loop and comprehension targets inside a function body."""
    seen = set()
    for function in [node for node in ast.walk(tree)
                     if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        for child in ast.walk(function):
            targets, line = [], None
            if isinstance(child, ast.Assign):
                targets, line = child.targets, child.lineno
            elif isinstance(child, ast.AugAssign):
                targets, line = [child.target], child.lineno
            elif isinstance(child, (ast.For, ast.AsyncFor, ast.comprehension)):
                targets, line = [child.target], child.target.lineno
            elif isinstance(child, ast.withitem) and child.optional_vars is not None:
                targets, line = [child.optional_vars], child.optional_vars.lineno
            for target in targets:
                for number, name in name_targets(target, line):
                    if (number, name) in seen:
                        continue
                    seen.add((number, name))
                    if re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
                        continue  # an all-caps binding follows the constant convention
                    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
                        yield number, name, "snake_case variable"


def python_identifier_issues(source):
    """Check declared names; allow inherited and aliased framework overrides."""
    tree = ast.parse(source)
    aliases = import_aliases(tree)
    ancestors = class_ancestors(tree, aliases)
    overrides = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        names = ancestors.get(node.name, set())
        methods = set().union(*(FRAMEWORK_METHODS[name] for name in names)) if names else set()
        for member in node.body:
            if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if member.name in methods:
                overrides.add(member)
            if "BaseHTTPRequestHandler" in names and re.fullmatch(r"do_[A-Z]+", member.name):
                overrides.add(member)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node in overrides:
                continue
            if not re.fullmatch(r"[a-z_][a-z0-9_]*", node.name):
                yield node.lineno, node.name, "snake_case function"
            elif returns_boolean(node) and not node.name.startswith(PREDICATE_PREFIXES):
                yield node.lineno, node.name, "predicate name for a boolean result"
        elif isinstance(node, ast.ClassDef):
            if not re.fullmatch(r"_*[A-Z][a-zA-Z0-9]*", node.name):
                yield node.lineno, node.name, "PascalCase class"
    yield from constant_issues(tree)
    yield from variable_issues(tree)


def schema_property_issues(document, location="$"):
    """Inspect schema declarations, not instance data in examples or defaults."""
    if not isinstance(document, dict):
        return
    # These keywords contain a map of names to subschemas. Only properties
    # declares literal instance property names; patternProperties uses regexes.
    for keyword in ("properties", "patternProperties", "$defs", "definitions",
                    "dependentSchemas"):
        children = document.get(keyword)
        if isinstance(children, dict):
            for name, child in children.items():
                child_location = location + "." + keyword + "." + name
                if keyword == "properties" and not re.fullmatch(r"[a-z][a-z0-9_]*", name):
                    yield child_location, name
                yield from schema_property_issues(child, child_location)
    # Older drafts allow tuple validation in items; dependencies can be
    # subschemas or arrays of required property names.
    for keyword in ("additionalProperties", "unevaluatedProperties",
                    "propertyNames", "items", "additionalItems", "contains",
                    "unevaluatedItems", "not", "if", "then", "else", "contentSchema"):
        child = document.get(keyword)
        if isinstance(child, list) and keyword == "items":
            for index, schema in enumerate(child):
                yield from schema_property_issues(schema, f"{location}.{keyword}[{index}]")
        else:
            yield from schema_property_issues(child, location + "." + keyword)
    for keyword in ("allOf", "anyOf", "oneOf", "prefixItems"):
        children = document.get(keyword)
        if isinstance(children, list):
            for index, child in enumerate(children):
                yield from schema_property_issues(child, f"{location}.{keyword}[{index}]")
    dependencies = document.get("dependencies")
    if isinstance(dependencies, dict):
        for name, child in dependencies.items():
            yield from schema_property_issues(child, location + ".dependencies." + name)


def phrase(word):
    return re.compile(r"(?<!\w)" + re.escape(normalized(word)) + r"(?:s|es)?(?!\w)")


def acronym_issues(rel, lines, acronyms):
    """Report the first use of a controlled acronym when its expansion is absent."""
    if Path(rel).suffix.lower() != ".md":
        return
    text = "\n".join(lines)
    for entry in acronyms:
        pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(entry["acronym"]) + r"(?![A-Za-z0-9])")
        match = pattern.search(text)
        if match is None:
            continue
        start = text.rfind("\n", 0, match.start()) + 1
        line = text[start:text.find("\n", match.start())] if text.find("\n", match.start()) != -1 else text[start:]
        if normalized(entry["expansion"]) in normalized(line):
            continue
        yield {"path": rel, "line": text.count("\n", 0, match.start()) + 1,
               "column": match.start() - start, "term": entry["acronym"],
               "action": "acronym-review",
               "preferred": "introduce " + entry["expansion"] + " on first use"}


def naming_snapshot(root, source):
    if EXCEPTIONS not in source.modes:
        return {"files": {}, "directories": {}}, {"state": "NOT RECORDED"}
    _, raw = source.read(EXCEPTIONS)
    return load_exceptions(root, raw), {"state": "LOADED", "path": EXCEPTIONS,
                                       "sha256": hashlib.sha256(raw).hexdigest()}


def historical_register_summary(source):
    """Read the specific inherited checklist quotation from its exact source blob."""
    if REGISTER_ARCHIVE not in source.modes:
        return None
    try:
        blob, raw = source.read(REGISTER_ARCHIVE)
        if blob != REGISTER_ARCHIVE_BLOB:
            return None
        rows = csv.DictReader(register_archive_text(raw), strict=True)
        matches = [row for row in rows if row.get("Register Key") == REGISTER_QUOTE_KEY]
        if len(matches) != 1:
            return None
        row = matches[0]
        if (row.get("Issue ID"), row.get("Parent"), row.get("Issue Type")) != ("2639", "2625", "Sub-task"):
            return None
        return row.get("Summary")
    except (csv.Error,) + EXTRACTION_ERRORS:
        # The regular inventory still reports any unreadable archive. Without
        # exact historical identity there is no quotation disposition.
        return None


def vendored_bytes(source):
    """Map each mirrored third-party path to the upstream blob its own index records.

    The index is not self-authorising: it re-states digests taken from the upstream
    integrity record, whose commit and tree are fixed in the authority record the same
    generator writes. Rewriting an imported file therefore changes its blob, voids the
    retention here and re-gates, while rewriting the index breaks that pin chain and the
    vendor gate.

    Two index shapes are read. A ``VENDOR-MANIFEST.json`` lists ``{path, git_blob}`` rows
    relative to its own directory. The single OAIF authority record
    ``src/engineering/integration/oaif/authority.json`` holds the same facts as a
    ``{path: {git_blob, sha256, bytes}}`` object over the executed corpus beside it, and is
    accepted only while it names the repository, release and interface format this lane
    pins; an unrecognised record contributes nothing rather than being trusted by shape.

    Nothing else here knows which directories hold vendored bytes. Coverage comes only from
    an index that declares a recognised schema, so a file no index lists stays gated and
    a file a newly recognised index adds is covered without editing this tool.
    """
    out = {}
    for manifest_rel, schema in VENDOR_INDEXES.items():
        if manifest_rel not in source.modes:
            continue
        try:
            _, raw = source.read(manifest_rel)
            document = json.loads(raw)
        except (OSError, ValueError):
            continue
        if document.get("schema") != schema or not isinstance(document.get("files"), list):
            continue
        vendor_root = manifest_rel.rsplit("/", 1)[0]
        for entry in document["files"]:
            if not isinstance(entry, dict):
                continue
            rel, blob = entry.get("path"), entry.get("git_blob")
            if isinstance(rel, str) and isinstance(blob, str) and OBJECT_ID.fullmatch(blob):
                out[vendor_root + "/" + rel] = blob
    if AUTHORITY_RECORD in source.modes:
        try:
            _, raw = source.read(AUTHORITY_RECORD)
            record = json.loads(raw)
        except (OSError, ValueError):
            record = None
        if (isinstance(record, dict) and record.get("release") == "6.0.0"  # version-axis: edition6_release
                and record.get("source_repository") == "zarc-labs/OAIF" and record.get("format") == "oaif/3.0.0"):
            rows = record.get("files")
            if isinstance(rows, dict):
                for rel, row in rows.items():
                    blob = row.get("git_blob") if isinstance(row, dict) else None
                    if isinstance(rel, str) and isinstance(blob, str) and OBJECT_ID.fullmatch(blob):
                        out[AUTHORITY_CORPUS + "/" + rel] = blob
    return out


def vendor_roots():
    """The directories a recognised vendor index mirrors upstream paths under.

    Derived from the same data `vendored_bytes` reads, so a newly recognised index extends
    citation coverage here without an edit, and no directory is exempted by name.
    """
    return sorted({manifest.rsplit("/", 1)[0] for manifest in VENDOR_INDEXES} | {AUTHORITY_CORPUS})


def vendor_paths(source, vendored):
    """Each path string a vendor index obliges the tree to write, with the blob pinning it.

    A vendored file is named twice over: by its tracked destination under the vendor root, and
    -- in the authority record, in the manifests and in the prose that cites the import -- by
    the relative path upstream spells. Neither name can be written without the other appearing
    as text, and a multi-word policy term can fall inside either one only because the scanner
    folds a path separator to a space. So the tree is asked to cite paths it cannot reword.

    Each form is returned only while its destination still carries the blob its own index
    recorded, which is what makes this a pinned-upstream-name exemption rather than an ignore:
    editing the imported bytes, renaming the file or dropping it from every recognised index
    voids the citation and re-gates every line that cites it.
    """
    out = []
    for rel in sorted(vendored):
        if source.modes.get(rel) not in {b"100644", b"100755"}:
            continue
        try:
            blob = source.read(rel)[0]
        except (OSError, ValueError):
            continue
        if blob != vendored[rel]:
            continue
        forms = [rel]
        for root in vendor_roots():
            if rel.startswith(root + "/"):
                forms.append(rel[len(root) + 1:])
                break
        out.extend((raw, blob) for raw in forms)
    return out


def citation_blob(line, pattern, citations):
    return _citation_blob(line, pattern, citations, normalized)

def historical_quotation(rel, line, entry, match, summary):
    """Recognize only the original summary's one mapped phrase, not other uses."""
    if (rel not in (REGISTER_ARCHIVE, REGISTER_CURRENT) or not summary
            or entry["action"] != "review" or entry["preferred"] != "Quality Gate"):
        return False
    try:
        row = next(csv.reader([line], strict=True))
    except (csv.Error, StopIteration):
        return False
    if len(row) < 7 or row[:4] != ["2639", "2625", "Sub-task", summary] or row[6] != REGISTER_QUOTE_KEY:
        return False
    # The archived export quotes every field; the migrated CSV quotes only
    # fields that need it. Both representations must preserve the same row.
    prefix = ('"2639","2625","Sub-task","' if rel == REGISTER_ARCHIVE
              else '2639,2625,Sub-task,"') + summary.replace('"', '""') + '",'
    if not line.startswith(prefix):
        return False
    hits = list(phrase(entry["term"]).finditer(normalized(prefix, preserve_commas=True)))
    return len(hits) == 1 and (hits[0].start(), hits[0].end()) == (match.start(), match.end())

def native_refusal_occurrence(rel, line, pattern, reference):
    return _native_refusal_occurrence(rel, line, pattern, reference, normalized)

def gating_finding(finding):
    if finding["action"] not in GATING_ACTIONS:
        return False
    if finding["action"] == "avoid" and finding.get("disposition") == "RETAIN_NATIVE_REFUSAL_CODE":
        return not (finding.get("path") == NATIVE_PACKAGE
                    and finding.get("case") == NATIVE_CASE
                    and finding.get("source_sha256") == NATIVE_CASES_DIGEST
                    and finding.get("source_blob"))
    if finding["action"] == "review" and finding.get("disposition") == "RETAIN_INHERITED_VENDOR_BYTES":
        # Retained only while the bytes still carry the blob the vendor index recorded.
        return not finding.get("source_blob")
    if finding["action"] == "avoid" and finding.get("disposition") == "RETAIN_INHERITED_VENDOR_PATH":
        # Retained only while the path still carries the blob the vendor index recorded,
        # which is what makes this a vendored-name exemption rather than a path ignore.
        return not finding.get("source_blob")
    if finding["action"] == "avoid" and finding.get("disposition") == "RETAIN_VENDOR_PATH_CITATION":
        # Both halves are re-measured on every scan: the cited path must still be an index-listed
        # vendor path at its recorded blob. A token carried in an old report names no authority.
        return not (finding.get("source_blob") and finding.get("vendor_path"))
    return not (
        finding["action"] == "review"
        and finding.get("path") in (REGISTER_ARCHIVE, REGISTER_CURRENT)
        and finding.get("preferred") == "Quality Gate"
        and finding.get("disposition") == "RETAIN_HISTORICAL_QUOTATION"
        and finding.get("source_blob") == REGISTER_ARCHIVE_BLOB)


def scan(root, revision="HEAD"):
    root = Path(root)
    # One resolve and one tree walk for the whole scan; both Revisions below read
    # the same committed tree, so they share this rather than re-measuring it.
    commit, paths, modes = commit_tree(root, revision)
    with Revision(root, tree=(commit, paths, modes)) as source:
        register, register_snapshot = naming_snapshot(root, source)
        _, policy_raw = source.read(POLICY)
        historic_summary = historical_register_summary(source)
    policy = load_policy(policy_raw)
    patterns = [(entry, phrase(entry["term"])) for entry in policy["terms"]]
    review = [(word, phrase(word)) for word in policy["review_words"]]
    files, findings, errors = [], [], []
    # One pass builds every directory's descendant list; the previous version
    # rescanned the whole population once per directory.
    descendants = defaultdict(list)
    for rel in paths:
        for parent in Path(rel).parents:
            name = str(parent).replace("\\", "/")
            if name != ".":
                descendants[name].append(rel)
    directories = sorted(descendants)
    with Revision(root, tree=(commit, paths, modes)) as source:
        vendored = vendored_bytes(source)
        citations = vendor_paths(source, vendored)
        native_reference = native_refusal_reference(source)
        for rel in paths:
            path = root / rel
            try:
                blob, data = source.read(rel)
                kind, lines, limits = extract(rel, data)
                record = {"path": rel, "blob": blob, "sha256": hashlib.sha256(data).hexdigest(),
                          "content_kind": kind, "lines_scanned": len(lines),
                          "semantic_review": "PENDING",
                          "review_method": "Automated extraction and naming/terminology scan only",
                          "reviewer": None, "review_date": None,
                          "extraction_limitations": list(limits),
                          "limitations": "Semantic and visual review not recorded"}
                files.append(record)
                if path.suffix == ".py":
                    for number, name, preferred in python_identifier_issues("\n".join(lines)):
                        action = ("predicate-review" if preferred.startswith("predicate name") else
                                  "identifier-review" if preferred in {"UPPER_SNAKE_CASE constant", "snake_case variable"}
                                  else "avoid")
                        findings.append({"path": rel, "line": number, "column": 0, "term": name,
                                         "preferred": preferred, "action": action})
                if rel.startswith("interfaces/schemas/") and path.suffix == ".json":
                    for location, name in schema_property_issues(json.loads("\n".join(lines))):
                        findings.append({"path": rel, "line": 0, "column": 0, "location": location,
                                         "term": name, "preferred": "snake_case schema property",
                                         "action": "avoid"})
                for number, line in enumerate([rel, *lines]):
                    # The dictionary itself is scanned, but definitions of discouraged
                    # terms are not instances of their use as project names.
                    if rel == POLICY and number:
                        continue
                    mapped_value = normalized(line, preserve_commas=True)
                    for entry, pattern in patterns:
                        # Every occurrence is recorded with its position, so a reviewed
                        # line does not hide the remaining instances.
                        for match in pattern.finditer(mapped_value):
                            finding = {"path": rel, "line": number, "column": match.start(),
                                       "term": entry["term"], "preferred": entry["preferred"],
                                       "action": entry["action"]}
                            if number and historical_quotation(rel, line, entry, match, historic_summary):
                                finding.update(disposition="RETAIN_HISTORICAL_QUOTATION",
                                               source_blob=REGISTER_ARCHIVE_BLOB,
                                               rationale="Verbatim inherited checklist summary; not current naming or semantic approval",
                                               reviewer=None, review_date=None)
                            elif number and entry["action"] == "review" and vendored.get(rel) == blob:
                                finding.update(disposition="RETAIN_INHERITED_VENDOR_BYTES",
                                               source_blob=blob,
                                               rationale="Byte-for-byte third-party import pinned by its vendor index; not a ZARC term choice",
                                               reviewer=None, review_date=None)
                            elif entry["action"] == "avoid" and (
                                    native_blob := native_refusal_occurrence(rel, line, pattern, native_reference)):
                                finding.update(disposition="RETAIN_NATIVE_REFUSAL_CODE",
                                               source_blob=native_blob,
                                               source_sha256=NATIVE_CASES_DIGEST,
                                               case=NATIVE_CASE,
                                               rationale="Exact upstream refusal identifier, not editorial terminology",
                                               reviewer=None, review_date=None)
                            elif entry["action"] == "avoid" and citations and (
                                    cited := citation_blob(line, pattern, citations)):
                                # The phrase is a slice of a path the tree is pinned to carry, so
                                # rewording it would misdescribe the upstream artifact it names.
                                finding.update(disposition="RETAIN_VENDOR_PATH_CITATION",
                                               vendor_path=cited[0], source_blob=cited[1],
                                               rationale="Discouraged phrase falls inside an upstream path "
                                                         "pinned by a vendor index blob; not a ZARC term choice",
                                               reviewer=None, review_date=None)
                            findings.append(finding)
                    value = normalized(line)
                    for word, pattern in review:
                        for match in pattern.finditer(value):
                            findings.append({"path": rel, "line": number, "column": match.start(),
                                             "term": word, "action": "context-review", "text": line,
                                             "text_sha256": hashlib.sha256(line.encode("utf-8")).hexdigest()})
                findings.extend(acronym_issues(rel, lines, policy["acronyms"]))
            except EXTRACTION_ERRORS as error:
                if files and files[-1]["path"] == rel:
                    files.pop()
                findings[:] = [finding for finding in findings if finding["path"] != rel]
                errors.append({"path": rel, "error": str(error)})
    scanned_blobs = {record["path"]: record["blob"] for record in files}
    for rel in paths:
        if not valid_filename(rel, register):
            finding = {"path": rel, "line": 0, "column": 0, "term": "filename convention",
                       "preferred": "standard descriptive filename", "action": "avoid"}
            # A vendored file cannot be renamed to satisfy the convention without breaking
            # the byte-and-path pin its own index records, so the two gates would be jointly
            # unsatisfiable. Retain the name only while the path still carries the recorded
            # blob: editing the bytes, renaming the file or dropping it from every recognised
            # index restores the gate. The finding stays in the report either way.
            if rel in vendored and scanned_blobs.get(rel) == vendored[rel]:
                finding.update(disposition="RETAIN_INHERITED_VENDOR_PATH",
                               source_blob=vendored[rel],
                               rationale="Verbatim third-party import whose path is fixed by the "
                                         "blob its own vendor index records; not a ZARC naming choice",
                               reviewer=None, review_date=None)
            findings.append(finding)
    for rel in directories:
        if not valid_directory(root, rel, register, revision=commit, paths=paths):
            findings.append({"path": rel, "line": 0, "column": 0, "term": "directory convention",
                             "preferred": "standard descriptive directory", "action": "avoid"})
    for rel in paths + directories:
        if re.search(r"(?:^|/)pages\d+\.py$", rel):
            findings.append({"path": rel, "line": 0, "column": 0, "term": "numbered page module",
                             "preferred": "descriptive module name", "action": "avoid"})
    by_path = {record["path"]: record for record in files}
    for finding in findings:
        record = by_path.get(finding["path"])
        if record:
            finding["file_sha256"] = record["sha256"]
        if finding["action"] == "context-review":
            finding.update(disposition="UNRESOLVED", rationale="Context requires accountable semantic review",
                           reviewer=None, review_date=None)
    directory_records = []
    for rel in directories:
        members = [(name, by_path[name]["sha256"]) for name in descendants[rel] if name in by_path]
        # A member that failed extraction is absent from the digest. Recording it keeps
        # member_count and sha256 from reading as a complete inventory.
        unrecorded = sorted(set(descendants[rel]) - {name for name, _ in members})
        digest = hashlib.sha256(json.dumps(members, ensure_ascii=False,
                                           separators=(",", ":")).encode("utf-8")).hexdigest()
        directory_records.append({"path": rel, "sha256": digest, "member_count": len(members),
                                  "unrecorded_members": unrecorded,
                                  "semantic_review": "PENDING", "reviewer": None, "review_date": None,
                                  "review_method": "Automated path and descendant inventory",
                                  "limitations": "Semantic organization not reviewed; members that "
                                                 "failed extraction are listed, not digested"})
    counts = {action: sum(item["action"] == action for item in findings) for action in ACTIONS}
    unresolved = [item for item in findings if item.get("disposition") == "UNRESOLVED"]
    candidates = sum(counts[action] for action in ("context-review", "predicate-review", "identifier-review", "acronym-review"))
    worktree = git(root, "status", "--porcelain=v1", "--untracked-files=no").strip()
    return {"schema": 1, "requested_revision": commit, "commit": commit,
            "worktree": "MODIFIED" if worktree else "CLEAN",
            "policy": {"path": POLICY, "sha256": hashlib.sha256(policy_raw).hexdigest(),
                       "terms": len(policy["terms"]), "review_words": len(policy["review_words"]),
                       "acronyms": len(policy["acronyms"])},
            # Which pdftotext actually produced the PDF text, beside the version the CI
            # lock validates against. A verdict is only reproducible in the environment
            # that produced it, and the front-end is part of that environment.
            "pdftotext": pdftotext_frontend(),
            "naming_exceptions": register_snapshot,
            "tracked_files": len(paths), "tracked_directories": directories,
            "directory_records": directory_records,
            "directories_with_unrecorded_members": sum(1 for row in directory_records
                                                       if row["unrecorded_members"]),
            "unresolved_findings": len(unresolved),
            "scanned_files": len(files), "scanned_lines": sum(f["lines_scanned"] for f in files),
            "coverage": {"tracked_files": len(paths), "extracted_files": len(files),
                         "extraction_errors": len(errors), "complete": not errors},
            "files": files, "findings": findings, "counts": counts, "errors": errors,
            "context_counts": dict(sorted(Counter(f["term"] for f in findings
                                                  if f["action"] == "context-review").items())),
            "acronym_counts": dict(sorted(Counter(f["term"] for f in findings
                                                  if f["action"] == "acronym-review").items())),
            "review_status": "INCOMPLETE" if candidates or errors else "CANDIDATES NONE RECORDED",
            "enforcement": {"fails_on": list(GATING_ACTIONS) + ["incomplete extraction"],
                            "historical_quotation_rule": "Only the exact pinned checklist summary is retained; all other mapped uses still gate",
                            "inherited_vendor_rule": {"retains": "mapped review terms in bytes whose blob matches the vendor index",
                                                      "retains_paths": "filename-convention findings on a path whose blob matches the vendor index that lists it",
                                                      "mirrored_paths": len(vendored),
                                                      "vendor_indexes": sorted(VENDOR_INDEXES),
                                                      "voided_by": "any edit to the imported bytes or to the pinned index chain, "
                                                                   "and for a retained path also any rename of that path"},
                            "does_not_establish": ["contextual dispositions", "acronym introduction",
                                                   "boolean predicate names", "heuristic constant and variable names", "semantic or visual review"],
                            "candidate_findings": candidates},
            "semantic_review_complete": False,
            "limitations": ["Automated line matching is not semantic or visual review.",
                            "Image pixels and raster text are not scanned by metadata or document text extraction.",
                            "Columns are offsets in the normalized line, not in the source line.",
                            "A passing enforcement run means no gating finding was observed; it is not a completed terminology review.",
                            "Mapped review terms in byte-pinned third-party imports are retained as inherited text; retention is not approval of upstream wording.",
                            "A retained inherited path is a vendored name ZARC may not change without voiding its "
                            "byte pin; retention is not approval of upstream naming and exempts no ZARC-authored path.",
                            "Identifier checks cover Python declarations, constants, local variables and project JSON Schema properties; other source identifiers require review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="HEAD", help="revision whose tree and bytes are scanned")
    parser.add_argument("--out", type=Path, default=Path("build/terminology-audit.json"))
    add_read_only_option(parser)
    parser.add_argument("--enforce", action="store_true",
                        help="fail on naming violations, mapped review terms, or incomplete extraction")
    parser.add_argument("--require-review-complete", action="store_true",
                        help="also fail while contextual, acronym or predicate candidates are unresolved")
    args = parser.parse_args()
    report = scan(ROOT, args.revision)
    out = resolve_report_path(args.out, ROOT, usage=parser.error)
    try:
        relative = out.relative_to(Path(ROOT).resolve()).as_posix()
    except ValueError:
        relative = None
    if relative in {row["path"] for row in report["files"]}:
        raise SystemExit("refusing to overwrite a tracked file: " + str(out)
                         + " -- the audit report must not land on a tracked path; pass --out with an "
                           "untracked path under build/, for example "
                           "--out build/terminology-audit-<revision>.json")
    if out.exists():
        raise SystemExit("refusing to overwrite an existing audit report: " + str(out)
                         + " -- this run keeps every audit report it writes, so repeat runs need a new "
                           "path: pass --out build/terminology-audit-<revision>.json (or delete the "
                           "previous report under build/ first) and pass the same --out to any reader "
                           "of the report")
    if not dry_run_notice(out, dry_run=args.dry_run):
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
    print(json.dumps({key: report[key] for key in ("commit", "tracked_files",
                     "scanned_files", "scanned_lines", "counts", "unresolved_findings",
                     "directories_with_unrecorded_members", "review_status", "errors")}, indent=2))
    print("Semantic review is pending; automated scanning is not approval.")
    for finding in report["findings"]:
        if gating_finding(finding):
            print(f"{finding['path']}:{finding['line']}: {finding['term']} -> {finding['preferred']}")
        elif finding.get("disposition") == "RETAIN_HISTORICAL_QUOTATION":
            print(f"HISTORICAL QUOTATION {finding['path']}:{finding['line']} retained from {finding['source_blob']}")
        elif finding.get("disposition") == "RETAIN_INHERITED_VENDOR_BYTES":
            print(f"INHERITED IMPORT {finding['path']}:{finding['line']}: {finding['term']} "
                  f"retained as upstream bytes {finding['source_blob']}")
        elif finding.get("disposition") == "RETAIN_INHERITED_VENDOR_PATH":
            print(f"INHERITED PATH {finding['path']}:{finding['line']}: {finding['term']} "
                  f"retained as upstream path pinned to blob {finding['source_blob']}")
        elif finding.get("disposition") == "RETAIN_NATIVE_REFUSAL_CODE":
            print(f"NATIVE REFUSAL {finding['path']}:{finding['line']} retained for "
                  f"{finding['case']} at digest {finding['source_sha256']}")
        elif finding.get("disposition") == "RETAIN_VENDOR_PATH_CITATION":
            print(f"INHERITED CITATION {finding['path']}:{finding['line']}: {finding['term']} "
                  f"retained inside upstream path {finding['vendor_path']} pinned to blob "
                  f"{finding['source_blob']}")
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
              f"retained in {out}")
    for action in ("acronym-review", "predicate-review", "identifier-review"):
        if report["counts"][action]:
            print(f"{action.upper()}: {report['counts'][action]} candidates retained in {out}")
    failed = bool(report["errors"]) or (args.enforce and any(gating_finding(f) for f in report["findings"]))
    if args.require_review_complete and not report["semantic_review_complete"]:
        failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
