"""Reference-versus-quantized equivalence for the declared linear fixture."""
# SPDX-License-Identifier: Apache-2.0
import math

from .inference_input_quality import digest as valid_digest, identity, numeric
from .virtual_mobility import digest, evaluate_model

CONVERSION_SCHEMA = "zarc.model-quantization/1"
TOLERANCE_SCHEMA = "zarc.conversion-tolerance/1"
EQUIVALENCE_SCHEMA = "zarc.conversion-equivalence/1"
ACCELERATED_SCHEMA = "zarc.accelerated-comparison/1"
BIT_WIDTHS = (8, 16)
MAX_SAMPLES = 256
TASK_LEVEL_PROXY = "SIGN_AGREEMENT"


def _text(value):
    """A declared runtime label; versions carry '+' so an identifier regex does not fit."""
    return isinstance(value, str) and 0 < len(value) <= 80


def _predict(model, samples):
    weights = model["weights"]
    return [math.fsum(w * v for w, v in zip(weights, sample["input"])) + model["bias"]
            for sample in samples]


def _conversion(conversion, model):
    if not isinstance(conversion, dict) or set(conversion) != {
            "schema", "model_sha256", "bits", "scale", "zero_point", "conversion_record_sha256"}:
        raise ValueError("invalid quantization conversion fields")
    if (conversion["schema"] != CONVERSION_SCHEMA or not valid_digest(conversion["model_sha256"])
            or conversion["model_sha256"] != digest(model)
            or conversion["bits"] not in BIT_WIDTHS
            or not numeric(conversion["scale"]) or conversion["scale"] <= 0
            or type(conversion["zero_point"]) is not int
            or not valid_digest(conversion["conversion_record_sha256"])):
        raise ValueError("unsupported quantization allocation")
    return dict(conversion)


def _tolerance(tolerance):
    if not isinstance(tolerance, dict) or set(tolerance) != {
            "schema", "approval_ref", "max_mean_absolute_error", "max_absolute_error",
            "max_task_flip_rate"}:
        raise ValueError("invalid tolerance fields")
    if (tolerance["schema"] != TOLERANCE_SCHEMA or not identity(tolerance["approval_ref"])
            or not tolerance["approval_ref"].strip()
            or not numeric(tolerance["max_mean_absolute_error"])
            or tolerance["max_mean_absolute_error"] < 0
            or not numeric(tolerance["max_absolute_error"]) or tolerance["max_absolute_error"] < 0
            or not numeric(tolerance["max_task_flip_rate"])
            or not 0 <= tolerance["max_task_flip_rate"] <= 1):
        raise ValueError("unapproved or malformed tolerance allocation")
    return dict(tolerance)


def quantize_linear(model, conversion):
    """Affine integer conversion of the declared weights and bias; no executable model."""
    conversion = _conversion(conversion, model)
    limit = (1 << (conversion["bits"] - 1)) - 1
    scale, zero_point = conversion["scale"], conversion["zero_point"]

    def convert(value):
        return max(-limit - 1, min(limit, int(round(value / scale)) + zero_point))

    return {"version": model["version"], "bits": conversion["bits"], "scale": scale,
            "zero_point": zero_point, "weights": [convert(v) for v in model["weights"]],
            "bias": convert(model["bias"])}


def dequantize_linear(quantized):
    if not isinstance(quantized, dict) or set(quantized) != {
            "version", "bits", "scale", "zero_point", "weights", "bias"}:
        raise ValueError("invalid quantized fixture")
    scale, zero_point = quantized["scale"], quantized["zero_point"]
    if not numeric(scale) or scale <= 0 or quantized["bits"] not in BIT_WIDTHS:
        raise ValueError("invalid quantized allocation")
    return {"version": quantized["version"],
            "weights": [(q - zero_point) * scale for q in quantized["weights"]],
            "bias": (quantized["bias"] - zero_point) * scale}


def evaluate_conversion_equivalence(model, samples, *, conversion, tolerance, accelerated=None):
    """Compare reference and quantized outputs on one pinned sample set.

    The tolerance set is a caller-declared, approval-referenced allocation; outputs
    outside it are rejected rather than averaged away. No conversion is executed on a
    target, no accelerator is called here and no performance tradeoff is measured.
    """
    conversion = _conversion(conversion, model)
    tolerance = _tolerance(tolerance)
    reference = evaluate_model(model, samples)
    if reference["sample_count"] > MAX_SAMPLES:
        raise ValueError("pinned dataset outside the declared budget")
    quantized = dequantize_linear(quantize_linear(model, conversion))
    reference_predictions = _predict(model, samples)
    quantized_predictions = _predict(quantized, samples)
    absolute = [abs(a - b) for a, b in zip(reference_predictions, quantized_predictions)]
    mean_absolute_error = math.fsum(absolute) / len(absolute)
    max_absolute_error = max(absolute)
    flips = sum((a >= 0) != (b >= 0) for a, b in zip(reference_predictions, quantized_predictions))
    flip_rate = flips / len(absolute)
    tradeoff = mean_absolute_error - reference["mean_absolute_error"]
    accelerated_state = "NOT RUN"
    performance = "NOT MEASURED"
    accelerated_error = None
    if accelerated is not None:
        if not isinstance(accelerated, dict) or set(accelerated) != {
                "schema", "runtime", "runtime_version", "device", "predictions",
                "latency_ns", "peak_memory_bytes"}:
            raise ValueError("invalid accelerated comparison fields")
        if (accelerated["schema"] != ACCELERATED_SCHEMA or not _text(accelerated["runtime"])
                or not _text(accelerated["runtime_version"]) or not _text(accelerated["device"])
                or not isinstance(accelerated["predictions"], list)
                or len(accelerated["predictions"]) != reference["sample_count"]
                or not all(numeric(v) for v in accelerated["predictions"])
                or type(accelerated["latency_ns"]) is not int or accelerated["latency_ns"] < 0
                or type(accelerated["peak_memory_bytes"]) is not int
                or accelerated["peak_memory_bytes"] < 0):
            raise ValueError("unbound accelerated comparison")
        delta = [abs(a - b) for a, b in zip(reference_predictions, accelerated["predictions"])]
        accelerated_error = math.fsum(delta) / len(delta)
        accelerated_state = "REPORTED"
        performance = {"latency_ns": accelerated["latency_ns"],
                       "peak_memory_bytes": accelerated["peak_memory_bytes"],
                       "energy_per_inference": "NOT MEASURED"}
    within = (mean_absolute_error <= tolerance["max_mean_absolute_error"]
              and max_absolute_error <= tolerance["max_absolute_error"]
              and flip_rate <= tolerance["max_task_flip_rate"]
              and (accelerated_error is None
                   or accelerated_error <= tolerance["max_mean_absolute_error"]))
    return {"schema": EQUIVALENCE_SCHEMA, "model_sha256": reference["model_sha256"],
            "samples_sha256": reference["samples_sha256"], "sample_count": reference["sample_count"],
            "conversion": {k: conversion[k] for k in ("bits", "scale", "zero_point",
                                                       "conversion_record_sha256")},
            "tolerance": tolerance, "reference_mean_absolute_error": reference["mean_absolute_error"],
            "quantized_mean_absolute_error": mean_absolute_error,
            "max_absolute_error": max_absolute_error, "task_level_proxy": TASK_LEVEL_PROXY,
            "task_flip_rate": flip_rate, "accuracy_tradeoff_mean_absolute_error": tradeoff,
            "accelerated_comparison": accelerated_state,
            "accelerated_mean_absolute_error": accelerated_error, "performance_tradeoff": performance,
            "state": "WITHIN_TOLERANCE" if within else "OUTSIDE_TOLERANCE",
            "target_conversion": "NOT RUN", "independent_reproduction": "NOT RUN",
            "deployment_authority": False, "acceptance": "NOT RUN"}
