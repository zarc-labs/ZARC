# SPDX-License-Identifier: Apache-2.0
"""Emit the virtual-lab claim map and the scenario parameter snapshots as one JSON report.

This is the consumer for the two reader modules in `engineering.simulation`:
:func:`engineering.simulation.virtual_lab_surface.surface_record` (what each virtual-lab surface is
allowed to mean) and :func:`engineering.simulation.scenario_snapshot.parameter_snapshot` /
`compare_runs` (whether two runs may be called the same scenario at all). Neither module is a library
another module imports for its own sake; this script is the thing that calls them, so the claim map is
reachable from a command rather than only from a test.

What it does:

* default — print the unified surface record;
* ``--snapshot SCN-XXX-NNN`` — print the full input-parameter digest for one committed scenario, and
  with ``--snapshot-document`` the printable form;
* ``--compare BEFORE.json AFTER.json`` — diff two run records produced by
  `scenario_snapshot.run_record_template`, refusing an unbound ``executed`` claim on the way out;
* ``--draft DRAFT.json`` — validate a draft scenario against the committed schema vocabulary without
  writing it anywhere;
* ``--out PATH`` — write the emitted document, and only outside the tracked evidence directories.

What it never does: run a scenario, start a provider or emulator, touch a build, or turn a report into
an execution claim. The four status axes are printed separately and stay ``NOT RUN`` here because no
run happened; the report's own *operation* axis is the only one this command can legitimately fill.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from engineering.simulation import scenario_snapshot as snap
from engineering.simulation import virtual_lab_surface as surface

ROOT = Path(__file__).resolve().parents[2]

#: Paths whose contents are committed records. A report must not overwrite a source it reads, so an
#: ``--out`` landing inside any of these is refused rather than politely allowed.
PROTECTED_PREFIXES = ("simulation/", "docs/", "src/", "tests/", "requirements/", ".github/")


def axes(operation):
    """The four status axes, kept apart on purpose.

    `operations` describes this command; the other three describe the lab and are NOT RUN because no
    lab run happened. Filling them from the report's own success is the exact conflation the mandate
    forbids, so they are printed as constants here.
    """
    return {"operations": operation, "terminal_result": "NOT RUN",
            "provider_health": "NOT RUN", "frontend_display_state": "NOT RENDERED"}


def guarded(operation, document):
    """Attach the axis block, then run the hardware guard over the whole outgoing record."""
    record = dict(document)
    record["axes"] = axes(operation)
    record["scope"] = ("virtual lab description only; no emulator, target, HIL, physical ECU or "
                       "production vehicle was involved in producing it")
    record["acceptance"] = "NOT RUN"
    record["product_acceptance"] = "NOT RUN"
    surface.refuse_hardware_claim(record)
    return record


def read_json(path, label):
    if not path.is_file() or path.is_symlink():
        raise surface.SurfaceRefusal("a committed " + label + " file is required: " + str(path))
    raw = path.read_bytes()
    if not 0 < len(raw) <= surface.MAX_FILE_BYTES:
        raise surface.SurfaceRefusal(label + " file is not size-bounded: " + str(path))
    return json.loads(raw.decode("utf-8"))


def build(options):
    """Return the document this invocation should emit, or refuse with a fixed reason."""
    if options.compare is not None:
        if len(options.compare) != 2:
            raise surface.SurfaceRefusal("--compare needs exactly two run records")
        before = read_json(options.compare[0], "run record")
        after = read_json(options.compare[1], "run record")
        return guarded("COMPARED", snap.compare_runs(ROOT, before, after))
    if options.draft is not None:
        draft = read_json(options.draft, "scenario draft")
        return guarded("DRAFT_VALIDATED", snap.merge_draft(ROOT, draft))
    if options.scenario is not None:
        snapshot = snap.parameter_snapshot(ROOT, options.scenario)
        if options.snapshot_document:
            return guarded("SNAPSHOT_DOCUMENTED", {
                "scenario_id": snapshot["scenario_id"],
                "scenario_file": snapshot["scenario_file"],
                "snapshot": snap.snapshot_document(snapshot),
                "run_state": snapshot["run_state"], "claim_class": snapshot["claim_class"],
                "acceptance": "NOT RUN"})
        return guarded("SNAPSHOT_READ", snapshot)
    record = surface.surface_record(ROOT)
    if options.claim_class is not None:
        record["claim_class_rows"] = surface.claim_class_evidence(record, options.claim_class)
    return guarded("RECORD_EMITTED", record)


def out_path_refusal(path):
    relative = path.resolve().relative_to(ROOT).as_posix() if _inside(path) else None
    if relative is None:
        return "an output path outside this repository is refused: " + str(path)
    if any(relative.startswith(prefix) for prefix in PROTECTED_PREFIXES):
        return ("an output path inside a tracked source directory is refused: " + relative
                + " -- this report is derived, and a derived file may not overwrite a source it reads")
    return None


def _inside(path):
    try:
        path.resolve().relative_to(ROOT)
    except ValueError:
        return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenario", "--snapshot", dest="scenario",
                        help="committed scenario id to parameter-snapshot")
    parser.add_argument("--snapshot-document", action="store_true",
                        help="with --scenario, emit the digest form rather than the whole snapshot")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("BEFORE", "AFTER"),
                        help="two run records to diff")
    parser.add_argument("--draft", type=Path, help="a draft scenario file to validate unpersisted")
    parser.add_argument("--claim-class", choices=list(surface.CLAIM_CLASSES),
                        help="with the default record, also list the rows carrying this class")
    parser.add_argument("--out", type=Path, help="write the report here instead of stdout")
    options = parser.parse_args(argv)
    try:
        document = build(options)
        text = json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True)
        if options.out is not None:
            refusal = out_path_refusal(options.out)
            if refusal is not None:
                raise surface.SurfaceRefusal(refusal)
            options.out.parent.mkdir(parents=True, exist_ok=True)
            with options.out.open("x", encoding="utf-8") as handle:
                handle.write(text + "\n")
    except snap.refusal_kinds() as error:
        # A refusal is the result. It is never converted into an empty success document.
        print("virtual lab report refused: " + str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError) as error:
        print("virtual lab report failed: " + str(error), file=sys.stderr)
        return 3
    if options.out is None:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
