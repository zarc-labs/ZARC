# SPDX-License-Identifier: MIT
import io
import json
import unittest
from unittest.mock import patch
from tools.check_python_advisories import query

class DependencyAdvisoryTests(unittest.TestCase):
    def test_exact_package_query_and_status(self):
        with patch("tools.check_python_advisories.urlopen", return_value=io.BytesIO(b'{"results":[{},{"vulns":[{"id":"OSV-TEST"}]}]}')) as mocked:
            result = query([("demo", "1.2"), ("other", "2")])
        self.assertEqual(result[0]["advisories"], "none-reported")
        self.assertEqual(result[1]["advisory_ids"], ["OSV-TEST"])
        self.assertEqual(result[0]["support"], "unknown")
        self.assertEqual(json.loads(mocked.call_args.args[0].data)["queries"][0]["version"], "1.2")

    def test_incomplete_response_held(self):
        for response in (b'{"results":[]}', b'{"results":[{"next_page_token":"next"}]}'):
            with patch("tools.check_python_advisories.urlopen", return_value=io.BytesIO(response)):
                with self.assertRaises(ValueError):
                    query([("demo", "1")])
