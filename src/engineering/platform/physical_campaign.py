# SPDX-License-Identifier: Apache-2.0
"""Fail-closed G1 physical evidence assessment; not an approval or acquisition device."""
import hashlib
import json
import re

from engineering.local_exchange.serialization import sha256_object
from engineering.services.observation_catalog import observation_catalog

from .continuous_indicators import compare_stream
from .physical_approval import verify_plan_decision
from .physical_artifacts import verify_supporting_items
from .physical_records import digest, exact, identity, integer, require
from .resource_high_water import reconcile

DAY_NS = 86_400_000_000_000
DOMAINS = {"cpu", "memory", "task", "communication", "io", "power", "storage", "update", "health"}


def placement_binding(plan, evidence, observation):
    """Check that the retained placement observation matches the reviewed G1 target."""
    if "placement" not in plan:
        require(observation is None and "placement_observation_sha256" not in evidence,
                "placement observation lacks a reviewed allocation")
        return {"result": "NOT ASSESSED"}

    allocation = plan["placement"]
    exact(allocation, ("board_serial", "firmware_sha256", "services"))
    services = allocation["services"]
    require(identity(allocation["board_serial"]) and digest(allocation["firmware_sha256"])
            and isinstance(services, list) and 1 <= len(services) <= 256
            and all(identity(service) for service in services) and len(services) == len(set(services)),
            "invalid reviewed placement")
    require(type(observation) is bytes and 0 < len(observation) <= 64 * 1024,
            "placement observation bytes required")
    observed_pin = hashlib.sha256(observation).hexdigest()
    require(observed_pin == evidence.get("placement_observation_sha256"),
            "placement observation fingerprint mismatch")

    def unique_fields(pairs):
        fields = {}
        for key, value in pairs:
            require(key not in fields, "duplicate placement observation field")
            fields[key] = value
        return fields

    observed = json.loads(observation.decode("utf-8"), object_pairs_hook=unique_fields)
    exact(observed, ("schema", "target", "board_serial", "firmware_sha256", "source_commit",
                     "configuration_sha256", "plan_sha256", "campaign_epoch", "start_ns", "stop_ns", "services"))
    require(observed["schema"] == "zarc.g1-target-placement-observation/1"
            and all(observed[key] == plan[key] for key in ("target", "source_commit", "configuration_sha256"))
            and all(observed[key] == allocation[key] for key in ("board_serial", "firmware_sha256")),
            "observed target or build differs from reviewed placement")
    require(observed["plan_sha256"] == evidence["plan_sha256"]
            and integer(observed["campaign_epoch"], 1) and observed["campaign_epoch"] == plan["campaign_epoch"]
            and all(integer(observed[key]) and observed[key] == evidence[key] for key in ("start_ns", "stop_ns")),
            "placement observation campaign identity mismatch")
    observed_services = observed["services"]
    require(isinstance(observed_services, list) and len(observed_services) == len(services)
            and all(identity(service) for service in observed_services)
            and sorted(observed_services) == sorted(services), "observed service placement differs")
    return {"result": "INPUTS MATCH", "target": observed["target"],
            "observation_sha256": observed_pin, "physical_origin": "NOT VERIFIED"}


def assessment(plan, evidence, timing_rows, *, reviewed_plan_sha256, principal,
               indicator_rows=None, memory_rows=None, queue_rows=None, placement_observation=None):
    """Assess one externally reviewed plan and a streamed independent timing trace.

    The expected plan digest must come from an external approval authority,
    not from the untrusted evidence package. Artifact digests identify inputs;
    this function cannot authenticate signatures, instruments or physical origin.
    Timing rows are integer triples (sequence, release_ns, completion_ns) from
    an independent timestamp acquisition system, in its campaign clock domain.
    """
    require(digest(reviewed_plan_sha256) and sha256_object(plan) == reviewed_plan_sha256,
            "reviewed plan identity mismatch")
    require(plan["profile"] == "G1-C-LAB" and identity(plan["target"])
            and digest(plan["workload_sha256"]) and digest(plan["configuration_sha256"])
            and isinstance(plan["source_commit"], str)
            and re.fullmatch(r"[0-9a-f]{40}", plan["source_commit"]), "invalid target binding")
    require(evidence["plan_sha256"] == reviewed_plan_sha256, "evidence plan mismatch")
    require(evidence["scope"] == "PHYSICAL_TARGET", "physical scope required")
    require(digest(evidence["instrument_calibration_sha256"]), "calibration reference required")
    require(digest(plan["response_time_analysis_sha256"]), "separate analysis reference required")
    deadline, period, uncertainty, jitter = (
        plan[k] for k in ("deadline_ns", "period_ns", "uncertainty_ns", "release_jitter_ns"))
    require(all(integer(x) for x in (deadline, period, uncertainty, jitter))
            and 0 < deadline and 0 < period <= DAY_NS and uncertainty < deadline
            and jitter < period, "invalid timing parameters")
    start, stop = evidence["start_ns"], evidence["stop_ns"]
    require(integer(start) and integer(stop) and stop - start >= DAY_NS, "24-hour window required")
    placement = placement_binding(plan, evidence, placement_observation)
    # Release slots cover the complete half-open measurement window; the last
    # completion may be recorded after its end. No silent missing sequence.
    expected = (stop - start + period - 1) // period
    count = misses = uncertain = peak = 0
    trace = hashlib.sha256()
    previous = -1
    for sequence, release, completion in timing_rows:
        require(all(integer(x) for x in (sequence, release, completion))
                and sequence == count and count < expected, "missing or extra release")
        nominal = start + count * period
        require(start <= release < stop and release > previous
                and nominal <= release <= nominal + jitter and completion >= release,
                "invalid timing or release schedule")
        elapsed = completion - release
        peak = max(peak, elapsed)
        misses += elapsed > deadline
        uncertain += elapsed <= deadline < elapsed + uncertainty
        trace.update(f"{sequence},{release},{completion}\n".encode("ascii"))
        count += 1
        previous = release
    require(count == expected, "incomplete timing trace")
    require(trace.hexdigest() == evidence["timing_sha256"], "timing trace identity mismatch")
    require(integer(evidence["timing_drops"]) and evidence["timing_drops"] == 0,
            "timing acquisition loss")
    results = {"RT-010": {"result": "HOLD" if misses or uncertain else "PASS",
                          "samples": count, "max_ns": peak, "misses": misses,
                          "uncertain": uncertain, "uncertainty_ns": uncertainty,
                          "analysis_reference": plan["response_time_analysis_sha256"]}}

    # Each region lists nonoverlapping linker/budget allocations (including
    # reserved sections and full stack/pool allocations), not overlapping totals.
    exact(plan["memory"], ("flash", "ram"))
    exact(evidence["memory"], plan["memory"])
    require(digest(evidence["linker_map_sha256"]) and digest(evidence["memory_trace_sha256"]),
            "memory evidence references required")
    memory = {}
    memory_ok = True
    for region, budget in plan["memory"].items():
        require(integer(budget["budget_bytes"], 1), "invalid memory budget")
        row = evidence["memory"][region]
        exact(row["allocated_bytes"], budget["allocations"])
        require(budget["allocations"] and all(integer(x) for x in row["allocated_bytes"].values()),
                "invalid allocation sizes")
        require(set(budget["high_water_allocations"]) <= set(budget["allocations"]),
                "unknown stack or pool allocation")
        exact(row["high_water_bytes"], budget["high_water_allocations"])
        require(region != "ram" or bool(row["high_water_bytes"]), "RAM high-water data required")
        require(all(integer(v) for v in row["high_water_bytes"].values()), "invalid high-water")
        used = sum(row["allocated_bytes"].values())
        available = budget["budget_bytes"]
        ok = (5 * used <= 4 * available and all(
            v <= row["allocated_bytes"][k] for k, v in row["high_water_bytes"].items()))
        memory_ok &= ok
        memory[region] = {"budget_bytes": available, "used_bytes": used,
                          "headroom_bytes": available - used, "result": "PASS" if ok else "HOLD"}
    results["RT-012"] = {"result": "PASS" if memory_ok else "HOLD", "regions": memory}

    exact(evidence["queues"], plan["queues"])
    require(bool(plan["queues"]) and digest(evidence["queue_trace_sha256"])
            and digest(evidence["separate_saturation_report_sha256"]), "queue evidence required")
    queues = {}
    # ZARC-RT-013 requires each occupancy ratio strictly below 0.80, unlike the
    # ZARC-RT-012 "at least 20 percent headroom" wording above, so exactly 80%
    # of capacity is a HOLD here and a PASS for flash or RAM.
    for queue, capacity in plan["queues"].items():
        peak = evidence["queues"][queue]
        require(integer(capacity, 1) and integer(peak) and peak <= capacity, "invalid queue peak")
        queues[queue] = {"peak": peak, "capacity": capacity,
                         "result": "PASS" if 5 * peak < 4 * capacity else "HOLD"}
    results["RT-013"] = {"result": "PASS" if all(
        q["result"] == "PASS" for q in queues.values()) else "HOLD", "queues": queues}

    # Summary arithmetic cannot establish a full-window high-water observation.
    resource_sources = plan.get("resource_sources")
    if "resource_sources" in plan:
        exact(resource_sources, ("memory", "queue"))
    for requirement, kind, rows, capacities, summaries in (
        ("RT-012", "memory", memory_rows,
         {region+"."+key: value for region, entry in evidence["memory"].items()
          for key, value in entry["allocated_bytes"].items()},
         {region+"."+key: value for region, entry in evidence["memory"].items()
          for key, value in entry["high_water_bytes"].items()}),
        ("RT-013", "queue", queue_rows, plan["queues"], evidence["queues"]),
    ):
        if resource_sources is not None:
            exact(resource_sources[kind], summaries)
            require(all(digest(value) for value in resource_sources[kind].values()),
                    "invalid reviewed resource source")
        if rows is None:
            results[requirement]["result"] = "HOLD"
            results[requirement]["coverage"] = "NOT RUN"
            continue
        selected = {key: capacities[key] for key in summaries}
        coverage = reconcile(selected, summaries, rows, start=start, stop=stop,
                             interval=plan["resource_interval_ns"], epoch=plan["campaign_epoch"],
                             expected_sha256=evidence[kind + "_trace_sha256"],
                             expected_sources=None if resource_sources is None else resource_sources[kind])
        results[requirement]["coverage"] = coverage
        if coverage["result"] != "PASS":
            results[requirement]["result"] = "HOLD"

    # Every domain must be explicitly allocated or excluded with a reason.
    exact(plan["indicators"], DOMAINS)
    exact(evidence["indicators"], DOMAINS)
    indicators = {}
    for domain, allocation in plan["indicators"].items():
        row = evidence["indicators"][domain]
        if allocation["allocated"] is False:
            require(isinstance(allocation["reason"], str) and allocation["reason"].strip()
                    and row == {"validity": "UNAVAILABLE", "reason": allocation["reason"]},
                    "exclusion reason required")
            indicators[domain] = "NOT_ALLOCATED"
            continue
        require(allocation["allocated"] is True and identity(allocation["owner"])
                and identity(allocation["unit"]) and integer(allocation["interval_ns"], 1)
                and integer(allocation["tolerance"]), "invalid indicator allocation")
        if row["validity"] != "VALID":
            require(isinstance(row.get("reason"), str) and row["reason"].strip(),
                    "unavailable reason required")
            indicators[domain] = "HOLD"
            continue
        require(row["unit"] == allocation["unit"] and row["owner"] == allocation["owner"]
                and digest(row["source_sha256"]) and digest(row["independent_sha256"])
                and row["source_sha256"] != row["independent_sha256"]
                and integer(row["timestamp_ns"]) and integer(row["independent_timestamp_ns"])
                and start <= row["timestamp_ns"] <= stop
                and start <= row["independent_timestamp_ns"] <= stop
                and integer(row["value"]) and integer(row["independent_value"])
                and integer(row["drops"]), "invalid indicator observation")
        indicators[domain] = "PASS" if (
            row["drops"] == 0 and
            abs(row["timestamp_ns"] - row["independent_timestamp_ns"]) <= allocation["interval_ns"]
            and abs(row["value"] - row["independent_value"]) <= allocation["tolerance"]
        ) else "HOLD"
    results["SVC-029"] = {"result": "PASS" if "HOLD" not in indicators.values()
                          and "PASS" in indicators.values() else "HOLD", "indicators": indicators}

    if indicator_rows is None:
        results["SVC-029"]["result"] = "HOLD"
        results["SVC-029"]["coverage"] = "NOT RUN"
    else:
        coverage = compare_stream(plan["indicators"], indicator_rows, start=start, stop=stop,
                                  expected_sha256=evidence["indicator_trace_sha256"])
        results["SVC-029"]["coverage"] = coverage
        if coverage["result"] != "PASS":
            results["SVC-029"]["result"] = "HOLD"

    catalog = observation_catalog(
        plan["inventory"], evidence["observations"], plan["observation_policy"],
        profile=plan["profile"], expected_inventory_sha256=plan["inventory_sha256"],
        expected_policy_sha256=plan["observation_policy_sha256"], principal=principal)
    results["SVC-028"] = {"result": "REVIEW_REQUIRED", "catalog": catalog}
    return {"schema": "zarc.g1-physical-campaign/1", "plan_sha256": reviewed_plan_sha256,
            "source_commit": plan["source_commit"],
            "configuration_sha256": plan["configuration_sha256"],
            "evidence_sha256": sha256_object(evidence),
            "results": results, "placement_binding": placement, "acceptance": "NOT RUN",
            "limitations": ["Arithmetic and input consistency only; physical origin and authority not authenticated.",
                            "Response-time analysis and RT-005 saturation disposition need separate review.",
                            "Continuous coverage depends on the reviewed sampling schedule and authentic source artifacts.",
                            "Inventory completeness and observer authority require independent inspection."]}


def review_campaign(plan, evidence, timing_rows, *, decision_bytes, signature,
                    public_key, trusted_key_sha256, supporting_paths, principal,
                    indicator_rows=None, memory_rows=None, queue_rows=None,
                    placement_observation=None):
    """Compose the existing independent plan, artifact and trace checks.

    The caller must provision the trusted decision key independently. The
    returned record is a review input, not a physical-origin or acceptance
    decision. In particular a signed plan does not sign the captured evidence.
    """
    approved = verify_plan_decision(
        plan, decision_bytes, signature, public_key,
        trusted_key_sha256=trusted_key_sha256)
    artifacts = verify_supporting_items(plan, evidence, supporting_paths)
    report = assessment(
        plan, evidence, timing_rows,
        reviewed_plan_sha256=approved["plan_sha256"], principal=principal,
        indicator_rows=indicator_rows, memory_rows=memory_rows, queue_rows=queue_rows,
        placement_observation=placement_observation)
    # A passing observed timing trace cannot replace required response analysis.
    analysis = artifacts["response_time_analysis"]
    if analysis["result"] != "PASS":
        report["results"]["RT-010"]["result"] = "HOLD"
    return {"schema": "zarc.g1-physical-review-input/1",
            "plan_decision": approved, "supporting_items": artifacts,
            "assessment": report, "assessment_sha256": sha256_object(report),
            "physical_origin": "NOT VERIFIED", "independent_review": "NOT RECORDED",
            "acceptance": "NOT RUN"}
