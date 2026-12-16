"""Selected reviewed linker evidence and declaration reconciliation."""
# SPDX-License-Identifier: Apache-2.0
import json
import unittest
from copy import deepcopy

from engineering.platform.memory_linker_evidence import (
    SCHEMA, INVENTORY_SCHEMA, digest, review_digest, reconcile_memory_linker)
from tests.platform.test_memory_placement import fixture


MAP = b"""Discarded input sections
 .buffer 0x0 0x10 old.o
Linker script and memory map
.buffer          0x1000 0x80
 .buffer         0x1000 0x80 file.o
.buffer_extra_long_name
                0x1080 0x80 load address 0x2000
"""


def reviewed(raw=MAP):
    plan = fixture()
    plan["placements"][0]["bytes"] = 128
    plan["placements"].append(dict(deepcopy(plan["placements"][0]), id="second", address=4224))
    inventory = {"schema": INVENTORY_SCHEMA, **{key: plan[key] for key in (
        "target", "profile", "image", "capabilities", "startup_dependencies", "banks")}}
    inventory_bytes = json.dumps(inventory).encode("utf-8")
    plan.update(inventory_sha256=digest(inventory_bytes), linker_map_sha256=digest(raw))
    review = {"schema": SCHEMA, "plan": plan,
              "section_bindings": {"buffer": ".buffer", "second": ".buffer_extra_long_name"}}
    return review, inventory_bytes


class MemoryLinkerEvidenceTests(unittest.TestCase):
    def run_review(self, review, inventory, raw=MAP, pin=None):
        return reconcile_memory_linker(review, expected_review_sha256=pin or review_digest(review),
                                       inventory_bytes=inventory, linker_map_bytes=raw,
                                       expected_target="board-a", expected_profile="profile-a",
                                       expected_image="image-a")

    def test_exact_pins_and_selected_output_sections(self):
        review, inventory = reviewed()
        before = deepcopy(review)
        report = self.run_review(review, inventory)
        self.assertEqual(report, self.run_review(review, inventory))
        self.assertEqual(report["linker_evidence"], "MATCH_SCOPED")
        self.assertEqual([x["address"] for x in report["section_matches"]], [4096, 4224])
        self.assertFalse(report["all_output_sections_accounted"])
        self.assertEqual(report["physical_verification"], "NOT RUN")
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["build_origin"], "NOT VERIFIED")
        self.assertEqual(review, before)

    def test_review_and_artifact_fingerprints_are_independent(self):
        review, inventory = reviewed()
        pin = review_digest(review)
        with self.assertRaisesRegex(ValueError, "inventory digest mismatch"):
            self.run_review(review, inventory + b" ")
        with self.assertRaisesRegex(ValueError, "linker map digest mismatch"):
            self.run_review(review, inventory, MAP + b"\n")
        review["section_bindings"]["buffer"] = ".another"
        with self.assertRaisesRegex(ValueError, "reviewed memory plan identity mismatch"):
            self.run_review(review, inventory, pin=pin)

    def test_map_refuses_missing_duplicate_malformed_and_different_extents(self):
        for raw, reason in (
            (MAP.replace(b"Linker script and memory map", b"Different linker"), "marker"),
            (MAP.replace(b".buffer          0x1000 0x80", b".buffer          0x1000 0x81"), "extent differs"),
            (MAP + b"\n.buffer 0x1000 0x80\n", "duplicate output section"),
            (MAP.replace(b".buffer          0x1000 0x80", b" .buffer          0x1000 0x80"), "section missing"),
            (MAP.replace(b".buffer_extra_long_name\n", b".buffer_extra_long_name invalid\n"), "malformed output section"),
        ):
            with self.subTest(reason=reason):
                review, inventory = reviewed(raw)
                with self.assertRaisesRegex(ValueError, reason):
                    self.run_review(review, inventory, raw)

    def test_inventory_contents_and_binding_inventory_must_match(self):
        review, inventory = reviewed()
        changed = json.loads(inventory)
        changed["capabilities"]["mpu"] = 1
        altered = json.dumps(changed).encode("utf-8")
        review["plan"]["inventory_sha256"] = digest(altered)
        with self.assertRaisesRegex(ValueError, "inventory differs"):
            self.run_review(review, altered)
        review, inventory = reviewed()
        duplicate = b'{"schema":"duplicate",' + inventory[1:]
        review["plan"]["inventory_sha256"] = digest(duplicate)
        with self.assertRaisesRegex(ValueError, "duplicate inventory field"):
            self.run_review(review, duplicate)
        for bindings in ({"buffer": ".buffer"}, {"buffer": ".buffer", "second": ".buffer"}):
            review, inventory = reviewed()
            review["section_bindings"] = bindings
            with self.assertRaisesRegex(ValueError, "section bindings"):
                self.run_review(review, inventory)


if __name__ == "__main__":
    unittest.main()
