# SPDX-License-Identifier: Apache-2.0
"""Offline lifecycle campaign against a trusted pinned OAIF source.

``OAIF_COMMIT`` and ``PINS`` below are historical attestations of the pinned OAIF
source this campaign replayed, not the current authority. They are deliberately
not repointed to a newer candidate, because that would falsify what this campaign
measured. The single authority record a future re-pin lands on, and the register
of every such site, is ``engineering.tooling.verification.oaif_revision_authority``.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from types import ModuleType

# Support the documented direct script invocation and the canonical module route.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from engineering.tooling.verification.oaif_governed_history import replay  # late import: the path is prepared above
from engineering.local_exchange.serialization import git_blob_sha1  # late import: the path is prepared above

OAIF_COMMIT = "3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01"
PINS = {
    "conformance/observation.py": "ab0fb09ad911ab7a415bd0cd4995ad0f039a9158",
    "conformance/stateful.py": "70a93d6447426fcd7bb6d9bc82ea256f83a87693",
    "conformance/governed_service.py": "91380c05c4fdbf38c546af71269ae8070ef72b8a",
    "test-vectors/draft-governed-service-v1.json": "644ae01ca076310591dc54a786473b49d551b1d3",
}


def require(condition, message):
    """Non-removable invariant guard. An `assert` here disappears under `python -O`,
    and this campaign reports PASS from the same code path, so the oracle checks are
    guards (PRD-326). AssertionError is kept because that is what these statements
    already raised on a normal interpreter; only their removability changes."""
    if not condition:
        raise AssertionError(message)


def source_bytes(root):
    result = {}
    for path, expected in PINS.items():
        data = (root / path).read_bytes()
        if git_blob_sha1(data) != expected:
            raise ValueError("OAIF review blob drift: " + path)
        result[path] = data
    return result


def load_pinned_review(data):
    # Execute only the three known, hash-verified source modules in a fresh
    # interpreter, not a local import cache or unverified checkout module.
    if any(n == "conformance" or n.startswith("conformance.") for n in sys.modules):
        raise ValueError("fresh review interpreter required")
    package = ModuleType("conformance")
    package.__path__ = []
    sys.modules["conformance"] = package
    for name in ("observation", "stateful", "governed_service"):
        full = "conformance." + name
        path = "conformance/" + name + ".py"
        module = ModuleType(full)
        module.__package__ = "conformance"
        sys.modules[full] = module
        exec(compile(data[path], path, "exec"), module.__dict__)
        setattr(package, name, module)
    return package.governed_service


def envelope(descriptors, steps):
    return {"schema": "zarc.oaif-governed-history-review/1",
            "scope": "OFFLINE_REVIEW_ONLY", "configuration": "config.a",
            "clock_domain": "clock-a", "epoch": "epoch-a",
            "descriptors": descriptors, "steps": steps}


def golden_trace(vector):
    old = {r["id"]: "STOPPED" for r in vector["descriptors"]}
    steps = []
    for step in vector["steps"]:
        changes = [[s, old[s], step["states"][s]] for s in sorted(old)
                   if old[s] != step["states"][s]]
        steps.append({**step, "changes": changes})
        old = step["states"]
    return envelope(vector["descriptors"], steps)


def recovery_trace():
    descriptors = [{"id": s, "dependencies": deps, "deadline_ms": 2}
                   for s, deps in (("a", []), ("b", ["a"]), ("c", ["b"]))]
    states = dict.fromkeys(("a", "b", "c"), "STOPPED")
    steps = []

    def step(service, target, start, end, expected, updates=None,
             configuration="config.a", preconditions=True):
        changes = [[s, states[s], new] for s, new in sorted((updates or {}).items())]
        states.update(updates or {})
        steps.append({"input": [configuration, service, target, start, end, preconditions],
                      "expected": expected, "states": dict(states), "changes": changes})

    step("a", "STARTING", 0, 1, "OK", {"a": "STARTING"})
    step("a", "STOPPED", 1, 2, "OK", {"a": "STOPPED"})
    step("a", "STARTING", 2, 3, "OK", {"a": "STARTING"})
    step("a", "FAILED", 3, 4, "OK", {"a": "FAILED"})
    step("a", "READY", 4, 5, "TRANSITION")
    step("a", "STOPPED", 4, 5, "OK", {"a": "STOPPED"})
    step("a", "STARTING", 5, 6, "OK", {"a": "STARTING"})
    step("a", "READY", 6, 8, "OK", {"a": "READY"})
    step("b", "STARTING", 8, 9, "OK", {"b": "STARTING"})
    step("b", "READY", 9, 10, "OK", {"b": "READY"})
    step("c", "STARTING", 10, 11, "OK", {"c": "STARTING"})
    step("c", "READY", 11, 12, "OK", {"c": "READY"})
    step("a", "DEGRADED", 12, 15, "DEADLINE")
    step("a", "DEGRADED", 12, 13, "PRECONDITION", preconditions=False)
    step("a", "DEGRADED", 12, 13, "OK",
         {"a": "DEGRADED", "b": "DEGRADED", "c": "DEGRADED"})
    step("a", "READY", 13, 14, "OK", {"a": "READY"})
    step("c", "READY", 14, 15, "DEPENDENCY")
    step("b", "READY", 14, 15, "OK", {"b": "READY"})
    step("c", "READY", 15, 16, "OK", {"c": "READY"})
    step("c", "STOPPED", 14, 15, "INVALID")
    step("missing", "STOPPED", 16, 16, "UNKNOWN_SERVICE")
    step("a", "STOPPED", 16, 16, "INCOMPATIBLE", configuration="config.b")
    step("a", "STOPPED", True, 17, "INVALID")
    step("a", "STOPPED", 16, 17, "OK",
         {"a": "STOPPED", "b": "DEGRADED", "c": "DEGRADED"})
    return envelope(descriptors, steps)


def run(root):
    data = source_bytes(root)
    upstream = load_pinned_review(data)
    fixture = json.loads(data["test-vectors/draft-governed-service-v1.json"])
    require(fixture["status"] == "REVIEW_ONLY" and fixture["revision"] == "1.0.0",
            "pinned vector is not the REVIEW_ONLY revision 1.0.0 this campaign replays")

    def review(trace):
        raw = json.dumps(trace, sort_keys=True, separators=(",", ":")).encode()
        return replay(raw, sha256(raw).hexdigest(), upstream.create, upstream.request)

    cases = []
    for vector in fixture["vectors"]:
        report = review(golden_trace(vector))
        require(report["accepted"] == vector["events"],
                f"vector accepted count moved: {report['accepted']} != {vector['events']}")
        require(report["final_states"] == vector["steps"][-1]["states"],
                f"vector final states moved: {report['final_states']} != {vector['steps'][-1]['states']}")
        cases.append(report)
    recovery = recovery_trace()
    report = review(recovery)
    require(report["accepted"] == 16 and report["refused"] == 8,
            f"recovery trace accounted {report['accepted']}/{report['refused']} instead of 16/8")
    require(report["final_states"] == {"a": "STOPPED", "b": "DEGRADED", "c": "DEGRADED"},
            f"recovery final states moved: {report['final_states']}")
    require(report["steps"][14]["effect"] == "DEPENDENCY_CASCADE",
            f"step 14 effect is {report['steps'][14]['effect']}, not DEPENDENCY_CASCADE")
    require(report["steps"][15]["states"]["b"] == "DEGRADED",
            f"step 15 state b is {report['steps'][15]['states']['b']}, not DEGRADED")
    require(report == review(recovery), "replaying the same trace twice gave two reports")
    cases.append(report)
    empty = review(envelope(recovery["descriptors"], []))
    require(empty["accepted"] == empty["refused"] == 0,
            f"empty envelope accounted {empty['accepted']}/{empty['refused']} instead of 0/0")
    require(empty["accepted_completion_ms"] is None,
            f"empty envelope reported completion {empty['accepted_completion_ms']}")
    cases.append(empty)

    def rejected(fn):
        try:
            fn()
        except ValueError:
            return
        raise AssertionError("invalid history was accepted")

    bad = [
        lambda t: t.update(scope="PRODUCTION"),
        lambda t: t.update(clock_domain=""),
        lambda t: t.update(epoch="9epoch"),
        lambda t: t["descriptors"].append(t["descriptors"][0]),
        lambda t: t["descriptors"][0]["dependencies"].append("c"),
        lambda t: t["descriptors"][0].update(deadline_ms=True),
        lambda t: t["steps"][0].update(expected="DEADLINE"),
        lambda t: t["steps"][0]["states"].update(a="READY"),
        lambda t: t["steps"][14]["changes"].pop(),
        lambda t: t["steps"][12]["changes"].append(["a", "READY", "DEGRADED"]),
        lambda t: t["steps"][20]["input"].append("extra"),
        lambda t: t.update(steps=t["steps"] * 22),
    ]
    for mutate in bad:
        trace = deepcopy(recovery)
        mutate(trace)
        rejected(lambda: review(trace))
    raw = json.dumps(recovery).encode()
    rejected(lambda: replay(raw, "0"*64, upstream.create, upstream.request))
    malformed = [b'{"x":1,"x":2}', b'{"x":NaN}', b"\xff", b" "*(1024*1024+1)]
    for value in malformed:
        rejected(lambda: replay(value, sha256(value).hexdigest(), upstream.create, upstream.request))
    return {"status": "PASS", "oaif_commit": OAIF_COMMIT, "source_blobs": PINS,
            "trace_cases": len(cases), "request_steps": sum(len(r["steps"]) for r in cases),
            "accepted": sum(r["accepted"] for r in cases), "refused": sum(r["refused"] for r in cases),
            "invalid_trace_cases": len(bad)+1+len(malformed),
            "trace_sha256": [r["source_sha256"] for r in cases],
            "scope": "OFFLINE_REVIEW_ONLY", "native_execution": "NOT RUN",
            "authorization": "NOT_GRANTED", "acceptance": "NOT RUN",
            "normative_admission": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oaif_root", type=Path)
    args = parser.parse_args()
    root = args.oaif_root.resolve()
    git = lambda *a: subprocess.check_output(["git", *a], cwd=root, text=True).strip()
    if git("rev-parse", "HEAD") != OAIF_COMMIT or git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("exact clean OAIF checkout required")
    print(json.dumps(run(root), indent=2))


if __name__ == "__main__":
    main()
