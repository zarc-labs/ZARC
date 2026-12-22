"""Regression cases for comparing committed Mermaid and SVG views."""
# SPDX-License-Identifier: Apache-2.0
import base64
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from engineering.tooling.architecture.verify_architecture_views import diagram_errors

VIEWS = Path(__file__).resolve().parents[1] / "docs" / "architecture" / "3.0.0" / "views"


class ArchitectureViewTests(unittest.TestCase):
    def setUp(self):
        self.source = (VIEWS / "VIEW-017-traceability.mmd").read_text(encoding="utf-8")
        self.svg = (VIEWS / "VIEW-017-traceability.svg").read_text(encoding="utf-8")

    def test_missing_and_stale_labels(self):
        mutated = self.svg.replace("active revision", "frozen baseline", 1)
        self.assertNotEqual(mutated, self.svg)
        errors = diagram_errors(self.source, mutated)
        self.assertTrue(any("rendered labels differ" in error for error in errors), errors)

    def test_changed_flowchart_topology(self):
        mutated = self.source.replace("NEED --> REQ", "NEED --> CAP")
        self.assertNotEqual(mutated, self.source)
        errors = diagram_errors(mutated, self.svg)
        self.assertTrue(any("rendered links differ" in error for error in errors), errors)

    def test_broken_svg_fragment_reference(self):
        mutated = self.svg.replace("url(#my-svg_flowchart-v2-pointEnd-margin)", "url(#missing-marker)", 1)
        self.assertNotEqual(mutated, self.svg)
        errors = diagram_errors(self.source, mutated)
        self.assertTrue(any("broken SVG fragment references" in error for error in errors), errors)

    def test_duplicate_svg_identifiers_are_reported(self):
        # A set of identifiers cannot see a second element reusing an id.
        root = ET.fromstring(self.svg)
        identified = [element for element in root.iter() if element.get("id")]
        identified[1].set("id", identified[0].get("id"))
        errors = diagram_errors(self.source, ET.tostring(root, encoding="unicode"))
        self.assertTrue(any("duplicate SVG identifiers" in error for error in errors), errors)

    def test_sequence_message_sender_and_receiver_are_compared(self):
        # Swapping the participants keeps every label and the message count, so
        # only a source/destination comparison can reject it.
        source = (VIEWS / "VIEW-007-contracts.mmd").read_text(encoding="utf-8")
        mutated = source.replace("BIND->>PEER: transport frame or message",
                                 "PEER->>BIND: transport frame or message")
        self.assertNotEqual(mutated, source)
        svg = (VIEWS / "VIEW-007-contracts.svg").read_text(encoding="utf-8")
        errors = diagram_errors(mutated, svg)
        self.assertTrue(any("rendered links differ" in error for error in errors), errors)

    def test_state_transition_source_and_destination_are_compared(self):
        source = (VIEWS / "VIEW-022-states.mmd").read_text(encoding="utf-8")
        mutated = source.replace("Reset --> Boot : power on", "Boot --> Reset : power on")
        self.assertNotEqual(mutated, source)
        svg = (VIEWS / "VIEW-022-states.svg").read_text(encoding="utf-8")
        errors = diagram_errors(mutated, svg)
        self.assertTrue(any("rendered links differ" in error for error in errors), errors)

    def test_rendered_sequence_direction_is_read_from_the_lifelines(self):
        source = (VIEWS / "VIEW-007-contracts.mmd").read_text(encoding="utf-8")
        root = ET.fromstring((VIEWS / "VIEW-007-contracts.svg").read_text(encoding="utf-8"))
        message = next(element for element in root.iter() if element.get("data-id") == "i0")
        message.set("x1", message.get("x2"))
        message.set("x2", "76")
        errors = diagram_errors(source, ET.tostring(root, encoding="unicode"))
        self.assertTrue(any("rendered links differ" in error for error in errors), errors)

    def test_rendered_state_direction_is_read_from_the_edge_endpoints(self):
        source = (VIEWS / "VIEW-022-states.mmd").read_text(encoding="utf-8")
        root = ET.fromstring((VIEWS / "VIEW-022-states.svg").read_text(encoding="utf-8"))
        transition = next(element for element in root.iter() if element.get("data-id") == "edge1")
        points = json.loads(base64.b64decode(transition.get("data-points")))
        points.reverse()
        transition.set("data-points", base64.b64encode(json.dumps(points).encode()).decode())
        errors = diagram_errors(source, ET.tostring(root, encoding="unicode"))
        self.assertTrue(any("rendered links differ" in error for error in errors), errors)

    def test_all_committed_views(self):
        for source in sorted(VIEWS.glob("VIEW-*.mmd")):
            with self.subTest(view=source.name):
                self.assertEqual(
                    diagram_errors(
                        source.read_text(encoding="utf-8"),
                        source.with_suffix(".svg").read_text(encoding="utf-8"),
                    ),
                    [],
                )

if __name__ == "__main__":
    unittest.main()
