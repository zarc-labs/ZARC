# SPDX-License-Identifier: MIT
import hashlib
from pathlib import Path
import tempfile
import unittest
from p01_gate import verify_manifest, verify_robot

class GateTests(unittest.TestCase):
    def test_artifacts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/"build/evidence"; folder.mkdir(parents=True)
            data=root/"build/image"; data.write_bytes(b"actual fixture bytes")
            h=hashlib.sha256(data.read_bytes()).hexdigest()
            commit="a"*40
            (folder/"source-commit.txt").write_text(commit)
            manifest=folder/"artifacts.sha256"
            manifest.write_text(f"{h}  build/image\n")
            self.assertEqual(verify_manifest(root,"evidence",{"build/image"},commit),{"build/image":h})
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},"b"*40)
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image","build/other"},commit)
            data.write_bytes(b"changed")
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},commit)
            manifest.write_text(f"{h}  ../outside\n")
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},commit)
    def test_robot(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); path=folder/"robot_output.xml"
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})
            path.write_text('<robot><suite><test name="native"><status status="PASS"/></test></suite></robot>')
            self.assertEqual(verify_robot(folder,{"native"}),["native"])
            with self.assertRaises(ValueError): verify_robot(folder,{"native","another"})
            path.write_text(path.read_text().replace("PASS","FAIL"))
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})

if __name__=="__main__": unittest.main()
