"""Optional upstream inference for the declared linear fixture only."""
# SPDX-License-Identifier: Apache-2.0
import math
from .virtual_mobility import evaluate_model


def evaluate_torch(model, samples, *, device, expected_version):
    import torch
    if str(torch.__version__) != expected_version:
        raise ValueError("unsupported PyTorch runtime version")
    if device not in ("cpu", "cuda:0"):
        raise ValueError("unsupported execution device")
    if device == "cuda:0":
        if not torch.cuda.is_available() or torch.cuda.device_count() < 1:
            raise ValueError("CUDA provider unavailable; no CPU fallback")
        if not torch.version.cuda or expected_version.rsplit("+cu", 1)[-1] != torch.version.cuda.replace(".", ""):
            raise ValueError("CUDA build identity mismatch")
    reference = evaluate_model(model, samples)
    with torch.inference_mode():
        weights = torch.tensor([model["weights"]], dtype=torch.float64, device=device)
        bias = torch.tensor([model["bias"]], dtype=torch.float64, device=device)
        inputs = torch.tensor([sample["input"] for sample in samples], dtype=torch.float64, device=device)
        output = torch.nn.functional.linear(inputs, weights, bias).flatten()
        if output.device.type != device.split(":")[0] or output.dtype != torch.float64:
            raise ValueError("execution device or precision mismatch")
        if device == "cuda:0":
            torch.cuda.synchronize(device=0)
        predictions = output.cpu().tolist()
    expected = [math.fsum(w * v for w, v in zip(model["weights"], sample["input"])) + model["bias"]
                for sample in samples]
    match = (len(predictions) == len(expected) and all(math.isfinite(a) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-2)
                    for a, b in zip(predictions, expected)))
    report = {**reference, "runtime": "PyTorch", "runtime_version": str(torch.__version__),
              "device": device, "predictions": predictions,
              "reference_comparison": "PASS" if match else "FAIL",
              "comparison_absolute_tolerance": 1e-2, "comparison_relative_tolerance": 1e-12,
              "runtime_mean_absolute_error": math.fsum(abs(p - s["expected"]) for p, s in zip(predictions, samples)) / len(samples)}
    if device == "cuda:0":
        properties = torch.cuda.get_device_properties(0)
        report.update(cuda_version=torch.version.cuda, device_name=properties.name,
                      device_compute_capability=[properties.major, properties.minor],
                      device_total_memory_bytes=properties.total_memory)
    return report


def evaluate_cpu(model, samples):
    return evaluate_torch(model, samples, device="cpu", expected_version="2.13.0+cpu")


def evaluate_cuda(model, samples, expected_version):
    return evaluate_torch(model, samples, device="cuda:0", expected_version=expected_version)
