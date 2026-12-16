"""Scoped local Studio application service regression tests (no GUI or native run)."""
# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from engineering.local_exchange import studio_project as studio
from engineering.local_exchange import studio_desktop as desktop
from engineering.local_exchange.studio_desktop import functional_run, twin_view, write_new, export_twin, exchange_view, functional_workspace, native_topology_view, static_resource_view


class StudioDesktopTests(unittest.TestCase):
    def setUp(self):
        self.ecus = [{"id": "body", "isa": "arm", "memory_bytes": 1024,
                      "peripherals": {"lamp": "gpio"}}]
        self.events = [{"tick": 1, "ecu": "body", "port": "lamp", "value": 1},
                       {"tick": 2, "ecu": "body", "port": "lamp", "value": 0}]
        self.project = {"schema": studio.SCHEMA, "name": "local", "source_commit": "a" * 40,
                        "cases": ["smoke"], "timeout": 20}

    def test_project_context_refuses_busy_switch(self):
        ui = Mock()
        ui.busy = True
        with self.assertRaises(ValueError):
            desktop.Desktop.reset_project_context(ui)
        ui.providers.close.assert_not_called()

    def test_project_context_closes_previous_native_owners(self):
        ui = Mock()
        ui.busy = False
        ui.session = None
        previous, provider = ui.demo, ui.providers
        with patch.object(desktop.sessions, "provider_coordinator") as create:
            desktop.Desktop.reset_project_context(ui)
        provider.close.assert_called_once()
        previous.close_viewer.assert_called_once()
        self.assertIsNone(ui.demo)
        self.assertIsNone(ui.capture_view)
        self.assertIsNone(ui.demo_previous)
        ui.clear_displayed_evidence.assert_called_once()
        self.assertIs(ui.providers, create.return_value)
        ui.demo_project.set.assert_called_once_with("")

    def test_functional_button_uses_revision_checked_workspace(self):
        ui = Mock()
        ui.functional_input.side_effect = ValueError("Checkout revision changed")
        with self.assertRaisesRegex(ValueError, "revision changed"):
            desktop.Desktop.run_functional(ui)
        ui.background.assert_not_called()
        ui.functional_input.side_effect = None
        ui.functional_input.return_value = {"configuration": self.ecus, "events": self.events}
        desktop.Desktop.run_functional(ui)
        with patch.object(desktop, "functional_run") as run:
            ui.background.call_args.args[0]()
            run.assert_called_once_with(self.ecus, self.events)

    def test_diagnostic_button_requires_current_project(self):
        ui = Mock()
        ui.current_project.side_effect = ValueError("Checkout revision changed")
        with self.assertRaisesRegex(ValueError, "revision changed"):
            desktop.Desktop.run_diagnostic(ui)
        ui.required.assert_not_called()
        ui.background.assert_not_called()

    def test_exchange_button_enforces_service_limit(self):
        ui = Mock()
        for value in ("0", "11", "100", "invalid"):
            ui.repeats.get.return_value = value
            desktop.Desktop.run_exchange(ui)
        ui.background.assert_not_called()
        self.assertEqual(ui.message.showerror.call_count, 4)
        ui.repeats.get.return_value = str(desktop.EXCHANGE_MAX_REPEATS)
        desktop.Desktop.run_exchange(ui)
        with patch.object(desktop, "exchange_view") as run:
            ui.background.call_args.args[0]()
            run.assert_called_once_with(desktop.EXCHANGE_MAX_REPEATS)

    def test_motion_view_is_revision_bound_and_uses_graph_outputs(self):
        result = desktop.motion_view(self.project, 4, 0, 0, 40)
        record = result["record"]
        self.assertEqual(record["source_commit"], self.project["source_commit"])
        self.assertEqual(result, studio.seal(record))
        frames = record["motion"]["record"]["graph_run"]["record"]["frames"]
        self.assertEqual(frames[0]["outputs"]["plant"]["speed_m_s"], 0)
        self.assertGreater(frames[-1]["outputs"]["plant"]["distance_m"], 0)
        self.assertEqual(record["acceptance"], "NOT RUN")
        for invalid in (0, 1001, True):
            with self.assertRaises(ValueError):
                desktop.motion_view(self.project, 4, 0, 0, invalid)

    def test_functional_execution_deterministic(self):
        value = functional_run(self.ecus, self.events)
        self.assertEqual(value, functional_run(self.ecus, self.events))
        self.assertEqual(value, studio.seal(value["record"]))
        self.assertEqual(value["record"]["final"]["values"]["body"]["lamp"], 0)
        self.assertEqual([x["tick"] for x in value["record"]["events"]], [1, 2])
        self.assertEqual(value["record"]["native_execution"], "NOT RUN")

    def test_functional_result_does_not_alias_input(self):
        value = functional_run(self.ecus, self.events)
        self.ecus[0]["id"] = "changed"
        self.assertEqual(value, studio.seal(value["record"]))
        self.assertEqual(value["record"]["configuration"][0]["id"], "body")

    def test_functional_workspace_revision_and_validation(self):
        value = {"schema": "zarc.studio-functional-workspace/1", "source_commit": "a" * 40,
                 "configuration": self.ecus, "events": self.events}
        self.assertEqual(functional_workspace(value, "a" * 40), value)
        with self.assertRaises(ValueError):
            functional_workspace(value, "b" * 40)
        with self.assertRaises(ValueError):
            functional_workspace(dict(value, events=[dict(self.events[0], value=2)]), "a" * 40)

    def test_functional_input_bounds(self):
        for events in ([dict(self.events[0], value=2)], [dict(self.events[0], port="unknown")],
                       [dict(self.events[0], tick=0)], self.events * 513, {"wrong": 1}):
            with self.subTest(events_type=type(events)), self.assertRaises(ValueError):
                functional_run(self.ecus, events)

    @patch("engineering.local_exchange.studio_desktop.presentation")
    def test_twin_refuses_wrong_revision(self, presentation):
        presentation.return_value = {"source_commit": "b" * 40}
        with self.assertRaisesRegex(ValueError, "different project revision"):
            twin_view(self.project, Path("unused"), "c" * 64, "baseline", "first")
        with self.assertRaises(ValueError):
            twin_view(self.project, Path("unused"), "not a pin", "baseline", "first")
        self.assertEqual(presentation.call_count, 1)

    @patch("engineering.local_exchange.studio_desktop.make_scene", return_value={"scene": 0})
    @patch("engineering.local_exchange.studio_desktop.presentation")
    def test_twin_delegates_to_existing_verified_projection(self, presentation, scene):
        data = {"source_commit": "a" * 40}
        presentation.return_value = data
        self.assertEqual(twin_view(self.project, Path("bundle"), "c" * 64, "revised", "second"),
                         (data, {"scene": 0}))
        presentation.assert_called_once_with(Path("bundle"), "c" * 64)
        scene.assert_called_once_with(data, "revised", "second")

    @patch("engineering.local_exchange.studio_desktop.verify_record", return_value=True)
    @patch("engineering.local_exchange.studio_desktop.build_preview")
    def test_exchange_scope_separate(self, preview, _verify):
        overview = {"record": {"scope": "SYNTHETIC_HOST_LOCAL_LOOPBACK", "acceptance": "NOT RUN",
                               "conformance": "C0", "reuse_authorized": False}}
        preview.return_value = {"overview": overview, "deliveries": {"internal": "not projected"}}
        self.assertEqual(exchange_view(2), overview)
        overview["record"]["reuse_authorized"] = True
        with self.assertRaises(ValueError):
            exchange_view(2)
        with self.assertRaises(ValueError):
            exchange_view(11)

    @patch("engineering.local_exchange.studio_desktop.studio.git_head", return_value="a" * 40)
    @patch("engineering.local_exchange.studio_desktop.studio.read", side_effect=[{"fixture": 1}, {"fixture": 2}])
    @patch("engineering.local_exchange.studio_desktop.validate_topology", return_value={"configuration_check": "PASS"})
    def test_topology_delegates_to_validator(self, validator, _read, _head):
        result = native_topology_view(self.project, Path("checkout"))
        validator.assert_called_once_with({"fixture": 1}, {"fixture": 2})
        self.assertEqual(result["record"]["native_execution"], "NOT RUN")
        self.assertEqual(result["record"]["source_commit"], "a" * 40)

    @patch("engineering.local_exchange.studio_desktop.measure_bundle", return_value={"fixture": "static only"})
    def test_static_resource_delegation(self, measure):
        self.assertEqual(static_resource_view(self.project, "bundle", "c" * 64), {"fixture": "static only"})
        measure.assert_called_once_with(Path("bundle"), "c" * 64, "a" * 40)
        with self.assertRaises(ValueError):
            static_resource_view(self.project, "bundle", "bad")

    def test_new_only_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project.json"
            write_new(path, self.project)
            self.assertEqual(studio.read(path), self.project)
            with self.assertRaises(FileExistsError):
                write_new(path, {})

    def test_write_new_refuses_invalid_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "evidence.json"
            with self.assertRaises(ValueError):
                write_new(path, {"value": float("nan")})
            self.assertFalse(path.exists())
            write_new(path, {"value": 1})
            with self.assertRaises(FileExistsError):
                write_new(path, {"value": 2})
            self.assertEqual(studio.read(path), {"value": 1})

    def test_display_retains_snapshot(self):
        ui = Mock()
        original = {"record": {"native_execution": "NOT RUN", "rows": [1]}}
        desktop.Desktop.display(ui, original, select=False)
        original["record"]["rows"].append(2)
        self.assertEqual(ui.last, {"record": {"native_execution": "NOT RUN", "rows": [1]}})
        self.assertEqual(json.loads(ui.results.insert.call_args.args[1]), ui.last)
        ui.tabs.select.assert_not_called()

    def test_invalid_display_preserves_previous_snapshot(self):
        ui = Mock()
        ui.last = {"previous": True}
        with self.assertRaises(ValueError):
            desktop.Desktop.display(ui, {"record": {"invalid": float("nan")}})
        self.assertEqual(ui.last, {"previous": True})
        ui.results.configure.assert_not_called()

    @patch("engineering.local_exchange.studio_desktop.render", return_value="<html>fixture</html>")
    def test_twin_export_new_only(self, _render):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "twin"
            page = export_twin(folder, {"scope": "test fixture"}, {"scene": 0})
            self.assertEqual(page.read_text(), "<html>fixture</html>")
            self.assertEqual(studio.read(folder / "scene.gltf"), {"scene": 0})
            with self.assertRaises(FileExistsError):
                export_twin(folder, {}, {})


if __name__ == "__main__":
    unittest.main()
