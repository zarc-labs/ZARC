# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
import unittest

from engineering.local_exchange.virtual_engineering_project import ProjectError
from engineering.local_exchange.virtual_engineering_planview import (
    import_planview_fragment, export_planview_fragment,
)


class StaticPlanViewTests(unittest.TestCase):
    def setUp(self):
        # Fictional geometric drawing, not a road for navigation or execution.
        self.source = b'''<planView>
            <geometry s="0" x="-1.25" y="2.5e-1" hdg="0" length="1.25"><line/></geometry>
            <geometry s="1.25" x="0" y=".25" hdg="0.000" length="2.75"><line/></geometry>
        </planView>'''

    def test_exact_decimal_round_trip(self):
        parsed = import_planview_fragment(self.source, "1.8.1")
        self.assertEqual(parsed["segments"], [
            {"s": "0", "x": "-1.25", "y": "0.25", "hdg": "0", "length": "1.25"},
            {"s": "1.25", "x": "0", "y": "0.25", "hdg": "0", "length": "2.75"}])
        self.assertEqual(parsed["distanceUnit"], "metre")
        self.assertEqual(parsed["spatialContinuity"], "NOT ASSESSED")
        output = export_planview_fragment(parsed)
        self.assertEqual(import_planview_fragment(output, "1.8.1"), parsed)

    def test_refuse_version_primitive_and_distance_gap(self):
        with self.assertRaises(ProjectError):
            import_planview_fragment(self.source, "1.7.0")
        for altered in (self.source.replace(b"<line/>", b"<arc curvature='1'/>", 1),
                        self.source.replace(b's="1.25"', b's="1.26"'),
                        self.source.replace(b'length="2.75"', b'length="0"'),
                        self.source.replace(b'length="2.75"', b'length="NaN"'),
                        self.source.replace(b'<planView>', b'<planView extra="1">')):
            with self.assertRaises(ProjectError):
                import_planview_fragment(altered, "1.8.1")

    def test_no_inferred_spatial_qualification(self):
        parsed = import_planview_fragment(self.source, "1.8.1")
        changed = deepcopy(parsed)
        changed["spatialContinuity"] = "verified"
        with self.assertRaises(ProjectError):
            export_planview_fragment(changed)
        changed = deepcopy(parsed)
        changed["segments"][0]["x"] = "-1.250"
        with self.assertRaises(ProjectError):
            export_planview_fragment(changed)


if __name__ == "__main__":
    unittest.main()
