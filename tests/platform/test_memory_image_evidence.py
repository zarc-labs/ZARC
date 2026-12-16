"""Scoped reviewed image reconciliation with actual ELF program-header bytes."""
# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from copy import deepcopy

from engineering.platform.memory_image_evidence import SCHEMA, reconcile_memory_image
from engineering.platform.memory_linker_evidence import INVENTORY_SCHEMA, digest, review_digest
from engineering.simulation.ecu_resources import HEADER, PROGRAM
from tests.platform.test_memory_linker_evidence import MAP, reviewed


def image(segments, machine=40):
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    header = HEADER.pack(ident, 2, machine, 1, 0, HEADER.size, 0, 0, HEADER.size,
                         PROGRAM.size, len(segments), 0, 0, 0)
    return (header + b"".join(PROGRAM.pack(*s) for s in segments)).ljust(512, b"\0")


SEGMENTS = [(1, 256, 4096, 4096, 128, 128, 6, 1),
            (1, 384, 4224, 8192, 128, 128, 6, 1)]
COMMIT = "a" * 40


def fixture(segments=SEGMENTS, machine=40, change=None):
    linker, _ = reviewed()
    plan = linker["plan"]
    flash = deepcopy(plan["banks"][0])
    flash.update(id="flash", kind="flash", address=8192, bytes=256, startup_dependency=None)
    flash["flags"]["writable"] = False
    plan["banks"].append(flash)
    if change:
        change(plan)
    inventory = {"schema": INVENTORY_SCHEMA, **{key: plan[key] for key in (
        "target", "profile", "image", "capabilities", "startup_dependencies", "banks")}}
    raw_inventory = json.dumps(inventory).encode("utf-8")
    plan["inventory_sha256"] = digest(raw_inventory)
    raw_elf = image(segments, machine)
    review = {"schema": SCHEMA, "source_commit": COMMIT, "elf_sha256": digest(raw_elf),
              "linker_review": linker}
    return review, raw_inventory, raw_elf


class MemoryImageEvidenceTests(unittest.TestCase):
    def run_review(self, review, inventory, elf, pin=None, revision=COMMIT, raw_map=MAP):
        return reconcile_memory_image(review, expected_review_sha256=pin or review_digest(review),
                                      expected_source_commit=revision, inventory_bytes=inventory,
                                      linker_map_bytes=raw_map, elf_bytes=elf,
                                      expected_target="board-a", expected_profile="profile-a",
                                      expected_image="image-a")

    def test_exact_image_and_bank_union(self):
        review, inventory, elf = fixture()
        original = deepcopy(review)
        report = self.run_review(review, inventory, elf)
        self.assertEqual(report, self.run_review(review, inventory, elf))
        self.assertEqual(review, original)
        self.assertEqual([x["static_load_bytes"] for x in report["bank_accounting"]], [256, 128])
        self.assertEqual(report["load_segments"][1]["load_bank"], "flash")
        self.assertTrue(report["all_load_segments_accounted"])
        self.assertFalse(report["all_output_sections_accounted"])
        for key, value in (("acceptance", "NOT RUN"), ("physical_verification", "NOT RUN"),
                           ("runtime_high_water", "NOT MEASURED"), ("approved_headroom", "NOT ESTABLISHED")):
            self.assertEqual(report[key], value)

    def test_independent_revision_and_artifact_pins(self):
        review, inventory, elf = fixture()
        pin = review_digest(review)
        for args, reason in (({"revision": "b" * 40}, "revision mismatch"),
                             ({"raw_map": MAP + b"\n"}, "map digest mismatch")):
            with self.assertRaisesRegex(ValueError, reason):
                self.run_review(review, inventory, elf, **args)
        with self.assertRaisesRegex(ValueError, "ELF digest mismatch"):
            self.run_review(review, inventory, elf + b"\0")
        with self.assertRaisesRegex(ValueError, "inventory digest mismatch"):
            self.run_review(review, inventory + b" ", elf)
        review["source_commit"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "review identity mismatch"):
            self.run_review(review, inventory, elf, pin=pin)

    def test_refuse_uncovered_placement_and_unallocated_load_ranges(self):
        cases = [(SEGMENTS[:1], "not fully covered"),
                 (SEGMENTS + [(1, 0, 9000, 9000, 0, 1, 6, 1)], "outside a single declared bank"),
                 ([SEGMENTS[0], (1, 384, 4224, 8440, 128, 128, 6, 1)], "outside a single declared bank"),
                 ([(1, 256, 4096, 4096, 128, 128, 7, 1), SEGMENTS[1]], "executable capability")]
        for segments, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.run_review(*fixture(segments))
        with self.assertRaisesRegex(ValueError, "ARM ELF"):
            self.run_review(*fixture(machine=62))
        with self.assertRaisesRegex(ValueError, "load bank unavailable"):
            self.run_review(*fixture(change=lambda p: p["banks"][1].update(available=False)))

    def test_required_placement_flags_need_full_segment_coverage(self):
        # A retained range alone is not evidence that the required access
        # capability is declared by its ELF load segment.
        first = SEGMENTS[0]
        read_only = first[:6] + (4, first[7])
        with self.assertRaisesRegex(ValueError, "lacks ELF writable coverage: buffer"):
            self.run_review(*fixture([read_only, SEGMENTS[1]]))
        def require_execution(plan):
            plan["banks"][0]["flags"]["executable"] = True
            plan["placements"][0]["flags"]["executable"] = True
        with self.assertRaisesRegex(ValueError, "lacks ELF executable coverage: buffer"):
            self.run_review(*fixture(change=require_execution))
        executable = first[:6] + (7, first[7])
        result = self.run_review(*fixture([executable, SEGMENTS[1]], change=require_execution))
        self.assertEqual(result["selected_placement_vma_coverage"], "MATCH_SCOPED")
        self.assertEqual(result["physical_verification"], "NOT RUN")

    def test_unused_bank_capacity_respects_declared_startup_dependency(self):
        def add_external(plan):
            external = deepcopy(plan["banks"][0])
            external.update(id="external", kind="external", address=12288,
                            bytes=512, startup_dependency="external-init", available=True)
            plan["banks"].append(external)

        for declare, available, capacity in ((False, False, 0), (True, True, 512)):
            def configure(plan):
                add_external(plan)
                if declare:
                    plan["startup_dependencies"].append("external-init")
            with self.subTest(declared=declare):
                report = self.run_review(*fixture(change=configure))
                row = next(b for b in report["bank_accounting"] if b["bank"] == "external")
                self.assertIs(row["available"], available)
                self.assertEqual(row["declared_available_bytes"], capacity)
                self.assertEqual(row["static_load_bytes"], 0)
                self.assertEqual(row["remaining_before_other_allocations"], capacity)
                self.assertEqual(report["physical_verification"], "NOT RUN")

    def test_zero_file_and_overlapping_load_ranges(self):
        segments = [(1, 0, 4096, 0, 0, 192, 6, 1), (1, 256, 4224, 8192, 128, 128, 6, 1)]
        report = self.run_review(*fixture(segments))
        self.assertIsNone(report["load_segments"][0]["load_bank"])
        self.assertEqual([x["static_load_bytes"] for x in report["bank_accounting"]], [256, 128])


if __name__ == "__main__":
    unittest.main()
