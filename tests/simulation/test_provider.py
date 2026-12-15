# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from engineering.simulation.provider import ROLES, parse_capture, RenodeArtifactProvider, compare_replays, change_impact

def synthetic(role, duty=50):
    lines = [f"ZARC-VEH READY {role}"]
    if role == "gateway": lines.append("ZARC-VEH REJECT gateway malformed")
    lines += [f"ZARC-VEH {role} {i} {100+i*10} {b} {duty if role=='body' and b else 0}"
              for i,b in enumerate([0,1,0])]
    lines += [f"ZARC-VEH DONE {role}"]
    return ("\n".join(lines)+"\n").encode()

class ProviderTests(unittest.TestCase):
    def test_synthetic_parser_and_replay(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for role in ROLES: (root/f"{role}.uart").write_bytes(synthetic(role))
            p=RenodeArtifactProvider()
            a=p.observe(root,"baseline")
            self.assertEqual(compare_replays(a,a)["logical_state"],"MATCH")
            self.assertEqual(a["acceptance"],"NOT RUN")
            self.assertIn("body", change_impact()["affected"])
            with self.assertRaises(ValueError): p.observe(root,"revised")
    def test_negative_inputs(self):
        raw=synthetic("body")
        for changed in [raw.replace(b" 1 50",b" 1 25"),
                        raw.replace(b"110",b"100"),
                        raw.replace(b"ZARC-VEH DONE body",b""),
                        raw+b"ZARC-VEH FAIL body io\n",
                        raw+b"ZARC-VEH body 2 130 0 0\n"]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                parse_capture(changed,"body","baseline")
        with self.assertRaises(ValueError):
            parse_capture(synthetic("gateway").replace(b"ZARC-VEH REJECT gateway malformed\n",b""),"gateway","baseline")

if __name__ == "__main__":
    unittest.main()
