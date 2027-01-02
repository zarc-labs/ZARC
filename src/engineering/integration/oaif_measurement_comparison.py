# SPDX-License-Identifier: Apache-2.0
"""Exact offline comparison on one admitted measurement document's clock."""
from copy import deepcopy
from fractions import Fraction

from .oaif_measurement_document import admit_measurement_document
from .oaif_native import ContractValueError


def _fail(code):
    raise ContractValueError(code, "Measurement series comparison refused")


def _fraction(value):
    return Fraction(int(value["numerator"]), int(value["denominator"]))


def _wire(value):
    return {"numerator": str(value.numerator), "denominator": str(value.denominator)}


def _sample(item, observation):
    sample = {"measurementId": item["id"], "quality": item["quality"],
              "source": item["source"], "observation": observation["id"],
              "timingUncertaintyNs": observation["uncertaintyNs"]}
    if item["quality"] == "unavailable":
        sample.update(state="UNAVAILABLE", unavailableReason=item["unavailableReason"])
    else:
        sample.update(state="PRESENT", canonicalValue=deepcopy(item["canonicalValue"]),
                      canonicalUncertainty=deepcopy(item["canonicalUncertainty"]))
    return sample


def compare_measurement_series(document, reference_ids, candidate_ids, schemas):
    """Align selected samples at exact nominal ticks within one admitted document.

    Both series must refer to the same quantity identity, reference frame and
    local clock. No cross-document clock equivalence or interpolation is
    inferred. The candidate-minus-reference delta and sum of absolute
    uncertainties are exact, potentially wider than OAIF wire rational bounds.
    Interval overlap is descriptive, not a statistical, acceptance or physical
    qualification decision. Timing uncertainty is reported separately.
    """
    outcome = admit_measurement_document(document, schemas)
    if outcome != "ADMIT":
        _fail(outcome)
    if not isinstance(reference_ids, list) or not isinstance(candidate_ids, list):
        _fail("SERIES_SELECTION")
    if not reference_ids and not candidate_ids:
        _fail("SERIES_EMPTY")
    measurements = {row["id"]: row for row in document["measurements"]}
    observations = {row["id"]: row for row in document["timing"]["observations"]}
    clocks = {row["id"]: row for row in document["timing"]["clocks"]}
    quantities = {row["id"]: row for row in document["semanticLibrary"]["quantities"]}
    context = None

    def select(ids):
        nonlocal context
        series = {}
        for identifier in ids:
            if not isinstance(identifier, str) or identifier not in measurements:
                _fail("SERIES_SELECTION")
            item = measurements[identifier]
            observation = observations[item["observation"]]
            selected = (item["quantity"], item["referenceFrame"], observation["clock"])
            if context is None:
                context = selected
            elif context != selected:
                _fail("SERIES_CONTEXT")
            tick = int(observation["ticks"])
            if tick in series:
                _fail("SERIES_DUPLICATE_TICK")
            series[tick] = _sample(item, observation)
        return series

    reference, candidate = select(reference_ids), select(candidate_ids)
    quantity, frame, clock = context
    scale = _fraction(clocks[clock]["tickNs"])
    counts = {"rows": 0, "compared": 0, "overlapping": 0, "disjoint": 0,
              "referenceAbsent": 0, "candidateAbsent": 0,
              "referenceUnavailable": 0, "candidateUnavailable": 0}
    rows = []
    for tick in sorted(reference.keys() | candidate.keys()):
        left = reference.get(tick, {"state": "ABSENT"})
        right = candidate.get(tick, {"state": "ABSENT"})
        row = {"ticks": str(tick), "timeNs": _wire(tick * scale),
               "reference": left, "candidate": right, "delta": None,
               "combinedUncertainty": None, "intervalsOverlap": None}
        for prefix, sample in (("reference", left), ("candidate", right)):
            if sample["state"] != "PRESENT":
                counts[prefix + sample["state"].title()] += 1
        if left["state"] == right["state"] == "PRESENT":
            delta = _fraction(right["canonicalValue"]) - _fraction(left["canonicalValue"])
            combined = (_fraction(left["canonicalUncertainty"])
                        + _fraction(right["canonicalUncertainty"]))
            overlap = abs(delta) <= combined
            row.update(delta=_wire(delta), combinedUncertainty=_wire(combined),
                       intervalsOverlap=overlap)
            counts["compared"] += 1
            counts["overlapping" if overlap else "disjoint"] += 1
        rows.append(row)
    counts["rows"] = len(rows)
    return {"format": "zarc.measurement-comparison/1",
            "alignment": "same-document-nominal-ticks", "quantity": quantity,
            "canonicalUnit": quantities[quantity]["unit"], "referenceFrame": frame,
            "clock": clock, "rows": rows, "counts": counts}
