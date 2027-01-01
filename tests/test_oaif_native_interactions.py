# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_interactions import admit_interactions


class InteractionTests(unittest.TestCase):
    def test_recorded_query_completion_and_typed_payload(self):
        library={"library":"sample","version":"1.0.0","units":[],"quantities":[],"frames":[],
                 "types":[{"id":"Label","kind":"boundedText","maxUtf8Bytes":4}]}
        schemas={"semantic-library":{"type":"object"},"interaction":{"type":"object"}}
        doc={"library":{"id":"sample","version":"1.0.0"},
             "queries":[{"id":"q","requestType":"Label","outcomes":[
                 {"id":"yes","kind":"success","payloadType":"Label"},
                 {"id":"no","kind":"unavailable"},{"id":"declined","kind":"declined"}]}],
             "queryHistories":[{"id":"h","query":"q","request":"x","outcome":"yes","payload":"é","complete":True}]}
        self.assertEqual(admit_interactions(doc,library,schemas),"ADMIT")
        doc["queryHistories"][0]["complete"]=False
        self.assertEqual(admit_interactions(doc,library,schemas),"IQ_COMPLETE")
        doc["queryHistories"][0]["complete"]=True
        doc["queryHistories"][0]["payload"]="ééé"
        self.assertEqual(admit_interactions(doc,library,schemas),"VALUE_LENGTH")
        doc["queryHistories"][0]["payload"]="x"
        doc["queryHistories"][0]["request"]=12
        self.assertEqual(admit_interactions(doc,library,schemas),"VALUE_LENGTH")
