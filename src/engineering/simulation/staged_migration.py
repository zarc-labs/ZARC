# SPDX-License-Identifier: Apache-2.0
"""Fixed staged receive-only virtual migration exercise; no bus access or control."""
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import platform

from engineering.local_exchange import serialization
from engineering.local_exchange.serialization import sha256_object
from engineering.platform import signal_migration
from . import can_observation, ldf, lin, lin_cluster
from . import staged_migration_fixture as fixture

DBC_PIN = "15421b94a5d758daaa09df1a098783c660654f652e920f84e0c617f09d299c2e"
LDF_PIN = "33685a1b983a90db2ea7460acb944c8c0b4781117add4f6769ffe22b1fb4d188"
RIGHTS_PIN = "8446ea1f42951ca27041a8ca95a1202d7610f5fb71ac848a845da6399dabd541"
PEER_PIN = "0e8ca9c2eb8366f96ec03ac2fc59f556c90ff2fcd3ece6f24f84f7dbbc21ba47"
CONFIG_PIN = "b79c5357dafbab9c971453bfab1d9e5436791961b4ca1ce7456adb786e47d183"
ALLOCATION_PIN = "991b3d7e35ca64d8f47c929b5570d683ec740e3b7cb2fd49ec0773bb52471a14"
ALLOCATION = {"schema": "zarc.dbc-migration-allocation/1",
              "edition": "DBC-DECLARED-LE-INTEGER-SUBSET/1",
              "receiver": "Sink", "rights": {"basis": "SYNTHETIC", "review_sha256": RIGHTS_PIN},
              "signals": {"Bench.Reading": {"native_id": "bench_reading", "initial_raw": 0, "invalid_raw": 255}}}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_digest(module):
    return digest(Path(module.__file__).read_bytes())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def admit(dbc, ldf_bytes, *, dbc_pin=DBC_PIN, ldf_pin=LDF_PIN):
    """Report refused descriptions before either virtual peer is exercised."""
    try:
        can = signal_migration.migrate_dbc(
            dbc, expected_source_sha256=dbc_pin, allocation=ALLOCATION,
            expected_allocation_sha256=ALLOCATION_PIN)
    except ValueError as exc:
        return None, {"status": "REFUSED", "description": "DBC", "reason": str(exc)}
    if can["translation_result"] != "CANDIDATE":
        return None, {"status": "REFUSED", "description": "DBC", "losses": can["losses"]}
    try:
        cluster = ldf.import_ldf(ldf_bytes, expected_sha256=ldf_pin)
    except ValueError as exc:
        return None, {"status": "REFUSED", "description": "LDF", "reason": str(exc)}
    # This campaign is deliberately one fixed workload, not a general DBC/LDF runner.
    if dbc_pin != DBC_PIN or ldf_pin != LDF_PIN:
        return None, {"status": "REFUSED", "reason": "description not allocated to fixed campaign"}
    return (can["candidate_configuration"]["signals"][0], cluster), {"status": "ADMITTED_SCOPED"}


def migrated_read(can_frame, lin_payload, mapping, cluster, tick):
    """Fresh observations only, decoded from imported receive metadata."""
    can_value = None
    if can_frame is not None:
        observation = can_observation.decode_observation(
            can_frame, timestamp_ns=tick, clock_id=fixture.CONFIG["clock"])
        if (observation.kind is can_observation.Kind.CLASSIC_DATA and not observation.extended
                and observation.identifier == mapping["frame_id"]
                and observation.length == mapping["frame_length_bytes"]):
            width = mapping["width_bits"]
            raw = (int.from_bytes(observation.payload, "little") >> mapping["start_bit"]) & ((1 << width) - 1)
            if mapping["signed"] and raw & (1 << (width - 1)):
                raw -= 1 << width
            with localcontext() as context:
                context.prec = 64
                scaled = Decimal(raw) * Decimal(mapping["factor_decimal"]) + Decimal(mapping["offset_decimal"])
                if raw != mapping["invalid_raw"] and Decimal(mapping["minimum_decimal"]) <= scaled <= Decimal(mapping["maximum_decimal"]):
                    can_value = format(scaled, "f")
    lin_value = None
    if lin_payload is not None:
        _, positions, _ = cluster["frames"]["Status"]
        width = cluster["signals"]["Reading"][0]
        lin_value = str((int.from_bytes(lin_payload, "little") >> positions["Reading"]) & ((1 << width) - 1))
    return can_value, lin_value


def golden():
    """Predeclared independent oracle; never calculated from the imported mappings."""
    rows = []
    for tick, can, reading, can_hex, lin_hex in ((0, "2.0", "3", "0600", "03"),
                                               (5_000_000, "4.0", "7", "0a00", "07"),
                                               (10_000_000, None, None, None, None)):
        for transport, identifier, value, raw in (("CAN", 42, can, can_hex), ("LIN", 16, reading, lin_hex)):
            rows.append({"sequence": len(rows), "clock": "bench-logical", "tick_ns": tick,
                         "transport": transport, "identifier": identifier, "unit": "count",
                         "observed_identifier": identifier if raw is not None else None, "payload_hex": raw,
                         "value": value, "quality": "VALID" if value is not None else "MISSING"})
    return rows


def stage(name, *, replacement=None, replacement_sha256=None):
    require(name in ("baseline", "replacement", "fallback"), "unknown stage")
    require((replacement is None and replacement_sha256 is None) or
            (name == "replacement" and callable(replacement) and
             isinstance(replacement_sha256, str) and len(replacement_sha256) == 64 and
             all(c in "0123456789abcdef" for c in replacement_sha256)),
            "replacement receiver and identity must be supplied together")
    admitted, review = admit(fixture.DBC, fixture.LDF)
    require(admitted is not None, "fixture admission refused: " + str(review))
    mapping, definition = admitted
    slot, = definition["schedules"]["Main"]
    binding, _, _ = definition["frames"]["Status"]
    require(definition["controller"] == fixture.CONFIG["receiver"]
            and binding.publisher == fixture.CONFIG["peer"]
            and binding.subscribers == (fixture.CONFIG["receiver"],)
            and slot.duration_ns == fixture.CONFIG["period_ns"],
            "LIN allocation differs from fixed schedule")
    rows = []
    for index in range(fixture.CONFIG["cycles"]):
        tick = index * fixture.CONFIG["period_ns"]
        can_frame, lin_payload = fixture.peer_cycle(index)
        cluster = definition["cluster"]
        if lin_payload is not None:
            cluster.publish(fixture.CONFIG["peer"], slot.profile.frame_id, lin_payload)
        delivery = cluster.run_slot(fixture.CONFIG["receiver"], slot.profile.frame_id, slot.duration_ns)
        require(delivery.result.start_ns == tick, "logical slot timing mismatch")
        if delivery.result.status is lin.SlotStatus.RECEIVED:
            require(delivery.subscribers == (fixture.CONFIG["receiver"],), "unexpected LIN receiver")
        else:
            require(delivery.result.status is lin.SlotStatus.NO_RESPONSE, "unexpected LIN slot outcome")
        can_value, lin_value = (
            (replacement or migrated_read)(can_frame, delivery.result.payload, mapping, definition, tick)
            if name == "replacement" else fixture.legacy_read(can_frame, delivery.result.payload))
        observed = None if can_frame is None else can_observation.decode_observation(
            can_frame, timestamp_ns=tick, clock_id=fixture.CONFIG["clock"])
        can_id = 42 if name != "replacement" else mapping["frame_id"]
        can_unit = "count" if name != "replacement" else mapping["unit"]
        for transport, identifier, value, actual_id, raw, unit in (
                ("CAN", can_id, can_value, observed.identifier if observed else None,
                 observed.payload if observed else None, can_unit),
                ("LIN", delivery.result.frame_id, lin_value,
                 delivery.result.frame_id if delivery.result.payload is not None else None,
                 delivery.result.payload, fixture.CONFIG["lin_unit"])):
            rows.append({"sequence": len(rows), "clock": fixture.CONFIG["clock"], "tick_ns": tick,
                         "transport": transport, "identifier": identifier, "unit": unit,
                         "observed_identifier": actual_id, "payload_hex": raw.hex() if raw is not None else None,
                         "value": value, "quality": "VALID" if value is not None else "MISSING"})
    return {"stage": name, "peer_sha256": source_digest(fixture), "configuration_sha256": sha256_object(fixture.CONFIG),
            "receiver_sha256": (replacement_sha256 or digest(Path(__file__).read_bytes()))
            if name == "replacement" else source_digest(fixture),
            "actual": rows, "verdict": "PASS_SCOPED" if rows == golden() else "FAIL"}


def run(*, replacement=None, replacement_sha256=None):
    require(source_digest(fixture) == PEER_PIN and digest(fixture.RIGHTS) == RIGHTS_PIN
            and sha256_object(fixture.CONFIG) == CONFIG_PIN, "peer, rights or schedule changed")
    stages = [stage("baseline"), stage("replacement", replacement=replacement,
                                     replacement_sha256=replacement_sha256), stage("fallback")]
    changed = fixture.DBC.replace(b"(0.5,-1)", b"(1.0,-1)")
    _, mismatch = admit(changed, fixture.LDF)
    unsupported = fixture.DBC.replace(b"@1", b"@0")
    _, dbc_refused = admit(unsupported, fixture.LDF, dbc_pin=digest(unsupported))
    unsupported_lin = fixture.LDF + b"Node_attributes {}"
    _, ldf_refused = admit(fixture.DBC, unsupported_lin, ldf_pin=digest(unsupported_lin))
    negative = {"mismatched_description": mismatch, "unsupported_dbc": dbc_refused,
                "unsupported_ldf": ldf_refused,
                "missing_peer_update": {"status": "REFUSED_STALE_VALUE" if all(
                    all(row["value"] is None and row["quality"] == "MISSING" for row in result["actual"][-2:])
                    for result in stages) else "FAIL"}}
    success = (all(result["verdict"] == "PASS_SCOPED" for result in stages)
               and all(result["peer_sha256"] == PEER_PIN and result["configuration_sha256"] == CONFIG_PIN for result in stages)
               and stages[0]["receiver_sha256"] == stages[2]["receiver_sha256"]
               and all(negative[name]["status"] == "REFUSED" for name in
                       ("mismatched_description", "unsupported_dbc", "unsupported_ldf"))
               and negative["missing_peer_update"]["status"] == "REFUSED_STALE_VALUE")
    report = {"schema": "zarc.staged-reference-migration/1",
              "scope": "IN_PROCESS_REFERENCE" if replacement is None else "INJECTED_RECEIVER_REFERENCE",
              "fixture_sha256": {"dbc": DBC_PIN, "ldf": LDF_PIN, "rights": RIGHTS_PIN,
                                 "peer_and_legacy": PEER_PIN, "configuration": CONFIG_PIN,
                                 "dbc_allocation": ALLOCATION_PIN},
              "source_sha256": {module.__name__: source_digest(module) for module in
                                (fixture, serialization, signal_migration, can_observation, ldf, lin, lin_cluster)},
              "runner_sha256": digest(Path(__file__).read_bytes()), "python": platform.python_version(),
              "expected": golden(), "stages": stages, "negative_cases": negative,
              "result": "PASS_SCOPED" if success else "FAIL",
              "arxml": "OPEN", "native_or_independent_restbus": "NOT RUN",
              "physical_protocol_fidelity": "NOT RUN", "acceptance": "NOT RUN"}
    return report


def main():
    report = run()
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0 if report["result"] == "PASS_SCOPED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
