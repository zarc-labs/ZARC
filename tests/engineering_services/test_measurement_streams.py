# SPDX-License-Identifier: Apache-2.0
"""Typed signal-stream ingest for the Z-WP11 measurement data services.

Expected shapes and rules are quoted from ZARC-Studio main ``b60e3241d``, not from the module
under test: the event envelope from ``core/contracts.mjs:1188`` (``shape(value,'executionEvent',
['version','identity','sequence','timestamp','type','payload'])``), the payload key set from
``lab/measurement.mjs:54``, the quality/value coupling from ``lab/measurement.mjs:57`` (``valid``
requires a typed value, ``unverified`` allows null or a value, every other quality requires
``null``), the recording rules from ``lab/measurement.mjs:68-70`` (sequence continues from
``dropped``, per-clock monotonicity, at most 64 clock domains) and the integer admission from
``lab/measurement.mjs:35`` (``Number.isSafeInteger``).
"""
import unittest

from engineering.services.measurement_streams import (MAX_CLOCK_DOMAINS, STUDIO_SAFE_INTEGER,
                                                      SignalStream, signal_definition, signal_key)

IDENTITY = {"version": 1, "workspaceId": "ws.zarc-lab", "projectId": "prj.p01",
            "sessionGeneration": 0, "sessionId": "ses.virtual-1",
            "providerId": "prov.zarc.virtual-environment", "mode": "synthetic"}
PROVENANCE = {"providerVersion": "4.0.0", "sourceRevision": None, "artifactSha256": None,
              "origin": "Virtual environment; no physical target involvement"}
PWM = {"namespace": "zarc.virtual-environment", "schemaVersion": 1, "localId": "pwm.duty",
       "sourceId": "ecu.body.lamp", "clockDomain": "sim.elapsed", "type": "integer",
       "unit": "permille", "min": 0, "max": 10000, "staleAfterMs": 500}
PWM_KEY = signal_key(PWM)
FLAG = {"namespace": "zarc.virtual-environment", "schemaVersion": 1, "localId": "lamp.state",
        "sourceId": "ecu.body.lamp", "clockDomain": "sim.elapsed", "type": "boolean",
        "unit": "boolean", "min": None, "max": None, "staleAfterMs": None}
# A signal on a second, genuinely declared clock domain. ``append_signal`` refuses an *undeclared*
# domain before it compares against the signal's own, so a cross-domain pair is the only way to reach
# the mismatch gate at measurement_streams.py:175-176. Kept out of the default catalog so every case
# that assumes one clock domain is untouched.
ALT = dict(PWM, localId="pwm.elapsed", clockDomain="dev.uptime")
ALT_KEY = signal_key(ALT)


def stream(capacity=100, *, evidence_class="synthetic", definitions=(PWM, FLAG),
           operation="observe", basis="SIMULATED"):
    return SignalStream(IDENTITY, PROVENANCE, list(definitions), evidence_class=evidence_class,
                        capacity=capacity, operation=operation, basis=basis)


class DefinitionTests(unittest.TestCase):
    def test_signal_key_is_the_frontend_projection(self):
        self.assertEqual(PWM_KEY, '["zarc.virtual-environment",1,"pwm.duty","ecu.body.lamp",'
                                  '"sim.elapsed"]')

    def test_unit_is_mandatory_and_storage_width_is_separate(self):
        prepared = signal_definition(dict(PWM, unit="permille"), storage_bits=16)
        self.assertEqual(prepared["storage_bits"], 16)
        self.assertNotIn("storage_bits", prepared["definition"])
        self.assertEqual(set(prepared["definition"]), {"namespace", "schemaVersion", "localId",
                                                       "sourceId", "clockDomain", "type", "unit",
                                                       "min", "max", "staleAfterMs"})

    def test_missing_unit_is_refused(self):
        with self.assertRaisesRegex(ValueError, "unit is required"):
            signal_definition(dict(PWM, unit=""))

    def test_inverted_range_and_unknown_type_refused(self):
        with self.assertRaises(ValueError):
            signal_definition(dict(PWM, min=10, max=1))
        with self.assertRaises(ValueError):
            signal_definition(dict(PWM, type="quantity"))

    def test_duplicate_signal_identity_refused(self):
        from engineering.services.measurement_streams import create_signal_catalog
        with self.assertRaises(ValueError):
            create_signal_catalog([dict(PWM), dict(PWM)])


class IngestTests(unittest.TestCase):
    def test_known_input_yields_the_declared_event_shape(self):
        event = stream().append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                       timestamp_ms=10, quality="valid", value=2500)
        self.assertEqual(event, {"version": 1, "identity": IDENTITY, "sequence": 0,
                                 "timestamp": {"clockDomain": "sim.elapsed", "timeMs": 10},
                                 "type": "signal",
                                 "payload": {"schema": "zarc-studio.measurement/1",
                                             "signalKey": PWM_KEY, "quality": "valid",
                                             "value": 2500}})

    def test_integer_signal_refuses_a_float_value(self):
        with self.assertRaisesRegex(ValueError, "declared signal type integer"):
            stream().append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                   timestamp_ms=10, quality="valid", value=2.5)

    def test_boolean_signal_does_not_accept_zero_or_one(self):
        target = stream()
        with self.assertRaises(ValueError):
            target.append_signal(signal_key_value=signal_key(FLAG),
                                 timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                 quality="valid", value=1)
        admitted = target.append_signal(signal_key_value=signal_key(FLAG),
                                        timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                        quality="valid", value=True)
        self.assertIs(admitted["payload"]["value"], True)

    def test_absent_data_stays_null_and_is_never_defaulted_to_zero(self):
        target = stream()
        for quality in ("missing", "unavailable", "stale", "disconnected", "unknown", "invalid"):
            with self.assertRaisesRegex(ValueError, "absent data is not zero"):
                target.append_signal(signal_key_value=PWM_KEY,
                                     timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                     quality=quality, value=0)
            event = target.append_signal(signal_key_value=PWM_KEY,
                                         timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                         quality=quality, value=None)
            self.assertIsNone(event["payload"]["value"])

    def test_an_undeclared_quality_state_is_refused_at_ingest(self):
        # ``lab/measurement.mjs:10`` is carried verbatim as a CLOSED set, and the exchange contract
        # refuses any state outside it (measurement_exchange.py:199). Before the ingest guard landed,
        # ``append_signal`` admitted a made-up state and handed the caller a recording that its own
        # ``validate_recording`` rejected, and a non-string state escaped as TypeError instead of a
        # refusal. ``append_observed_event`` already refused it, so the gap was an omission.
        target = stream()
        for quality in ("measured", "QUALIFIED", "", None, 1, True):
            with self.subTest(quality=quality):
                with self.assertRaisesRegex(ValueError, "unknown quality state"):
                    target.append_signal(signal_key_value=PWM_KEY,
                                         timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                         quality=quality, value=None)
        # The guard is about the state, not the value: a well-formed sample cannot smuggle one in.
        with self.assertRaisesRegex(ValueError, "unknown quality state"):
            target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                 timestamp_ms=10, quality="measured", value=1)
        # And nothing was retained by the refusals above.
        self.assertEqual(target.as_recording()["events"], [])

    def test_declared_range_is_enforced_not_clamped(self):
        with self.assertRaisesRegex(ValueError, "above the declared range"):
            stream().append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                   timestamp_ms=10, quality="valid", value=10001)

    def test_unknown_signal_and_clock_mismatch_refused(self):
        target = stream()
        with self.assertRaisesRegex(ValueError, "unknown signal key"):
            target.append_signal(signal_key_value='["nope",1,"x","y","z"]',
                                 timestamp_clock_domain="sim.elapsed", timestamp_ms=10,
                                 quality="valid", value=1)
        # A domain no signal declares is refused as undeclared. That is the truer statement about the
        # input, and it is a different gate from the per-signal comparison below, which the old
        # fixture never reached because "other.clock" is undeclared in this catalog.
        with self.assertRaisesRegex(ValueError, "unknown clock domain"):
            target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="other.clock",
                                 timestamp_ms=10, quality="valid", value=1)
        # The mismatch gate proper: the domain is declared, but by another signal, so it cannot be
        # stamped onto this one. Only this shape reaches the comparison.
        cross = stream(definitions=(PWM, FLAG, ALT))
        for key, stamp in ((PWM_KEY, "dev.uptime"), (ALT_KEY, "sim.elapsed")):
            with self.subTest(clock=stamp):
                with self.assertRaisesRegex(ValueError, "clock domain mismatch"):
                    cross.append_signal(signal_key_value=key, timestamp_clock_domain=stamp,
                                        timestamp_ms=10, quality="valid", value=1)
        # A refused stamp retains nothing, so it cannot leak into the series or the recording.
        self.assertEqual(cross.as_recording()["events"], [])
        self.assertEqual(cross.series(PWM_KEY)["points"], [])

    def test_clock_may_not_move_backwards_within_a_domain(self):
        target = stream()
        target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                             timestamp_ms=20, quality="valid", value=1)
        with self.assertRaisesRegex(ValueError, "moved backwards"):
            target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                 timestamp_ms=19, quality="valid", value=2)

    def test_timestamp_must_be_an_integer_millisecond(self):
        with self.assertRaises(ValueError):
            stream().append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                   timestamp_ms=10.5, quality="valid", value=1)


class RetentionTests(unittest.TestCase):
    def test_evictions_are_counted_and_sequence_keeps_counting(self):
        target = stream(capacity=2)
        for index in range(3):
            target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                                 timestamp_ms=10 + index, quality="valid", value=index)
        recording = target.as_recording()
        self.assertEqual(recording["capacity"], 2)
        self.assertEqual(recording["dropped"], 1)
        self.assertEqual(recording["droppedSignals"], 1)
        self.assertEqual([event["sequence"] for event in recording["events"]], [1, 2])
        self.assertLessEqual(recording["droppedSignals"], recording["dropped"])
        self.assertEqual(len(recording["events"]), recording["capacity"])

    def test_partial_stream_reports_no_evictions(self):
        recording = stream(capacity=5).as_recording()
        self.assertEqual((recording["dropped"], recording["droppedSignals"], recording["events"]),
                         (0, 0, []))


class SeriesReadTests(unittest.TestCase):
    def test_freshness_is_derived_at_read_time_not_rewritten(self):
        target = stream()
        target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                             timestamp_ms=100, quality="valid", value=40)
        self.assertEqual(target.series(PWM_KEY)["points"],
                         [{"sequence": 0, "clock_domain": "sim.elapsed", "time_ms": 100,
                           "quality": "valid", "value": 40}])
        self.assertEqual(target.series(PWM_KEY, now_ms=600)["points"],
                         [{"sequence": 0, "clock_domain": "sim.elapsed", "time_ms": 100,
                           "quality": "stale", "value": None}])
        self.assertEqual(target.series(PWM_KEY)["points"][0]["quality"], "valid")

    def test_recording_refuses_to_narrow_an_integer(self):
        wide = dict(PWM, localId="counter.raw", min=0, max=2 ** 62, staleAfterMs=None)
        target = stream(definitions=(wide,))
        key = signal_key(wide)
        target.append_signal(signal_key_value=key, timestamp_clock_domain="sim.elapsed",
                             timestamp_ms=1, quality="valid", value=STUDIO_SAFE_INTEGER + 1)
        self.assertEqual(target.series(key)["points"][0]["value"], STUDIO_SAFE_INTEGER + 1)
        with self.assertRaisesRegex(ValueError, "silently narrow"):
            target.as_recording()

    def test_snapshot_carries_provenance_and_states_no_authority(self):
        target = stream()
        target.append_signal(signal_key_value=PWM_KEY, timestamp_clock_domain="sim.elapsed",
                             timestamp_ms=10, quality="valid", value=1)
        record = target.snapshot()
        self.assertEqual(record["kind"], "measurement-stream")
        self.assertEqual(record["evidence_class"], "synthetic")
        self.assertEqual(len(record["payload_sha256"]), 64)
        self.assertIs(record["truncated"], False)
        self.assertIs(record["physical_authority"], False)
        self.assertEqual(record["acceptance"], "NOT RUN")


class ObservedEventTests(unittest.TestCase):
    def test_communication_event_states_its_route(self):
        event = stream().append_observed_event(
            kind="communication", source_id="ecu.body.lamp", event_id="uart-1", quality="valid",
            label="Observed ECU UART record; device-local uptime; no inferred network route",
            sender="ecu.body", receiver="host.bridge", channel="uart.0",
            timestamp_clock_domain="sim.elapsed", timestamp_ms=5)
        self.assertEqual(event["type"], "diagnostic")
        self.assertEqual(event["payload"]["schema"], "zarc-studio.observed-event/1")
        self.assertEqual(event["payload"]["kind"], "communication")

    def test_communication_without_a_route_is_refused(self):
        with self.assertRaisesRegex(ValueError, "states sender, receiver and channel"):
            stream().append_observed_event(kind="communication", source_id="ecu.body",
                                           event_id="uart-1", quality="valid", label="observed",
                                           timestamp_clock_domain="sim.elapsed", timestamp_ms=5)

    def test_runtime_event_may_not_invent_a_route(self):
        with self.assertRaisesRegex(ValueError, "only communication events carry route"):
            stream().append_observed_event(kind="runtime", source_id="sched.0", event_id="tick",
                                           quality="valid", label="observed", sender="a",
                                           timestamp_clock_domain="sim.elapsed", timestamp_ms=5)

    def test_clock_domain_bound_is_declared(self):
        self.assertEqual(MAX_CLOCK_DOMAINS, 64)


class ScopeTests(unittest.TestCase):
    def test_constructing_a_stream_for_a_target_operation_is_refused(self):
        for operation in ("target_actuation", "ecu_write", "clear_dtc_on_target"):
            with self.assertRaisesRegex(ValueError, "outside this mandate"):
                stream(operation=operation)


if __name__ == "__main__":
    unittest.main()
