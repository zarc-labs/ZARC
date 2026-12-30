"""Selected declared memory and isolation admission; no hardware claim."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.platform.memory_placement import SCHEMA, check_memory_placement


def fixture():
    flags = {"cacheable": False, "executable": False, "writable": True,
             "dma_protected": True, "integrity": True}
    return {"schema": SCHEMA, "target": "board-a", "profile": "profile-a",
            "image": "image-a", "inventory_sha256": "a" * 64, "linker_map_sha256": "b" * 64,
            "capabilities": {"privilege": True, "mpu": True, "mmu": False, "dma": True},
            "startup_dependencies": ["ram-init"],
            "banks": [{"id": "external-ram", "kind": "external", "address": 4096,
                       "bytes": 256, "flags": dict(flags), "protection": "mpu", "available": True,
                       "startup_dependency": "ram-init", "bandwidth_bps": 1000,
                       "endurance_writes": 100}],
            "placements": [{"id": "buffer", "bank": "external-ram", "address": 4096,
                            "bytes": 256, "kind": "external", "flags": dict(flags),
                            "protection": "mpu", "privilege": True, "min_bandwidth_bps": 1000,
                            "min_endurance_writes": 100}]}


class MemoryPlacementTests(unittest.TestCase):
    def admit(self, plan):
        return check_memory_placement(plan, expected_target="board-a",
                                      expected_profile="profile-a", expected_image="image-a")

    def test_exact_configuration_bounds_and_independent_result(self):
        plan = fixture()
        before = deepcopy(plan)
        result = self.admit(plan)
        self.assertEqual(result["declaration_admission"], "PASS_SCOPED")
        self.assertEqual(result["physical_verification"], "NOT RUN")
        self.assertEqual(result["acceptance"], "NOT RUN")
        self.assertEqual(result, self.admit(plan))
        result["placements"][0]["flags"]["writable"] = False
        self.assertEqual(plan, before)
        plan["image"] = "different"
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.admit(plan)

    def test_memory_placement_and_startup_limits(self):
        cases = [
            (lambda p: p["placements"][0].update(bytes=257), "outside bank"),
            (lambda p: p["placements"][0].update(address=(1 << 64) - 1), "invalid address"),
            (lambda p: p["placements"][0].update(bytes=True), "invalid address"),
            (lambda p: p["placements"][0].update(kind="tcm"), "memory kind mismatch"),
            (lambda p: p["placements"][0]["flags"].update(cacheable=True), "cacheability"),
            (lambda p: p["placements"][0]["flags"].update(executable=True), "unavailable executable"),
            (lambda p: p["banks"][0].update(available=False), "bank unavailable"),
            (lambda p: p["banks"][0].update(startup_dependency=None), "requires a startup"),
            (lambda p: p["startup_dependencies"].clear(), "startup dependency not declared"),
            (lambda p: p["placements"][0].update(min_bandwidth_bps=1001), "bandwidth"),
            (lambda p: p["banks"][0].update(endurance_writes=None), "endurance"),
            (lambda p: p["placements"][0].update(min_endurance_writes=101), "endurance"),
        ]
        for change, reason in cases:
            with self.subTest(reason=reason):
                plan = fixture()
                change(plan)
                before = deepcopy(plan)
                with self.assertRaisesRegex(ValueError, reason):
                    self.admit(plan)
                self.assertEqual(plan, before)

    def test_protection_capability_and_privilege_refusals(self):
        cases = [
            (lambda p: p["capabilities"].update(mpu=False), "unavailable protection"),
            (lambda p: p["capabilities"].update(dma=False), "DMA protection"),
            (lambda p: p["capabilities"].update(privilege=False), "privilege separation"),
            (lambda p: p["placements"][0].update(protection="mmu"), "required protection"),
            (lambda p: p["placements"][0].update(protection="none"), "privilege separation"),
            (lambda p: p["banks"][0]["flags"].update(dma_protected=False), "unavailable dma_protected"),
            (lambda p: p["capabilities"].update(mpu=1), "boolean flags"),
        ]
        for change, reason in cases:
            with self.subTest(reason=reason):
                plan = fixture()
                change(plan)
                with self.assertRaisesRegex(ValueError, reason):
                    self.admit(plan)

    def test_inventory_overlap_and_schema_refusals(self):
        plan = fixture()
        plan["banks"].append(dict(plan["banks"][0], id="alias"))
        with self.assertRaisesRegex(ValueError, "overlapping extent"):
            self.admit(plan)
        plan = fixture()
        plan["placements"].append(dict(plan["placements"][0], id="other"))
        with self.assertRaisesRegex(ValueError, "overlapping extent"):
            self.admit(plan)
        plan = fixture()
        plan["placements"].append(deepcopy(plan["placements"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate placement"):
            self.admit(plan)
        plan = fixture()
        plan["schema"] = "future"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            self.admit(plan)
        plan = fixture()
        plan["inventory_sha256"] = "not-a-digest"
        with self.assertRaisesRegex(ValueError, "evidence reference"):
            self.admit(plan)

    def test_adjacent_and_maximal_extents_are_the_declared_boundaries(self):
        """The half-open extent rule is graded at its three equalities.

        `disjoint` admits a region that abuts an existing one from above
        (`b <= start`) and from below (`end <= a`), and `extent` admits a bank
        whose last address is the unsigned-64 maximum (`length <= U64 -
        address`). Tightening any of the three equalities to a strict
        inequality turns a legal allocation into a refusal, so each is
        exercised with the one-byte-past case asserted as a refusal beside it.
        """
        flags = {"cacheable": False, "executable": False, "writable": True,
                 "dma_protected": True, "integrity": True}
        bank = {"kind": "ram", "flags": dict(flags), "protection": "mpu", "available": True,
                "startup_dependency": None, "bandwidth_bps": 1000, "endurance_writes": 100}
        top = (1 << 64) - 1
        plan = fixture()
        plan["banks"].append(dict(bank, id="above", address=4352, bytes=256))
        plan["banks"].append(dict(bank, id="below", address=3840, bytes=256))
        plan["banks"].append(dict(bank, id="top", address=top - 256, bytes=256))
        admitted = self.admit(plan)
        self.assertEqual(admitted["declaration_admission"], "PASS_SCOPED")
        self.assertEqual([row["id"] for row in admitted["placements"]], ["buffer"])
        for change, reason in (
                (lambda b: b.update(id="above", address=4351, bytes=256), "overlapping extent"),
                (lambda b: b.update(id="below", address=3841, bytes=256), "overlapping extent"),
                (lambda b: b.update(id="top", address=top - 256, bytes=257), "invalid address extent")):
            plan = fixture()
            plan["banks"].append(dict(bank))
            change(plan["banks"][-1])
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ValueError, reason):
                    self.admit(plan)


if __name__ == "__main__":
    unittest.main()
