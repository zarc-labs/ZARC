#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Decide whether ZARC-Studio carries the Edition 6 contract bytes ZARC vendored.

`.github/scripts/verify-studio-pin.sh` audits where a pinned Studio revision sits relative to
Studio main, and `.github/scripts/verify_studio_pin_green.py` audits the verdict recorded for it.
Neither says one word about which OAIF bytes that revision carries. The only Edition 6 integrity
check on the Studio side is `candidateAuthority()` inside `studio/oaif5-zonal-lab.mjs`, which
hashes the module's own embedded text against the module's own embedded `blob:` literal — a
self-consistency check. A ZARC re-key of the Edition 6 carrier can therefore leave Studio's
workbench validating bundles against a superseded `bundle.schema.json` while every Studio gate
stays green (lane L3, F6, the only BLOCKER). This script is the missing cross-repo half: it
re-derives, from the two trees, every digest that
`docs/governance/oaif6-studio-blob-parity-2026-12-28.json` claims, and refuses any row whose
recorded bytes no longer reproduce.

Why a record at all, rather than a bare equality test. Two of the seven audited surfaces are
genuinely divergent today (Studio still embeds the pre-re-key `bundle.schema.json` and
`LANGUAGE.md`) and the live Studio pin predates the Edition 6 workbench entirely. A gate that can
only say "equal or fail" would have to be written red today, and a gate everybody expects to be red
teaches nobody anything. So the record states the measured relation per row and this script
enforces five things instead of one:

  1. every recorded ZARC-side digest reproduces from `HEAD` **and** from the working tree, and the
     two must agree — an uncommitted carrier edit may not flatter the gate. This matters
     specifically because `oaif6_vendor --check` reads `authority.json` and every vendored payload
     off the filesystem (`src/engineering/tooling/verification/oaif6_vendor.py:279`, `:285`) and
     never from a git object, so on its own it proves "checked-out bytes match the pin", not
     "committed bytes match the pin";
  2. the ZARC carrier's own OAIF pin reproduces: `basis.oaif_pin_of_the_zarc_side` must equal
     `source_commit` in both `docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json` and
     `src/engineering/integration/oaif/authority.json` as committed;
  3. every recorded Studio-side digest reproduces from the Studio tree being audited, at exactly the
     revision the record names as its basis;
  4. a row marked PARITY is byte-equal right now and a row marked DIVERGENT is still unequal right
     now — convergence is detected rather than assumed, so the row has to be rewritten by someone
     who measured it, and the equality is enforced afterwards instead of hoped for;
  5. the pinned Studio revision's Edition 6 presence matches `basis.pin_carries_edition6`, so
     advancing the pin onto a workbench-carrying revision without re-measuring this record is a
     finding rather than a silent widening of what the gate covers.

A Studio surface that no row maps is also a finding: that is precisely how a new Edition 6 carry
would join the estate un-audited.

Outcomes, kept separable for the same reason the two pin scripts keep theirs:

  exit 0  every row reproduced and every declared relation holds. Warnings may still be printed.
  exit 1  a finding: a stale row, an unmapped or dropped Studio surface, a PARITY row whose bytes
          differ, a DIVERGENT row whose bytes have converged, a pin or carrier whose state
          disagrees with the record.
  exit 2  measurement failure: a tree is absent or is not a git repository, is not at the revision
          the record claims, lacks a file a row depends on, has a working tree that disagrees with
          HEAD, or parses to zero Edition 6 surfaces. An empty read is never a conclusion.

`--mode report` performs the identical measurement and prints the identical record but always exits
0, so the question can be asked without asserting a verdict; CI runs `--mode enforce`.

What a pass does NOT claim: nothing was executed in Studio, no behaviour was compared, no product
acceptance is asserted, and nothing was admitted, approved, cut over or released — `authority.json`
stays `normative_admission: NOT_APPROVED`, `consumer_cutover: NOT_AUTHORIZED`,
`rights_clearance: NOT_RECORDED`, `release_authorization: NOT_GRANTED`, `independent_review:
NOT_RUN`, and `provider-protocol.json` stays `acceptance: "NOT RUN"`. This is byte agreement on
seven contract files, which is exactly the residue L3 recorded and no more. The script has no write
path to either repository.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

# This file lives at .github/scripts/, so the repository root is two levels above it, not one.
REPO = Path(__file__).resolve().parents[2]
RECORD_REL = "docs/governance/oaif6-studio-blob-parity-2026-12-28.json"
STUDIO_WORKBENCH = "studio/oaif5-zonal-lab.mjs"
STUDIO_CARRIER = "studio/oaif5-authority.mjs"
ZARC_MANIFEST = "docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json"
ZARC_AUTHORITY = "src/engineering/integration/oaif/authority.json"
PIN_FILE = ".github/zarc-studio-pin.json"
SCHEMA = "zarc.oaif6-studio-blob-parity/1"

WORKBENCH_RE = re.compile(r'"(edition6/[^"]+)"\s*:\s*\{\s*blob:\s*"([0-9a-f]{40})"')
CARRIER_RE = re.compile(r'"originPath"\s*:\s*"(edition6/[^"]+)"'
                        r'[^{}]*?"gitBlob"\s*:\s*"([0-9a-f]{40})"')
REV40 = re.compile(r"\A[0-9a-f]{40}\Z")
RELATIONS = ("PARITY", "DIVERGENT")
CARRIERS = ("vendored_payload", "vendor_manifest_row")

EXIT_PASS = 0
EXIT_FINDING = 1
EXIT_MEASUREMENT = 2


class MeasurementError(Exception):
    """The comparison could not be made; no verdict may be drawn from this run."""


def blob_of(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(("git", "-C", str(repo), *args), stdin=subprocess.DEVNULL,
                          capture_output=True)


def head_revision(repo: Path) -> str:
    if not repo.is_dir():
        raise MeasurementError(f"{repo} does not exist")
    done = _run(repo, "rev-parse", "HEAD")
    revision = done.stdout.decode("ascii", "strict").strip() if not done.returncode else ""
    if not REV40.match(revision):
        raise MeasurementError(f"{repo} does not resolve HEAD to a full 40-hex revision")
    return revision


def committed_text(repo: Path, path: str):
    """The file as committed at HEAD, or None when HEAD does not carry it."""
    done = _run(repo, "show", f"HEAD:{path}")
    if done.returncode:
        return None
    return done.stdout.decode("utf-8", "replace")


def unique_matches(pattern: re.Pattern, text: str, label: str) -> dict:
    found = {}
    for key, value in pattern.findall(text):
        if found.setdefault(key, value) != value:
            raise MeasurementError(f"{label} declares {key} twice with different digests")
    return found


def studio_surfaces(studio: Path):
    """(revision, {(surface, key): blob}, workbench_present) for a Studio tree.

    A missing module is not an error here — the live pin predates the workbench, and that absence is
    itself the fact `pin_carries_edition6` records. A tree with neither module is not Studio.
    """
    revision = head_revision(studio)
    surfaces, present, seen = {}, False, 0
    for surface, path, pattern in (("workbench_inputs", STUDIO_WORKBENCH, WORKBENCH_RE),
                                   ("authority_carrier", STUDIO_CARRIER, CARRIER_RE)):
        text = committed_text(studio, path)
        if text is None:
            continue
        seen += 1
        hits = unique_matches(pattern, text, f"{studio}@{revision}:{path}")
        if surface == "workbench_inputs":
            present = bool(hits)
        for key, blob in hits.items():
            surfaces[(surface, key)] = blob
    if not seen:
        # The modules are absent altogether, which is a different claim from "present and carrying
        # no Edition 6 digest" — the latter is exactly the state of the live Studio pin today and is
        # a fact this record publishes, not a measurement failure.
        raise MeasurementError(f"{studio}@{revision} carries neither {STUDIO_WORKBENCH} nor "
                              f"{STUDIO_CARRIER}; this tree is not a Studio tree")
    return revision, surfaces, present


def zarc_carrier(zarc: Path, rows: list) -> dict:
    """{(carrier, path): blob} for every ZARC-side path a row depends on, HEAD-bound.

    The working-tree hash of a `vendored_payload` path must equal the committed one. Refusing on a
    disagreement is what stops the cross-repo gate from being satisfied by bytes nobody published.
    """
    revision = head_revision(zarc)
    observed = {}
    manifest_rows = None
    for row in rows:
        carrier, path = row["zarc_carrier"], row["zarc_path"]
        if carrier not in CARRIERS:
            raise MeasurementError(f"unknown zarc_carrier {carrier!r} for {path}")
        if carrier == "vendor_manifest_row":
            # The payload is not vendored; the digest ZARC publishes for it is a row of the
            # upstream vendor manifest, so the manifest is the carrier and `zarc_path` is the
            # *upstream* path it enumerates.
            if manifest_rows is None:
                text = committed_text(zarc, ZARC_MANIFEST)
                if text is None:
                    raise MeasurementError(f"{zarc}@{revision} does not carry {ZARC_MANIFEST}")
                document = json.loads(text)
                manifest_rows = {entry["path"]: entry for entry in document.get("files", [])
                                 if isinstance(entry, dict) and "path" in entry}
                if not manifest_rows:
                    raise MeasurementError(f"{ZARC_MANIFEST} at {revision} enumerates no files")
            entry = manifest_rows.get(path)
            observed[(carrier, path)] = None if entry is None else entry.get("git_blob")
            continue
        target = zarc / path
        done = _run(zarc, "rev-parse", "HEAD:" + path)
        if done.returncode:
            raise MeasurementError(f"{zarc}@{revision} does not carry {path}")
        committed = done.stdout.decode("ascii", "strict").strip()
        if not target.is_file():
            raise MeasurementError(f"{path} is committed at {revision} but absent from the "
                                   "working tree")
        on_disk = blob_of(target.read_bytes())
        if on_disk != committed:
            raise MeasurementError(
                f"{path}: the working tree holds {on_disk} while {revision} commits {committed}. "
                "The vendor checker reads the filesystem, so an unpublished byte could otherwise "
                "satisfy this gate.")
        observed[(carrier, path)] = committed
    return revision, observed


def pins_of_the_carrier(zarc: Path) -> dict:
    revision = head_revision(zarc)
    out = {}
    for label, path in (("vendor_manifest", ZARC_MANIFEST), ("authority", ZARC_AUTHORITY)):
        text = committed_text(zarc, path)
        if text is None:
            raise MeasurementError(f"{zarc}@{revision} does not carry {path}")
        document = json.loads(text)
        out[label] = document.get("source_commit")
    return out


def load_record(path: Path) -> dict:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        raise MeasurementError(f"{path} is unreadable: {error}") from error
    except json.JSONDecodeError as error:
        raise MeasurementError(f"{path} is not readable JSON: {error}") from error
    if record.get("schema") != SCHEMA:
        raise MeasurementError(f"{path} has schema {record.get('schema')!r}, expected {SCHEMA!r}")
    rows = record.get("rows") or []
    if not rows:
        raise MeasurementError(f"{path} enumerates no parity rows")
    for row in rows:
        for field in ("surface", "studio_key", "zarc_carrier", "zarc_path", "relation",
                      "expected_zarc_blob", "expected_studio_blob"):
            if not row.get(field):
                raise MeasurementError(f"{path}: a row is missing {field}")
        for field in ("expected_zarc_blob", "expected_studio_blob"):
            if not REV40.match(row[field]):
                raise MeasurementError(f"{path}: {row['studio_key']} records {field} "
                                       f"{row[field]!r}, which is not a full revision")
        if row["relation"] not in RELATIONS:
            raise MeasurementError(f"{path}: unknown relation {row['relation']!r}")
        if row["relation"] == "DIVERGENT" and not row.get("resolves_on"):
            raise MeasurementError(f"{path}: {row['studio_key']} is DIVERGENT without naming the "
                                   "act that resolves it")
    if "pin_carries_edition6" not in record.get("basis", {}):
        raise MeasurementError(f"{path}: basis.pin_carries_edition6 is not stated")
    return record


def evaluate(record: dict, zarc_observed: dict, studio_observed: dict, carrier_pins: dict,
             pin_claim: bool):
    findings, warnings = [], []
    basis = record["basis"]
    for label in ("vendor_manifest", "authority"):
        if carrier_pins[label] != basis["oaif_pin_of_the_zarc_side"]:
            findings.append(f"CARRIER_PIN_STALE: {label} source_commit is {carrier_pins[label]}, "
                            f"the record is measured at {basis['oaif_pin_of_the_zarc_side']}")
    mapped = set()
    for row in record["rows"]:
        key = (row["surface"], row["studio_key"])
        mapped.add(key)
        zarc = zarc_observed.get((row["zarc_carrier"], row["zarc_path"]))
        studio = studio_observed.get(key)
        if studio is None:
            findings.append(f"SURFACE_DROPPED {key}: the audited Studio tree no longer carries "
                            "this digest, but the record maps it")
            continue
        if zarc is None:
            findings.append(f"NO_ZARC_AUTHORITY {key}: ZARC publishes no {row['zarc_carrier']} for "
                            f"{row['zarc_path']}")
            continue
        if zarc != row["expected_zarc_blob"]:
            findings.append(f"STALE_ZARC_ROW {key}: the record says {row['expected_zarc_blob']}, "
                            f"the committed tree carries {zarc}; re-measure or re-vendor")
        if studio != row["expected_studio_blob"]:
            findings.append(f"STUDIO_MOVED {key}: the record says {row['expected_studio_blob']}, "
                            f"the audited Studio tree carries {studio}; re-measure the record")
        if row["relation"] == "PARITY":
            if row["expected_zarc_blob"] != row["expected_studio_blob"]:
                findings.append(f"RECORD_CONTRADICTION {key}: marked PARITY with two different "
                                "digests")
            if zarc != studio:
                findings.append(f"PARITY_BROKEN {key}: ZARC {zarc} != Studio {studio}")
        else:
            if row["expected_zarc_blob"] == row["expected_studio_blob"]:
                findings.append(f"RECORD_CONTRADICTION {key}: marked DIVERGENT with one digest")
            if zarc == studio:
                findings.append(f"DIVERGENCE_RESOLVED {key}: both sides now carry {zarc}; rewrite "
                                "the row to PARITY so the equality is enforced, not assumed")
            else:
                warnings.append(f"open divergence {key}: ZARC {zarc} vs Studio {studio}")
    for key in sorted(set(studio_observed) - mapped):
        findings.append(f"UNMAPPED_STUDIO_SURFACE {key}: Studio carries an Edition 6 digest that "
                        "no parity row audits, so a change to it would be invisible to this gate")
    if pin_claim is not None and pin_claim != bool(record["basis"]["pin_carries_edition6"]):
        findings.append(f"PIN_STATE_STALE: the record says the pinned Studio revision carries an "
                        f"Edition 6 workbench = {record['basis']['pin_carries_edition6']}, the "
                        f"pinned tree says {pin_claim}; re-measure the record and let the owner "
                        "decide whether the pin should move")
    return findings, warnings


def audit(zarc: Path, record_path: Path, pinned: Path = None, basis: Path = None):
    record = load_record(record_path)
    rows = record["rows"]
    zarc_revision, zarc_observed = zarc_carrier(zarc, rows)
    carrier_pins = pins_of_the_carrier(zarc)
    if basis is None:
        raise MeasurementError("no Studio basis tree to audit; a parity run with one side missing "
                               "is a measurement failure, never a pass")
    basis_revision, studio_observed, _ = studio_surfaces(basis)
    if basis_revision != record["basis"]["studio_revision_measured"]:
        raise MeasurementError(f"the basis Studio tree is {basis_revision} while the record is "
                               f"measured at {record['basis']['studio_revision_measured']}")
    if not studio_observed:
        raise MeasurementError(f"{basis}@{basis_revision} exposes no Edition 6 digest literal; an "
                               "empty read is not a parity verdict")
    pin_claim = None
    if pinned is not None:
        pin_revision, _, pin_present = studio_surfaces(pinned)
        declared = json.loads(committed_text(zarc, PIN_FILE) or "{}").get("studio_commit")
        if not declared:
            raise MeasurementError(f"{PIN_FILE} names no studio_commit")
        if pin_revision != declared:
            raise MeasurementError(f"the pinned tree under audit is {pin_revision}, not the "
                                   f"{declared} declared by {PIN_FILE}")
        pin_claim = pin_present
    findings, warnings = evaluate(record, zarc_observed, studio_observed, carrier_pins, pin_claim)
    summary = {"schema": SCHEMA, "zarc_head": zarc_revision, "studio_basis": basis_revision,
               "studio_pin": json.loads(committed_text(zarc, PIN_FILE) or "{}").get("studio_commit")
               if pinned is not None else None,
               "rows": len(rows), "findings": len(findings), "warnings": len(warnings)}
    return summary, findings, warnings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zarc-dir", type=Path, default=REPO)
    parser.add_argument("--record", type=Path, default=None,
                        help=f"parity record (default: {RECORD_REL} in the ZARC checkout)")
    parser.add_argument("--studio-basis-dir", type=Path,
                        help="Studio tree checked out at basis.studio_revision_measured")
    parser.add_argument("--studio-dir", type=Path,
                        help="Studio tree checked out at the live studio_commit in "
                             f"{PIN_FILE}; required in enforce mode so the pin is audited too")
    parser.add_argument("--mode", choices=("enforce", "report"), default="enforce",
                        help="report prints the same measurement and always exits 0")
    args = parser.parse_args(argv)
    enforce = args.mode == "enforce"
    try:
        if enforce and (args.studio_dir is None or args.studio_basis_dir is None):
            raise MeasurementError("enforce mode needs both --studio-dir (the pinned revision) and "
                                   "--studio-basis-dir (the revision the record was measured at); "
                                   "auditing one and assuming the other is how a false green is "
                                   "published")
        summary, findings, warnings = audit(
            args.zarc_dir, args.record or (args.zarc_dir / RECORD_REL),
            args.studio_dir, args.studio_basis_dir)
    except MeasurementError as error:
        print(f"MEASUREMENT FAILURE: {error}", file=sys.stderr)
        return EXIT_MEASUREMENT if enforce else EXIT_PASS
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    print(json.dumps(summary, indent=2, sort_keys=True))
    if findings:
        for finding in findings:
            print(f"FINDING: {finding}", file=sys.stderr)
        print(f"edition6 studio parity: {len(findings)} finding(s) over {summary['rows']} row(s)",
              file=sys.stderr)
        return EXIT_FINDING if enforce else EXIT_PASS
    print(f"edition6 studio parity: {summary['rows']}/{summary['rows']} row(s) reproduce "
          "exactly as recorded")
    return EXIT_PASS


if __name__ == "__main__":
    sys.exit(main())
