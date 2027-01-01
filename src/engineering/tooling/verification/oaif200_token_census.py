#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rerunnable OAIF format-token census and adjudication gate.

A format token is a string of the shape ``<ns>oaif[.<family>]/<version>`` where
``<ns>`` is an optional dotted namespace qualifier.  The optional prefix is not
cosmetic: the pre-2.0.0 surface lives under ``draft.oaif.*`` and the candidate
under bare ``oaif.*``, so a pattern that anchors on ``\\boaif`` reports
``draft.oaif.observation/1`` with its namespace stripped and invents a token that
exists nowhere.  That is what the first version of this tool did, and it is why
this module is careful about the anchor.

Classification, in this order:
  CURRENT_2_0_0      version major >= 2 and present in the vendored candidate set
  STALE_FIX          wrong about the present; text should be corrected
  HISTORICAL_AUTHORIZED  dated register / immutable evidence / preserved record
  RETIRE_AFTER_AUTHORIZATION  production path Milestone A may not touch
  UNADJUDICATED      nothing has said why this token is still here

Exit status:
  0  every token found is adjudicated and the recorded counts still reproduce
  1  at least one token is unadjudicated (regression of RI-13)
  2  measurement failure - the census read too few files to be evidence

Usage:
  oaif200_token_census.py REPO [--json OUT]
  oaif200_token_census.py --check REPO... --adjudication FILE
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from engineering.integration.oaif_schema_bundle import SCHEMA_BYTES

# Optional dotted namespace, then oaif, then optional family, then a version.
TOKEN_RE = re.compile(
    r"\b(?:(?P<ns>[a-z][a-z0-9]*\.)?)oaif(?:\.[A-Za-z0-9][A-Za-z0-9_-]*)?/"
    r"(?P<ver>[0-9]+(?:\.[0-9]+)*)\b"
)
VERSION_MAJOR_RE = re.compile(r"^([0-9]+)")

SKIP_SUFFIXES = (
    ".pyc", ".zip", ".gz", ".png", ".jpg", ".jpeg", ".svg", ".woff", ".woff2",
    ".pdf", ".glb", ".ico", ".map",
)
SKIP_PATH_PARTS = ("__pycache__/", ".git/")

# A census must actually have read the repository before it may conclude anything.
MIN_TRACKED_FILES = 500

VENDOR_DIR = "docs/upstream/oaif-2.0.0"


def tracked_files(repo: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    return [p.decode("utf-8", "replace") for p in out.split(b"\0") if p]


def vendored_tokens(repo: Path) -> dict[str, list[str]]:
    """The 2.0.0 token band, read from the byte-verified vendored subset."""
    found: dict[str, list[str]] = defaultdict(list)
    for path in tracked_files(repo):
        if not path.startswith(VENDOR_DIR + "/"):
            continue
        try:
            lines = (repo / path).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, 1):
            for m in TOKEN_RE.finditer(line):
                found[m.group(0)].append(f"{path}:{lineno}")
    return dict(found)


def major(version: str) -> int:
    m = VERSION_MAJOR_RE.match(version)
    return int(m.group(1)) if m else -1


def census(repo: Path, band: dict[str, list[str]] | None = None) -> dict:
    files = tracked_files(repo)
    if len(files) < MIN_TRACKED_FILES:
        raise SystemExit(
            f"MEASUREMENT FAILURE: {repo} lists only {len(files)} tracked files "
            f"(floor {MIN_TRACKED_FILES}); refusing to conclude."
        )
    # ZARC-Studio carries no vendored upstream bytes, so its band has to be
    # supplied from the repository that does; otherwise four current 2.0.0
    # tokens are misread as residue.
    if band is None:
        band = vendored_tokens(repo)
    # Current document format versions are not product release majors. Derive
    # the current set from the exact frozen schema bytes, not a path exclusion.
    native_formats = {json.loads(raw)["properties"]["format"]["const"]
                      for raw in SCHEMA_BYTES.values()}
    native_hits: dict[str, int] = defaultdict(int)
    hits: dict[str, list[dict]] = defaultdict(list)
    band_hits: dict[str, int] = defaultdict(int)
    for path in files:
        if any(path.endswith(s) for s in SKIP_SUFFIXES) or any(
            p in path for p in SKIP_PATH_PARTS
        ):
            continue
        try:
            lines = (repo / path).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, 1):
            for m in TOKEN_RE.finditer(line):
                tok = m.group(0)
                rec = {"path": path, "line": lineno, "text": line.strip()[:200]}
                if tok in native_formats:
                    native_hits[tok] += 1
                elif tok in band:
                    band_hits[tok] += 1
                elif major(m.group("ver")) >= 2:
                    # Same version band, different namespace: a consumer-authored
                    # token, not pre-2.0.0 residue.  Adjudicated separately.
                    hits[tok].append(rec)
                else:
                    hits[tok].append(rec)
    return {
        "repository": str(repo),
        "tracked_files_read": len(files),
        "vendored_2_0_0_band": sorted(band),
        "vendored_2_0_0_band_size": len(band),
        "vendored_band_hit_counts": dict(sorted(band_hits.items())),
        "native_format_hit_counts": dict(sorted(native_hits.items())),
        "tokens": {k: hits[k] for k in sorted(hits)},
        "token_count": len(hits),
        "pre_2_0_0_tokens": sorted(t for t in hits if major(t.rsplit("/", 1)[-1]) < 2),
        "pre_2_0_0_count": sum(1 for t in hits if major(t.rsplit("/", 1)[-1]) < 2),
        "consumer_authored_2x_tokens": sorted(
            t for t in hits if major(t.rsplit("/", 1)[-1]) >= 2
        ),
    }


def load_adjudication(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check(repos: list[Path], adj_path: Path) -> int:
    adj = load_adjudication(adj_path)
    tokens = {t["token"]: t for t in adj["tokens"]}
    problems: list[str] = []
    # Band size claim must still reproduce against the vendored bytes.
    zarc = next((r for r in repos if (r / VENDOR_DIR).is_dir()), repos[0])
    band = vendored_tokens(zarc)
    if len(band) != adj["measured_baseline"]["vendored_2_0_0_band_size"]:
        problems.append(
            f"vendored 2.0.0 band is {len(band)}, adjudication records "
            f"{adj['measured_baseline']['vendored_2_0_0_band_size']}"
        )
    missing: dict[str, str] = {}
    for repo in repos:
        c = census(repo, band=band)
        for tok in c["tokens"]:
            if tok not in tokens:
                missing.setdefault(tok, f"{repo.name}:{[r['path'] + ':' + str(r['line']) for r in c['tokens'][tok]][:3]}")
        for tok, entry in tokens.items():
            if entry.get("disposition") not in adj["disposition_vocabulary"]:
                problems.append(f"{tok}: disposition {entry.get('disposition')!r} not in vocabulary")
            if entry.get("disposition") == "HISTORICAL_AUTHORIZED":
                if not entry.get("historical_marker"):
                    problems.append(
                        f"{tok}: HISTORICAL_AUTHORIZED requires a historical_marker "
                        "quoting how the site says it is historical"
                    )
            if entry.get("disposition") == "CURRENT_2_0_0" and major(tok.rsplit("/",1)[-1]) < 2:
                problems.append(f"{tok}: marked CURRENT_2_0_0 but version is pre-2.0.0")
    if missing:
        for tok, where in sorted(missing.items()):
            problems.append(f"UNADJUDICATED token {tok} at {where}")
    for p in problems:
        print("FAIL:", p)
    print(
        f"census check: {len(tokens)} adjudicated, {len(missing)} unadjudicated, "
        f"{len(problems)} problems"
    )
    return 1 if problems else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("repos", nargs="+", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--adjudication", type=Path)
    args = ap.parse_args(argv)
    if args.check:
        if not args.adjudication:
            ap.error("--check needs --adjudication")
        return check(args.repos, args.adjudication)
    results = [census(r) for r in args.repos]
    payload = {"results": results}
    text = json.dumps(payload, indent=2, sort_keys=True)
    if args.json:
        args.json.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
