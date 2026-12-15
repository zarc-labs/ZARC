#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a scoped, owner-approved Apache-2.0 header migration.

This changes only explicit first-party MIT header candidates. It never removes
copyright notices, historical grants, third-party notices, controlled records,
or fixture text. Author screening is a conservative filter, not independent
proof of legal ownership. Uncertain files are reported for manual review.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
APPROVED_AUTHORS = {
    "Drisya Chandrika Surendran", "Susmith Manalil Radhakrishnan",
    "Susmith", "NewtonRedRing",
}
PREFIXES = ("src/", "tests/", "simulation/", "docker/", ".github/", "website/")
EXCLUDED = {
    "vendor", "vendored", "third_party", "third-party", "thirdparty", "external",
    "assets", "evidence", "fixtures", "fixture", "generated", "candidates",
    "candidate", "node_modules", "licenses", "licences",
}
HEADER = re.compile(
    rb"(?m)^(?P<prefix>[ \t]*(?:\#|//|/\*|<!--|;|\*)[ \t]*"
    rb"SPDX-License-Identifier:[ \t]*)MIT"
    rb"(?P<suffix>[ \t]*(?:\*/|-->)?[ \t]*\r?)$"
)
NOTICE = re.compile(rb"(?i)copyright|SPDX-FileCopyrightText")
ORIGIN = re.compile(rb"(?i)\b(?:copied from|adapted from|derived from|third.party)\b")
KNOWN = re.compile(rb"(?i)Susmith Manalil Radhakrishnan|Drisya Chandrika Surendran|ZARC (?:Labs|contributors)")


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def tracked():
    return [p.decode("utf-8") for p in git("ls-files", "-z").split(b"\0") if p]


def in_scope(path):
    # The runner can write source files but cannot modify Actions definitions.
    # Workflow headers are an explicit residual for authorized manual review.
    if path.startswith('.github/workflows/'):
        return False
    parts = Path(path).parts
    return (path.startswith(PREFIXES) or path == "docs/verify_requirements_5.py") and not any(
        p.lower() in EXCLUDED for p in parts
    )


def transform(path, data):
    if b"\0" in data or not in_scope(path):
        return None, ("workflow definition requires separate authorized update"
                      if path.startswith(".github/workflows/") else "outside approved source scope")
    lines = data.splitlines(keepends=True)
    head = b"".join(lines[:40])
    matches = list(HEADER.finditer(head))
    if not matches:
        return None, "no standalone MIT source header"
    if len(matches) != 1:
        return None, "ambiguous SPDX headers"
    match = matches[0]
    # Do not interpret embedded literals or example blocks as actual headers.
    prior = head[:match.start()]
    if prior.count(b'"""') % 2 or prior.count(b"'''") % 2:
        return None, "header inside multiline literal"
    top = b"".join(lines[:100])
    if ORIGIN.search(top):
        return None, "possible external origin notice"
    if any(NOTICE.search(line) and not KNOWN.search(line) for line in lines[:100]):
        return None, "copyright or attribution requires review"
    authors = set(git("log", "--follow", "--format=%an", "--", path).decode("utf-8").splitlines())
    if not authors or not authors <= APPROVED_AUTHORS:
        return None, "author history requires review: " + ", ".join(sorted(authors))
    result = data[:match.start()] + match.group("prefix") + b"Apache-2.0" + match.group("suffix") + data[match.end():]
    return result, "owner-approved original source candidate"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if git("status", "--porcelain", "--untracked-files=no").strip():
        raise SystemExit("Require a clean tracked checkout.")
    revision = git("rev-parse", "HEAD").decode().strip()
    changes, residual = {}, []
    for path in tracked():
        file = ROOT / path
        if not file.is_file() or file.is_symlink():
            continue
        data = file.read_bytes()
        if not HEADER.search(b"".join(data.splitlines(keepends=True)[:40])):
            continue
        result, reason = transform(path, data)
        if result is None:
            residual.append({"path": path, "reason": reason})
        else:
            changes[path] = result
    if args.apply and changes:
        reuse = ROOT / "REUSE.toml"
        with reuse.open("a", encoding="utf-8", newline="\n") as out:
            out.write("\n# Owner-approved first-party Apache-2.0 header migration.\n")
            out.write("[[annotations]]\npath = [\n")
            for path in sorted(changes):
                out.write("  " + json.dumps(path, ensure_ascii=False) + ",\n")
            out.write(']\nprecedence = "override"\n')
            out.write('SPDX-FileCopyrightText = "2026 Susmith Manalil Radhakrishnan and ZARC contributors"\n')
            out.write('SPDX-License-Identifier = "Apache-2.0"\n')
        for path, data in changes.items():
            (ROOT / path).write_bytes(data)
    report = {
        "source_commit": revision, "apply": args.apply,
        "basis": "Recorded 2026-12-12 original-code ownership declaration and 2026-12-15 explicit project-owner migration direction; conservative header and author screening, not independent legal clearance.",
        "migrated_candidates": sorted(changes), "residual": residual,
        "historical_and_third_party_notices": "Preserved",
        "qualification": "NOT RUN",
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"source_commit": revision, "candidates": len(changes), "residual": len(residual), "apply": args.apply}))


if __name__ == "__main__":
    main()
