"""Bounded virtual mobility and inference fixtures; no vehicle or radio access."""
import hashlib
import json
import math


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("integer outside allocated range")
    return value


class ChargingFixture:
    """Integer watt-second energy accounting; no wire protocol or power control."""

    def __init__(self, capacity_ws, initial_ws, limit_w):
        self.capacity_ws = integer(capacity_ws, 1, 10**12)
        self.energy_ws = integer(initial_ws, 0, capacity_ws)
        self.limit_w = integer(limit_w, 1, 10**6)
        self.state = "disconnected"
        self.elapsed_s = 0

    def connect(self):
        if self.state != "disconnected":
            raise ValueError("invalid charging state")
        self.state = "connected"

    def start(self):
        if self.state != "connected" or self.energy_ws == self.capacity_ws:
            raise ValueError("charging unavailable")
        self.state = "charging"

    def step(self, power_w, duration_s):
        if self.state != "charging":
            raise ValueError("charging unavailable")
        integer(power_w, 0, self.limit_w)
        integer(duration_s, 1, 3600)
        integer(self.elapsed_s + duration_s, 0, 10**9)
        self.elapsed_s += duration_s
        self.energy_ws = min(self.capacity_ws, self.energy_ws + power_w * duration_s)
        if self.energy_ws == self.capacity_ws:
            self.state = "connected"
        return self.observe()

    def disconnect(self):
        self.state = "disconnected"

    def observe(self):
        return {"energy_ws": self.energy_ws, "capacity_ws": self.capacity_ws,
                "elapsed_s": self.elapsed_s, "state": self.state,
                "scope": "virtual energy model", "protocol_conformance": "NOT RUN"}


def mobility_observation(record):
    """Normalize private fixture observations without granting access or routing."""
    if not isinstance(record, dict) or set(record) != {
        "time_ms", "latitude_e7", "longitude_e7", "accuracy_mm", "medium", "available"
    }:
        raise ValueError("invalid observation fields")
    integer(record["time_ms"], 0, 2**63 - 1)
    if record["medium"] not in ("BLE", "UWB", "NFC", "Wi-Fi", "GNSS", "V2X", "cellular"):
        raise ValueError("unsupported observation medium")
    if type(record["available"]) is not bool:
        raise ValueError("invalid availability")
    if record["available"]:
        integer(record["latitude_e7"], -900000000, 900000000)
        integer(record["longitude_e7"], -1800000000, 1800000000)
        integer(record["accuracy_mm"], 1, 10**9)
    elif any(record[key] is not None for key in ("latitude_e7", "longitude_e7", "accuracy_mm")):
        raise ValueError("unavailable observation must not carry a position")
    return {"observation": dict(record), "sha256": digest(record), "scope": "synthetic observation",
            "access_authority": False, "radio_verification": "NOT RUN"}


def evaluate_model(model, samples):
    """Evaluate a declarative linear fixture without loading executable models."""
    if not isinstance(model, dict) or set(model) != {"version", "weights", "bias"}:
        raise ValueError("unsupported model structure")
    if not isinstance(model["version"], str) or not 1 <= len(model["version"]) <= 64:
        raise ValueError("invalid model version")
    weights = model["weights"]
    if not isinstance(weights, list) or not 1 <= len(weights) <= 64:
        raise ValueError("invalid model width")
    if not isinstance(samples, list) or not 1 <= len(samples) <= 256:
        raise ValueError("invalid evaluation size")

    def number(value):
        if type(value) not in (int, float) or not -10**6 <= value <= 10**6 or not math.isfinite(value):
            raise ValueError("invalid numeric input")
        return value

    weights = [number(value) for value in weights]
    bias = number(model["bias"])
    errors = []
    for sample in samples:
        if not isinstance(sample, dict) or set(sample) != {"input", "expected"}:
            raise ValueError("invalid evaluation sample")
        values = sample["input"]
        if not isinstance(values, list) or len(values) != len(weights):
            raise ValueError("input dimension mismatch")
        prediction = math.fsum(w * number(v) for w, v in zip(weights, values)) + bias
        errors.append(abs(prediction - number(sample["expected"])))
    return {"model_sha256": digest(model), "samples_sha256": digest(samples),
            "sample_count": len(errors), "mean_absolute_error": math.fsum(errors) / len(errors),
            "human_review": "NOT RUN", "deployment_authority": False, "acceptance": "NOT RUN"}
