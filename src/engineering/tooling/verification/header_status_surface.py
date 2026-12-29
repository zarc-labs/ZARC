"""Assert every public runtime header has a recorded surface status.

The runtime include directory holds supervision headers that no translation
unit includes yet. Silence about that is not a verdict: an unconsumed
safety-adjacent header reads the same as a delivered one. This check makes the
default an error instead.

Each header in the public include surface has one status:

``consumed``   some tracked native source includes it;
``candidate``  nothing includes it, but it is a deliberately held design whose
               remaining obligations are recorded in the candidate
               implementation links;
``retired``    nothing includes it and it is retained only pending removal.

A header with no consumers must declare ``candidate`` or ``retired`` in a
machine-readable ``ZARC-SURFACE`` marker. Safety-adjacent headers must declare
a status even when consumed, so a supervision interface cannot fall out of the
record by quietly acquiring or losing an includer.

The marker records agreement with the tree, not verification. Nothing here
demonstrates that a supervision mechanism works on a target; that needs a
Zephyr-capable build, which this host does not provide.

Consumption is direct inclusion, matching how the audit counted it. A header
included only by another candidate header therefore still reads as consumed.
Reachability from a compiled translation unit would be the stronger claim, but it
depends on the native build graph rather than this surface, so it is left to
that build rather than approximated here.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

from engineering.local_exchange.serialization import git_blob_sha1

INCLUDE_DIR = PurePosixPath("src/runtime/core/include/zarc")
CANDIDATE_PATH = PurePosixPath(
    "docs/design/engineering-services/candidate-implementation-links.json")
NATIVE_SUFFIXES = frozenset((".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"))
# The tracked-tree listing is a local git read, so a hang here is a broken repository or a
# pathological tree, not slow work. Bounding it keeps the surface reporting a measurement failure
# instead of holding the gate open indefinitely.
GIT_LISTING_TIMEOUT_SECONDS = 120
CONSUMED, CANDIDATE, RETIRED = "consumed", "candidate", "retired"
STATUSES = (CONSUMED, CANDIDATE, RETIRED)

_INCLUDES = re.compile(r'^\s*#\s*include\s*[<"](?:zarc/)?([\w./+-]+\.h(?:pp)?)')
_MARKER = re.compile(
    r"ZARC-SURFACE:[ \t]*(consumed|candidate|retired)\b"
    r"(?:[ \t]*\(([A-Za-z0-9][A-Za-z0-9.,\- ]*)\))?")
_REQUIREMENT = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+")

# Named by the audit as safety-adjacent supervision surfaces. These carry an
# explicit status whether or not something includes them.
SAFETY_ADJACENT = frozenset((
    "zephyr_dma_boundary.h",
    "zephyr_pm_guard.h",
    "zephyr_progress_watchdog.h",
    "zephyr_smp_channel.h",
    "zephyr_timing_marker.h",
    "zephyr_trigger_capture.h",
    "zephyr_health.h",
))


def _relative_files(root):
    """Tracked native sources as (posix relative path, absolute path).

    The set is `git ls-tree -r HEAD` filtered to native suffixes, not a walk of the working
    tree: an untracked scratch file that includes a header must not discharge the condition this
    module exists to assert, and the docstring's word for the population is *tracked*. Each file
    is then checked against the blob HEAD records (the `source_quality.inventory` pattern), so a
    locally modified consumer cannot be counted as evidence about the revision under review.
    """
    try:
        listing = subprocess.run(["git", "-C", str(root), "ls-tree", "-r", "-z", "HEAD"],
                                 capture_output=True, timeout=GIT_LISTING_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError("the tracked-tree listing at %s did not finish within %ds"
                         % (root, GIT_LISTING_TIMEOUT_SECONDS)) from None
    if listing.returncode != 0:
        raise ValueError("cannot read the tracked tree at %s: %s"
                         % (root, listing.stderr.decode("utf-8", "replace").strip()[:200]))
    for record in listing.stdout.split(b"\0"):
        if not record:
            continue
        metadata, raw_path = record.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        relative = raw_path.decode("utf-8")
        if kind != "blob" or PurePosixPath(relative).suffix.lower() not in NATIVE_SUFFIXES:
            continue
        path = Path(root, *PurePosixPath(relative).parts)
        if git_blob_sha1(path.read_bytes()) != blob:
            raise ValueError("tracked native source differs from HEAD: " + relative)
        yield relative, path


def _status_marker(text):
    """Return (status, cited requirement ids) for the single marker in a header."""
    matches = list(_MARKER.finditer(text))
    if not matches:
        return None, ()
    if len(matches) > 1:
        raise ValueError("multiple ZARC-SURFACE markers")
    ids = tuple(dict.fromkeys(_REQUIREMENT.findall(matches[0].group(2) or "")))
    return matches[0].group(1), ids


def _candidate_index(root):
    """Map header name -> requirement ids, split by how the register cites it.

    ``source`` is the field ``generate_implementation_register`` refuses when a
    candidate path is not tracked, so a candidate designation must appear there.
    ``anchor`` is the symbol-anchor copy, which pins the definition text.
    """
    record = root.joinpath(*CANDIDATE_PATH.parts)
    if not record.is_file():
        raise ValueError("candidate implementation links are missing")
    data = json.loads(record.read_text(encoding="utf-8"))
    if data.get("schema") != 1 or not isinstance(data.get("links"), list):
        raise ValueError("unsupported candidate link format")
    sources, anchors = defaultdict(set), defaultdict(set)
    for link in data["links"]:
        requirement = link.get("requirement_id")
        if not isinstance(requirement, str) or not requirement:
            raise ValueError("candidate link without requirement identity")
        for path in link.get("source_paths") or []:
            if isinstance(path, str) and PurePosixPath(path).parent == INCLUDE_DIR:
                sources[PurePosixPath(path).name].add(requirement)
        for anchor in link.get("native_source_anchors") or []:
            path = anchor.get("path") if isinstance(anchor, dict) else None
            if isinstance(path, str) and PurePosixPath(path).parent == INCLUDE_DIR:
                anchors[PurePosixPath(path).name].add(requirement)
    return {name: {"source": frozenset(sources[name]), "anchor": frozenset(anchors.get(name, ()))}
            for name in set(sources) | set(anchors)}


def _includers(root):
    """Header name -> tracked native files that include it, excluding itself."""
    found = defaultdict(set)
    for relative, path in _relative_files(root):
        text = path.read_text(encoding="utf-8", errors="ignore")
        name = PurePosixPath(relative).name
        for line in text.splitlines():
            match = _INCLUDES.match(line)
            if not match:
                continue
            included = PurePosixPath(match.group(1)).name
            if included != name:
                found[included].add(relative)
    return found


def _classify(row, header, candidates, findings, safety_adjacent):
    """Cross-check one header's declaration against the tree, collecting defects."""
    declared, consumers = row["declared"], row["consumers"]

    def defect(message):
        findings.append(f"{header}: {message}")

    if declared is None:
        # Silence is tolerable only where consumption itself proves the status.
        if not consumers:
            defect("no recorded status and no consumer; declare "
                   "ZARC-SURFACE: candidate (...) or ZARC-SURFACE: retired (...)")
            row["status"] = "unrecorded"
        elif header in safety_adjacent:
            defect("safety-adjacent header needs an explicit ZARC-SURFACE status")
            row["status"] = "unrecorded"
        else:
            row["status"] = CONSUMED
        return
    row["status"] = declared
    if declared == CONSUMED and not consumers:
        defect("declared consumed but no tracked source includes it")
    elif declared == CANDIDATE:
        if consumers:
            defect("declared candidate but now included by "
                   f"{', '.join(consumers)}; move the record to {CONSUMED}")
        if not row["requirements"]:
            defect("candidate status must cite the requirement ids holding it open")
        else:
            recorded = candidates.get(header, {}).get("source", frozenset())
            unrecorded = sorted(set(row["requirements"]) - recorded)
            if unrecorded:
                defect("candidate citation not in the implementation links source_paths: "
                       + ", ".join(unrecorded))
    elif declared == RETIRED:
        if consumers:
            defect("declared retired but still included by " + ", ".join(consumers))
        if header in candidates:
            defect("declared retired but still carries a candidate implementation link")
        if not row["requirements"]:
            defect("retired status must cite the requirement ids it is withdrawn from")


def inspect(root, safety_adjacent=SAFETY_ADJACENT):
    """Classify the public include surface; never infer a functional verdict.

    ``safety_adjacent`` is the set of header names that must record a status
    even when something includes them.
    """
    root = Path(root)
    safety_adjacent = frozenset(safety_adjacent)
    surface = root / INCLUDE_DIR.as_posix()
    if not surface.is_dir():
        raise ValueError("public include surface is missing")
    headers = sorted(p.name for p in surface.iterdir() if p.suffix in (".h", ".hpp"))
    if not headers:
        raise ValueError("empty public include surface")

    includers = _includers(root)
    candidates = _candidate_index(root)
    findings, rows = [], []
    for header in headers:
        text = (surface / header).read_text(encoding="utf-8")
        linked = candidates.get(header, {})
        row = {"header": header, "declared": None, "requirements": [],
               "consumers": sorted(includers.get(header, ())),
               "candidate_source_requirements": sorted(linked.get("source", ())),
               "candidate_anchor_requirements": sorted(linked.get("anchor", ()))}
        try:
            declared, ids = _status_marker(text)
        except ValueError as exc:
            # The header stays on the published surface: dropping it from `rows` while
            # `headers` still counts it made the report and its own breakdown irreconcilable.
            findings.append(f"{header}: {exc}")
            row["status"] = "invalid"
            rows.append(row)
            continue
        row["declared"], row["requirements"] = declared, list(ids)
        _classify(row, header, candidates, findings, safety_adjacent)
        rows.append(row)
    return {"schema": "zarc.header-status-surface/1",
            "verdict": "PASS" if not findings else "FAIL",
            "acceptance": "NOT RUN", "headers": len(headers),
            "counts": dict(Counter(row["status"] for row in rows)),
            "findings": findings, "rows": rows,
            "safety_adjacent": sorted(safety_adjacent)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="write the full classification here")
    args = parser.parse_args()
    report = inspect(Path(__file__).resolve().parents[4])
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                             encoding="utf-8", newline="\n")
    summary = ", ".join(f"{count} {status}" for status, count in sorted(report["counts"].items()))
    print(f'{report["verdict"]}: {report["headers"]} public runtime headers ({summary})'
          + (f"; {len(report['findings'])} unrecorded or stale" if report["findings"] else ""))
    for finding in report["findings"]:
        print("  " + finding)
    return int(report["verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
