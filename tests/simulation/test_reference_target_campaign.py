# SPDX-License-Identifier: Apache-2.0
import shutil
import tempfile
import unittest
from pathlib import Path
from engineering.simulation.reference_target_campaign import build_targets, elf_identity, vector_header


class ReferenceTargetTests(unittest.TestCase):
    def test_exact_vectors(self):
        raw,count,reference=vector_header()
        self.assertEqual(count,504)
        self.assertEqual((raw,count,reference),vector_header())

    def test_invalid_elf_refused(self):
        with self.assertRaises(ValueError):
            elf_identity(b"not ELF",40)

    @unittest.skipUnless(all(shutil.which(x) for x in ("clang","ld.lld","cc")),"target build tools unavailable")
    def test_build_both_targets_and_host_oracle(self):
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp)/"images"
            record=build_targets(output)["record"]
            self.assertEqual(record["host_vector_execution"],"PASS")
            self.assertEqual(record["targets"]["arm-m3"]["elf_machine"],40)
            self.assertEqual(record["targets"]["arm-m4"]["elf_machine"],40)
            self.assertEqual(record["targets"]["riscv32"]["elf_machine"],243)
            self.assertEqual(set(record["targets"]), {"arm-m3", "arm-m4", "riscv32"})
            self.assertNotEqual(record["targets"]["arm-m3"]["sha256"],
                                record["targets"]["arm-m4"]["sha256"])
            self.assertEqual(record["target_execution"],"NOT RUN")
            self.assertEqual(record["acceptance"],"NOT RUN")
            with self.assertRaises(ValueError):
                build_targets(output)

if __name__ == "__main__":
    unittest.main()
