# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_composition import admit_composition


class CompositionTests(unittest.TestCase):
    def test_selected_configuration_checks_required_links(self):
        library={"library":"sample","version":"1.0.0","units":[],"quantities":[],"frames":[],"types":[]}
        schemas={"semantic-library":{"type":"object"},"composition":{"type":"object"}}
        doc={"library":{"id":"sample","version":"1.0.0"},"groups":[{"id":"g"}],
             "components":[{"id":"source","version":"1.0.0","ports":[{"id":"p","direction":"out","type":"bool"}]},
                           {"id":"sink","version":"1.0.0","ports":[{"id":"p","direction":"in","type":"bool","cardinality":{"minimum":1,"maximum":1}}]}],
             "instances":[{"id":"s","component":"source","version":"1.0.0","group":"g"},
                          {"id":"t","component":"sink","version":"1.0.0","group":"g"}],
             "links":[{"id":"l","source":{"instance":"s","port":"p"},"target":{"instance":"t","port":"p"}}],
             "configurations":[{"id":"c","instances":["s","t"],"links":["l"]}]}
        self.assertEqual(admit_composition(doc,library,schemas),"ADMIT")
        doc["configurations"][0]["links"]=[]
        self.assertEqual(admit_composition(doc,library,schemas),"CMP_CARDINALITY")
