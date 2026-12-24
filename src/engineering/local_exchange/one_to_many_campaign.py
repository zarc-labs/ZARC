"""Run the synthetic producer-to-recipient exchange and repeat its benchmark.

This is a local loopback verification, not a supplier agreement, an independent
organization's acceptance, or an incumbent-tool labor comparison.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
from pathlib import Path
from time import perf_counter_ns

from . import one_to_many, recipient_review
from .one_to_many import FIXTURES, PROFILES, ROOT, _profiles, run_demo
from .recipient_review import review_against_workspace
from .serialization import load_json, sha256_file, sha256_object, write_json

MAX_REPEATS = 30


def _timing_statistics(samples):
    return {"minimum_ns": min(samples), "median_ns": int(statistics.median(samples)),
            "maximum_ns": max(samples), "samples_ns": samples}


def run_campaign(workspace: Path, profiles_path: Path, case_path: Path,
                 repeats: int = 3) -> dict:
    if type(repeats) is not int or not 1 <= repeats <= MAX_REPEATS:
        raise ValueError(f"repeats must be between 1 and {MAX_REPEATS}")
    workspace = Path(workspace)
    profile_pin = sha256_file(profiles_path)
    case_pin = sha256_file(case_path)
    source_pin = sha256_file(workspace / "workspace.json")
    profiles = {p["recipient_id"]: p for p in _profiles(load_json(profiles_path))}
    samples = {"baseline_observation_ns": [], "full_recheck_ns": [],
               "selected_recheck_ns": [], "complete_loopback_ns": []}
    first = None
    for _ in range(repeats):
        start = perf_counter_ns()
        producer = run_demo(workspace, profiles_path, case_path)
        evidence = producer["evidence"]
        summary = evidence["record"]
        if (summary["source_manifest_sha256"] != source_pin
                or summary["profiles_file_sha256"] != profile_pin
                or summary["change_case_sha256"] != case_pin):
            raise ValueError("campaign input identity changed")
        if not summary["equivalent_to_full_reference"]:
            raise ValueError("selective recomputation differed from full reference")
        reviews = []
        recipients_seen = set()
        for envelope in summary["recipient_records"]:
            recipient = envelope["record"]["recipient_id"]
            if recipient in recipients_seen or recipient not in profiles:
                raise ValueError("invalid recipient coverage")
            recipients_seen.add(recipient)
            # Local loopback pins are intentionally not asserted to originate
            # from an external recipient or out-of-band authority.
            review = review_against_workspace(
                envelope, profiles[recipient], envelope["record_sha256"],
                source_pin, workspace)
            reviews.append(review)
        if recipients_seen != set(profiles):
            raise ValueError("incomplete recipient coverage")
        samples["complete_loopback_ns"].append(perf_counter_ns() - start)
        for key in ("baseline_observation_ns", "full_recheck_ns", "selected_recheck_ns"):
            samples[key].append(producer["benchmark"][key])
        trial = {"producer_evidence": evidence,
                 "recipient_reviews": sorted(reviews, key=lambda x: x["recipient_id"])}
        if first is None:
            first = trial
        elif first != trial:
            raise ValueError("non-deterministic synthetic evidence or recipient review")
    if (sha256_file(profiles_path) != profile_pin or sha256_file(case_path) != case_pin
            or sha256_file(workspace / "workspace.json") != source_pin):
        raise ValueError("campaign input identity changed")
    if first is None:
        # Was `assert first is not None`, which `python -O` strips: the campaign would
        # then read counts out of None and report a run that produced no trial at all
        # (PRD-326). ValueError is how this module refuses every other input, and main()
        # turns it into the `campaign refused` exit instead of a silent pass.
        raise ValueError("no trial produced campaign evidence")
    counts = first["producer_evidence"]["record"]["executed_checks"]
    record = {
        "schema": "synthetic.one-to-many-campaign/1",
        "scope": "SYNTHETIC_HOST_LOCAL_LOOPBACK",
        "development_checks": "PASS",
        "source_manifest_sha256": source_pin,
        "profile_file_sha256": profile_pin,
        "case_file_sha256": case_pin,
        "producer_module_sha256": sha256_file(Path(one_to_many.__file__)),
        "recipient_module_sha256": sha256_file(Path(recipient_review.__file__)),
        "campaign_module_sha256": sha256_file(Path(__file__)),
        "repeat_count": repeats,
        "repeat_equivalence": True,
        "counts_per_trial": counts,
        "result": first,
        "pin_authority": "LOCAL_SYNTHETIC_LOOPBACK_ONLY",
        "external_recipient_decision": "NOT_RECORDED",
        "commercial_benefit": "NOT MEASURED",
        "acceptance": "NOT RUN",
        "conformance": "C0",
    }
    benchmark = {
        "schema": "synthetic.one-to-many-benchmark/1",
        "campaign_record_sha256": sha256_object(record),
        "repeat_count": repeats,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "timing": {key: _timing_statistics(values) for key, values in samples.items()},
        "counts_per_trial": counts,
        "repeated_checks_avoided_per_trial": counts["full_recheck"] - counts["selected_recheck"],
        "timing_scope": {
            "baseline_observation_ns": "Synthetic baseline computation only",
            "full_recheck_ns": "Full synthetic revised computation only",
            "selected_recheck_ns": "Selection, digest checks and revised computation",
            "complete_loopback_ns": "Producer, reference computation and all recipient checks",
        },
        "cost_savings": "NOT MEASURED",
        "limitations": [
            "No real incumbent tool or engineer time is measured.",
            "Baseline setup, integration overhead, tool adaptation and review labor are not a matched commercial comparison.",
            "Timing varies by execution environment; operation counts are the reproducible metric.",
        ],
    }
    return {"campaign": {"record": record, "record_sha256": sha256_object(record)},
            "benchmark": benchmark}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "one-to-many-campaign")
    args = parser.parse_args()
    output, build = args.out.resolve(), (ROOT / "build").resolve()
    if output == build or not output.is_relative_to(build):
        parser.error("--out must be a subdirectory of build/")
    try:
        result = run_campaign(FIXTURES / "supplier-workspace", PROFILES,
                              FIXTURES / "cases" / "H0-03.json", args.repeats)
        write_json(output / "campaign.json", result["campaign"])
        write_json(output / "benchmark.json", result["benchmark"])
        for review in result["campaign"]["record"]["result"]["recipient_reviews"]:
            write_json(output / (review["recipient_id"] + "-review.json"), review)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"campaign refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"development_checks": "PASS", "repeat_count": args.repeats,
                      "counts_per_trial": result["benchmark"]["counts_per_trial"],
                      "acceptance": "NOT RUN", "cost_savings": "NOT MEASURED"},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
