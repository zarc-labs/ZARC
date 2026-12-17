"""Headless tests of the topology window decision gates.

No Tk display is opened: the pure validation, draft-cleanliness, refusal and
export logic is driven through the real TopologyEditor with lightweight fakes
for the tkinter variable, text and combobox widgets.
"""
# SPDX-License-Identifier: MIT
import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from engineering.simulation.reference_topology import fingerprint

HAVE_TKINTER = importlib.util.find_spec("tkinter") is not None


class FakeVar:
    """Stand-in for tk.StringVar: only get/set are used by the window logic."""

    def __init__(self, value=""):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


class FakeText:
    """Stand-in for tk.Text covering the used 1.0/end delete/insert/get span."""

    def __init__(self):
        self.content = ""

    def delete(self, start, end):
        self.content = ""

    def insert(self, index, text):
        self.content += text

    def get(self, start, end):
        return self.content + "\n"


class FakeCombo:
    def __init__(self):
        self.values = []

    def configure(self, values=None):
        if values is not None:
            self.values = values


@unittest.skipUnless(HAVE_TKINTER, "tkinter unavailable on this host")
class TopologyWindowTests(unittest.TestCase):
    def editor(self):
        from engineering.simulation.studio_topology_editor import TopologyEditor
        profile = {"id": "p", "provider": "renode", "processor": "arm", "os": "zephyr",
                   "target": "board", "firmware_sha256": "a" * 64, "capabilities": ["io"],
                   "protocols": ["canfd"], "route_pairs": []}
        catalog = {"schema": "zarc.virtual-profile-catalog/1", "profiles": [profile,
                   dict(profile, id="q", firmware_sha256="b" * 64)], "protocols": ["canfd"]}
        topology = {"schema": "zarc.reference-topology/1", "id": "draft",
                    "catalog_sha256": fingerprint(catalog),
                    "ecus": [{"id": x, "profile": "p", "capabilities": ["io"]}
                             for x in ("a", "b", "c")],
                    "networks": [{"id": "bus", "protocol": "canfd",
                                  "members": ["a", "b", "c"]},
                                 {"id": "aux", "protocol": "canfd", "members": ["c", "a"]}],
                    "routes": [{"id": "r", "source": "a", "destination": "b",
                                "networks": ["bus"], "gateways": []}]}
        return TopologyEditor(topology, catalog,
                               expected_topology_sha256=fingerprint(topology),
                               expected_catalog_sha256=fingerprint(catalog))

    def window(self):
        from engineering.simulation.studio_topology_window import TopologyWindow
        win = object.__new__(TopologyWindow)
        win.editor = self.editor()
        win.root = None
        win.profiles = {p["id"]: p for p in win.editor.snapshot().get("profiles", [])}
        for name in ("status", "selection", "profile", "capabilities", "network", "member"):
            setattr(win, name, FakeVar())
        win.draft = FakeText()
        win.network_box = FakeCombo()
        win.member_box = FakeCombo()
        win.draw = lambda: None
        win.refresh()
        return win

    def draft_value(self, win):
        return json.loads(win.draft.get("1.0", "end"))

    def test_refresh_projects_snapshot_into_draft_and_choices(self):
        win = self.window()
        snapshot = win.editor.snapshot()
        self.assertEqual(self.draft_value(win), {k: snapshot[k] for k in
                                                 ("ecus", "networks", "routes")})
        self.assertEqual(win.network_box.values, ["bus", "aux"])
        self.assertEqual(win.member_box.values, ["a", "b", "c"])
        self.assertEqual(win.network.get(), "bus")
        self.assertEqual(win.member.get(), "a")

    def test_select_reads_ecu_allocation(self):
        win = self.window()
        win.select("b")
        self.assertEqual(win.selection.get(), "b")
        self.assertEqual(win.member.get(), "b")
        self.assertEqual(win.profile.get(), "p")
        self.assertEqual(win.capabilities.get(), "io")

    def test_apply_requires_exact_inventories(self):
        win = self.window()
        clean = self.draft_value(win)
        win.draft.content = "not json"
        with self.assertRaises(ValueError):
            win.apply()
        win.draft.content = json.dumps([1, 2, 3])
        with self.assertRaisesRegex(ValueError, "Expected ECU, network and route inventories"):
            win.apply()
        partial = {k: v for k, v in clean.items() if k != "routes"}
        win.draft.content = json.dumps(partial)
        with self.assertRaisesRegex(ValueError, "Expected ECU, network and route inventories"):
            win.apply()
        extra = dict(clean, extra=1)
        win.draft.content = json.dumps(extra)
        with self.assertRaisesRegex(ValueError, "Expected ECU, network and route inventories"):
            win.apply()
        invalid = json.loads(json.dumps(clean))
        invalid["ecus"][0]["capabilities"] = ["not-allocated"]
        win.draft.content = json.dumps(invalid)
        with self.assertRaisesRegex(ValueError, "unsupported ECU capability"):
            win.apply()
        self.assertEqual(win.editor.snapshot()["ecus"][0]["capabilities"], ["io"])

    def test_apply_commits_validated_edit(self):
        win = self.window()
        win.selection.set("stale")
        valid = self.draft_value(win)
        valid["ecus"][0]["profile"] = "q"
        win.draft.content = json.dumps(valid)
        win.apply()
        self.assertEqual(win.status.get(), "Validated configuration — native execution NOT RUN")
        self.assertEqual(win.selection.get(), "")
        self.assertEqual(win.editor.snapshot()["ecus"][0]["profile"], "q")
        self.assertEqual(self.draft_value(win), {k: win.editor.snapshot()[k]
                                                 for k in ("ecus", "networks", "routes")})

    def test_dirty_draft_blocks_membership_and_allocate(self):
        win = self.window()
        dirty = self.draft_value(win)
        dirty["routes"][0]["id"] = "edited"
        win.draft.content = json.dumps(dirty)
        with self.assertRaisesRegex(ValueError,
                                    "Apply or revert the pending JSON draft first"):
            win.membership(True)
        with self.assertRaisesRegex(ValueError,
                                    "Apply or revert the pending JSON draft first"):
            win.allocate()
        with patch("engineering.simulation.studio_topology_window.messagebox") as errors:
            win.guard(lambda: win.membership(True))
        self.assertEqual(win.status.get(),
                         "Edit refused: Apply or revert the pending JSON draft first")
        errors.showerror.assert_called_once_with("Topology edit refused",
                                                 "Apply or revert the pending JSON draft first",
                                                 parent=None)

    def test_membership_and_allocate_refusals_are_reported(self):
        win = self.window()
        with patch("engineering.simulation.studio_topology_window.messagebox") as errors:
            win.guard(lambda: win.membership(True))
            self.assertEqual(win.status.get(), "Edit refused: ECU is already connected")
            errors.showerror.assert_called_once()
            win.network.set("missing")
            win.guard(lambda: win.membership(False))
            self.assertEqual(win.status.get(), "Edit refused: Unknown network")
        win.network.set("bus")
        win.member.set("c")
        win.selection.set("a")
        win.profile.set("q")
        win.capabilities.set("io,,  ")
        win.allocate()
        self.assertEqual(win.status.get(), "Firmware profile allocated — native execution NOT RUN")
        ecu = next(e for e in win.editor.snapshot()["ecus"] if e["id"] == "a")
        self.assertEqual(ecu["profile"], "q")
        self.assertEqual(ecu["capabilities"], ["io"])
        win.member.set("c")
        win.membership(False)
        self.assertEqual(win.status.get(), "Validated network membership — native execution NOT RUN")
        bus = next(n for n in win.editor.snapshot()["networks"] if n["id"] == "bus")
        self.assertEqual(bus["members"], ["a", "b"])

    def test_guard_classification(self):
        win = self.window()

        def boom(error):
            raise error

        with patch("engineering.simulation.studio_topology_window.messagebox") as errors:
            with self.assertRaises(RuntimeError):
                win.guard(lambda: boom(RuntimeError("not a refusal")))
            win.guard(lambda: boom(KeyError("k")))
        errors.showerror.assert_called_once_with("Topology edit refused", "'k'", parent=None)
        self.assertEqual(win.status.get(), "Edit refused: 'k'")

    def test_export_writes_snapshot_and_refuses_existing_file(self):
        win = self.window()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch("engineering.simulation.studio_topology_window.filedialog") as dialog:
                dialog.asksaveasfilename.return_value = ""
                win.export()
                self.assertFalse((root / "out.json").exists())
                target = root / "out.json"
                dialog.asksaveasfilename.return_value = str(target)
                win.export()
                snapshot = win.editor.snapshot()
                self.assertEqual(json.loads(target.read_text(encoding="utf-8")), snapshot)
                self.assertEqual(win.status.get(),
                                 "Exported validated topology; SHA-256 " + fingerprint(snapshot))
                with patch("engineering.simulation.studio_topology_window.messagebox"):
                    win.guard(win.export)
                self.assertTrue(win.status.get().startswith("Edit refused: "))


if __name__ == "__main__":
    unittest.main()