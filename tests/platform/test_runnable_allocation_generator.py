# SPDX-License-Identifier: MIT
"""Check generation against the actual selected native fixture input."""
import json
from pathlib import Path
import tempfile
import unittest
from engineering.platform.generate_runnable_allocations import compile_source, retain_results

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"src/runtime/core/zephyr-tests/rt-002/allocations.json"

class AllocationGeneratorTests(unittest.TestCase):
    def test_selected_header(self):
        _,identity,header=compile_source(SOURCE)
        self.assertIn(f'#define ZARC_ALLOC_SOURCE_SHA256 "{identity}"',header)
        self.assertIn("#define ZARC_ALLOC_0_PRIORITY (1)",header)
        self.assertIn("#define ZARC_ALLOC_0_STACK_BYTES 2048ULL",header)
        self.assertIn("#define ZARC_ALLOC_0_HAS_PERIOD_NS 1",header)

    def test_invalid_budget_refused(self):
        data=json.loads(SOURCE.read_text())
        data["contexts"][0]["limits"]["cpu_ns"]=90000000
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"allocations.json"
            source.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                compile_source(source)

    def test_binding_refuses_missing_or_changed_header(self):
        with tempfile.TemporaryDirectory() as d:
            results=Path(d)
            with self.assertRaises(ValueError):
                retain_results(SOURCE,results)
            generated=results/"zarc.runtime.rt_002.generated_allocations/generated"
            generated.mkdir(parents=True)
            (generated/"zarc_runnable_allocations.h").write_text("wrong")
            with self.assertRaises(ValueError):
                retain_results(SOURCE,results)

if __name__=="__main__":
    unittest.main()
