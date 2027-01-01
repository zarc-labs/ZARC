# SPDX-License-Identifier: Apache-2.0
import unittest

from engineering.integration.oaif_native import encoding_outcome


class NativeEncodingTests(unittest.TestCase):
    def test_exact_object_parsing(self):
        self.assertEqual(encoding_outcome('{"x":"\\ud83d\\ude00"}'),"PARSE_ADMIT")
        self.assertEqual(encoding_outcome('{"x":1,"\\u0078":2}'),"PARSE_REFUSE")
        self.assertEqual(encoding_outcome('{"x":"\\ud800"}'),"PARSE_REFUSE")
        self.assertEqual(encoding_outcome('[]'),"PARSE_REFUSE")
