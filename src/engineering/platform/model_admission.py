"""Admission of a selected non-executable model fixture."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import validate_exact_fields, is_valid_identifier
from engineering.services.deployment import valid_digest
from .virtual_mobility import evaluate_model, digest


def admit_model(model, manifest, *, expected_manifest_sha256, runtime, preprocessing):
    validate_exact_fields(manifest, ("schema", "model_id", "artifact_sha256", "version",
                                    "inputs", "outputs", "preprocessing", "precision",
                                    "runtime", "operations", "provenance"))
    if (not valid_digest(expected_manifest_sha256)
            or sha256_object(manifest) != expected_manifest_sha256
            or manifest["schema"] != "zarc.model-admission/1"
            or not is_valid_identifier(manifest["model_id"])
            or not is_valid_identifier(manifest["version"])):
        raise ValueError("model manifest identity refused")
    if not isinstance(model, dict) or set(model) != {"version", "weights", "bias"}:
        raise ValueError("unsupported model structure")
    if (manifest["version"] != model["version"]
            or manifest["artifact_sha256"] != digest(model)):
        raise ValueError("model artifact mismatch")
    if (manifest["operations"] != ["linear"] or manifest["precision"] != "float64"
            or manifest["runtime"] != runtime or runtime not in ("reference/1", "PyTorch/2.13.0+cpu")
            or manifest["preprocessing"] != preprocessing
            or preprocessing != "identity-1"):
        raise ValueError("unsupported operation, precision, runtime or preprocessing")
    weights = model["weights"]
    if not isinstance(weights, list) or not 1 <= len(weights) <= 64:
        raise ValueError("unsupported input width")
    # JSON booleans and floating-point values must not alias integer dimensions.
    expected_inputs = [{"name": "input", "shape": [len(weights)], "dtype": "float64"}]
    expected_outputs = [{"name": "output", "shape": [1], "dtype": "float64"}]
    if (sha256_object(manifest["inputs"]) != sha256_object(expected_inputs)
            or sha256_object(manifest["outputs"]) != sha256_object(expected_outputs)):
        raise ValueError("model schema mismatch")
    p = manifest["provenance"]
    validate_exact_fields(p, ("producer", "source_sha256", "training_record_sha256", "license"))
    if (not is_valid_identifier(p["producer"]) or not is_valid_identifier(p["license"])
            or not all(valid_digest(p[k]) for k in ("source_sha256", "training_record_sha256"))):
        raise ValueError("incomplete provenance")
    # Reuse the bounded reference evaluator to reject malformed parameters.
    evaluate_model(model, [{"input": [0] * len(weights), "expected": 0}])
    return {"model_id": manifest["model_id"], "artifact_sha256": manifest["artifact_sha256"],
            "manifest_sha256": expected_manifest_sha256, "runtime": runtime,
            "preprocessing": preprocessing, "precision": manifest["precision"],
            "inputs": deepcopy(manifest["inputs"]), "outputs": deepcopy(manifest["outputs"]),
            "provenance": dict(p), "admission": "MATCHED_DECLARED_CONTRACT",
            "deployment_authority": False, "acceptance": "NOT RUN"}


def evaluate_admitted_model(model, manifest, samples, **policy):
    # Evaluate a private snapshot of the exact admitted objects.
    model, manifest, samples = deepcopy((model, manifest, samples))
    admission = admit_model(model, manifest, **policy)
    if admission["runtime"] == "reference/1":
        result = evaluate_model(model, samples)
    else:
        from .inference_runtime import evaluate_cpu
        result = evaluate_cpu(model, samples)
    if result["model_sha256"] != admission["artifact_sha256"]:
        raise ValueError("evaluated artifact differs from admission")
    return {"admission": admission, "evaluation": result}
