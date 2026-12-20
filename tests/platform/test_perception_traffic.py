# SPDX-License-Identifier: Apache-2.0
import unittest
from copy import deepcopy

from engineering.platform.isolation_budget import METRICS
from engineering.platform.perception_traffic import (ADMITTED, MAX_BYTES, MAX_PATHS, MAX_STREAMS,
                                                    MODALITIES, PROFILES, REFUSALS,
                                                    PerceptionAllocation, PerceptionContract,
                                                    PerceptionStream, admit_integration, allocate)

CORE = "perception-core"
EDGE = "sensor-edge"


class PerceptionTrafficTests(unittest.TestCase):
    def setUp(self):
        self.camera = PerceptionStream("camera", "front-c0", "raw", 60, 2)
        self.lidar = PerceptionStream("lidar", "top-l0", "raw", 40, 1)
        self.radar = PerceptionStream("radar", "corner-r0", "encoded", 20, 2)
        self.streams = (self.camera, self.lidar, self.radar)
        self.limits = {CORE: {"cpu_ns": 100, "stack_bytes": 0, "heap_bytes": 160,
                              "static_bytes": 0, "queue_items": 3, "io_bytes": 100},
                       EDGE: {"cpu_ns": 60, "stack_bytes": 0, "heap_bytes": 40,
                              "static_bytes": 0, "queue_items": 2, "io_bytes": 20}}
        self.total = {metric: sum(row[metric] for row in self.limits.values()) for metric in METRICS}
        self.budget = {"total": self.total, "limits": self.limits,
                       "capabilities": dict.fromkeys(METRICS, True)}
        self.domains = ({"domain": CORE, "streams": (self.camera.key, self.lidar.key)},
                        {"domain": EDGE, "streams": (self.radar.key,)})

    def model(self, **kw):
        status, detail = allocate(kw.get("streams", self.streams), kw.get("domains", self.domains),
                                  kw.get("budget", self.budget),
                                  workload=kw.get("workload", "virtual-perception"))
        self.assertEqual(status, "OK", detail)
        return detail

    def demand(self, **kw):
        return dict({"cpu_ns": 0, "io_bytes": 0, "heap_bytes": 0, "queue_items": 0}, **kw)

    def budget_with(self, domain, metric, delta):
        budget = deepcopy(self.budget)
        budget["limits"][domain][metric] += delta
        return budget

    def test_all_modality_allocation_at_exact_budget_passes(self):
        model = self.model()
        self.assertEqual(model.paths(), (CORE, EDGE))
        self.assertEqual(model.verify(), ("OK", model.report()))
        self.assertEqual(model.charge(), ("OK", 2))
        rows = {row["id"]: row for row in model.report()["domains"]}
        for domain in (CORE, EDGE):
            self.assertEqual(rows[domain]["headroom"], dict.fromkeys(ADMITTED, 0))
            self.assertEqual(rows[domain]["saturated"], list(ADMITTED))
            self.assertEqual(rows[domain]["exceeds_allocation"], [])
        self.assertEqual(rows[CORE]["charged"], self.demand(cpu_ns=100, heap_bytes=160, io_bytes=100, queue_items=3))

    def test_declared_rate_model_aggregates_per_path(self):
        model = self.model()
        self.assertEqual(model.demand(), {CORE: self.demand(cpu_ns=100, heap_bytes=160, io_bytes=100, queue_items=3),
                                          EDGE: self.demand(cpu_ns=60, heap_bytes=40, io_bytes=20, queue_items=2)})
        self.assertEqual(self.camera.demand(), self.demand(cpu_ns=60, heap_bytes=120, io_bytes=60, queue_items=2))
        self.assertEqual(self.lidar.demand(), self.demand(cpu_ns=40, heap_bytes=40, io_bytes=40, queue_items=1))
        self.assertEqual(model.demand(2)[CORE], self.demand(cpu_ns=200, heap_bytes=320, io_bytes=200, queue_items=6))
        fused = PerceptionStream("lidar", "top-l0", "fused", 40, 1)
        self.assertEqual(fused.demand(), self.demand(cpu_ns=200, heap_bytes=80, io_bytes=40, queue_items=2))
        routes = ({"domain": CORE, "streams": (self.camera.key, fused.key)},
                  {"domain": EDGE, "streams": (self.radar.key,)})
        table = self.model(streams=(self.camera, fused, self.radar), domains=routes)
        self.assertEqual(table.demand()[CORE], self.demand(cpu_ns=260, heap_bytes=200, io_bytes=100, queue_items=4))
        self.assertEqual(table.verify()[0], "EXCEEDED")
        self.assertEqual(table.verify()[1], tuple(("perception-core", metric)
                                                  for metric in ("cpu_ns", "heap_bytes", "queue_items")))
        self.assertEqual(table.charge()[0], "LIMIT")

    def test_one_tick_over_any_metric_refuses_without_trace(self):
        for domain in (CORE, EDGE):
            for metric in ADMITTED:
                with self.subTest(domain=domain, metric=metric):
                    model = self.model(budget=self.budget_with(domain, metric, -1))
                    offenders = ((domain, metric),)
                    report, isolation = model.report(), model.budget_report()
                    self.assertEqual(model.charge(), ("LIMIT", offenders))
                    self.assertEqual(model.report(), report)
                    self.assertEqual(model.budget_report(), isolation)
                    self.assertEqual(model.verify(), ("EXCEEDED", offenders))
                    self.assertEqual(model.demand()[domain][metric], self.limits[domain][metric])
                    rows = {row["id"]: row for row in model.report()["domains"]}
                    self.assertEqual(rows[domain]["allocated"][metric], self.limits[domain][metric] - 1)
                    self.assertEqual(rows[domain]["exceeds_allocation"], [metric])

    def test_refusal_across_paths_leaves_the_other_path_uncharged(self):
        model = self.model(budget=self.budget_with(EDGE, "cpu_ns", -1))
        isolation = model.budget_report()
        self.assertEqual(model.charge(), ("LIMIT", ((EDGE, "cpu_ns"),)))
        self.assertEqual(model.budget_report(), isolation)
        self.assertEqual({row["id"]: row["reserved_or_charged"] for row in isolation["domains"]}[EDGE]["cpu_ns"], 0)
        self.assertEqual(model.charge(), ("LIMIT", ((EDGE, "cpu_ns"),)))
        self.assertEqual(model.budget_report(), isolation)

    def test_unapproved_modality_and_profile_are_refused_as_unknown_class(self):
        sonar = PerceptionStream("sonar", "bow-s0", "raw", 8, 1)
        self.assertEqual(allocate(self.streams + (sonar,), self.domains, self.budget, workload="virtual-perception"),
                         ("UNKNOWN_CLASS", (sonar.key,)))
        thermal = PerceptionStream("radar", "corner-r0", "thermal", 20, 2)
        routes = ({"domain": CORE, "streams": (self.camera.key, self.lidar.key)},
                  {"domain": EDGE, "streams": (thermal.key,)})
        self.assertEqual(allocate((self.camera, self.lidar, thermal), routes, self.budget,
                                  workload="virtual-perception"), ("UNKNOWN_CLASS", (thermal.key,)))
        ghost = ("camera", "unlit-c9", "raw")
        routes = ({"domain": CORE, "streams": (self.camera.key, self.lidar.key, ghost)},
                  {"domain": EDGE, "streams": (self.radar.key,)})
        self.assertEqual(allocate(self.streams, routes, self.budget, workload="virtual-perception"),
                         ("UNKNOWN_CLASS", (ghost,)))

    def test_unallocated_stream_is_surfaced(self):
        routes = ({"domain": CORE, "streams": (self.camera.key, self.lidar.key)},)
        self.assertEqual(allocate(self.streams, routes, self.budget, workload="virtual-perception"),
                         ("UNALLOCATED", (self.radar.key,)))
        table = PerceptionAllocation("virtual-perception", self.streams, routes, self.budget)
        self.assertEqual(table.report()["unrouted"], [self.radar.key])
        self.assertNotIn(self.radar.key, [row["key"] for row in table.report()["streams"]])

    def test_summary_names_every_approved_modality(self):
        summary = self.model().report()
        self.assertEqual(summary["schema"], "zarc.perception-allocation/1")
        self.assertEqual(summary["modalities"], MODALITIES)
        self.assertEqual(summary["by_modality"], {"camera": 1, "radar": 1, "lidar": 1})
        self.assertEqual(summary["by_profile"], {"raw": 2, "encoded": 1, "fused": 0})
        self.assertEqual({row["key"][0] for row in summary["streams"]}, set(MODALITIES))
        self.assertEqual({row["path"] for row in summary["streams"]}, {CORE, EDGE})
        self.assertEqual(summary["totals"], {"streams": 3, "paths": 2, "routed": 3,
                                             **self.demand(cpu_ns=160, heap_bytes=200, io_bytes=120, queue_items=5)})

    def test_report_structures_are_detached(self):
        model = self.model()
        report = model.report()
        snapshot = deepcopy(report)
        report["domains"][0]["allocated"]["cpu_ns"] = 10 ** 9
        report["domains"][0]["saturated"].append("fabricated")
        report["domains"][0]["planned_per_tick"]["heap_bytes"] = -1
        report["streams"][0]["charge"]["heap_bytes"] = -1
        report["by_modality"]["camera"] = 99
        report["totals"]["streams"] = 0
        report["domains"].clear()
        self.assertEqual(model.report(), snapshot)
        status, verified = model.verify()
        self.assertEqual(status, "OK")
        verified["domains"].append({"id": "fabricated"})
        self.assertEqual(model.report(), snapshot)
        self.assertEqual(model.budget_report()["domains"][0]["limits"]["cpu_ns"], 100)

    def test_scope_is_never_asserted_as_acceptance(self):
        model = self.model()
        report = model.report()
        self.assertEqual(list(report)[-2:], ["native_enforcement", "acceptance"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["native_enforcement"], "NOT ASSESSED")
        self.assertEqual(model.budget_report()["acceptance"], "NOT RUN")
        self.assertEqual(model.budget_report()["native_enforcement"], "NOT ASSESSED")

    def test_window_advances_once_and_retires_frame_leases(self):
        model = self.model()
        self.assertEqual(model.charge(), ("OK", 2))
        self.assertEqual(model.charge(), ("LIMIT", tuple(sorted((d, m) for d in (CORE, EDGE) for m in ADMITTED))))
        isolation = model.budget_report()
        self.assertEqual(model.next_window(3), ("CONFLICT", None))
        self.assertEqual(model.budget_report(), isolation)
        self.assertEqual(model.next_window(2), ("OK", 2))
        self.assertEqual(model.charge(), ("OK", 2))
        report = model.report()
        self.assertEqual((report["window"], report["service_ticks"], report["active_leases"]), (2, 2, 2))
        self.assertEqual(model.verify()[0], "OK")

    def test_path_without_budget_and_envelope_oversubscription_are_refused(self):
        routes = ({"domain": CORE, "streams": (self.camera.key, self.lidar.key)},
                  {"domain": "unallocated-core", "streams": (self.radar.key,)})
        self.assertEqual(allocate(self.streams, routes, self.budget, workload="virtual-perception"),
                         ("UNKNOWN_DOMAIN", ("unallocated-core",)))
        budget = deepcopy(self.budget)
        budget["total"]["heap_bytes"] -= 1
        self.assertEqual(allocate(self.streams, self.domains, budget, workload="virtual-perception"),
                         ("OVERCOMMITTED", ("heap_bytes",)))
        for status in ("UNALLOCATED", "UNKNOWN_CLASS", "UNKNOWN_DOMAIN", "LIMIT", "EXCEEDED",
                       "OVERCOMMITTED", "EXHAUSTED", "CONFLICT"):
            with self.subTest(status=status):
                self.assertIn(status, REFUSALS)

    def test_contract_violations_are_rejected_before_admission(self):
        for bad in (None, 7, "front c0", "camera/1"):
            with self.subTest(modality=bad):
                with self.assertRaises(ValueError):
                    PerceptionStream(bad, "front-c0", "raw", 60, 2)
        with self.assertRaises(ValueError): PerceptionStream("camera", "front-c0", "raw", 0, 2)
        with self.assertRaises(ValueError): PerceptionStream("camera", "front-c0", "raw", MAX_BYTES + 1, 2)
        with self.assertRaises(ValueError): PerceptionStream("camera", "front-c0", "raw", 60, 0)
        with self.assertRaises(ValueError): self.model(streams=list(self.streams))
        with self.assertRaises(ValueError): self.model(streams=self.streams + (self.camera,))
        crowd = tuple(PerceptionStream("camera", "c%d" % index, "raw", 1, 1) for index in range(MAX_STREAMS + 1))
        with self.assertRaises(ValueError): self.model(streams=crowd)
        paths = tuple({"domain": "path%d" % index, "streams": ()} for index in range(MAX_PATHS + 1))
        with self.assertRaises(ValueError): self.model(domains=paths, streams=(self.camera,))
        with self.assertRaises(ValueError):
            self.model(domains=({"domain": CORE, "streams": (self.camera.key, self.radar.key)},
                                {"domain": EDGE, "streams": (self.radar.key,)}))
        with self.assertRaises(ValueError):
            self.model(domains=({"domain": EDGE, "streams": (self.radar.key, self.radar.key)},))
        with self.assertRaises(ValueError): self.model(domains=self.domains[:1] + self.domains[:1])
        with self.assertRaises(ValueError): self.model(domains=({"domain": CORE, "streams": self.camera.key},))
        with self.assertRaises(ValueError): self.model(budget={"total": self.total, "limits": self.limits})
        with self.assertRaises(ValueError): self.model(budget=dict(self.budget, limits=[]))
        text = deepcopy(self.budget)
        text["limits"][CORE]["queue_items"] = "3"
        with self.assertRaises(ValueError): self.model(budget=text)
        with self.assertRaises(ValueError): self.model(budget=self.budget_with(CORE, "static_bytes", -1))
        unsupported = deepcopy(self.budget)
        unsupported["capabilities"]["io_bytes"] = False
        with self.assertRaises(ValueError): self.model(budget=unsupported)
        with self.assertRaises(ValueError): self.model(workload="unallocated core")


class PerceptionContractTests(unittest.TestCase):
    """ZARC-ADOPT-023 second limb: perception integration is bounded by an
    approved supervision/control contract naming consumer, mode and scope."""

    def setUp(self):
        self.camera_key = ("camera", "front-c0", "raw")
        self.lidar_key = ("lidar", "top-l0", "raw")
        self.supervision = PerceptionContract(
            contract_id="CTR-SUPERVISION-01", consumer="perception-core", mode="SUPERVISION",
            scope=(self.camera_key, self.lidar_key), approval_record="APPR-0001",
            approval_sha256="a" * 64)
        self.control = PerceptionContract(
            contract_id="CTR-CONTROL-01", consumer="vehicle-control", mode="CONTROL",
            scope=(self.camera_key,), approval_record="APPR-0002", approval_sha256="b" * 64)

    def admit(self, contracts, consumer, klass, mode):
        return admit_integration(contracts, {"consumer": consumer, "class": klass, "mode": mode})

    def test_supervised_integration_is_admitted_under_contract(self):
        status, detail = self.admit((self.supervision,), "perception-core", self.camera_key, "SUPERVISION")
        self.assertEqual(status, "OK")
        self.assertEqual(detail["contract_id"], "CTR-SUPERVISION-01")
        self.assertEqual(detail["mode"], "SUPERVISION")
        self.assertEqual(detail["approval_record"], "APPR-0001")
        # An admission is a declaration-level verdict, never an acceptance.
        self.assertEqual(detail["acceptance"], "NOT RUN")
        self.assertEqual(detail["approval_authentication"], "NOT ASSERTED")
        self.assertEqual(detail["runtime_enforcement"], "NOT ASSESSED")

    def test_control_integration_needs_a_control_contract(self):
        # A supervision contract never feeds control: the mode is capped.
        status, detail = self.admit((self.supervision,), "perception-core", self.camera_key, "CONTROL")
        self.assertEqual(status, "MODE_EXCEEDED")
        self.assertEqual(detail, ("CTR-SUPERVISION-01", "SUPERVISION"))
        # A dedicated control contract admits control integration in scope.
        status, detail = self.admit((self.control,), "vehicle-control", self.camera_key, "CONTROL")
        self.assertEqual(status, "OK")
        self.assertEqual(detail["mode"], "CONTROL")

    def test_out_of_scope_class_and_unknown_consumer_are_refused(self):
        # The lidar class is outside the control contract's single-class scope.
        status, _ = self.admit((self.control,), "vehicle-control", self.lidar_key, "CONTROL")
        self.assertEqual(status, "SCOPE_EXCEEDED")
        # A consumer with no contract is refused, never defaulted to allow.
        status, detail = self.admit((self.supervision,), "infotainment", self.camera_key, "SUPERVISION")
        self.assertEqual(status, "CONTRACT_ABSENT")
        self.assertEqual(detail, ("infotainment",))

    def test_ambiguous_consumer_contract_is_never_resolved_by_choice(self):
        clash = PerceptionContract(
            contract_id="CTR-SUPERVISION-02", consumer="perception-core", mode="SUPERVISION",
            scope=(self.camera_key,), approval_record="APPR-0003", approval_sha256="c" * 64)
        status, detail = self.admit((self.supervision, clash), "perception-core", self.camera_key, "SUPERVISION")
        self.assertEqual(status, "CONSUMER_MISMATCH")
        self.assertEqual(detail, ("CTR-SUPERVISION-01", "CTR-SUPERVISION-02"))

    def test_contract_and_request_violations_raise_before_admission(self):
        # An unapproved modality or profile is refused as out-of-scope, not raised.
        status, _ = self.admit((self.supervision,), "perception-core", ("sonar", "s0", "raw"), "SUPERVISION")
        self.assertEqual(status, "SCOPE_EXCEEDED")
        # A contract without a pinned approval digest is a contract violation.
        with self.assertRaises(ValueError):
            PerceptionContract(contract_id="C", consumer="u", mode="SUPERVISION",
                               scope=(self.camera_key,), approval_record="A", approval_sha256="short")
        # A scope carrying an unapproved perception class is refused at construction.
        with self.assertRaises(ValueError):
            PerceptionContract(contract_id="C", consumer="u", mode="SUPERVISION",
                               scope=(("sonar", "s0", "raw"),), approval_record="A", approval_sha256="a" * 64)
        # An empty or unbounded contract inventory is a contract violation.
        with self.assertRaises(ValueError):
            admit_integration((), {"consumer": "u", "class": self.camera_key, "mode": "SUPERVISION"})
        # A request naming an unknown mode is a contract violation.
        with self.assertRaises(ValueError):
            admit_integration((self.supervision,), {"consumer": "u", "class": self.camera_key, "mode": "MAYBE"})
        # A request missing a field is a contract violation.
        with self.assertRaises(ValueError):
            admit_integration((self.supervision,), {"consumer": "u", "class": self.camera_key})


if __name__ == "__main__":
    unittest.main()
