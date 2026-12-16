# SPDX-License-Identifier: Apache-2.0
import os
import subprocess
import sys
import unittest

from engineering.simulation.communication_dds import validate


class DDSTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(validate(1, 1, 42), (1, 1, 42))
        for args in ((0, 1, 42), (1, 0, 42), (1, 1, -1), (True, 1, 0),
                     (1, 1, 2**32)):
            with self.assertRaises(ValueError):
                validate(*args)

    @unittest.skipUnless(os.environ.get('ZARC_RUN_DDS_FIXTURE') == '1',
                         'opt-in dedicated SDK fixture')
    def test_native(self):
        subprocess.run([sys.executable, '-c',
                        'from engineering.simulation.communication_dds import exchange; '
                        'assert exchange()["sample"] == (1, 1, 42)'],
                       check=True, timeout=15)

if __name__ == "__main__":
    unittest.main()
