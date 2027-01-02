# SPDX-License-Identifier: Apache-2.0
"""Portable offline lab bundles and a fictional reference experiment.

No external platform is launched. The CSV envelope is ZARC-specific, not an
implementation of an automotive vendor's CSV dialect or ASAM MDF.
"""
from __future__ import annotations

import csv
from copy import deepcopy
from fractions import Fraction
from io import StringIO
from itertools import product

from .serialization import canonical_bytes, sha256_object
from .virtual_engineering_project import (
    PROJECT, EXPERIMENT, OAIF_EDITION, MAX_BYTES, ProjectError,
    _decode, _fields, _index, _refs, _require, _size,
    compare_experiments, provider_catalog, resolve_scenario, validate_experiment,
    validate_project,
)
from ..integration.oaif_native import rational_value
from ..integration.oaif_measurement_document import (
    create_measurement_document, export_measurement_document, import_measurement_document,
    convert_measurement_document_unit,
)

BUNDLE = "zarc.virtual-engineering-lab/1"
CSV_FORMAT = "zarc.measurement-table/1"


def _wire(value):
    value = Fraction(value)
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def compatibility_catalog():
    """List only artifact subsets this module actually consumes and produces."""
    return [{"format": "oaif.measurement-document/1", "version": OAIF_EDITION,
             "scope": "admitted measurement JSON", "status": "implemented", "semanticLoss": "none in admitted subset"},
            {"format": CSV_FORMAT, "version": "1", "scope": "ordered measurement records with JSON metadata",
             "status": "implemented", "semanticLoss": "none in admitted subset"},
            {"format": "zarc.flat-measurement-table/1", "version": "1", "scope": "rectangular measurement CSV plus separate OAIF metadata JSON",
             "status": "implemented", "semanticLoss": "none in admitted subset"},
            {"format": "MATLAB MAT", "version": "Level 5", "scope": "exact integer rational columns plus companion OAIF metadata; optional NumPy/SciPy",
             "status": "implemented-optional", "semanticLoss": "none in admitted subset; no Simulink model support"},
            {"format": "OpenLABEL", "version": "1.0.0", "scope": "static named integer rectangle annotations only",
             "status": "implemented", "semanticLoss": "none in admitted subset; unsupported constructs refused"},
            {"format": "OpenLABEL object data", "version": "1.0.0", "scope": "static rectangles and bounded named generic labels",
             "status": "implemented", "semanticLoss": "none in admitted subset; unsupported constructs refused"},
            {"format": "OpenDRIVE", "version": "1.8.1", "scope": "static straight-line planView fragments only; caller-declared source version",
             "status": "implemented", "semanticLoss": "numeric fields preserved; full road documents and spatial qualification excluded"},
            {"format": "ROS 2 .msg", "version": "legacy design 2021-02", "scope": "offline primitive field declaration inventory only",
             "status": "implemented", "semanticLoss": "field declarations preserved; comments and whitespace normalized; runtime compatibility excluded"},
            {"format": "Yocto IMAGE_MANIFEST", "version": "5.1", "scope": "offline package, architecture and version inventory; AGL source family caller-declared",
             "status": "implemented", "semanticLoss": "opaque package fields preserved; whitespace and row order normalized"},
            {"format": "Protobuf measurement artifact", "version": "ZARC file 1", "scope": "exact OAIF measurement document file; optional Protobuf library",
             "status": "implemented-optional", "semanticLoss": "none in admitted subset; no runtime binding"},
            {"format": "OpenSCENARIO", "version": "1.2.0", "scope": "empty catalogue and descriptive file header metadata only",
             "status": "implemented", "semanticLoss": "admitted metadata preserved; scenario behavior excluded"},
            *[{"format": name, "version": None, "scope": "not implemented by this lab adapter",
               "status": "not-qualified", "semanticLoss": "not assessed"}
              for name in ("ARXML", "VSS", "MDF", "FMI", "SSP", "Modelica", "Arrow", "Parquet", "Simulink")]]


def plan_parameter_sweep(project, scenario_id, axes):
    """Produce explicit authored parameter combinations, not execution requests."""
    resolved = resolve_scenario(project, scenario_id)
    defaults = {row["id"]: row for row in resolved["parameters"]}
    _require(type(axes) is dict and set(axes) <= defaults.keys(), "unknown parameter sweep axis")
    count = 1
    keys, values = [], []
    for key in sorted(axes):
        axis = axes[key]
        _require(type(axis) is list and bool(axis), "empty parameter sweep axis")
        count *= len(axis)
        _require(count <= 4096, "parameter sweep limit")
        normalized = [_wire(rational_value(value)) for value in axis]
        _require(len({rational_value(v) for v in normalized}) == len(normalized), "duplicate sweep value")
        keys.append(key)
        values.append(normalized)
    cases = []
    for i, combination in enumerate(product(*values)):
        choices = dict(zip(keys, combination))
        cases.append({"ordinal": i, "parameters": [{**row, "value": deepcopy(choices.get(row["id"], row["value"]))}
                                                    for row in defaults.values()], "outcome": "not-run"})
    return {"format": "zarc.parameter-sweep/1", "projectDigest": sha256_object(project),
            "scenario": scenario_id, "cases": cases}


def convert_experiment_unit(project, experiment, measurement_id, target_unit, schemas):
    """Return an exact unit-edited result without mutating its authored source."""
    parsed = validate_experiment(project, experiment, schemas)
    _require(parsed["outcome"] == "complete", "incomplete experiment")
    parsed["document"] = convert_measurement_document_unit(parsed["document"], measurement_id, target_unit, schemas)
    return validate_experiment(project, parsed, schemas)


def export_measurement_table(document, schemas):
    """Lossless CSV envelope: one metadata row, then ordered measurement objects."""
    doc = import_measurement_document(export_measurement_document(document, schemas), schemas)
    rows = doc.pop("measurements")
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([CSV_FORMAT, "ordinal", "json"])
    def payload(value):
        text = canonical_bytes(value).decode("utf-8")
        _require(len(text) <= csv.field_size_limit(), "measurement table field limit")
        return text

    writer.writerow(["metadata", "0", payload(doc)])
    for i, row in enumerate(rows):
        writer.writerow(["measurement", str(i), payload(row)])
    data = output.getvalue().encode("utf-8")
    _require(len(data) <= MAX_BYTES, "measurement table too large")
    return data


def import_measurement_table(data, schemas):
    _require(type(data) is bytes and len(data) <= MAX_BYTES, "measurement table bytes")
    try:
        reader = csv.reader(StringIO(data.decode("utf-8"), newline=""), strict=True)
        _require(next(reader, None) == [CSV_FORMAT, "ordinal", "json"], "unsupported table version")
        row = next(reader, None)
        _require(row is not None and len(row) == 3 and row[:2] == ["metadata", "0"], "metadata row")
        doc = _decode(row[2].encode("utf-8"))
        _fields(doc, "format semanticLibrary timing", "measurement metadata")
        measurements = []
        for i, row in enumerate(reader):
            _require(len(row) == 3 and row[:2] == ["measurement", str(i)], "measurement row order")
            _require(i < 4096, "too many measurements")
            measurements.append(_decode(row[2].encode("utf-8")))
        doc["measurements"] = measurements
        return import_measurement_document(canonical_bytes(doc), schemas)
    except (csv.Error, UnicodeError) as exc:
        raise ProjectError("invalid measurement table") from exc


def _experiments(project, experiments, schemas):
    records = _index(experiments, "experiments")
    return {k: validate_experiment(project, v, schemas) for k, v in records.items()}


def summarize_experiments(project, experiments, schemas):
    records = _experiments(project, experiments, schemas)
    counts = dict.fromkeys(("complete", "failed", "not-run"), 0)
    rows = []
    for record in records.values():
        counts[record["outcome"]] += 1
        rows.append({"id": record["id"], "digest": sha256_object(record), "mode": record["mode"],
                     "scenario": record["scenario"], "component": record["component"],
                     "outcome": record["outcome"], "reason": record["reason"],
                     "selectedMeasurements": len(record["selection"]),
                     "evidence": "imported declaration" if record["mode"].startswith("reported-") else record["mode"]})
    return {"counts": counts, "experiments": rows, "externalQualification": "NOT RUN"}


def create_lab_bundle(project, experiments, comparisons, schemas):
    """Compute reports from admitted inputs; reports are not caller-supplied verdicts."""
    project = validate_project(project)
    records = _experiments(project, experiments, schemas)
    requests = _index(comparisons, "comparisons")
    results = []
    for request in requests.values():
        _fields(request, "id reference candidate mapping", "comparison request")
        _refs([request["reference"], request["candidate"]], records, "comparison participants")
        results.append({"id": request["id"], "result": compare_experiments(
            project, records[request["reference"]], records[request["candidate"]], request["mapping"], schemas)})
    bundle = {"format": BUNDLE, "oaifEdition": OAIF_EDITION, "project": project,
              "projectDigest": sha256_object(project), "experiments": list(records.values()),
              "comparisonRequests": deepcopy(comparisons), "comparisons": results,
              "providers": provider_catalog(project), "compatibility": compatibility_catalog(),
              "summary": summarize_experiments(project, list(records.values()), schemas),
              "physicalQualification": "NOT RUN"}
    _size(bundle)
    return bundle


def export_lab_bundle(bundle, schemas):
    data = canonical_bytes(bundle)
    import_lab_bundle(data, schemas)
    return data


def import_lab_bundle(data, schemas):
    record = _decode(data)
    _fields(record, "format oaifEdition project projectDigest experiments comparisonRequests comparisons providers compatibility summary physicalQualification", "lab bundle")
    _require(record["format"] == BUNDLE and record["oaifEdition"] == OAIF_EDITION, "unsupported bundle version")
    expected = create_lab_bundle(record["project"], record["experiments"], record["comparisonRequests"], schemas)
    _require(canonical_bytes(record) == canonical_bytes(expected), "bundle derived content disagrees with inputs")
    return expected


def reference_lab(source_revision, schemas):
    """Generate a reproducible fictional specimen experiment, not platform execution."""
    technologies = ("AAOS", "Linux", "Zephyr", "QEMU", "Renode", "FMI", "AUTOSAR", "ASAM")
    project = {"format": PROJECT, "oaifEdition": OAIF_EDITION, "id": "ReferenceSDVLab",
               "name": "Hardware-free virtual SDV engineering", "sourceRevision": source_revision,
               "providers": [{"id": p, "technology": p, "version": "not-qualified",
                              "artifactFormats": [], "fidelity": "descriptive",
                              "timingSemantics": "not measured", "limitations": ["No native execution observed"]}
                             for p in technologies] + [{"id": "ReferenceModel", "technology": "custom",
                               "version": "1", "artifactFormats": ["oaif.measurement-document/1"],
                               "fidelity": "mathematical", "timingSemantics": "logical sample index",
                               "limitations": ["Fictional specimen, no physical timing"]}],
               "components": [{"id": p + "View", "name": p + " architecture view", "version": "illustrative", "provider": p}
                              for p in technologies] + [{"id": p, "name": p, "version": "1", "provider": "ReferenceModel"}
                                                         for p in ("Baseline", "Variant")],
               "relationships": [{"id": "Compare", "source": "Baseline", "target": "Variant", "description": "Compare fictional specimen lengths"}],
               "parameters": [{"id": "initial", "unit": "metre", "default": _wire(1)},
                              {"id": "increment", "unit": "metre", "default": _wire(Fraction(1, 2))}],
               "variants": [{"id": "Default", "components": ["Baseline", "Variant"] + [p + "View" for p in technologies], "overrides": {}}],
               "scenarios": [{"id": "Specimen", "name": "Fictional specimen", "variant": "Default",
                              "description": "Three mathematical length samples", "seed": 0}]}
    params = {p["id"]: rational_value(p["value"]) for p in resolve_scenario(project, "Specimen")["parameters"]}
    dim = [1, 0, 0, 0, 0, 0, 0]
    library = {"format": "oaif.semantic-library/1", "library": "org.example.referenceLab", "version": "1.0.0",
               "units": [{"id": "metre", "symbol": "m", "dimension": dim, "scale": _wire(1), "offset": _wire(0)},
                         {"id": "centimetre", "symbol": "cm", "dimension": dim, "scale": _wire(Fraction(1, 100)), "offset": _wire(0)}],
               "quantities": [{"id": "Length", "meaning": "Fictional specimen length", "dimension": dim, "unit": "metre"}], "frames": [], "types": []}
    timing = {"format": "oaif.timing-domains/1", "id": "org.example.referenceLabTime", "version": "1.0.0",
              "clocks": [{"id": "Logical", "kind": "logical", "epoch": "sampleStart", "tickNs": _wire(1)}],
              "observations": [{"id": f"T{i}", "clock": "Logical", "ticks": str(i), "uncertaintyNs": "0"} for i in range(3)], "budgets": []}
    experiments = []
    for component, bias, scale, unit in (("Baseline", Fraction(0), 1, "metre"),
                                         ("Variant", Fraction(1, 10), 100, "centimetre")):
        rows = [{"id": f"M{i}", "quantity": "Length", "unit": unit, "referenceFrame": None,
                 "observation": f"T{i}", "quality": "estimated", "source": "Fictional mathematical specimen",
                 "value": _wire((params["initial"] + i * params["increment"] + bias) * scale),
                 "absoluteUncertainty": _wire(Fraction(1, 20) * scale)} for i in range(3)]
        experiments.append({"format": EXPERIMENT, "oaifEdition": OAIF_EDITION, "id": component,
                            "projectDigest": sha256_object(project), "scenario": "Specimen", "component": component,
                            "mode": "modeled", "tool": "ZARC reference lab", "toolVersion": "1", "outcome": "complete",
                            "reason": None, "document": create_measurement_document(library, timing, rows, schemas),
                            "selection": [r["id"] for r in rows]})
    for platform in technologies:
        experiments.append({"format": EXPERIMENT, "oaifEdition": OAIF_EDITION, "id": platform + "Evidence",
                            "projectDigest": sha256_object(project), "scenario": "Specimen", "component": platform + "View",
                            "mode": "replayed", "tool": platform, "toolVersion": "not assessed", "outcome": "not-run",
                            "reason": "No native provider observation available", "document": None, "selection": []})
    context = {"quantity": "Length", "referenceFrame": None, "clock": "Logical"}
    mapping = {"reference": context, "candidate": deepcopy(context),
               "candidateToReferenceTime": {"scale": _wire(1), "offsetNs": _wire(0)},
               "candidateToReferenceValue": {"scale": _wire(1), "offset": _wire(0)}}
    return create_lab_bundle(project, experiments,
                             [{"id": "Comparison", "reference": "Baseline", "candidate": "Variant", "mapping": mapping}], schemas)
