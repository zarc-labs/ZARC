"""Synthetic ARM ELF vectors for bounded static-load measurement."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import unittest

from engineering.simulation.ecu_resources import (HEADER, PROGRAM, measure_elf, union_size,
                                                   assess_headroom, apply_allocations)
from engineering.local_exchange.serialization import sha256_object


def image(segments, machine=40):
    ident = b"\x7fELF\x01\x01\x01" + bytes(9)
    header = HEADER.pack(ident, 2, machine, 1, 0, HEADER.size, 0, 0, HEADER.size,
                         PROGRAM.size, len(segments), 0, 0, 0)
    return (header + b"".join(PROGRAM.pack(*s) for s in segments)).ljust(512, b"\0")


class EcuResourceTests(unittest.TestCase):
    def test_exact_load_ranges_and_nonadditive_metrics(self):
        raw = image([(1, 256, 0x20000000, 0x08000000, 32, 64, 6, 1),
                     (1, 288, 0x20000020, 0x08000010, 32, 48, 6, 1)])
        result = measure_elf(raw)
        self.assertEqual(result["unique_file_backed_load_address_bytes"], 48)
        self.assertEqual(result["unique_virtual_load_memory_bytes"], 80)
        self.assertEqual(result["unique_zero_fill_virtual_range_bytes"], 48)
        self.assertEqual(result["elf_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["runtime_high_water"], "NOT MEASURED")

    def test_zero_file_bytes_and_union(self):
        raw = image([(1, 0, 0x20000000, 0, 0, 64, 6, 1)])
        self.assertEqual(measure_elf(raw)["unique_file_backed_load_address_bytes"], 0)
        self.assertEqual(measure_elf(raw)["unique_virtual_load_memory_bytes"], 64)
        self.assertEqual(union_size([(4, 8), (1, 5), (10, 12)]), 9)

    def test_native_zero_file_segment_offset_alignment(self):
        # Exact memory-only PT_LOAD vector observed in both sensor ELF variants.
        raw = image([(1, 0, 0x24000098, 0x24000098, 0, 0x12e8, 6, 0x40)])
        result = measure_elf(raw)
        self.assertEqual(result["unique_file_backed_load_address_bytes"], 0)
        self.assertEqual(result["unique_virtual_load_memory_bytes"], 0x12e8)
        self.assertEqual(result["unique_zero_fill_virtual_range_bytes"], 0x12e8)

    def test_memory_only_segment_still_rejects_bad_alignment(self):
        with self.assertRaises(ValueError):
            measure_elf(image([(1, 0, 0x24000098, 0x24000098, 0, 64, 6, 3)]))

    def test_invalid_load_or_header_refused(self):
        valid = (1, 256, 0x20000000, 0x08000000, 32, 64, 6, 1)
        for raw in (b"not an ELF", image([valid], machine=62), image([]),
                    image([(1, 500, 0, 0, 32, 64, 6, 1)]),
                    image([(1, 256, 0, 0, 64, 32, 6, 1)]),
                    image([(1, 256, 0xffffffff, 0, 0, 2, 6, 1)]),
                    image([(1, 256, 3, 0, 32, 64, 6, 4)])):
            with self.subTest(raw=raw[:16]), self.assertRaises(ValueError):
                measure_elf(raw)

    def test_nonload_segments_do_not_establish_footprint(self):
        with self.assertRaises(ValueError):
            measure_elf(image([(4, 256, 0, 0, 32, 32, 0, 1)]))


    def test_declared_headroom_exact_boundary_and_union(self):
        measured = measure_elf(image([(1, 256, 0x20000000, 0x08000000, 80, 80, 6, 1)]))
        allocation = {"elf_sha256": measured["elf_sha256"], "linker_map_sha256": "a" * 64,
                      "regions": {"flash": [[0x08000000, 0x08000064]],
                                  "ram": [[0x20000000, 0x20000064]]},
                      "reserved": [], "stack": [[0x20000010, 0x20000020]], "pool": []}
        result = assess_headroom(measured, allocation)
        for bank in ("flash", "ram"):
            self.assertEqual(result["regions"][bank]["used_bytes"], 80)
            self.assertEqual(result["regions"][bank]["headroom_basis_points"], 2000)
            self.assertTrue(result["regions"][bank]["meets_20_percent"])
        allocation["pool"] = [[0x20000050, 0x20000051]]
        self.assertFalse(assess_headroom(measured, allocation)["regions"]["ram"]["meets_20_percent"])
        self.assertEqual(result["acceptance"], "NOT RUN")

    def test_headroom_refuses_bad_regions_and_unbound_image(self):
        measured = measure_elf(image([(1, 256, 0x20000000, 0x08000000, 32, 64, 6, 1)]))
        allocation = {"elf_sha256": measured["elf_sha256"], "linker_map_sha256": "b" * 64,
                      "regions": {"flash": [[0x08000000, 0x08000100]],
                                  "ram": [[0x20000000, 0x20000100]]},
                      "reserved": [], "stack": [], "pool": []}
        for change in ({"elf_sha256": "0"*64},
                       {"stack": [[0x08000000, 0x08000010]]},
                       {"pool": [[0x20000100, 0x20000101]]},
                       {"regions": {"flash": [[0, 100]], "ram": [[50, 200]]}},
                       {"reserved": [[False, 1]]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                assess_headroom(measured, {**allocation, **change})

    def test_allocation_report_binds_inventory_and_identity(self):
        measured = measure_elf(image([(1, 256, 0x20000000, 0x08000000, 32, 64, 6, 1)]))
        allocation = {"elf_sha256": measured["elf_sha256"], "linker_map_sha256": "c" * 64,
                      "regions": {"flash": [[0x08000000, 0x08000100]],
                                  "ram": [[0x20000000, 0x20000100]]},
                      "reserved": [], "stack": [], "pool": []}
        record = {"source_commit": "a"*40, "manifest_sha256": "b"*64,
                  "rows": [{"variant": "fixture", "ecu_role": "sensor", **measured}],
                  "limitations": [], "acceptance": "NOT RUN"}
        report = {"record": record, "record_sha256": sha256_object(record)}
        rows = [{"variant": "fixture", "ecu_role": "sensor", "allocation": allocation}]
        manifest = {"schema": "zarc.virtual-memory-allocations/1",
                    "source_commit": record["source_commit"],
                    "manifest_sha256": record["manifest_sha256"], "rows": rows}
        digest = sha256_object(manifest)
        result = apply_allocations(report, manifest, digest)
        self.assertEqual(result["record_sha256"], sha256_object(result["record"]))
        self.assertEqual(result["record"]["acceptance"], "NOT RUN")
        self.assertNotIn("allocation_accounting", record["rows"][0])
        for bad in ({**manifest, "rows": []}, {**manifest, "source_commit": "f"*40},
                    {**manifest, "rows": [{**rows[0], "ecu_role": "other"}]}):
            with self.assertRaises(ValueError):
                apply_allocations(report, bad, sha256_object(bad))
        with self.assertRaises(ValueError):
            apply_allocations(report, manifest, "0"*64)


if __name__ == "__main__":
    unittest.main()
