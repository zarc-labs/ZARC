# SPDX-License-Identifier: Apache-2.0
"""ZARC-ADOPT-009 -- factory / end-of-line record mechanics owned by the fixture sources.

Requirement (G5): "Factory provisioning and end-of-line interfaces shall produce traceable
unit or replacement-unit verification records linking the approved product configuration,
serial identity, exact firmware/configuration identity and required test outcomes with
approved retention." Acceptance asks that a repeatable benign factory fixture creates a unit
record, and that a wrong version, a duplicate serial or incomplete mandatory tests prevent
acceptance, with the credential lifecycle following ZARC-ASR-005.

Honest scope. The sources named by the register row -- `engineering.simulation.diagnostic_events`,
`engineering.simulation.diagnostic_uds`, `engineering.simulation.diagnostic_doip` -- are synthetic
host fixtures. None of them provisions a physical unit, mints or checks a serial number, or
enforces a retention schedule; the native end-of-line path keeps that obligation. What these
three modules genuinely own is the record mechanics the requirement is made of, and that is what
this file pins:

* `diagnostic_events.save_event_history` / `load_event_history` / `EventManager.restore` produce
  an explicit, digest-bound retention record whose identity is the digest of the event-policy and
  function configuration, and refuse a record made under a different configuration -- the
  "wrong version prevents acceptance" mechanic, exercised on the fixture's own refusal.
* `EventManager.observe` can only report a function `AVAILABLE` when every mandatory dependency
  test reached `PASSED`; an incomplete or confirmed-faulted set yields `UNKNOWN`/`INHIBITED`.
* `ReadOnlyUDS.catalog_descriptor` binds every identifier and diagnostic-code mapping to the
  digest of its recorded bytes, and `ReadOnlyUDS.exchange` / `doip.Session.handle` refuse a
  request without authority, the DoIP route being torn down rather than merely declined.

Every assertion below is on a value the implementation returned or a message it raised; the
anti-vacuity methods neutralise the exact guard in memory and show the same assertion going red.
"""
import importlib
import importlib.util
import inspect
import itertools
import pathlib
import struct
import sys
import tempfile
import unittest

from engineering.simulation import diagnostic_events, diagnostic_uds

REQUIREMENT = "ZARC-ADOPT-009"
CODES = ("FIXTURE_EOL_MAIN", "FIXTURE_EOL_SECOND")
DTC_MAP = {0x000019: 0xF1A0}
COUNTER = itertools.count()


def mutant(module, old, new):
    """Run an in-memory copy of `module`'s source with the single guard `old` replaced.

    Nothing on disk changes: the edited text is compiled here and executed into a fresh
    module object registered under a private name, so the real `engineering.simulation.*`
    import stays untouched. Callers must drop the result with `unload`.
    """
    path = pathlib.Path(inspect.getsourcefile(module))
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise AssertionError(f"{REQUIREMENT}: anti-vacuity target is not a unique source span: {old!r}")
    spec = importlib.util.spec_from_file_location(
        f"engineering.simulation._wb_a_adopt009_{next(COUNTER)}", path)
    copy = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = copy
    try:
        exec(compile(text.replace(old, new), str(path), "exec"), copy.__dict__)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return copy


def unload(module):
    sys.modules.pop(module.__name__, None)


def refusal(action):
    """Return the ValueError message `action` raises, or None when it returns normally.

    Returning the message lets an assertion name which guard fired instead of only
    that something failed.
    """
    try:
        action()
    except ValueError as error:
        return str(error)
    return None


def station(manager_module, *, pass_samples=1, fail_samples=2):
    """Build one benign factory station: two mandatory tests, one required function."""
    policies = [manager_module.EventPolicy(code, fail_samples=fail_samples,
                                           pass_samples=pass_samples, aging_cycles=3,
                                           stale_ms=60_000) for code in CODES]
    return manager_module.EventManager(policies, {"FIXTURE_EOL_FUNCTION": list(CODES)})


class RetentionRecordIdentityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.record_path = pathlib.Path(self.directory.name) / "unit-history.json"

    def _run_mandatory_tests(self, manager):
        """Store one confirmed episode on the first mandatory test, pass the second."""
        manager.sample(CODES[0], failed=True, now=100, measurement=42)
        manager.sample(CODES[0], failed=True, now=101, measurement=7)
        manager.sample(CODES[1], failed=False, now=102, measurement=None)
        return manager

    def test_history_record_is_reusable_only_under_its_own_configuration(self):
        first = self._run_mandatory_tests(station(diagnostic_events))
        digest = diagnostic_events.save_event_history(first, self.record_path, now=200)
        self.assertEqual(len(digest), 64, f"{REQUIREMENT}: retained record must carry a digest")
        # Same configuration: the retention record is accepted, and it restores stored
        # evidence while the measured health stays unknown -- retention is not acceptance.
        view = diagnostic_events.load_event_history(station(diagnostic_events),
                                                    self.record_path, digest, now=201)
        restored = view["events"][CODES[0]]
        self.assertTrue(restored["stored"], f"{REQUIREMENT}: retained episode must survive the record")
        self.assertEqual(restored["occurrences"], 1, f"{REQUIREMENT}: retained occurrence count must be exact")
        self.assertEqual(restored["freeze_frame"], {"fixture_time_ms": 101, "measurement": 7},
                         f"{REQUIREMENT}: retained freeze frame must be the recorded one")
        self.assertEqual(restored["status"], "UNKNOWN",
                         f"{REQUIREMENT}: a restored record must not resurrect a measured verdict")
        self.assertEqual(view["persistence"], "EXPLICIT_SNAPSHOT_ONLY",
                         f"{REQUIREMENT}: retention must stay explicit, not implicit persistence")
        # Different configuration identity (the station's pass criteria changed): refused.
        wrong_version = station(diagnostic_events, pass_samples=3)
        message = refusal(lambda: diagnostic_events.load_event_history(
            wrong_version, self.record_path, digest, now=201))
        self.assertEqual(message, "invalid snapshot identity",
                         f"{REQUIREMENT}: a record built under another configuration must be refused, got {message!r}")

    def test_incomplete_or_confirmed_mandatory_tests_never_report_available(self):
        manager = station(diagnostic_events)
        manager.sample(CODES[0], failed=False, now=10, measurement=None)
        incomplete = manager.observe(11)["availability"]["FIXTURE_EOL_FUNCTION"]
        self.assertEqual(incomplete, "UNKNOWN",
                         f"{REQUIREMENT}: one passed test of two mandatory ones must not read as available, got {incomplete!r}")
        manager.sample(CODES[1], failed=True, now=12, measurement=3)
        manager.sample(CODES[1], failed=True, now=13, measurement=4)
        faulted = manager.observe(14)["availability"]["FIXTURE_EOL_FUNCTION"]
        self.assertEqual(faulted, "INHIBITED",
                         f"{REQUIREMENT}: a confirmed mandatory fault must inhibit, got {faulted!r}")
        manager.sample(CODES[1], failed=False, now=15, measurement=None)
        complete = manager.observe(16)["availability"]["FIXTURE_EOL_FUNCTION"]
        self.assertEqual(complete, "AVAILABLE",
                         f"{REQUIREMENT}: completing every mandatory test must clear the inhibition, got {complete!r}")

    def test_neutralising_the_configuration_identity_guard_turns_refusal_red(self):
        """Anti-vacuity: `record["policy_sha256"] == self._identity()` is what refuses a record."""
        first = self._run_mandatory_tests(station(diagnostic_events))
        digest = diagnostic_events.save_event_history(first, self.record_path, now=200)
        real = refusal(lambda: diagnostic_events.load_event_history(
            station(diagnostic_events, pass_samples=3), self.record_path, digest, now=201))
        self.assertEqual(real, "invalid snapshot identity",
                         f"{REQUIREMENT}: the shipped guard must be the one refusing the stale record")
        permissive = mutant(diagnostic_events,
                            'record["policy_sha256"] == self._identity()', "True")
        try:
            wrong_version = station(permissive, pass_samples=3)
            accepted = refusal(lambda: permissive.load_event_history(
                wrong_version, self.record_path, digest, now=201))
            self.assertIsNone(accepted,
                              f"{REQUIREMENT}: with the identity guard removed the other-configuration record must slip through, got {accepted!r}")
            self.assertTrue(accepted is None or wrong_version.observe(202)["events"][CODES[0]]["stored"],
                            f"{REQUIREMENT}: the neutralised fixture must actually take on the foreign history")
        finally:
            unload(permissive)

    def test_neutralising_the_completion_guard_turns_inhibition_red(self):
        """Anti-vacuity: `all(s == "PASSED" ...)` is what withholds AVAILABLE from an incomplete set."""
        manager = station(diagnostic_events)
        manager.sample(CODES[0], failed=False, now=10, measurement=None)
        real = manager.observe(11)["availability"]["FIXTURE_EOL_FUNCTION"]
        self.assertEqual(real, "UNKNOWN",
                         f"{REQUIREMENT}: the shipped guard must keep an incomplete set un-available")
        permissive = mutant(diagnostic_events,
                            'all(s == "PASSED" for s in states.values())', "True")
        try:
            clone = station(permissive)
            clone.sample(CODES[0], failed=False, now=10, measurement=None)
            claimed = clone.observe(11)["availability"]["FIXTURE_EOL_FUNCTION"]
            self.assertEqual(claimed, "AVAILABLE",
                             f"{REQUIREMENT}: with the completion guard removed an incomplete mandatory set must read as available, got {claimed!r}")
        finally:
            unload(permissive)


class IdentityCatalogTests(unittest.TestCase):
    def setUp(self):
        self.records = {0xF1A0: b"fixture-configuration-identity", 0xF1B0: bytes(range(8))}
        self.catalog = diagnostic_uds.ReadOnlyUDS(self.records, DTC_MAP)

    def test_descriptor_binds_each_identity_to_the_recorded_bytes(self):
        descriptor = self.catalog.catalog_descriptor()
        self.assertEqual(descriptor["catalog_version"], diagnostic_uds.CATALOG_VERSION,
                         f"{REQUIREMENT}: the record must carry the catalog version it was built from")
        self.assertEqual(descriptor["dtc_mappings"][0x000019]["did"], self.catalog.dtc_mapping(0x000019),
                         f"{REQUIREMENT}: a diagnostic code must map to the identifier it resolves to")
        self.assertEqual(descriptor["dtc_mappings"][0x000019]["sha256"],
                         descriptor["identifiers"][0xF1A0]["sha256"],
                         f"{REQUIREMENT}: the mapping digest must be the digest of the bound record")
        # Binding has to be data-sensitive: one byte of recorded data changes that identifier's
        # digest and the whole descriptor, while re-keying the same data does not.
        altered = diagnostic_uds.ReadOnlyUDS({**self.records, 0xF1A0: b"fixture-configuration-identitX"},
                                             DTC_MAP)
        same_data = diagnostic_uds.ReadOnlyUDS(dict(reversed(list(self.records.items()))), DTC_MAP)
        self.assertNotEqual(altered.catalog_descriptor()["descriptor_sha256"],
                            descriptor["descriptor_sha256"],
                            f"{REQUIREMENT}: the descriptor digest must follow the recorded bytes")
        self.assertEqual(altered.catalog_descriptor()["identifiers"][0xF1B0]["sha256"],
                         descriptor["identifiers"][0xF1B0]["sha256"],
                         f"{REQUIREMENT}: only the changed identifier digest may move")
        self.assertEqual(same_data.catalog_descriptor()["descriptor_sha256"],
                         descriptor["descriptor_sha256"],
                         f"{REQUIREMENT}: the descriptor must be canonical, not insertion-order dependent")
        self.assertEqual(descriptor["acceptance"], "NOT RUN",
                         f"{REQUIREMENT}: the fixture record must not claim acceptance")

    def test_identity_read_without_authority_is_refused_with_security_denial(self):
        request = b"\x22\xf1\xa0"
        self.assertEqual(self.catalog.exchange(request, authorized=True)[:1], b"\x62",
                         f"{REQUIREMENT}: an authorized identity read must return the recorded data")
        self.assertEqual(self.catalog.exchange(request, authorized=False), b"\x7f\x22\x33",
                         f"{REQUIREMENT}: an unauthorized identity read must be denied, not served")
        self.assertEqual(diagnostic_uds.NEGATIVE_RESPONSES[0x33], "security_access_denied",
                         f"{REQUIREMENT}: the denial code must be the security-access denial")

    def test_neutralising_the_authority_guard_turns_denial_red(self):
        """Anti-vacuity: `if authorized is not True` is what withholds the catalog record."""
        permissive = mutant(diagnostic_uds, "if authorized is not True:", "if False:")
        try:
            self.assertEqual(self.catalog.exchange(b"\x22\xf1\xa0", authorized=False), b"\x7f\x22\x33",
                             f"{REQUIREMENT}: the real catalog must still deny an unauthorized read")
            served = permissive.ReadOnlyUDS(self.records, DTC_MAP).exchange(b"\x22\xf1\xa0",
                                                                           authorized=False)
            self.assertTrue(served.startswith(b"\x62"),
                            f"{REQUIREMENT}: with the authority guard removed the read must be served, got {served[:1]!r}")
        finally:
            unload(permissive)


class RouteActivationTests(unittest.TestCase):
    def _session(self, module, clock):
        catalog = diagnostic_uds.ReadOnlyUDS({0xF1A0: b"identity"})
        return module.Session(module.FIXTURE_TESTER, module.FIXTURE_ENTITY,
                              lambda request: catalog.exchange(request, authorized=True),
                              clock=lambda: clock[0])

    def _activation(self, module):
        return struct.pack("!HB", module.FIXTURE_TESTER, 0) + bytes(4)

    def test_eol_route_requires_authority_and_refuses_a_replayed_activation(self):
        from engineering.simulation import diagnostic_doip
        clock = [0]
        session = self._session(diagnostic_doip, clock)
        message = refusal(lambda: session.handle(0x0005, self._activation(diagnostic_doip),
                                                 authorized=False))
        self.assertEqual(message, "diagnostic route authority absent",
                         f"{REQUIREMENT}: an unauthenticated activation must be refused, got {message!r}")
        self.assertTrue(session.closed,
                        f"{REQUIREMENT}: an unauthenticated activation must close the route, not leave it usable")
        replay = self._session(diagnostic_doip, clock)
        ack = replay.handle(0x0005, self._activation(diagnostic_doip), authorized=True)
        self.assertEqual(ack, (diagnostic_doip.encode(0x0006, struct.pack("!HHB4x",
                         diagnostic_doip.FIXTURE_TESTER, diagnostic_doip.FIXTURE_ENTITY, 0x10)),),
                         f"{REQUIREMENT}: the first activation must acknowledge the allocated route")
        message = refusal(lambda: replay.handle(0x0005, self._activation(diagnostic_doip),
                                                authorized=True))
        self.assertEqual(message, "duplicate route activation",
                         f"{REQUIREMENT}: a replayed activation on an already-bound route must be refused, got {message!r}")
        self.assertTrue(replay.closed,
                        f"{REQUIREMENT}: a duplicate activation must invalidate the route")


if __name__ == "__main__":
    unittest.main()
