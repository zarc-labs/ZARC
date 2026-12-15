# SPDX-License-Identifier: Apache-2.0
import io
import json
import unittest
from unittest.mock import patch
from engineering.tooling.verification.aggregate_verification import fetch_runs

class DependencyAggregatePaginationTests(unittest.TestCase):
    def test_complete_second_page(self):
        def response(items):
            return io.BytesIO(json.dumps({"total_count": 101, "workflow_runs": items}).encode())
        first = [{"id": i} for i in range(100)]
        with patch("engineering.tooling.verification.aggregate_verification.urlopen", side_effect=[response(first), response([{"id": 100}])]):
            self.assertEqual(len(fetch_runs("owner/repo", "a" * 40, "test")), 101)

    def test_duplicate_page_held(self):
        def response(items):
            return io.BytesIO(json.dumps({"total_count": 2, "workflow_runs": items}).encode())
        with patch("engineering.tooling.verification.aggregate_verification.urlopen", side_effect=[response([{"id": 1}]), response([{"id": 1}])]):
            with self.assertRaises(ValueError):
                fetch_runs("owner/repo", "a" * 40, "test")

if __name__ == "__main__":
    unittest.main()
