"""Optional upstream CPU inference for the declared linear fixture only."""
import math
from .virtual_mobility import evaluate_model


def evaluate_cpu(model, samples):
    reference = evaluate_model(model, samples)
    import torch
    if str(torch.__version__) != "2.10.0+cpu":
        raise ValueError("unsupported PyTorch runtime version")
    with torch.inference_mode():
        weights = torch.tensor([model["weights"]], dtype=torch.float64, device="cpu")
        bias = torch.tensor([model["bias"]], dtype=torch.float64, device="cpu")
        inputs = torch.tensor([sample["input"] for sample in samples], dtype=torch.float64, device="cpu")
        predictions = torch.nn.functional.linear(inputs, weights, bias).flatten().tolist()
    expected = [math.fsum(w * v for w, v in zip(model["weights"], sample["input"])) + model["bias"]
                for sample in samples]
    match = all(math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-2) for a, b in zip(predictions, expected))
    return {**reference, "runtime": "PyTorch", "runtime_version": str(torch.__version__),
            "device": "cpu", "predictions": predictions,
            "reference_comparison": "PASS" if match else "FAIL",
            "comparison_absolute_tolerance": 1e-2, "comparison_relative_tolerance": 1e-12,
            "runtime_mean_absolute_error": math.fsum(abs(p - s["expected"]) for p, s in zip(predictions, samples)) / len(samples)}
