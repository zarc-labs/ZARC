# SPDX-License-Identifier: Apache-2.0
"""Exact offline comparison on one admitted measurement document's clock."""
from copy import deepcopy
from fractions import Fraction

from .oaif_measurement_document import admit_measurement_document
from .oaif_native import ContractValueError, rational_value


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


def _mapping_fields(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        _fail("SERIES_MAPPING")
    return value


def _mapping_ratio(value, positive=False):
    try:
        result = rational_value(value)
    except ContractValueError:
        _fail("SERIES_MAPPING")
    if positive and result <= 0:
        _fail("SERIES_MAPPING")
    return result


def _declared_context(document, selection):
    selection = _mapping_fields(selection, ("quantity", "referenceFrame", "clock"))
    quantity_id, frame_id, clock_id = (selection["quantity"], selection["referenceFrame"],
                                       selection["clock"])
    if not isinstance(quantity_id, str) or not isinstance(clock_id, str):
        _fail("SERIES_MAPPING")
    if frame_id is not None and not isinstance(frame_id, str):
        _fail("SERIES_MAPPING")
    quantities = {row["id"]: row for row in document["semanticLibrary"]["quantities"]}
    frames = {row["id"]: row for row in document["semanticLibrary"]["frames"]}
    clocks = {row["id"]: row for row in document["timing"]["clocks"]}
    if quantity_id not in quantities or clock_id not in clocks or (frame_id is not None and frame_id not in frames):
        _fail("SERIES_MAPPING")
    return quantities[quantity_id], frames.get(frame_id), clocks[clock_id]


def _mapped_series(document, ids, selection, clock, time_scale, time_offset, value_scale, value_offset):
    measurements = {row["id"]: row for row in document["measurements"]}
    observations = {row["id"]: row for row in document["timing"]["observations"]}
    tick_ns = _fraction(clock["tickNs"])
    result = {}
    for identifier in ids:
        if not isinstance(identifier, str) or identifier not in measurements:
            _fail("SERIES_SELECTION")
        item = measurements[identifier]
        observation = observations[item["observation"]]
        if (item["quantity"], item["referenceFrame"], observation["clock"]) != (
                selection["quantity"], selection["referenceFrame"], selection["clock"]):
            _fail("SERIES_CONTEXT")
        local_time = int(observation["ticks"]) * tick_ns
        mapped_time = local_time * time_scale + time_offset
        if mapped_time in result:
            _fail("SERIES_DUPLICATE_TICK")
        sample = _sample(item, observation)
        sample.update(localTicks=observation["ticks"], localTimeNs=_wire(local_time),
                      comparisonTimingUncertaintyNs=_wire(
                          int(observation["uncertaintyNs"]) * time_scale))
        if sample["state"] == "PRESENT":
            sample["comparisonValue"] = _wire(_fraction(sample["canonicalValue"]) * value_scale + value_offset)
            sample["comparisonUncertainty"] = _wire(_fraction(sample["canonicalUncertainty"]) * value_scale)
        result[mapped_time] = sample
    return result


def compare_cross_document_series(reference_document, candidate_document,
                                  reference_ids, candidate_ids, mapping, schemas):
    """Compare two admitted offline measurement documents using an explicit map.

    The caller declares the corresponding quantity, frame and clock per
    document, and positive affine time/value scales plus signed offsets from
    the candidate to the reference axis. Mapping rationals use the signed
    OAIF rational input domain. Quantities must have equal dimensions; frames
    must both be absent or both be root declarations with identical axis order.
    A declared mapping is an offline comparison assumption, not OAIF clock
    correspondence, calibration, physical equivalence or acceptance evidence.
    Only exact nominal time matches are compared; no interpolation is inferred.
    """
    for document in (reference_document, candidate_document):
        outcome = admit_measurement_document(document, schemas)
        if outcome != "ADMIT":
            _fail(outcome)
    if not isinstance(reference_ids, list) or not isinstance(candidate_ids, list):
        _fail("SERIES_SELECTION")
    if not reference_ids and not candidate_ids:
        _fail("SERIES_EMPTY")
    mapping = _mapping_fields(mapping, ("reference", "candidate",
                                       "candidateToReferenceTime", "candidateToReferenceValue"))
    rq, rf, rc = _declared_context(reference_document, mapping["reference"])
    cq, cf, cc = _declared_context(candidate_document, mapping["candidate"])
    if rq["dimension"] != cq["dimension"] or (rf is None) != (cf is None):
        _fail("SERIES_CONTEXT")
    if rf is not None and ("parent" in rf or "parent" in cf or rf["axes"] != cf["axes"]):
        _fail("SERIES_CONTEXT")
    time = _mapping_fields(mapping["candidateToReferenceTime"], ("scale", "offsetNs"))
    value = _mapping_fields(mapping["candidateToReferenceValue"], ("scale", "offset"))
    time_scale, time_offset = _mapping_ratio(time["scale"], True), _mapping_ratio(time["offsetNs"])
    value_scale, value_offset = _mapping_ratio(value["scale"], True), _mapping_ratio(value["offset"])
    reference = _mapped_series(reference_document, reference_ids, mapping["reference"],
                               rc, Fraction(1), Fraction(0), Fraction(1), Fraction(0))
    candidate = _mapped_series(candidate_document, candidate_ids, mapping["candidate"],
                               cc, time_scale, time_offset, value_scale, value_offset)
    counts = {"rows": 0, "compared": 0, "overlapping": 0, "disjoint": 0,
              "referenceAbsent": 0, "candidateAbsent": 0,
              "referenceUnavailable": 0, "candidateUnavailable": 0}
    rows = []
    for time_ns in sorted(reference.keys() | candidate.keys()):
        left = reference.get(time_ns, {"state": "ABSENT"})
        right = candidate.get(time_ns, {"state": "ABSENT"})
        row = {"timeNs": _wire(time_ns), "reference": left, "candidate": right,
               "delta": None, "combinedUncertainty": None, "intervalsOverlap": None}
        for prefix, sample in (("reference", left), ("candidate", right)):
            if sample["state"] != "PRESENT":
                counts[prefix + sample["state"].title()] += 1
        if left["state"] == right["state"] == "PRESENT":
            delta = _fraction(right["comparisonValue"]) - _fraction(left["comparisonValue"])
            combined = (_fraction(left["comparisonUncertainty"])
                        + _fraction(right["comparisonUncertainty"]))
            overlap = abs(delta) <= combined
            row.update(delta=_wire(delta), combinedUncertainty=_wire(combined),
                       intervalsOverlap=overlap)
            counts["compared"] += 1
            counts["overlapping" if overlap else "disjoint"] += 1
        rows.append(row)
    counts["rows"] = len(rows)
    return {"format": "zarc.cross-document-measurement-comparison/1",
            "alignment": "caller-declared-affine-nominal-time", "mapping": deepcopy(mapping),
            "referenceCanonicalUnit": rq["unit"], "candidateCanonicalUnit": cq["unit"],
            "rows": rows, "counts": counts}
