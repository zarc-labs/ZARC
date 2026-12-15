# SPDX-License-Identifier: Apache-2.0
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

    def test_source_has_bounded_read(self):
        from unittest.mock import patch
        with patch.object(Path,"read_bytes",side_effect=AssertionError("unbounded read")):
            _,identity,header=compile_source(SOURCE)
        self.assertIn(identity,header)
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"allocations.json"
            source.write_bytes(b" "*(1024*1024+1))
            with self.assertRaisesRegex(ValueError,"source size"):
                compile_source(source)

    def test_ambiguous_or_nonobject_source_refused(self):
        raw=SOURCE.read_text()
        duplicate=raw.replace('"priority_min": -2,','"priority_min": -2, "priority_min": -2,',1)
        nested=raw.replace('"cpu_ns": 1000000,','"cpu_ns": 1000000, "cpu_ns": 1000000,',1)
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"allocations.json"
            for invalid in (duplicate,nested,"null","[]","false"):
                with self.subTest(invalid=invalid[:80]):
                    source.write_text(invalid)
                    with self.assertRaises(ValueError):
                        compile_source(source)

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

    def test_retained_manifest_feeds_runtime_context_review(self):
        from engineering.local_exchange.serialization import sha256_object
        from engineering.platform.runnable_allocations import reconcile_runnable_manifest
        # Explicit artifact fixture; not a native execution or complete ELF.
        with tempfile.TemporaryDirectory() as d:
            results=Path(d)
            generated=results/"zarc.runtime.rt_002.generated_allocations/generated"
            generated.mkdir(parents=True)
            data,_,header=compile_source(SOURCE)
            (generated/"zarc_runnable_allocations.h").write_text(header)
            zephyr=generated.parent/"zephyr"
            zephyr.mkdir()
            (zephyr/"zephyr.exe").write_bytes(b"\x7fELFfixture")
            (zephyr/".config").write_text("CONFIG_NUM_COOP_PRIORITIES=2\nCONFIG_NUM_PREEMPT_PRIORITIES=4\n")
            binding=retain_results(SOURCE,results)
            manifest=json.loads((results/"runnable-allocation-manifest.json").read_text())
            self.assertEqual(manifest,dict(data,schema="zarc.runnable-allocations/1",
                                          build_sha256=binding["executable_sha256"]))
            self.assertEqual(binding["manifest_sha256"],sha256_object(manifest))
            self.assertEqual(binding["acceptance"],"NOT RUN")
            build=manifest["build_sha256"]
            contexts=[dict(id="zarc-selected",kind="thread",owner="fixture-owner",stack_bytes=2048)]
            startup=dict(build_sha256=build,phase="startup",contexts=contexts)
            steady=dict(build_sha256=build,phase="steady",contexts=contexts)
            memory=dict(build_sha256=build,context_stack_bytes={"zarc-selected":2048},
                        kernel_stack_bytes=128,isr_stack_bytes=128,total_stack_bytes=2304)
            pins={"manifest":binding["manifest_sha256"],**{name:sha256_object(value) for name,value in
                  (("startup",startup),("steady",steady),("memory",memory))}}
            result=reconcile_runnable_manifest(manifest,startup,steady,memory,
                       expected_build_sha256=build,expected_input_sha256=pins)
            self.assertEqual(result["record"]["review"]["record"]["context_reconciliation"]["reconciliation"],"MATCH")
            self.assertEqual(result["record"]["acceptance"],"NOT RUN")
            manifest["contexts"][0]["priority"]=2
            with self.assertRaisesRegex(ValueError,"manifest digest mismatch"):
                reconcile_runnable_manifest(manifest,startup,steady,memory,
                    expected_build_sha256=build,expected_input_sha256=pins)

if __name__=="__main__":
    unittest.main()
