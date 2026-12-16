# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import tempfile
import unittest
from p01_metrics import verify, ROLES

def metric(role):
    return (f"ZARC-P01-METRIC {role} generation=1 elapsed_ms=2 pending=0 peak=1 capacity=4 "
            f"stack_free=500 refused=0 expired=0 dropped=0\n")

class NativeMetricsTests(unittest.TestCase):
    def captures(self,root):
        for role in ROLES:
            (root/(role+".uart")).write_text(metric(role),encoding="utf-8")

    def test_require_every_role_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.captures(root)
            self.assertEqual(len(verify(root)),4)
            p=root/"front.uart"
            p.write_text(p.read_text().replace("elapsed_ms=2","elapsed_ms=101"),encoding="utf-8")
            with self.assertRaises(ValueError): verify(root)
            p.unlink()
            with self.assertRaises(ValueError): verify(root)

    def test_native_failure_marker_is_a_contradiction(self):
        # A metric line is not evidence while the same capture records a native
        # failure, including the end-of-line STORAGE-FAIL forms.
        for marker in ("ZARC-P01-NET body FAIL init","ZARC-P01-DIAG body STORAGE-FAIL",
                       "ZARC-P01-DIAG body STORAGE-CLOSE-FAIL"):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as d:
                root=Path(d); self.captures(root)
                p=root/"body.uart"
                p.write_text(p.read_text()+marker+"\n",encoding="utf-8")
                with self.assertRaises(ValueError): verify(root)

if __name__=="__main__": unittest.main()
