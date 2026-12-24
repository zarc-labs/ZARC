# SPDX-License-Identifier: Apache-2.0
"""Read-only projections for an unadmitted OAIF review revision.

No runtime dependency on OAIF and no production authority transfer.
"""
import re
from copy import deepcopy

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.diagnostic_identity import reconcile_records
from engineering.simulation.runtime_memory import summarize_runtime_memory
from ._utilities import require_bounded_integer

# The three identifiers below are a historical attestation of the review base
# this projection family measured. They are not the current authority and must
# not be repointed: rewriting a recorded revision would falsify what these
# projections measured. The single authority record that a future re-pin lands
# on is named by
# src/engineering/tooling/verification/oaif_revision_authority.py, which also
# records this site in its attestation register.
OAIF_REVIEW_COMMIT = "0741c52b534628dc2db5bd291031c0db177e5a1f"
OAIF_PROFILE_BLOB = "31c43f17740bd1fe5c2b1bedcf580ba5083a9de5"
OAIF_VALIDATOR_BLOB = "bd4e41633d0ebbc69a82f61557f7cbc68bb2d7eb"
MAX_REVIEW_INTEGER = 2**53 - 1
_QUALITY = {"VALID": "valid", "UNKNOWN": "unknown"}


def _identifier(value):
    # The draft review profile is narrower than ZARC's local identifier.
    if type(value) is not str or re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,63}", value) is None:
        raise ValueError("identifier not representable in OAIF review profile")
    return value


def _integer(value):
    return require_bounded_integer(value, 0, MAX_REVIEW_INTEGER, 'integer not representable in OAIF review profile')



def _result(contract, records, provenance, source_summary):
    report = {
        "schema": "zarc.oaif-observation-review/1",
        "scope": "READ_ONLY_REVIEW",
        "authority": "zarc-labs/ZARC",
        "normative_admission": False,
        "acceptance": "NOT RUN",
        "target": {
            "repository": "zarc-labs/OAIF", "commit": OAIF_REVIEW_COMMIT,
            "profile_blob": OAIF_PROFILE_BLOB, "validator_blob": OAIF_VALIDATOR_BLOB,
            "contract": contract, "revision": "1.0.0",
        },
        "provenance": provenance,
        "records": records,
        "source_summary": source_summary,
    }
    return {"record": report, "record_sha256": sha256_object(report)}


def project_diagnostic_review(records, allocation, clock_domains, *,
                              expected_records_sha256, expected_allocation_sha256,
                              expected_clock_domains_sha256):
    """Project validated diagnostic metadata; refuse ambiguous quality or clocks.

    Clock declarations are nested by source and epoch, with a unique local
    domain per observed pair. They are caller-pinned, not calibration evidence.
    The original ZARC reconciliation remains authoritative and is not modified.
    """
    if type(records) is not list or len(records) > 4096:
        raise ValueError("diagnostic review record limit")
    if type(allocation) is not dict or not 1 <= len(allocation) <= 256:
        raise ValueError("diagnostic review allocation limit")
    if type(clock_domains) is not dict or len(clock_domains) > 4096:
        raise ValueError("invalid review clock declarations")
    records, allocation, clock_domains = deepcopy((records, allocation, clock_domains))
    for group, producers in allocation.items():
        _identifier(group)
        if type(producers) is not list or not 1 <= len(producers) <= 64:
            raise ValueError("diagnostic review producer limit")
        for producer in producers:
            _identifier(producer)
    if sha256_object(records) != expected_records_sha256:
        raise ValueError("diagnostic records digest mismatch")
    if sha256_object(clock_domains) != expected_clock_domains_sha256:
        raise ValueError("clock declaration digest mismatch")
    result = reconcile_records(records, allocation,
                               expected_allocation_sha256=expected_allocation_sha256)
    declared = {}
    for producer, epochs in clock_domains.items():
        _identifier(producer)
        if type(epochs) is not dict or not 1 <= len(epochs) <= 4096:
            raise ValueError("invalid review clock epochs")
        for epoch, domain in epochs.items():
            _identifier(epoch)
            if len(declared) >= 4096:
                raise ValueError("diagnostic review clock limit")
            declared[producer, epoch] = _identifier(domain)
    observed = {(row["source"], row["epoch"]) for row in records}
    if set(declared) != observed or len(set(declared.values())) != len(declared):
        raise ValueError("review requires unique declared local domains for observed source epochs")
    contract = "draft.oaif.diagnostic-correlation/1"
    projected = []
    for row in records:
        source, epoch = _identifier(row["source"]), _identifier(row["epoch"])
        if row["quality"] not in _QUALITY:
            raise ValueError("diagnostic quality has no reviewed equivalent")
        projected.append({
            "contract": contract, "revision": "1.0.0",
            "correlation": _identifier(row["correlation_id"]),
            "producer": source, "epoch": epoch,
            "clock_domain": declared[source, epoch],
            "timestamp_ms": _integer(row["monotonic_timestamp_ms"]),
            "quality": _QUALITY[row["quality"]],
            "build_sha256": row["build_sha256"],
            "configuration_sha256": row["configuration_sha256"],
        })
    # Preserve the source's stricter reconciliation and clock declarations
    # separately; the portable record is not a calibrated time statement.
    return _result(contract, projected, {
        "records_sha256": expected_records_sha256,
        "allocation_sha256": expected_allocation_sha256,
        "clock_domains_sha256": expected_clock_domains_sha256,
        "clock_identity": "CALLER_DECLARED_LOCAL_DOMAINS",
    }, {"allocation": allocation, "correlations": result["correlations"],
        "distributed_time_order_verified": False})


def project_memory_review(plan, observations, *, epoch, expected_plan_sha256,
                          expected_observations_sha256, expected_context_sha256):
    """Project supplied sampled maxima, never a physical memory measurement."""
    _identifier(epoch)
    plan, observations = deepcopy((plan, observations))
    # Bind the additional caller-declared epoch to the actual plan and samples.
    context = {"epoch": epoch, "plan_sha256": expected_plan_sha256,
               "observations_sha256": expected_observations_sha256}
    if sha256_object(context) != expected_context_sha256:
        raise ValueError("memory review context digest mismatch")
    summary = summarize_runtime_memory(
        plan, observations, expected_plan_sha256=expected_plan_sha256,
        expected_observations_sha256=expected_observations_sha256)
    clock = _identifier(plan["clock_id"])
    window = (_integer(plan["start_ms"] * 1000000), _integer(plan["end_ms"] * 1000000))
    contract = "draft.oaif.resource-measurement/1"
    projected = []
    for row in summary["record"]["rows"]:
        peak = row["observed_peak_bytes"]
        # An absent region uses the requested window, not a fictional observation.
        # A partial region reports the first and last actual sample timestamps.
        start, end = window if peak is None else (
            _integer(row["first_sample_ms"] * 1000000),
            _integer(row["last_sample_ms"] * 1000000))
        record = {"contract": contract, "revision": "1.0.0",
                  "measurement": _identifier(row["region_id"]),
                  "scope": "supplied-samples", "origin": "supplied",
                  "quantity": "memory-peak", "unit": "B",
                  "clock_domain": clock, "epoch": epoch,
                  "interval_start": start, "interval_end": end,
                  "status": "unavailable" if peak is None else "available"}
        if peak is None:
            record["reason"] = "not-observed"
        else:
            record["value"] = _integer(peak)
        projected.append(record)
    return _result(contract, projected, {
        "plan_sha256": expected_plan_sha256,
        "observations_sha256": expected_observations_sha256,
        "context_sha256": expected_context_sha256,
        "source_summary_sha256": summary["record_sha256"],
    }, summary["record"])
