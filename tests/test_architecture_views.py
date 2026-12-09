"""Regression cases for comparing committed Mermaid and SVG views."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import unittest

from engineering.tooling.architecture.verify_architecture_views import diagram_errors

VIEWS = Path(__file__).resolve().parents[1] / "docs" / "architecture" / "5.0.0" / "views"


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
