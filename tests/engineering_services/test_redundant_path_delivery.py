# SPDX-License-Identifier: Apache-2.0
"""ZARC-NET-010 -- duplicate, path-quality, recovery and delivery rules the fixtures own.

Requirement (G4): "ZARC shall define duplicate handling, path quality, recovery and delivery
guarantees for redundant network paths independently of application authority." Acceptance: a
benign test removes each path independently and restores it, and duplicates and stale data are
handled per the approved contract.

What is genuinely owned here. `engineering.simulation.communication_session` models two
independent paths with per-path availability, a bounded queue, an epoch that advances when a path
goes and comes back, and a freshness budget that expires stale data instead of exporting it.
`engineering.simulation.mailbox_transport` refuses traffic that carries a stale generation stamp
and discards pending old-generation data on restart. `engineering.simulation.transport_budget`
refuses a delivery-accounting capture that repeats an ordinal or repeats a field.
`engineering.simulation.transport_contracts` is the *definition* half of the requirement: every
binding's ordering, delivery and recovery-outcome declaration must come from a bounded
vocabulary and cover the whole failure inventory, and no binding is allowed to claim more than
the selected fixture delivers.

Residual, stated rather than asserted away: none of these modules moves a real redundant network
path. Physical path failover, duplicate suppression inside a provider, and any guarantee measured
on a target stay with the linked native tests (`src/runtime/core/tests/test_redundant_replica.c`,
`test_redundant_loopback.c`) and the provider adapters; `conformance()` itself reports
`production_transport_conformance: NOT RUN`. The session and mailbox also do not model application
authority at all, so "independently of application authority" is covered only in the negative
sense: these path rules are enforced with no authority input anywhere in their signatures.
"""
import hashlib
import importlib.util
import inspect
import itertools
import json
import pathlib
import sys
import unittest

from engineering.simulation import (communication_session, mailbox_transport, transport_budget,
                                    transport_contracts)
from engineering.simulation.communication_session import CommunicationSession, Link
from engineering.simulation.mailbox_transport import Mailbox
from engineering.simulation.service_ipc import MAX_FRAME
from engineering.simulation.transport_contracts import admit

REQUIREMENT = "ZARC-NET-010"
COUNTER = itertools.count()

PLAN = {"schema": "zarc.transport-budget/1", "line_bps": 1_000_000, "window_ns": 10_000_000,
        "max_wire_permille": 500, "max_processing_permille": 400, "max_latency_ns": 8_000_000,
        "queue_capacity": 4, "max_offered": 8}
BOUNDED_CLAIMS = ("NO_RETRY", "OR_UNKNOWN", "MAY_DUPLICATE", "NOT_EXACTLY_ONCE", "REJECT_MULTIPLE")


def module_copy(module, edits=()):
    """Run an in-memory copy of `module`'s source with each `(old, new)` guard edit applied.

    `edits` may be empty, which yields a pristine copy whose module-level tables can be rebound
    by the test without touching the shipped file. Nothing in `src/` is modified on disk; the
    caller drops the copy with `unload`.
    """
    path = pathlib.Path(inspect.getsourcefile(module))
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        if text.count(old) != 1:
            raise AssertionError(f"{REQUIREMENT}: anti-vacuity target is not a unique source span: {old!r}")
        text = text.replace(old, new)
    spec = importlib.util.spec_from_file_location(
        f"engineering.simulation._wb_a_net010_{next(COUNTER)}", path)
    copy = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = copy
    try:
        exec(compile(text, str(path), "exec"), copy.__dict__)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return copy


def unload(module):
    sys.modules.pop(module.__name__, None)


def refusal(action):
    """Return the ValueError message `action` raises, or None when it returns normally."""
    try:
        action()
    except ValueError as error:
        return str(error)
    return None


def session_of(*links):
    session = CommunicationSession(links)
    session.start()
    return session


class PathLossRecoveryTests(unittest.TestCase):
    def test_each_path_fails_and_recovers_without_affecting_the_other(self):
        session = session_of(Link("primary", "canfd", ("sensor", "body"), 4, 2),
                             Link("backup", "lin", ("body", "lamp")))
        session.send("primary", "sensor", "body", b"up-1")
        session.send("backup", "body", "lamp", b"up-2")
        self.assertEqual(sorted(event["link"] for event in session.step()), ["backup", "primary"],
                         f"{REQUIREMENT}: both redundant paths must deliver while both are up")
        session.send("primary", "sensor", "body", b"in-flight")
        session.set_link("primary", False)
        message = refusal(lambda: session.send("primary", "sensor", "body", b"queued"))
        self.assertEqual(message, "link unavailable",
                         f"{REQUIREMENT}: a removed path must refuse new traffic, got {message!r}")
        session.send("backup", "body", "lamp", b"still-up")
        survivors = session.step()
        self.assertEqual([event["link"] for event in survivors], ["backup"],
                         f"{REQUIREMENT}: the surviving path must keep running while the other is out")
        links = session.observe()["links"]
        self.assertEqual(links["primary"]["invalidated"], 1,
                         f"{REQUIREMENT}: the message queued on the failed path must be accounted as invalidated")
        self.assertEqual(links["primary"]["delivered"], 1,
                         f"{REQUIREMENT}: losing one path must not rewrite the other path's delivery history")
        self.assertEqual(links["backup"]["delivered"], 2)
        self.assertFalse(links["primary"]["up"])
        # Recovery: the path comes back on a new generation; pre-loss data is gone.
        session.set_link("primary", True)
        session.send("primary", "sensor", "body", b"recovered")
        recovered = session.step()
        self.assertEqual([event["link"] for event in recovered], ["primary"],
                         f"{REQUIREMENT}: a restored path must deliver again")
        self.assertEqual(recovered[0]["epoch"], 2,
                         f"{REQUIREMENT}: loss plus restoration must advance the path generation")
        self.assertEqual(recovered[0]["payload"], b"recovered".hex(),
                         f"{REQUIREMENT}: the restored path must carry post-recovery data only")
        self.assertEqual(session.observe()["links"]["primary"]["delivered"], 2,
                         f"{REQUIREMENT}: post-recovery delivery must be counted on the restored path")

    def test_stale_data_expires_instead_of_being_exported(self):
        session = session_of(Link("slow", "can", ("a", "b"), 16, 2))
        session.send("slow", "a", "b", b"old")
        self.assertEqual(session.step(3), [],
                         f"{REQUIREMENT}: data older than the freshness budget must not be delivered")
        self.assertEqual(session.observe()["links"]["slow"]["expired"], 1,
                         f"{REQUIREMENT}: expired data must be counted, not silently dropped")
        self.assertEqual(session.observe()["links"]["slow"]["latest"], [],
                         f"{REQUIREMENT}: no stale observation may remain exportable")
        session.send("slow", "a", "b", b"fresh")
        fresh = session.step(2)
        self.assertEqual(len(fresh), 1, f"{REQUIREMENT}: data inside the budget must still be delivered")
        self.assertEqual(fresh[0]["age_ticks"], 2, f"{REQUIREMENT}: delivered age must be reported")
        self.assertEqual(fresh[0]["validity"], "VALID_LOGICAL_ONLY",
                         f"{REQUIREMENT}: a simulated delivery must not be stamped as physical evidence")
        self.assertEqual(session.observe()["links"]["slow"]["latest"][0]["payload"], b"fresh".hex(),
                         f"{REQUIREMENT}: the freshest observation per pair is what remains")
        session.step()
        self.assertEqual(session.observe()["links"]["slow"]["latest"], [],
                         f"{REQUIREMENT}: the exported view must age the observation out in turn")

    def test_neutralising_the_path_availability_guard_turns_refusal_red(self):
        """Anti-vacuity: `require(state["up"], "link unavailable")` is what stops sends on a lost path."""
        session = session_of(Link("primary", "can", ("a", "b"), 4, 2))
        session.set_link("primary", False)
        self.assertEqual(refusal(lambda: session.send("primary", "a", "b", b"x")), "link unavailable",
                         f"{REQUIREMENT}: the shipped guard must refuse the removed path")
        permissive = module_copy(communication_session,
                                 [('require(state["up"], "link unavailable")', 'require(True, "link unavailable")')])
        try:
            clone = permissive.CommunicationSession((permissive.Link("primary", "can", ("a", "b"), 4, 2),))
            clone.start()
            clone.set_link("primary", False)
            self.assertIsNone(refusal(lambda: clone.send("primary", "a", "b", b"x")),
                              f"{REQUIREMENT}: with the guard removed the removed path must accept traffic")
            self.assertEqual(clone.step(), [], f"{REQUIREMENT}: the accepted message sits on a path CI reports as down")
        finally:
            unload(permissive)

    def test_neutralising_the_freshness_guard_turns_expiry_red(self):
        """Anti-vacuity: `if age > link.ttl_ticks:` is what keeps stale data out of the delivery set."""
        session = session_of(Link("slow", "can", ("a", "b"), 16, 2))
        session.send("slow", "a", "b", b"old")
        self.assertEqual(session.step(3), [], f"{REQUIREMENT}: the shipped guard must expire the stale send")
        permissive = module_copy(communication_session, [("if age > link.ttl_ticks:", "if False:")])
        try:
            clone = permissive.CommunicationSession((permissive.Link("slow", "can", ("a", "b"), 16, 2),))
            clone.start()
            clone.send("slow", "a", "b", b"old")
            stale = clone.step(3)
            self.assertEqual(len(stale), 1, f"{REQUIREMENT}: with the guard removed the stale message must be delivered, got {len(stale)}")
            self.assertEqual(stale[0]["age_ticks"], 3, f"{REQUIREMENT}: the stale delivery is three ticks past a two-tick budget")
        finally:
            unload(permissive)


class DuplicateAccountingTests(unittest.TestCase):
    def capture(self, requests, offered):
        return {"schema": "zarc.transport-capture/1", "plan_sha256": transport_budget._digest(PLAN),
                "source_commit": "a" * 40, "evidence_sha256": "b" * 64,
                "window_uncertainty_ns": 100_000, "wire_bits": 1000, "processing_ns": 1_000_000,
                "queue_high_water": 2, "offered": offered, "requests": requests}

    def test_duplicate_delivery_entries_are_refused_in_a_complete_capture(self):
        clean = self.capture([{"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 3_000_000,
                               "uncertainty_ns": 100_000},
                              {"ordinal": 2, "outcome": "ADMITTED", "latency_ns": 4_000_000,
                               "uncertainty_ns": 0}], 2)
        report = transport_budget.evaluate_transport_budget(PLAN, clean)
        self.assertEqual(report["status"], "WITHIN_BUDGET",
                         f"{REQUIREMENT}: a complete non-duplicated capture must evaluate, got {report['status']}")
        self.assertEqual(report["missing_ordinals"], [], f"{REQUIREMENT}: the offered inventory must be fully accounted")
        self.assertEqual([row["ordinal"] for row in report["requests"]], [1, 2],
                         f"{REQUIREMENT}: each offered request appears exactly once in the report")
        duplicated = self.capture([{"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 3_000_000,
                                    "uncertainty_ns": 100_000},
                                   {"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 4_000_000,
                                    "uncertainty_ns": 0}], 2)
        message = refusal(lambda: transport_budget.evaluate_transport_budget(PLAN, duplicated))
        self.assertEqual(message, "ambiguous request classification",
                         f"{REQUIREMENT}: a capture that repeats an ordinal must be refused, got {message!r}")

    def test_duplicate_field_in_the_retained_export_is_refused(self):
        requests = [{"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 3_000_000, "uncertainty_ns": 0}]
        body = json.dumps({"schema": "zarc.transport-capture/1",
                           "plan_sha256": transport_budget._digest(PLAN), "source_commit": "a" * 40,
                           "window_uncertainty_ns": 100_000, "wire_bits": 1000,
                           "processing_ns": 1_000_000, "queue_high_water": 2, "offered": 1,
                           "requests": requests}, separators=(",", ":"))
        tampered = body.replace('"offered":1', '"offered":1,"offered":1').encode("utf-8")
        message = refusal(lambda: transport_budget.evaluate_capture_bytes(
            PLAN, tampered, expected_evidence_sha256=hashlib.sha256(tampered).hexdigest(),
            expected_source_commit="a" * 40))
        self.assertEqual(message, "duplicate capture field",
                         f"{REQUIREMENT}: a retained export that repeats a field must be refused, got {message!r}")
        honest = body.encode("utf-8")
        accepted = transport_budget.evaluate_capture_bytes(
            PLAN, honest, expected_evidence_sha256=hashlib.sha256(honest).hexdigest(),
            expected_source_commit="a" * 40)
        self.assertEqual(accepted["capture_byte_identity"], "MATCH",
                         f"{REQUIREMENT}: the same evaluator accepts the byte-identical export")
        self.assertEqual(accepted["status"], "WITHIN_BUDGET")

    def test_neutralising_the_duplicate_ordinal_guard_turns_refusal_red(self):
        """Anti-vacuity: `ordinal in rows` is what refuses a capture that double-counts a request."""
        duplicated = self.capture([{"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 3_000_000,
                                    "uncertainty_ns": 100_000},
                                   {"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 4_000_000,
                                    "uncertainty_ns": 0}], 2)
        self.assertEqual(refusal(lambda: transport_budget.evaluate_transport_budget(PLAN, duplicated)),
                         "ambiguous request classification",
                         f"{REQUIREMENT}: the shipped guard must refuse the repeated ordinal")
        permissive = module_copy(transport_budget, [("if ordinal in rows", "if False")])
        try:
            collapse = permissive.evaluate_transport_budget(PLAN, duplicated)
            self.assertEqual([row["ordinal"] for row in collapse["requests"]], [1],
                             f"{REQUIREMENT}: with the guard removed the duplicate must silently overwrite its own row")
            self.assertEqual(collapse["missing_ordinals"], [2],
                             f"{REQUIREMENT}: and the double-counted request must masquerade as an unaccounted one")
        finally:
            unload(permissive)

    def test_neutralising_the_duplicate_key_hook_turns_refusal_red(self):
        """Anti-vacuity: `if key in result:` inside `_unique_capture_fields` is what refuses the export."""
        raw = json.dumps({"schema": "zarc.transport-capture/1",
                          "plan_sha256": transport_budget._digest(PLAN), "source_commit": "a" * 40,
                          "window_uncertainty_ns": 100_000, "wire_bits": 1000,
                          "processing_ns": 1_000_000, "queue_high_water": 2, "offered": 1,
                          "requests": [{"ordinal": 1, "outcome": "ADMITTED", "latency_ns": 3_000_000,
                                        "uncertainty_ns": 0}]}, separators=(",", ":")).encode("utf-8")
        tampered = raw.replace(b'"offered":1', b'"offered":1,"offered":1')
        digest = hashlib.sha256(tampered).hexdigest()
        self.assertEqual(refusal(lambda: transport_budget.evaluate_capture_bytes(
            PLAN, tampered, expected_evidence_sha256=digest, expected_source_commit="a" * 40)),
            "duplicate capture field", f"{REQUIREMENT}: the shipped hook must refuse the repeated field")
        permissive = module_copy(transport_budget, [("if key in result:", "if False:")])
        try:
            accepted = refusal(lambda: permissive.evaluate_capture_bytes(
                PLAN, tampered, expected_evidence_sha256=digest, expected_source_commit="a" * 40))
            self.assertNotEqual(accepted, "duplicate capture field",
                                f"{REQUIREMENT}: with the hook neutralised the repeated field must survive parsing")
            self.assertIsNone(accepted, f"{REQUIREMENT}: the neutralised reader should evaluate the export")
        finally:
            unload(permissive)


class DeliveryDeclarationTests(unittest.TestCase):
    def test_redundant_path_claims_are_bounded_by_declaration(self):
        zenoh = admit("zenoh", "eclipse-zenoh-1.6.2", ("call",), 128)
        self.assertEqual(zenoh.delivery, "REJECT_MULTIPLE_OR_MISSING_REPLIES",
                         f"{REQUIREMENT}: a reply-correlated binding must declare its duplicate posture")
        mqtt = admit("mqtt", "mqtt-3.1.1+paho-2.1.0", ("call", "publish"), 128)
        self.assertEqual(mqtt.delivery, "QOS1_MAY_DUPLICATE_PROVIDER_CACHE_NOT_DURABLE",
                         f"{REQUIREMENT}: a duplicating binding may not be declared as exactly-once")
        self.assertEqual(dict(mqtt.failure_mapping)["reset"], "EXPLICIT_REHANDSHAKE_REQUIRED",
                         f"{REQUIREMENT}: recovery after a reset must be declared as explicit re-handshake")
        self.assertEqual(dict(mqtt.failure_mapping)["timeout"], "UNKNOWN_SESSION_INVALIDATED_NO_RETRY",
                         f"{REQUIREMENT}: a timeout must be declared unknown-without-retry, not retried")
        for request, expected in ((("unix-stream", "zarc-fixture/1", ("call",), MAX_FRAME + 1),
                                   "invalid selected request"),
                                  (("mqtt", "mqtt-3.1.1+paho-2.1.0", ("teleport",), 128),
                                   "selected contract not supported"),
                                  (("mqtt", "no-such-edition", ("call",), 128),
                                   "unsupported provider edition")):
            with self.subTest(binding=request[0], case=expected):
                self.assertEqual(refusal(lambda: admit(*request)), expected,
                                 f"{REQUIREMENT}: an out-of-contract request must be refused as {expected!r}")
        report = transport_contracts.conformance()
        self.assertEqual(len(report["contracts"]), len(transport_contracts.contracts()),
                         f"{REQUIREMENT}: every published binding must be conformance-checked")
        self.assertEqual({record["status"] for record in report["contracts"]}, {"DECLARED_CONFORMANT"},
                         f"{REQUIREMENT}: conformance is declared for the selected fixture only")
        for record in report["contracts"]:
            with self.subTest(binding=record["id"]):
                self.assertTrue(any(claim in record["delivery"] for claim in BOUNDED_CLAIMS),
                                f"{REQUIREMENT}: {record['id']} declares an unqualified delivery guarantee: {record['delivery']}")
                self.assertEqual(set(record["failure_mapping"]),
                                 {name for name, _ in transport_contracts.FAILURES},
                                 f"{REQUIREMENT}: {record['id']} must map the whole failure inventory")
        self.assertEqual(report["production_transport_conformance"], "NOT RUN",
                         f"{REQUIREMENT}: the declaration must not stand in for measured transport conformance")

    def test_neutralising_the_delivery_vocabulary_guard_turns_refusal_red(self):
        """Anti-vacuity: the bounded DELIVERY_VOCABULARY is what refuses an invented delivery claim."""
        stray = {**transport_contracts.DETAILS,
                 "mqtt": ("TOKEN_CORRELATION", "EXACTLY_ONCE_GUARANTEED",
                          "FINITE_QOS1_ACK_AND_REPLY_WAIT")}
        guarded = module_copy(transport_contracts)
        guarded.DETAILS = stray
        self.assertEqual(refusal(guarded.conformance),
                         "delivery declaration outside the bounded vocabulary",
                         f"{REQUIREMENT}: the shipped guard must refuse an undeclared delivery token")
        permissive = module_copy(transport_contracts,
                                 [("if c.delivery not in DELIVERY_VOCABULARY:", "if False:")])
        try:
            permissive.DETAILS = stray
            passed = permissive.conformance()
            claimed = [r for r in passed["contracts"] if r["id"] == "mqtt"][0]["delivery"]
            self.assertEqual(claimed, "EXACTLY_ONCE_GUARANTEED",
                             f"{REQUIREMENT}: with the guard removed the invented claim must be published as conformant")
        finally:
            unload(guarded)
            unload(permissive)


class GenerationRecoveryTests(unittest.TestCase):
    def test_replayed_generation_cannot_enter_the_current_queue(self):
        mailbox = Mailbox(capacity=2, max_bytes=8)
        epoch, producer, consumer = mailbox.handles()
        self.assertEqual(mailbox.send(producer, epoch, b"first"), "QUEUED",
                         f"{REQUIREMENT}: an in-generation send must be accepted")
        self.assertEqual(mailbox.send(producer, epoch, b"second"), "QUEUED")
        self.assertEqual(mailbox.send(producer, epoch, b"third"), "BUSY",
                         f"{REQUIREMENT}: a full path must report backpressure instead of dropping silently")
        first = mailbox.receive(consumer, epoch)
        self.assertEqual((first.epoch, first.sequence), (epoch, 1),
                         f"{REQUIREMENT}: a delivered message must carry the identity a peer deduplicates on")
        restored = mailbox.restart()
        self.assertEqual(restored, epoch + 1, f"{REQUIREMENT}: recovery must advance the generation")
        self.assertEqual(refusal(lambda: mailbox.receive(consumer, restored)),
                         "consumer or generation refused",
                         f"{REQUIREMENT}: the pre-recovery consumer capability must stop working")
        _, _, restored_consumer = mailbox.handles()
        self.assertIsNone(mailbox.receive(restored_consumer, restored),
                          f"{REQUIREMENT}: pending old-generation data must be discarded on recovery")
        new_epoch, new_producer, new_consumer = mailbox.handles()
        message = refusal(lambda: mailbox.send(new_producer, epoch, b"replay"))
        self.assertEqual(message, "producer or generation refused",
                         f"{REQUIREMENT}: a current handle must not accept a stale generation stamp, got {message!r}")
        self.assertEqual(mailbox.send(new_producer, new_epoch, b"replay"), "QUEUED",
                         f"{REQUIREMENT}: the same payload in the live generation must be accepted")
        delivered = mailbox.receive(new_consumer, new_epoch)
        self.assertEqual((delivered.epoch, delivered.sequence), (new_epoch, 1),
                         f"{REQUIREMENT}: post-recovery numbering must restart inside the new generation")
        self.assertEqual(refusal(lambda: mailbox.send(new_producer, new_epoch, b"x" * 9)),
                         "message bounds",
                         f"{REQUIREMENT}: the restored path must still enforce its size bound")

    def test_neutralising_the_generation_guard_turns_refusal_red(self):
        """Anti-vacuity: `epoch != self._epoch` in `Mailbox.send` is what refuses the stale generation."""
        mailbox = Mailbox(capacity=2, max_bytes=8)
        epoch, producer, _ = mailbox.handles()
        mailbox.restart()
        _, current, _ = mailbox.handles()
        self.assertEqual(refusal(lambda: mailbox.send(current, epoch, b"replay")),
                         "producer or generation refused",
                         f"{REQUIREMENT}: the shipped guard must refuse the stale generation stamp")
        permissive = module_copy(mailbox_transport, [(
            "if handle is not self._producer or type(epoch) is not int or epoch != self._epoch:",
            "if handle is not self._producer or type(epoch) is not int:")])
        try:
            clone = permissive.Mailbox(capacity=2, max_bytes=8)
            start, clone_producer, _ = clone.handles()
            clone.restart()
            _, live_producer, _ = clone.handles()
            accepted = refusal(lambda: clone.send(live_producer, start, b"replay"))
            self.assertIsNone(accepted,
                              f"{REQUIREMENT}: with the generation check removed the stale stamp must be accepted, got {accepted!r}")
            self.assertEqual(len(clone._queue), 1, f"{REQUIREMENT}: the stale-generation message must have entered the live queue")
        finally:
            unload(permissive)


if __name__ == "__main__":
    unittest.main()
