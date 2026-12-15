# SPDX-License-Identifier: Apache-2.0
import copy
import json
import unittest
from pathlib import Path

from engineering.services.composition import CompositionRejection
from engineering.services.native_configuration import render_native_configuration


class NativeConfigurationTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[2] / "src/runtime/core/bindings/native-app/native_configuration.json"
        self.manifest = json.loads(path.read_text(encoding="utf-8"))

    def test_exact_budget_and_deterministic_generation(self):
        before = copy.deepcopy(self.manifest)
        result = render_native_configuration(self.manifest)
        self.assertIn("ZARC_GENERATED_COUNT 2u", result)
        self.assertIn(".budget={8192u,65536u,800u}", result)
        self.assertIn(".dependencies={1u}", result)
        self.assertIn("{1u,2u,0u}", result)
        self.assertIn("ZARC_GENERATED_LOCAL_CONTROLLER 1u", result)
        self.assertIn("ZARC_GENERATED_PLACEMENT_COUNT 2u", result)
        self.assertIn("zarc_generated_placements[]", result)
        self.assertEqual(result, render_native_configuration(self.manifest))
        self.assertEqual(before, self.manifest)

    def test_invalid_native_combinations(self):
        cases = [
            lambda m: m["composition"]["services"][0].update(selected=False),
            lambda m: m["composition"]["services"][0].update(dependencies=["sink"]),
            lambda m: m["composition"]["services"][1].update(dependencies=["unknown"]),
            lambda m: m["composition"]["services"][1].update(requires=["unknown"]),
            lambda m: m["composition"]["capabilities"].update(native=False),
            lambda m: m["bindings"]["sink"].update(forbidden=["native"]),
            lambda m: m["bindings"]["sink"].update(forbidden=["unknown"]),
            lambda m: m["bindings"]["sink"].update(allowed_modes=["isolated-host"]),
            lambda m: m["bindings"]["sink"].update(id=1),
            lambda m: m["resource_ids"].update({"sink-output": 0}),
            lambda m: m["routes"][0].update(resource="sink-output"),
        ]
        for change in cases:
            with self.subTest(change=change):
                candidate = copy.deepcopy(self.manifest)
                change(candidate)
                with self.assertRaises(CompositionRejection):
                    render_native_configuration(candidate)
        for key in ("ram_bytes", "flash_bytes", "cpu_permille"):
            with self.subTest(budget=key):
                candidate = copy.deepcopy(self.manifest)
                candidate["composition"]["services"][1]["allocation"][key] += 1
                with self.assertRaises(CompositionRejection):
                    render_native_configuration(candidate)
                candidate = copy.deepcopy(self.manifest)
                del candidate["composition"]["services"][1]["allocation"][key]
                with self.assertRaises(CompositionRejection):
                    render_native_configuration(candidate)

    def test_fixture_authority_cannot_be_self_declared(self):
        cases = [
            lambda m: m["composition"]["capabilities"].update(unknown=True),
            lambda m: m["composition"]["capabilities"].update(physical=True),
            lambda m: m["composition"]["capabilities"].pop("physical"),
            lambda m: m["composition"]["services"][0].update(mandatory=False),
            lambda m: m["composition"]["services"][1].update(mandatory=False, selected=False),
            lambda m: m["composition"]["services"].pop(),
            lambda m: m["composition"].update(target="unadmitted-target"),
        ]
        for change in cases:
            with self.subTest(change=change):
                candidate = copy.deepcopy(self.manifest)
                change(candidate)
                with self.assertRaises(CompositionRejection):
                    render_native_configuration(candidate)
        # A mutually consistent, but unauthorized, invented capability
        # must not become known by appearing in both input sections.
        candidate = copy.deepcopy(self.manifest)
        candidate["composition"]["capabilities"]["invented"] = True
        candidate["composition"]["services"][0]["requires"].append("invented")
        with self.assertRaises(CompositionRejection):
            render_native_configuration(candidate)

    def test_controller_placement(self):
        cases = [
            lambda p: p.update(known=[]),
            lambda p: p.update(known=[p["local"], p["local"]]),
            lambda p: p.update(local="unknown"),
            lambda p: p["services"].pop("sink"),
            lambda p: p["services"].update(sink=["unknown"]),
            lambda p: p["services"].update(sink=[]),
            lambda p: p["services"].update(extra=[p["local"]]),
            lambda p: p["services"].update(sink=[p["local"], p["local"]]),
            lambda p: (p["known"].append("other"), p["services"].update(sink=["other"])),
            lambda p: (p["known"].append("other"), p.update(local="other")),
        ]
        for change in cases:
            with self.subTest(change=change):
                candidate = copy.deepcopy(self.manifest)
                change(candidate["controller_placement"])
                with self.assertRaises(CompositionRejection):
                    render_native_configuration(candidate)

    def test_disabled_dependency_inventory(self):
        candidate = copy.deepcopy(self.manifest)
        optional = copy.deepcopy(candidate["composition"]["services"][0])
        optional.update(id="optional", mandatory=False, selected=False,
                        dependencies=["absent"], resources=["optional-resource"])
        candidate["composition"]["services"].append(optional)
        candidate["bindings"]["optional"] = dict(id=3, deadline_ms=1000,
            forbidden=["physical"], allowed_modes=["native-sil"])
        candidate["resource_ids"]["optional-resource"] = 2
        with self.assertRaises(CompositionRejection):
            render_native_configuration(candidate)

if __name__ == "__main__":
    unittest.main()
