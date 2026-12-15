# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from p01_gate import verify_manifest, verify_robot, verify_retained_images

class GateTests(unittest.TestCase):
    def test_artifacts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/"build/evidence"; folder.mkdir(parents=True)
            data=root/"build/image"; data.write_bytes(b"actual fixture bytes")
            h=hashlib.sha256(data.read_bytes()).hexdigest()
            commit="a"*40
            (folder/"source-commit.txt").write_text(commit)
            manifest=folder/"images.sha256"
            manifest.write_text(f"{h}  build/image\n")
            self.assertEqual(verify_manifest(root,"evidence",{"build/image"},commit),{"build/image":h})
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},"b"*40)
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image","build/other"},commit)
            data.write_bytes(b"changed")
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},commit)
            manifest.write_text(f"{h}  ../outside\n")
            with self.assertRaises(ValueError): verify_manifest(root,"evidence",{"build/image"},commit)
    def test_every_embedded_image_is_checked(self):
        root=Path("fixture")
        with patch("p01_gate.verify_images", return_value={"fixture": True}) as verify:
            result=verify_retained_images(root)
        roles={"single","front","rear","body","power","front-variant","front-supply","front-position"}
        self.assertEqual(set(result),roles)
        self.assertEqual(verify.call_count,len(roles))
        for role in roles:
            folder=root/"build/p01/zephyr" if role=="single" else root/"build/p01-network"/role/"zephyr"
            verify.assert_any_call(folder/"zephyr.elf",folder/"zephyr.bin",folder/"zephyr.hex")
        with patch("p01_gate.verify_images", side_effect=ValueError("image mismatch")):
            with self.assertRaisesRegex(ValueError,"image mismatch"):
                verify_retained_images(root)

    def test_robot(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); path=folder/"robot_output.xml"
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})
            path.write_text('<robot><suite><test name="native"><status status="PASS"/></test><status status="PASS"/></suite></robot>')
            self.assertEqual(verify_robot(folder,{"native"}),["native"])
            with self.assertRaises(ValueError): verify_robot(folder,{"native","another"})
            # A suite-level failure contradicts the run even with passing tests.
            path.write_text('<robot><suite><test name="native"><status status="PASS"/></test><status status="FAIL"/></suite></robot>')
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})
            path.write_text('<robot><suite><test name="native"><status status="PASS"/></test></suite></robot>')
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})
            path.write_text('<robot><suite><test name="native"><status status="FAIL"/></test><status status="PASS"/></suite></robot>')
            with self.assertRaises(ValueError): verify_robot(folder,{"native"})

    def test_statistics_block_is_not_a_suite_result(self):
        # Real output.xml carries a <suite> element inside <statistics> that has no
        # status of its own; reading it as a suite result would contradict every run.
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            (folder/"robot_output.xml").write_text(
                '<robot><suite id="s1" name="P01"><test name="native">'
                '<status status="PASS"/></test><status status="PASS"/></suite>'
                '<statistics><suite><stat id="s1" name="P01">4</stat></suite></statistics>'
                '</robot>')
            self.assertEqual(verify_robot(folder,{"native"}),["native"])

    def test_recorded_failure_message_is_refused(self):
        # Robot reports a failure raised outside a test body only in <errors>, and
        # a keyword failure can be logged while its parent status reads PASS. Either
        # way the message contradicts the report. A warning is not a contradiction.
        passing = ('<robot><suite id="s1" name="P01"><test name="native">'
                   '<status status="PASS"/></test><status status="PASS"/></suite>')
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); path=folder/"robot_output.xml"
            for report in ('<errors><msg level="WARN">slow</msg></errors>',
                           '<kw><msg level="INFO">checked</msg></kw>'):
                with self.subTest(allowed=report):
                    path.write_text(passing+report+'</robot>')
                    self.assertEqual(verify_robot(folder,{"native"}),["native"])
            for report in ('<errors><msg level="FAIL">teardown</msg></errors>',
                           '<errors><msg level="ERROR">teardown</msg></errors>',
                           '<kw><msg level="FAIL">inside a passing test</msg></kw>'):
                with self.subTest(refused=report):
                    path.write_text(passing+report+'</robot>')
                    with self.assertRaisesRegex(ValueError,"recorded failure message"):
                        verify_robot(folder,{"native"})

if __name__=="__main__": unittest.main()
