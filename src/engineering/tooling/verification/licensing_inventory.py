"""Exact-tree licensing review inputs and SPDX-declaration coverage checks.

Residual M33, measured at `2c14ac9e` before this file changed anything:

* The exact-tree inventory had no licensing *gate*. `--require-complete` (every
  tracked file carries an exact-blob human review record) is called by nothing in
  `.github/workflows/`, and enabling it could not preserve a green run: at the tip
  it reports `2881 files; 2881 without review records`, because the repository has
  no licensing review envelope at all. That half stays open and needs an owner-level
  rights review, not a tool change.
* Nothing refused a newly added tracked file that declares no licence.
  `tests/test_reuse_coverage.py` checks that fifteen named paths appear in an
  annotation and that annotation patterns name a real file; neither check notices
  the file the next pull request adds. The tree happens to be clean (0 of 2,881
  paths undeclared and unannotated), which is an accident of authorship, not a gate.
* `tests/test_reuse_coverage.py::annotations()` read only the **first** ``path =
  [...]`` list in `REUSE.toml`. Measured: the file holds 7 annotation blocks with
  27/3/1/2/1480/1/4 patterns (1518 in all), so 1491 patterns - 98.2%, including
  every path in the 1480-pattern Apache-2.0 integration block - were never
  liveness-checked by anything. Deleting one of those files leaves a stale
  annotation and no test notices.

`--require-annotated` closes the reachable halves: every tracked path must either
carry an `SPDX-License-Identifier` header inside the 80-line header this module
already reads, or match an annotation in **all** blocks, and a refusal names the
paths. `--check-spdx-annotations` is the same REUSE.toml validation without the
tree walk. Both are stdlib-only (`tomllib`), and the whole tree scan measures
**0.9 s** here, so the pre-merge fast path can carry it - unlike `build()`, which
spends 75 s reading one blob per `git cat-file` and stays where it is, in the
consolidated register gate.

The queue classifier also changed: root `LICENSE-MIT` and `NOTICE` are
`LICENSE_TEXT_REVIEW`, not `UNDECLARED_OR_AGGREGATE_REVIEW`. They are licence
texts; sending a human to the undeclared queue to find the licence the repository
prints in its root is noise, and noise there is how a real undeclared file gets
missed.
"""
# SPDX-License-Identifier: MIT
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
try:
    import tomllib
except ImportError:  # tomllib is 3.11+; pyproject.toml declares a lower floor
    tomllib = None

from .source_quality import git, identity, inventory, load_json

VENDOR_PREFIXES = ("website/vendor/",)
CONTROLLED_PREFIXES = ("docs/requirements/5.0.0/", "docs/architecture/5.0.0/")
LICENSE_TEXT_PREFIXES = ("LICENSE", "NOTICE")
REUSE_FILE = "REUSE.toml"
# A declaration lives in the header this module actually reads; a document that
# discusses the token outside those lines is not a declaration.
HEADER_READ_LIMIT = 65536
HEADER_LINE_LIMIT = 80
DISPOSITIONS = {"FIRST_PARTY_AUTHORIZED", "THIRD_PARTY_RETAIN", "EXCLUDE"}
# The REUSE.toml `precedence` vocabulary; anything else is read as "closest" by
# some tools and rejected by others, so a typo would silently change coverage.
PRECEDENCES = {"closest", "override", "aggregate"}


def license_text_queue(path):
    """`LICENSES/**` plus root licence/notice documents, whatever their extension.

    `LICENSE-MIT` and `NOTICE` were `UNDECLARED_OR_AGGREGATE_REVIEW`: the queue
    recognised only `LICENSE` and `LICENSES/**`, so a human reviewing the
    undeclared queue was sent to look for a licence the repository states in its
    root. The root-name test is deliberately not a suffix match, which would put
    `docs/architecture/5.0.0/zarc-license-framework.md` in the same queue.
    """
    if path.startswith("LICENSES/"):
        return True
    return "/" not in path and path.startswith(LICENSE_TEXT_PREFIXES)


def observations(path, raw):
    """Classify review queues, not rights. Inspect a bounded text header."""
    try:
        text = raw[:HEADER_READ_LIMIT].decode("utf-8", errors="replace")
        if b"\x00" in raw or "\ufffd" in text:
            text = ""
    except UnicodeError:
        text = ""
    header = "\n".join(text.splitlines()[:HEADER_LINE_LIMIT])
    identifiers = sorted(set(re.findall(
        r"SPDX-License-Identifier:\s*([^\r\n]+)", header)))
    copyright_lines = sorted(set(line.strip()[:300] for line in header.splitlines()
                                 if re.search(r"copyright|SPDX-FileCopyrightText", line, re.I)))
    if path.startswith(VENDOR_PREFIXES):
        queue = "THIRD_PARTY_REVIEW"
    elif path.startswith(CONTROLLED_PREFIXES):
        queue = "CONTROLLED_ARTIFACT_REVIEW"
    elif license_text_queue(path):
        queue = "LICENSE_TEXT_REVIEW"
    elif not text:
        queue = "BINARY_OR_EMPTY_REVIEW"
    elif identifiers:
        queue = "DECLARED_LICENSE_REVIEW"
    else:
        queue = "UNDECLARED_OR_AGGREGATE_REVIEW"
    return {"queue": queue, "spdx_header": identifiers,
            "copyright_header": copyright_lines}


def _glob_to_regex(pattern):
    """Translate a REUSE.toml path pattern; the estate writes them root-relative.

    `**` crosses directory separators, `*` and `?` do not - the same reading as
    `tests/test_reuse_coverage.py::covers` for the `dir/**` form this file uses.
    A leading "/" is tolerated because the REUSE tooling accepts it.
    """
    if pattern.startswith("/"):
        pattern = pattern[1:]
    out, index, length = [], 0, len(pattern)
    while index < length:
        char = pattern[index]
        if char == "*":
            if index + 1 < length and pattern[index + 1] == "*":
                index += 1
                if index + 1 < length and pattern[index + 1] == "/":
                    index += 1
                    out.append("(?:.*/)?")
                else:
                    out.append(".*")
            else:
                out.append("[^/]*")
        elif char == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(char))
        index += 1
    return re.compile("^" + "".join(out) + "$")


def matches(pattern, name):
    return _glob_to_regex(pattern).match(name) is not None


def reuse_annotations(root, name=REUSE_FILE):
    """Return (annotations, findings) over every usable ``[[annotations]]`` block.

    An absent or unusable file raises rather than yielding nothing: a REUSE.toml
    that cannot be read must not turn "everything is annotated" into a vacuous
    truth. Measured at `2c14ac9e`, `tests/test_reuse_coverage.py` parsed only the
    first of 7 blocks and required an absolute ``path`` list of fifteen named
    documents, so 1491 of 1518 annotation patterns were never examined by any test.

    The block key is ``path`` (singular), which is what this file uses and what the
    estate's own reader greps; an author writing ``paths`` would produce an
    annotation that no reader honours, so that mistake is reported rather than
    skipped.
    """
    path = Path(root) / name
    if tomllib is None:
        raise ValueError(
            "%s needs the tomllib stdlib module, which requires Python 3.11; on a lower "
            "interpreter SPDX annotations cannot be verified" % name)
    try:
        document = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError("%s is absent, so SPDX annotations cannot be verified" % name)
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError("%s is unreadable: %s" % (name, error))
    blocks = document.get("annotations")
    if blocks is None:
        blocks = []
    if isinstance(blocks, dict):
        blocks = [blocks]
    if not isinstance(blocks, list):
        raise ValueError("%s annotations must be a table array" % name)
    annotations, findings = [], []
    for index, block in enumerate(blocks):
        if not isinstance(block, dict):
            findings.append("%s: annotation entry %d is not a table" % (name, index))
            continue
        targets = block.get("path")
        if targets is None and "paths" in block:
            findings.append("%s: annotation entry %d uses the key 'paths'; REUSE.toml spells "
                            "it 'path', so this annotation is unread" % (name, index))
            continue
        if targets is None:
            continue
        if isinstance(targets, str):
            targets = [targets]
        if not isinstance(targets, list) or not targets or not all(
                isinstance(item, str) and item.strip() for item in targets):
            findings.append("%s: annotation entry %d has a malformed 'path' list"
                            % (name, index))
            continue
        license_id = block.get("SPDX-License-Identifier")
        if not isinstance(license_id, str) or not license_id.strip():
            findings.append("%s: annotation entry %d covering %d pattern(s) declares no "
                            "SPDX-License-Identifier" % (name, index, len(targets)))
            license_id = "(none)"
        copyright_text = block.get("SPDX-FileCopyrightText")
        has_copyright = (isinstance(copyright_text, str) and copyright_text.strip()) or \
            (isinstance(copyright_text, list) and copyright_text)
        if not has_copyright and not str(block.get("Comment", "")).strip():
            findings.append("%s: annotation entry %d declares neither a copyright holder "
                            "nor a comment" % (name, index))
        precedence = block.get("precedence", "closest")
        if precedence not in PRECEDENCES:
            findings.append("%s: annotation entry %d has precedence %r, not one of %s"
                            % (name, index, precedence, ", ".join(sorted(PRECEDENCES))))
        annotations.append({"entry": index, "license": license_id, "patterns": list(targets),
                            "excludes": [item for item in (block.get("excludePaths") or [])
                                         if isinstance(item, str)]})
    if not annotations:
        if findings:
            # Refuse for the reason that is true rather than the generic one. Returning the
            # findings keeps the caller's exit non-zero (the report turns them into a refusal)
            # and, because nothing is annotated, the covered-file partition also reports every
            # unheadered path, so a misspelled key cannot pass.
            return annotations, findings
        raise ValueError("%s carries no usable [[annotations]] path block" % name)
    return annotations, findings


def annotation_findings(root, annotations, names=None):
    """Annotation patterns that match no tracked file are dead, which is a finding."""
    names = tracked_paths(root) if names is None else names
    findings = []
    for annotation in annotations:
        # Deadness is per pattern, not per entry. Reporting it per entry let one live
        # pattern mask its siblings: at the tip the seven entries hold 1518 patterns, so
        # a retired glob inside a still-used block would have been invisible, which is the
        # case this function exists to catch.
        dead = [pattern for pattern in annotation["patterns"]
                if not any(_glob_to_regex(pattern).match(name) for name in names)]
        if dead:
            findings.append("%s: annotation entry %d pattern(s) %s match no tracked file"
                            % (REUSE_FILE, annotation["entry"],
                               ", ".join(repr(pattern) for pattern in dead)))
        for pattern in annotation["excludes"]:
            if not any(_glob_to_regex(pattern).match(name) for name in names):
                findings.append("%s: excluded pattern %r in annotation entry %d matches nothing"
                                % (REUSE_FILE, pattern, annotation["entry"]))
    return sorted(findings)


def tracked_paths(root):
    revision = identity(root)
    listing = git(root, "ls-tree", "-r", "-z", "--name-only", "--full-tree", revision)
    names = [entry.decode("utf-8") for entry in listing.split(b"\0") if entry]
    if not names:
        raise ValueError("empty tracked tree")
    if identity(root) != revision:
        raise ValueError("checkout changed during tracked-path listing")
    return names


def is_annotated(name, annotations):
    for annotation in annotations:
        if any(matches(pattern, name) for pattern in annotation["patterns"]) \
                and not any(matches(pattern, name) for pattern in annotation["excludes"]):
            return True
    return False


def coverage_findings(uncovered):
    if not uncovered:
        return []
    return ["%d tracked files carry neither an SPDX-License-Identifier header in the first "
            "%d lines nor a %s annotation: %s%s"
            % (len(uncovered), HEADER_LINE_LIMIT, REUSE_FILE,
               ", ".join(sorted(uncovered)[:40]), " ..." if len(uncovered) > 40 else "")]


def declaration_partition(root, names, annotations):
    """How each tracked path states its licence: header, annotation, licence text, neither.

    One predicate serves both the report and the refusal, so the gate cannot pass
    on a reading that the inventory disagrees with. `observations()` already puts
    the root `LICENSE`/`NOTICE` documents and `LICENSES/**` in
    `LICENSE_TEXT_REVIEW`: those files *are* a licence, and demanding that a
    licence text carry an SPDX header naming itself would be nonsense.
    """
    counts = Counter()
    uncovered = []
    for name in names:
        queue = observations(name, (Path(root) / name).read_bytes())["queue"]
        if queue == "THIRD_PARTY_REVIEW":
            counts["vendor"] += 1
        if queue == "LICENSE_TEXT_REVIEW":
            # A licence text declares itself; demanding an SPDX header naming the
            # file inside the licence would be nonsense.
            counts["licence_text"] += 1
        elif queue == "DECLARED_LICENSE_REVIEW":
            counts["header"] += 1
        elif is_annotated(name, annotations):
            counts["annotation"] += 1
        else:
            uncovered.append(name)
    return counts, uncovered


def license_declaration_findings(root, names=None, annotations=None):
    """Tracked paths with neither a header nor an annotation, plus REUSE.toml errors."""
    if annotations is None:
        annotations, findings = reuse_annotations(root)
    else:
        findings = []
    names = tracked_paths(root) if names is None else names
    findings = list(findings) + annotation_findings(root, annotations, names)
    _, uncovered = declaration_partition(root, names, annotations)
    return sorted(set(findings)) + coverage_findings(uncovered)


def coverage_report(root, annotations_only=False):
    """Declaration coverage, computed with nothing beyond the standard library.

    Reads the working tree rather than `git cat-file` per blob, which is what makes
    it cheap enough for the pre-merge fast path: measured at `2c14ac9e`, this
    function takes 1.0 s over the 2,881-file tree while `build()` takes 75 s for
    the same observations through one subprocess read per file. `identity()`
    before and after the listing pins the report to a commit, and CI checks out a
    clean tree at that commit.
    """
    annotations, findings = reuse_annotations(root)
    names = tracked_paths(root)
    findings = list(findings) + annotation_findings(root, annotations, names)
    counts = Counter()
    uncovered = []
    if not annotations_only:
        counts, uncovered = declaration_partition(root, names, annotations)
        findings += coverage_findings(uncovered)
    return {"schema": "zarc.licensing-declaration-coverage/1",
            "source_commit": identity(root), "tracked_files": len(names),
            "mode": "annotations-only" if annotations_only else "header-or-annotation",
            "annotation_entries": len(annotations),
            "annotation_patterns": sum(len(item["patterns"]) for item in annotations),
            "header_declared": counts["header"], "annotation_only": counts["annotation"],
            "licence_texts": counts["licence_text"], "vendor_paths": counts["vendor"],
            "undeclared_unannotated": len(uncovered),
            "authority": "Coverage of stated SPDX declarations only. Not a rights review, a "
                         "licence clearance, or a claim that any declaration is correct.",
            "findings": sorted(set(findings)), "uncovered": sorted(uncovered)}


def build(root, review=None):
    revision, files = inventory(root)
    if review is None:
        review = {"source_commit": revision, "files": []}
    if not isinstance(review, dict) or set(review) != {"source_commit", "files"}:
        raise ValueError("invalid review envelope")
    if review["source_commit"] != revision:
        raise ValueError("review source commit does not match exact tree")
    if not isinstance(review["files"], list):
        raise ValueError("review files must be an array")
    rows = []
    known = {row["path"]: row["blob"] for row in files}
    supplied = {}
    for entry in review["files"]:
        if (not isinstance(entry, dict)
                or set(entry) != {"path", "blob", "disposition", "reviewer", "basis"}
                or not isinstance(entry["path"], str)
                or not isinstance(entry["blob"], str)):
            raise ValueError("invalid review record fields")
        path = entry["path"]
        if path not in known or path in supplied or known[path] != entry["blob"]:
            raise ValueError(f"duplicate, unknown or stale review identity: {path}")
        if (not isinstance(entry.get("disposition"), str)
                or entry["disposition"] not in DISPOSITIONS
                or not isinstance(entry.get("reviewer"), str)
                or not entry["reviewer"].strip()
                or not isinstance(entry.get("basis"), str)
                or not entry["basis"].strip()):
            raise ValueError(f"invalid review record: {path}")
        if (path.startswith(VENDOR_PREFIXES)
                and entry["disposition"] == "FIRST_PARTY_AUTHORIZED"):
            raise ValueError(f"vendor material cannot be classified first-party: {path}")
        supplied[path] = entry
    for row in files:
        path, blob = row["path"], row["blob"]
        raw = git(root, "cat-file", "blob", blob)
        rows.append({"path": path, "blob": blob, "bytes": len(raw),
                     **observations(path, raw),
                     "review": supplied.get(path),
                     "status": "REVIEW_RECORD_PRESENT" if path in supplied else "NOT_REVIEWED"})
    if identity(root) != revision:
        raise ValueError("checkout changed during licensing inventory")
    return {"schema": "zarc.licensing-review-inventory/1",
            "source_commit": revision, "file_count": len(rows),
            "queues": dict(sorted(Counter(row["queue"] for row in rows).items())),
            "review_records_present": len(supplied),
            "unreviewed": len(rows) - len(supplied),
            "authority": "Observations and supplied review records only; no authentication, legal clearance, relicensing or release approval.",
            "files": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--review", type=Path)
    parser.add_argument("--out", type=Path,
                        help="write the exact-tree review inventory JSON here (required "
                             "unless a coverage mode is selected)")
    parser.add_argument("--require-complete", action="store_true",
                        help="fail if any file lacks an exact-blob human review record "
                             "(needs a --review envelope the estate does not have; no CI caller)")
    parser.add_argument("--require-annotated", action="store_true",
                        help="fail if any tracked file has neither an SPDX header nor a "
                             "REUSE.toml annotation, and name the paths")
    parser.add_argument("--check-spdx-annotations", action="store_true",
                        help="validate the REUSE.toml blocks and pattern liveness only, "
                             "without reading the rest of the tree")
    parser.add_argument("--json-out", type=Path,
                        help="write the coverage report JSON here (coverage modes only)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.check_spdx_annotations or args.require_annotated:
        report = coverage_report(root, annotations_only=args.check_spdx_annotations)
        for finding in report["findings"]:
            print("  finding: %s" % finding, file=sys.stderr)
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
        print("%s: %d tracked files, %d annotation entries / %d patterns, %d header-declared, "
              "%d annotation-only, %d undeclared-and-unannotated, %d findings"
              % ("FAIL" if report["findings"] else "PASS", report["tracked_files"],
                 report["annotation_entries"], report["annotation_patterns"],
                 report["header_declared"], report["annotation_only"],
                 report["undeclared_unannotated"], len(report["findings"])))
        return int(bool(report["findings"]))
    if args.out is None:
        parser.error("--out is required unless a coverage mode is selected")
    review = load_json(args.review) if args.review else None
    report = build(root, review)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(f"{report['file_count']} files; {report['unreviewed']} without review records")
    return int(args.require_complete and report["unreviewed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
