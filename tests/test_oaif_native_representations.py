# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_representations import admit_representations


class RepresentationTests(unittest.TestCase):
    def test_prefix_preserves_whole_scalars_and_reports_loss(self):
        library={"library":"sample","version":"1.0.0","units":[],"quantities":[],"frames":[],
                 "types":[{"id":"Label","kind":"boundedText","maxUtf8Bytes":16}]}
        schemas={"semantic-library":{"type":"object"},"representations":{"type":"object"}}
        doc={"library":{"id":"sample","version":"1.0.0"},
             "mappings":[{"id":"p","type":"Label","representation":"utf8-prefix","maxUtf8Bytes":4,
                          "classification":"lossy","reason":"explicit-prefix-loss"}],
             "trials":[{"id":"trial","mapping":"p","input":"aé猫","outcome":"represented",
                        "output":"aé","loss":True}]}
        self.assertEqual(admit_representations(doc,library,schemas),"ADMIT")
        doc["trials"][0]["loss"]=False
        self.assertEqual(admit_representations(doc,library,schemas),"BM_TRIAL_LOSS")
