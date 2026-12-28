# SPDX-License-Identifier: Apache-2.0
"""Project native vehicle UART evidence into bounded diagnostic metadata."""
from pathlib import Path
from engineering.local_exchange.serialization import canonical_bytes, sha256_object
from engineering.services.composition import is_valid_identifier
from engineering.services.deployment import valid_digest
from .diagnostic_collection import collect
from engineering.services.diagnostic_identity import SCHEMA
from .provider import ROLES, VARIANTS, RenodeArtifactProvider


def collect_native_vehicle(folder, variant, *, epoch, expected_captures,
                           build_digests, configuration_sha256):
    """Read the selected finite four-role capture, not a live vehicle interface.

    The caller owns evidence pins and allocates an epoch for each execution.
    The fixture's source sequence is the shared correlation allocation.
    Missing clocks and unknown physical loss must remain explicit.
    """
    if (variant not in VARIANTS or not is_valid_identifier(epoch) or
            not valid_digest(configuration_sha256) or
            any(type(pins) is not dict or set(pins) != set(ROLES) or
                not all(valid_digest(v) for v in pins.values())
                for pins in (expected_captures, build_digests))):
        raise ValueError("invalid native capture identity")
    observed = RenodeArtifactProvider().observe(Path(folder), variant)
    actual = {role: observed["nodes"][role]["sha256"] for role in ROLES}
    if actual != expected_captures:
        raise ValueError("native capture digest mismatch")
    allocation = {f"vehicle-{n}": list(ROLES) for n in range(3)}
    captures = {}
    for role in ROLES:
        rows = [dict(schema=SCHEMA, source=role, epoch=epoch,
                     monotonic_timestamp_ms=event["device_uptime_ms"],
                     quality="HISTORICAL", correlation_id=f'vehicle-{event["sequence"]}',
                     build_sha256=build_digests[role], configuration_sha256=configuration_sha256,
                     clock_synchronization="UNAVAILABLE")
                for event in observed["nodes"][role]["events"]]
        captures[role] = {"data": b"".join(canonical_bytes(row) + b"\n" for row in rows),
                          "lost": None}
    result = collect(captures, allocation, allocation_sha256=sha256_object(allocation),
                     clocks=[], clocks_sha256=sha256_object([]))
    result.update(environment="SIL", provider=observed["provider"],
                  capture_sha256=actual, epoch=epoch, variant=variant,
                  clock_evidence="UNAVAILABLE", capture_scope="RECORDED_NATIVE_UART",
                  loss_scope="PHYSICAL_OR_UNOBSERVED_LOSS_UNKNOWN")
    return result
