"""Publish selected service descriptors from the existing resolved composition."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from engineering.local_exchange.serialization import sha256_object
from .composition import resolve_service_configuration, validate_exact_fields, is_valid_identifier

STATES = {"NOT_STARTED", "STARTING", "READY", "QUIESCENT", "STOPPED", "FAULT", "BLOCKED", "UNAVAILABLE", "DEGRADED"}
ACCESS = {"LOCAL_ONLY", "AUTHORIZED_OBSERVATION", "AUTHORIZED_TYPED_INTENT"}
TRANSITIONS = {"start", "stop", "pause", "resume"}
MAX_DEADLINE = (1 << 31) - 1


def publish_service_registry(manifest, catalog, observation=None):
    """Join exact selected service descriptors with an optional current observation.

    The caller supplies the authorized catalog and observed engine state.
    Manifest resolution is always repeated; descriptors cannot select services.
    Absent observation is explicitly unavailable. This is publication, not
    independent authentication of catalog, native readiness or effect authority.
    """
    resolved = resolve_service_configuration(manifest)
    selected = {row["id"]: row for row in manifest["services"] if row["selected"]}
    validate_exact_fields(catalog, ("schema", "services"), "catalog")
    if catalog["schema"] != "zarc.service-catalog/1":
        raise ValueError("unsupported service catalog schema")
    entries = catalog["services"]
    validate_exact_fields(entries, selected, "catalog.services")
    observed = {}
    if observation is not None:
        validate_exact_fields(observation, ("manifest_sha256", "services"), "observation")
        if observation["manifest_sha256"] != resolved["manifest_sha256"]:
            raise ValueError("observation configuration mismatch")
        observed = observation["services"]
        if not isinstance(observed, dict) or not set(observed) <= set(selected):
            raise ValueError("unknown observed service")
        for state in observed.values():
            if not isinstance(state, str) or state not in STATES:
                raise ValueError("unknown observed lifecycle state")
    rows = []
    ready_by_id = {}
    for sid in resolved["start_order"]:
        item = selected[sid]
        descriptor = entries[sid]
        validate_exact_fields(descriptor, ("version", "dependencies", "mandatory", "allocation",
                                          "access", "readiness_ref", "lifecycle"), "catalog." + sid)
        for key in ("version", "dependencies", "mandatory", "allocation"):
            if key == "mandatory" and type(descriptor[key]) is not bool:
                raise ValueError("invalid mandatory descriptor")
            if key == "allocation" and (not isinstance(descriptor[key], dict)
                    or any(type(v) is not int for v in descriptor[key].values())):
                raise ValueError("invalid catalog allocation")
            if descriptor[key] != item[key]:
                raise ValueError("descriptor differs from resolved service: " + sid)
        if not isinstance(descriptor["access"], str) or descriptor["access"] not in ACCESS:
            raise ValueError("unknown access classification")
        if not is_valid_identifier(descriptor["readiness_ref"]):
            raise ValueError("readiness condition reference required")
        lifecycle = descriptor["lifecycle"]
        validate_exact_fields(lifecycle, TRANSITIONS, "catalog." + sid + ".lifecycle")
        for transition in lifecycle.values():
            validate_exact_fields(transition, ("deadline_ticks", "policy_ref"), "transition")
            ticks = transition["deadline_ticks"]
            if type(ticks) is not int or not 1 <= ticks <= MAX_DEADLINE:
                raise ValueError("transition deadline missing or invalid")
            if not is_valid_identifier(transition["policy_ref"]):
                raise ValueError("transition policy reference required")
        state = observed.get(sid, "UNAVAILABLE")
        dependencies_ready = all(ready_by_id[dep] for dep in item["dependencies"])
        ready_by_id[sid] = state == "READY" and dependencies_ready
        rows.append({"id": sid, "descriptor": deepcopy(descriptor), "observed_state": state,
                     "ready": ready_by_id[sid]})
    result = {"schema": "zarc.service-registry/1", "manifest_sha256": resolved["manifest_sha256"],
              "catalog_sha256": sha256_object(catalog), "services": rows,
              "mandatory_services_reported_ready": all(row["ready"] for row in rows
                  if row["descriptor"]["mandatory"]),
              "catalog_authenticity": "NOT ASSESSED", "native_readiness": "NOT ASSESSED",
              "acceptance": "NOT RUN"}
    return {**result, "registry_sha256": sha256_object(result)}
