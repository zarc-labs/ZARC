# SPDX-License-Identifier: Apache-2.0
"""Digest-pinned declarative model admission and isolated advisory evaluation."""
from copy import deepcopy
import json
import multiprocessing
import platform
import re
import threading
import time

from .virtual_mobility import digest, evaluate_model

SCHEMA = "zarc.linear-model-admission/1"
RUNTIMES = ("python-reference", "pytorch-cpu", "pytorch-cuda")
MAX_TIMEOUT_MS = 60000
LIMITS_SCHEMA = "zarc.accelerator-limits/1"
MAX_BUFFER_BUDGET_BYTES = 65536


def _pin(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def _limits(value):
    """Validate the declared accelerator job/buffer/completion/concurrency limits.

    This single-worker fixture honors exactly one job at a time; a declared
    concurrency bound above one cannot be honored and is refused at admission.
    """
    if not isinstance(value, dict) or set(value) != {
            "schema", "max_concurrent_jobs", "buffer_budget_bytes", "completion_timeout_ms"}:
        raise ValueError("invalid accelerator limits fields")
    if value["schema"] != LIMITS_SCHEMA:
        raise ValueError("unsupported accelerator limits schema")
    if type(value["max_concurrent_jobs"]) is not int or value["max_concurrent_jobs"] != 1:
        raise ValueError("declared concurrency bound exceeds the single-worker fixture")
    if type(value["buffer_budget_bytes"]) is not int or not 1 <= value["buffer_budget_bytes"] <= MAX_BUFFER_BUDGET_BYTES:
        raise ValueError("invalid buffer budget")
    if type(value["completion_timeout_ms"]) is not int or not 1 <= value["completion_timeout_ms"] <= MAX_TIMEOUT_MS:
        raise ValueError("invalid completion timeout")
    return deepcopy(value)


def admit_model(model, manifest, *, expected_manifest_sha256):
    """Validate metadata and declarative artifact against an external digest pin."""
    fields = {"schema", "model_id", "model_version", "model_sha256", "input_width",
              "input_schema", "output_schema", "preprocessing", "precision",
              "runtime", "runtime_version", "provenance_sha256"}
    if not isinstance(manifest, dict) or set(manifest) != fields:
        raise ValueError("invalid model manifest fields")
    if manifest["schema"] != SCHEMA or not _pin(expected_manifest_sha256):
        raise ValueError("invalid model manifest identity")
    if not isinstance(manifest["model_id"], str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", manifest["model_id"]):
        raise ValueError("invalid model identity")
    width = manifest["input_width"]
    if type(width) is not int or not 1 <= width <= 64:
        raise ValueError("invalid input width")
    # Existing bounded evaluator rejects unsupported operations and numeric types.
    evaluated = evaluate_model(model, [{"input": [0] * width, "expected": 0}])
    if (manifest["model_version"] != model["version"]
            or not _pin(manifest["model_sha256"])
            or manifest["model_sha256"] != evaluated["model_sha256"]
            or not _pin(manifest["provenance_sha256"])):
        raise ValueError("model version, artifact or provenance mismatch")
    if (manifest["input_schema"], manifest["output_schema"],
            manifest["preprocessing"], manifest["precision"]) != (
            "linear-vector/1", "linear-scalar/1", "identity/1", "float64"):
        raise ValueError("unsupported schema, preprocessing or precision")
    runtime = manifest["runtime"]
    if runtime not in RUNTIMES:
        raise ValueError("unsupported runtime")
    version = manifest["runtime_version"]
    if runtime == "pytorch-cuda":
        if type(version) is not str or not re.fullmatch(r"2\.10\.0\+cu[0-9]{2,4}", version):
            raise ValueError("explicit pinned CUDA build required")
    elif version != (platform.python_version() if runtime == "python-reference" else "2.13.0+cpu"):
        raise ValueError("unsupported runtime version")
    if digest(manifest) != expected_manifest_sha256:
        raise ValueError("manifest digest mismatch")
    return {"manifest": deepcopy(manifest), "manifest_sha256": expected_manifest_sha256,
            "model": deepcopy(model), "deployment_authority": False}


FAILURE_CLASSES = ("runtime-import-failed", "memory-exhausted", "operand-shape-mismatch",
                   "evaluation-rejected", "worker-channel-closed", "provider-error")


def _failure_class(error):
    """Map one caught child-process exception onto a machine-readable failure class."""
    if isinstance(error, ImportError):
        return "runtime-import-failed"
    if isinstance(error, MemoryError):
        return "memory-exhausted"
    if isinstance(error, (EOFError, ConnectionError)):
        return "worker-channel-closed"
    if isinstance(error, (AttributeError, IndexError, KeyError, TypeError)):
        return "operand-shape-mismatch"
    if isinstance(error, ValueError):
        return "evaluation-rejected"
    return "provider-error"


def _failure_record(error):
    """Bounded plain-text cause record: only these three string fields cross the pipe."""
    message = " ".join(str(error).split())[:256]
    return {"classification": _failure_class(error),
            "exception_type": type(error).__name__,
            "message": message or "no exception message"}


def _worker(connection, runtime, model, samples, runtime_version):
    """Only these built-in declarative evaluators can execute in the child."""
    try:
        if runtime == "python-reference":
            report = evaluate_model(model, samples)
            report.update(runtime="python-reference", runtime_version=platform.python_version())
        elif runtime == "pytorch-cpu":
            from .inference_runtime import evaluate_cpu
            report = evaluate_cpu(model, samples)
        elif runtime == "pytorch-cuda":
            from .inference_runtime import evaluate_cuda
            report = evaluate_cuda(model, samples, runtime_version)
        else:
            raise ValueError("unsupported runtime")
        connection.send(("COMPLETED", report))
    except Exception as error:
        connection.send(("PROVIDER_FAILED", _failure_record(error)))
    finally:
        connection.close()


def _execute(runtime, model, samples, timeout_ms, runtime_version):
    context = multiprocessing.get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(send, runtime, model, samples, runtime_version), daemon=True)
    start = time.monotonic_ns()
    started = False
    try:
        process.start()
        started = True
        send.close()
        remaining = max(0, timeout_ms * 1000000 - (time.monotonic_ns() - start))
        if not receive.poll(remaining / 1000000000):
            return "TIMEOUT", None
        try:
            status, report = receive.recv()
        except (EOFError, OSError) as error:
            return "PROVIDER_FAILED", _failure_record(error)
        if time.monotonic_ns() - start > timeout_ms * 1000000:
            return "TIMEOUT", None
        return status, report
    except (OSError, RuntimeError):
        return "PROVIDER_UNAVAILABLE", None
    finally:
        receive.close()
        send.close()
        if started:
            process.join(0)
            if process.is_alive():
                process.terminate()
                process.join(1)
            if process.is_alive():
                process.kill()
                process.join(1)
            if not process.is_alive():
                process.close()


class AdvisoryProvider:
    """One local advisory worker at a time; no physical or acceptance authority.

    Startup and execution are bounded by the selected process deadline except
    OS startup/cleanup latency. No target real-time isolation claim is made.
    Admission requires an explicit declared limits record; the buffer budget
    bounds the serialized job payload and the completion timeout caps each
    job. Reset withdraws the admitted provider and its current output.
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._epoch = 0
        self._admitted = None
        self._output = None
        self._limits = None
        self._reset_count = 0

    def start(self, model, manifest, *, expected_manifest_sha256, limits):
        if not self._lock.acquire(blocking=False):
            raise ValueError("provider busy")
        try:
            candidate = admit_model(model, manifest, expected_manifest_sha256=expected_manifest_sha256)
            declared = _limits(limits)
            if self._admitted is not None:
                raise ValueError("stop existing provider before restart")
            self._epoch += 1
            self._admitted = candidate
            self._limits = declared
            self._output = None
            return self._epoch
        finally:
            self._lock.release()

    def stop(self):
        if not self._lock.acquire(blocking=False):
            raise ValueError("provider busy")
        try:
            self._admitted = None
            self._limits = None
            self._output = None
        finally:
            self._lock.release()

    def reset(self):
        """Withdraw the admitted provider and current output as a bounded reset.

        The reset is a defined job outcome, not a physical accelerator reset;
        re-admission requires an explicit start with a fresh limits record.
        """
        if not self._lock.acquire(blocking=False):
            return self._refusal("BUSY")
        try:
            self._admitted = None
            self._limits = None
            self._output = None
            self._reset_count += 1
            return {"decision": "RESET", "provider_epoch": self._epoch,
                    "reset_count": self._reset_count,
                    "execution_authority": False, "acceptance": "NOT RUN"}
        finally:
            self._lock.release()

    def evaluate(self, samples, *, expected_samples_sha256, timeout_ms, validity_ms):
        if not self._lock.acquire(blocking=False):
            return self._refusal("BUSY")
        try:
            if self._admitted is None:
                return self._refusal("PROVIDER_UNAVAILABLE")
            self._output = None
            if (type(timeout_ms) is not int or not 1 <= timeout_ms <= MAX_TIMEOUT_MS
                    or type(validity_ms) is not int or not 1 <= validity_ms <= MAX_TIMEOUT_MS):
                raise ValueError("invalid timeout or validity window")
            if timeout_ms > self._limits["completion_timeout_ms"]:
                raise ValueError("completion timeout exceeds declared allocation")
            payload_bytes = len(json.dumps(samples, separators=(",", ":")).encode())
            if payload_bytes > self._limits["buffer_budget_bytes"]:
                return self._refusal("BUFFER_BUDGET_EXCEEDED")
            model = self._admitted["model"]
            manifest = self._admitted["manifest"]
            reference = evaluate_model(model, samples)
            if not _pin(expected_samples_sha256) or reference["samples_sha256"] != expected_samples_sha256:
                raise ValueError("sample identity mismatch")
            status, report = _execute(manifest["runtime"], model, deepcopy(samples), timeout_ms, manifest["runtime_version"])
            if status != "COMPLETED":
                cause = report if status == "PROVIDER_FAILED" and isinstance(report, dict) else None
                return self._refusal(status, provider_failure=cause)
            if (not isinstance(report, dict) or report.get("model_sha256") != manifest["model_sha256"]
                    or report.get("samples_sha256") != expected_samples_sha256
                    or report.get("runtime_version") != manifest["runtime_version"]
                    or (manifest["runtime"] in ("pytorch-cpu", "pytorch-cuda")
                        and (report.get("runtime") != "PyTorch" or report.get("reference_comparison") != "PASS"
                             or report.get("device") != ("cpu" if manifest["runtime"] == "pytorch-cpu" else "cuda:0")))
                    or (manifest["runtime"] == "pytorch-cuda" and not report.get("device_name"))
                    or (manifest["runtime"] == "python-reference"
                        and report.get("runtime") != "python-reference")):
                return self._refusal("PROVIDER_OUTPUT_MISMATCH")
            now = time.monotonic_ns()
            self._output = {"decision": "ADVISORY_EVALUATION", "provider_epoch": self._epoch,
                            "provider": manifest["runtime"], "provider_version": manifest["runtime_version"],
                            "model_id": manifest["model_id"], "model_version": manifest["model_version"],
                            "model_sha256": manifest["model_sha256"],
                            "manifest_sha256": self._admitted["manifest_sha256"],
                            "samples_sha256": expected_samples_sha256,
                            "created_monotonic_ns": now, "valid_until_monotonic_ns": now + validity_ms * 1000000,
                            "evaluation": deepcopy(report), "confidence": "NOT ESTABLISHED",
                            "execution_authority": False, "acceptance": "NOT RUN"}
            return deepcopy(self._output)
        finally:
            self._lock.release()

    def observe(self):
        if not self._lock.acquire(blocking=False):
            return self._refusal("BUSY")
        try:
            if self._admitted is None:
                return self._refusal("PROVIDER_UNAVAILABLE")
            if self._output is None:
                return self._refusal("NO_CURRENT_OUTPUT")
            if time.monotonic_ns() >= self._output["valid_until_monotonic_ns"]:
                self._output = None
                return self._refusal("EXPIRED")
            return deepcopy(self._output)
        finally:
            self._lock.release()

    @staticmethod
    def _refusal(reason, provider_failure=None):
        record = {"decision": "UNAVAILABLE", "reason": reason,
                  "execution_authority": False, "acceptance": "NOT RUN"}
        if provider_failure is not None:
            record["provider_failure"] = deepcopy(provider_failure)
        return record
