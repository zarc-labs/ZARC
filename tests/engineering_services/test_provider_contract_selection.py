# SPDX-License-Identifier: Apache-2.0
"""Behavioural coverage for versioned provider contracts and crypto provider selection.

Rows:
  ZARC-PL-018 (G2) - versioned native/vendor provider contracts declaring
      supported operations, memory and timeout capabilities.
      Implementation: engineering.services.component_contract and
      engineering.services.composition.
  ZARC-ASR-014 (G4) - cryptographic provider interface with controlled
      algorithm and key-format selection that cannot be silently weakened.
      Implementation: engineering.services.trust.

Precision and buffer-alignment capability terms are absent from the Python
candidates (they exist only in the native accelerator contract); see the
findings file for that partial-coverage statement.
"""
import inspect
import hashlib
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from engineering.local_exchange.serialization import sha256_object, sha256_bytes
from engineering.services import component_contract, composition, trust
from engineering.services.component_contract import compose
from engineering.services.composition import CompositionRejection, resolve_service_configuration
from engineering.services.trust import (MAX_KEY, MAX_RECORD, openssl, sign_development,
                                        verify_detached)

DIGEST = "a" * 64
PORT_TYPE = "b" * 64
IMPL = "c" * 64


def neutralise(module, obsolete, replacement):
    """Return a module namespace whose single named guard has been relaxed."""
    source = Path(inspect.getsourcefile(module)).read_text(encoding="utf-8-sig")
    if obsolete not in source:
        raise AssertionError(f"anti-vacuity anchor disappeared from {module.__name__}: {obsolete!r}")
    namespace = {"__name__": f"{module.__name__}_neutralised", "__package__": module.__package__}
    exec(compile(source.replace(obsolete, replacement, 1),
                 f"<neutralised {module.__name__}>", "exec"), namespace)
    return namespace


def component(cid, ports, dependencies=(), release="1.0.0"):
    return {"schema": "zarc.component-contract/1", "id": cid, "release": release,
            "ports": ports,
            "runnables": [{"id": cid + ".tick", "trigger": "periodic", "trigger_port": None,
                           "period_ticks": 10, "deadline_ticks": 8, "execution_ticks": 2}],
            "allocation": {"ram_bytes": 100, "flash_bytes": 100, "cpu_permille": 20},
            "resources": [cid + ".buf"], "lifecycle": dict.fromkeys(("start", "stop", "pause",
                                                                    "resume"), 10),
            "dependencies": list(dependencies), "criticality": "noncritical",
            "failure_disposition": "stop", "state_schema_sha256": DIGEST, "maintainer": "owner"}


def port(direction, name=None, required=None):
    return {"id": name or direction, "direction": direction, "type_sha256": PORT_TYPE,
            "required": direction == "in" if required is None else required}


def bindings(contracts):
    return {c["id"]: {"contract_sha256": sha256_object(c), "implementation_sha256": IMPL,
                      "maintainer": "supplier"} for c in contracts}


class ProviderContractAdmissionTests(unittest.TestCase):
    """ZARC-PL-018: a provider contract is versioned, pinned and capability-bounded."""

    def setUp(self):
        self.budgets = {"ram_bytes": 500, "flash_bytes": 500, "cpu_permille": 100}
        self.producer = component("producer", [port("out")])
        self.consumer = component("consumer", [port("in")], ["producer"])
        self.routes = [{"source": "producer", "out": "out", "destination": "consumer", "in": "in"}]

    def admit(self, contracts, routes, implementations=None):
        return compose(contracts, routes, bindings(contracts) if implementations is None
                       else implementations, self.budgets)

    def test_contract_version_pin_and_implementation_rebinding(self):
        """ZARC-PL-018: only the admitted contract schema version resolves, and an
        implementation stays bound to the exact contract digest it was pinned to."""
        result = self.admit([self.producer, self.consumer], self.routes)
        self.assertEqual(result["schema"], "zarc.component-composition/1")
        self.assertEqual(result["contracts"], {"producer": sha256_object(self.producer),
                                               "consumer": sha256_object(self.consumer)},
                         msg="ZARC-PL-018: each provider contract is pinned by digest")
        self.assertEqual(result["order"], ["producer", "consumer"])
        migrated = deepcopy(self.consumer)
        migrated["release"] = "2.0.0"
        with self.assertRaisesRegex(ValueError, "implementation contract mismatch"):
            self.admit([self.producer, migrated], self.routes,
                       implementations=bindings([self.producer, self.consumer]))
        re_pinned = self.admit([self.producer, migrated], self.routes)
        self.assertEqual(re_pinned["contracts"]["producer"], result["contracts"]["producer"],
                         msg="ZARC-PL-018: migrating one provider version leaves the other pin alone")
        self.assertEqual(re_pinned["bindings_sha256"], result["bindings_sha256"],
                         msg="ZARC-PL-018: routes and composition data are unchanged by migration")
        self.assertNotEqual(re_pinned["contracts"]["consumer"], result["contracts"]["consumer"])
        self.assertEqual(re_pinned["implementation_conformance"], "NOT ASSESSED")
        off_version = deepcopy(self.producer)
        off_version["schema"] = "zarc.component-contract/2"
        with self.assertRaisesRegex(ValueError, "invalid component identity or state contract"):
            self.admit([off_version], [])

    def test_memory_and_timeout_capability_bounds(self):
        """ZARC-PL-018: declared memory and timeout capabilities are bounded per field."""
        for mutate, message in (
                (lambda c: c["allocation"].update(cpu_permille=1001), "invalid execution allocation"),
                (lambda c: c["allocation"].update(ram_bytes=2**31), "invalid execution allocation"),
                (lambda c: c["lifecycle"].update(start=0), "invalid lifecycle deadline"),
                (lambda c: c["lifecycle"].update(stop=2**31), "invalid lifecycle deadline"),
                (lambda c: c["runnables"][0].update(execution_ticks=9), "invalid runnable allocation"),
                (lambda c: c["runnables"][0].update(deadline_ticks=0), "invalid runnable allocation")):
            bad = deepcopy(self.producer)
            mutate(bad)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.admit([bad], [])
        tight = {"ram_bytes": 500, "flash_bytes": 500, "cpu_permille": 30}
        with self.assertRaisesRegex(ValueError, "composition over budget"):
            compose([self.producer, self.consumer], self.routes,
                    bindings([self.producer, self.consumer]), tight)
        self.assertEqual(self.admit([self.producer, self.consumer], self.routes)["allocation"],
                         {"ram_bytes": 200, "flash_bytes": 200, "cpu_permille": 40},
                         msg="ZARC-PL-018: the admitted total is the computed sum, not the ceiling")

    def test_unsupported_operations_and_routes_are_refused_clearly(self):
        """ZARC-PL-018: operations outside the declared vocabulary never compose."""
        for mutate, message in (
                (lambda r: r.update(trigger="level"), "unknown trigger"),
                (lambda r: r.update(trigger="event", trigger_port="out", period_ticks=0),
                 "invalid event trigger"),
                (lambda r: r.update(trigger="event", trigger_port="absent", period_ticks=0),
                 "invalid event trigger"),
                (lambda r: r.update(trigger="event", trigger_port="out", period_ticks=4),
                 "invalid event trigger")):
            bad = deepcopy(self.producer)
            mutate(bad["runnables"][0])
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.admit([bad], [])
        event_capable = deepcopy(self.producer)
        event_capable["ports"].append(port("in", required=False))
        event_capable["runnables"][0].update(trigger="event", trigger_port="in", period_ticks=0)
        self.assertEqual(self.admit([event_capable], [])["order"], ["producer"],
                         msg="ZARC-PL-018: an event operation bound to a declared input port admits")
        with self.assertRaisesRegex(ValueError, "required input unconnected"):
            self.admit([self.producer, self.consumer], [])
        doubled = self.routes + [{"source": "producer", "out": "out",
                                  "destination": "consumer", "in": "in"}]
        with self.assertRaisesRegex(ValueError, "incompatible or multiply driven port"):
            self.admit([self.producer, self.consumer], doubled)
        mismatched = deepcopy(self.consumer)
        mismatched["ports"][0]["type_sha256"] = "e" * 64
        with self.assertRaisesRegex(ValueError, "incompatible or multiply driven port"):
            self.admit([self.producer, mismatched], self.routes)

    def test_provider_contract_guards_are_load_bearing(self):
        """ZARC-PL-018 anti-vacuity: relaxing one predicate admits what the module refuses."""
        off_version = deepcopy(self.producer)
        off_version["schema"] = "zarc.component-contract/2"
        with self.assertRaisesRegex(ValueError, "invalid component identity or state contract"):
            self.admit([off_version], [])
        unversioned = neutralise(component_contract, 'raw["schema"] == "zarc.component-contract/1"',
                                 "True")
        admitted = unversioned["compose"]([off_version], [], bindings([off_version]), self.budgets)
        self.assertEqual(admitted["order"], ["producer"],
                         msg="ZARC-PL-018: the schema-version equality alone refused this contract")

        migrated = deepcopy(self.producer)
        migrated["release"] = "2.0.0"
        with self.assertRaisesRegex(ValueError, "implementation contract mismatch"):
            self.admit([migrated], [], implementations=bindings([self.producer]))
        unbound = neutralise(component_contract,
                             'binding["contract_sha256"] == sha256_object(by_id[cid])', "True")
        self.assertEqual(unbound["compose"]([migrated], [], bindings([self.producer]),
                                            self.budgets)["contracts"],
                         {"producer": sha256_object(migrated)},
                         msg="ZARC-PL-018: the digest equality alone pinned the implementation")

        overrun = deepcopy(self.producer)
        overrun["runnables"][0]["execution_ticks"] = 9
        with self.assertRaisesRegex(ValueError, "invalid runnable allocation"):
            self.admit([overrun], [])
        unbounded = neutralise(component_contract, '0 < r["execution_ticks"] <= r["deadline_ticks"]',
                               "True")
        unbounded["compose"]([overrun], [], bindings([overrun]), self.budgets)


class ProviderVersionResolutionTests(unittest.TestCase):
    """ZARC-PL-018: composition resolves provider versions and refuses unsupported ones."""

    def service(self, sid, version, selected=True, mandatory=False, requires=(), dependencies=(),
                resources=None, allocation=None):
        return {"id": sid, "version": version, "selected": selected, "mandatory": mandatory,
                "requires": list(requires), "dependencies": list(dependencies),
                "resources": resources if resources is not None else [sid + ".buf"],
                "allocation": allocation or {"ram_bytes": 100, "flash_bytes": 100,
                                             "cpu_permille": 20}}

    def manifest(self, services, capabilities=None, budgets=None):
        return {"schema": "zarc.service-composition/1", "target": "bench-1",
                "environment": "SYNTHETIC_HOST", "execution_mode": "isolated-host",
                "capabilities": {"npu": True, "gpu": True} if capabilities is None else capabilities,
                "budgets": {"ram_bytes": 500, "flash_bytes": 500,
                            "cpu_permille": 100} if budgets is None else budgets,
                "services": services}

    def test_declared_provider_versions_are_resolved_and_unselected_ones_excluded(self):
        """ZARC-PL-018: the resolved configuration reports the version actually selected."""
        manifest = self.manifest([self.service("accel", "1.2.0"),
                                  self.service("vendor-off", "9.9.9", selected=False,
                                               allocation={"ram_bytes": 4000, "flash_bytes": 1,
                                                           "cpu_permille": 1}),
                                  self.service("core", "0.9.0", mandatory=True, requires=["npu"])])
        resolved = resolve_service_configuration(manifest)
        self.assertEqual(resolved["selected_versions"], {"accel": "1.2.0", "core": "0.9.0"},
                         msg="ZARC-PL-018: selection is per declared provider version")
        self.assertEqual(resolved["totals"], {"ram_bytes": 200, "flash_bytes": 200,
                                              "cpu_permille": 40},
                         msg="ZARC-PL-018: an unselected provider contributes no budget")
        self.assertEqual(resolved["resources"], {"accel.buf": "accel", "core.buf": "core"})
        self.assertEqual(resolved["start_order"], ["accel", "core"])
        self.assertEqual(resolved["manifest_sha256"], sha256_object(manifest))
        self.assertFalse(resolved["measured_schedulability"])
        self.assertEqual(resolved["acceptance"], "NOT RUN")
        re_pinned = self.manifest([self.service("accel", "2.0.0"), self.service("core", "0.9.0",
                                                                                requires=["npu"])])
        self.assertEqual(resolve_service_configuration(re_pinned)["manifest_sha256"],
                         sha256_object(re_pinned),
                         msg="ZARC-PL-018: the resolution is pinned to the exact manifest bytes")

    def test_refusals_carry_the_constraint_that_rejected_the_provider(self):
        """ZARC-PL-018: unsupported capability, version collision and budget overrun are attributed."""
        cases = (
            (self.manifest([self.service("accel", "1.0.0", requires=["npu"])],
                           capabilities={"npu": False}),
             "selected capability unavailable", "manifest.capabilities.npu"),
            (self.manifest([self.service("accel", "1.0.0"), self.service("accel", "2.0.0")]),
             "duplicate or invalid service identity", "manifest.services[1].id/version"),
            (self.manifest([self.service("accel", "1.0.0"), self.service("body", "1.0.0")],
                           budgets={"ram_bytes": 150, "flash_bytes": 500, "cpu_permille": 100}),
             "over budget: ram_bytes", "manifest.budgets.ram_bytes"),
            (self.manifest([self.service("accel", "1.0.0", mandatory=True, selected=False)]),
             "mandatory service omitted", "services.accel.mandatory"),
            (self.manifest([self.service("a", "1", resources=["shared"]),
                            self.service("b", "1", resources=["shared"])]),
             "conflicting resource ownership", "resources.shared"),
            (self.manifest([self.service("a", "1", requires=["tpu"])]),
             "unknown capability", "services.a.requires/manifest.capabilities"))
        for manifest, reason, constraint in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(CompositionRejection) as caught:
                    resolve_service_configuration(manifest)
                self.assertIn(reason, str(caught.exception))
                self.assertEqual(caught.exception.source_constraint, constraint,
                                 msg="ZARC-PL-018: the refusal names the violating constraint")
                self.assertIsInstance(caught.exception, ValueError)
        for invalid in (self.manifest([]), self.manifest([self.service("a", "1")], budgets={
                "ram_bytes": 1, "flash_bytes": 1, "cpu_permille": 1001}),
                        dict(self.manifest([self.service("a", "1")]),
                             schema="zarc.service-composition/2"),
                        dict(self.manifest([self.service("a", "1")]), environment="FPGA")):
            with self.subTest(invalid=invalid.get("schema") or invalid.get("environment")):
                with self.assertRaises(CompositionRejection):
                    resolve_service_configuration(invalid)

    def test_capability_and_budget_predicates_are_load_bearing(self):
        """ZARC-PL-018 anti-vacuity: relax one predicate and the provider is admitted."""
        unavailable = self.manifest([self.service("accel", "1.0.0", requires=["npu"])],
                                    capabilities={"npu": False})
        with self.assertRaisesRegex(CompositionRejection, "selected capability unavailable"):
            resolve_service_configuration(unavailable)
        permissive = neutralise(composition, "if not caps[capability]:", "if False:")
        self.assertEqual(permissive["resolve_service_configuration"](
            deepcopy(unavailable))["selected_versions"], {"accel": "1.0.0"},
            msg="ZARC-PL-018: that predicate alone refused the unsupported provider operation")

        over_budget = self.manifest([self.service("a", "1"), self.service("b", "1")],
                                    budgets={"ram_bytes": 150, "flash_bytes": 500,
                                             "cpu_permille": 100})
        with self.assertRaisesRegex(CompositionRejection, "over budget"):
            resolve_service_configuration(over_budget)
        uncapped = neutralise(composition, "if totals[k]>budgets[k]:", "if False:")
        self.assertEqual(uncapped["resolve_service_configuration"](
            deepcopy(over_budget))["totals"]["ram_bytes"], 200,
            msg="ZARC-PL-018: that comparison alone enforced the memory budget")


class CryptoProviderAlgorithmTests(unittest.TestCase):
    """ZARC-ASR-014: the provider interface pins the admitted algorithm and key format."""

    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory(prefix="zarc-provider-")
        root = Path(cls.temp.name)
        cls.data = b"zarc candidate record bytes"
        cls.keys = {}
        openssl("genpkey", "-algorithm", "ED25519", "-out", root / "ed25519.key")
        for name, args in (("ed25519", ()),
                           ("rsa", ("-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048")),
                           ("ec", ("-algorithm", "EC", "-pkeyopt", "group:P-256"))):
            private = root / (name + ".key")
            if args:
                openssl("genpkey", *args, "-out", private)
            public = root / (name + ".pub")
            openssl("pkey", "-in", private, "-pubout", "-out", public)
            cls.keys[name] = {"private": private, "public": public.read_bytes(),
                              "anchor": sha256_bytes(public.read_bytes())}
        cls.signature = sign_development(cls.data, cls.keys["ed25519"]["private"])

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def verify(self, name, signature=None, anchor=None):
        key = self.keys[name]
        return verify_detached(self.data, signature if signature is not None else self.signature,
                               key["public"], key["anchor"] if anchor is None else anchor)

    def test_unadmitted_algorithm_and_key_format_are_refused_with_a_valid_trust_anchor(self):
        """ZARC-ASR-014: a foreign provider key is rejected on algorithm, not on signature."""
        passed = self.verify("ed25519")
        self.assertEqual((passed["signature"], passed["algorithm"]), ("PASS", "Ed25519"))
        self.assertEqual(passed["trusted_key_sha256"], self.keys["ed25519"]["anchor"])
        self.assertEqual(passed["signed_record_sha256"], sha256_bytes(self.data))
        self.assertEqual(passed["acceptance"], "NOT RUN")
        well_formed = b"0" * 64
        for name in ("rsa", "ec"):
            with self.subTest(name=name):
                self.assertNotEqual(self.keys[name]["public"], self.keys["ed25519"]["public"])
                with self.assertRaisesRegex(ValueError, "unadmitted key algorithm"):
                    self.verify(name, signature=well_formed)
        with self.assertRaisesRegex(ValueError, "unadmitted key algorithm"):
            sign_development(self.data, self.keys["rsa"]["private"])

    def test_key_format_and_anchor_binding_are_enforced_before_the_provider_runs(self):
        """ZARC-ASR-014: the external anchor and key/signature format gate the provider."""
        with self.assertRaisesRegex(ValueError, "public key does not match external trust anchor"):
            self.verify("ed25519", anchor=sha256_bytes(self.keys["rsa"]["public"]))
        with self.assertRaisesRegex(ValueError, "public key does not match external trust anchor"):
            self.verify("rsa", anchor=sha256_bytes(self.keys["ec"]["public"]))
        for mutate, label in ((lambda d: {**d, "signature": self.signature[:-1]}, "short signature"),
                              (lambda d: {**d, "signature": self.signature + b"0"}, "long signature"),
                              (lambda d: {**d, "data": b""}, "empty record"),
                              (lambda d: {**d, "data": b"z" * (MAX_RECORD + 1)}, "oversized record"),
                              (lambda d: {**d, "public": b""}, "empty key"),
                              (lambda d: {**d, "public": b"0" * (MAX_KEY + 1)}, "oversized key")):
            call = mutate({"data": self.data, "signature": self.signature,
                           "public": self.keys["ed25519"]["public"],
                           "anchor": self.keys["ed25519"]["anchor"]})
            with self.subTest(case=label), self.assertRaisesRegex(ValueError, "invalid signature input"):
                verify_detached(call["data"], call["signature"], call["public"], call["anchor"])
        tampered = bytearray(self.signature)
        tampered[0] ^= 1
        with self.assertRaisesRegex(ValueError, "signature provider rejected the operation"):
            self.verify("ed25519", signature=bytes(tampered))
        self.assertEqual(hashlib.sha256(self.keys["ed25519"]["public"]).hexdigest(),
                         self.keys["ed25519"]["anchor"])

    def test_algorithm_gate_is_load_bearing(self):
        """ZARC-ASR-014 anti-vacuity: without the pin the caller silently reaches another provider."""
        for name in ("rsa", "ec"):
            with self.assertRaisesRegex(ValueError, "unadmitted key algorithm"):
                self.verify(name, signature=b"0" * 64)
        relaxed = neutralise(trust, 'if not info.startswith(b"ED25519 Public-Key:"):', "if False:")
        for name in ("rsa", "ec"):
            key = self.keys[name]
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as caught:
                    relaxed["verify_detached"](self.data, b"0" * 64, key["public"], key["anchor"])
                self.assertNotIn("unadmitted key algorithm", str(caught.exception),
                                 msg="ZARC-ASR-014: that line is the only thing classifying the "
                                     "provider algorithm")
        self.assertEqual(relaxed["verify_detached"](
            self.data, self.signature, self.keys["ed25519"]["public"],
            self.keys["ed25519"]["anchor"])["signature"], "PASS",
            msg="ZARC-ASR-014: the neutralised module still verifies the admitted provider path")


if __name__ == "__main__":
    unittest.main()
