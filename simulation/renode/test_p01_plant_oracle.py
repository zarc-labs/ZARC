# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import re
import unittest

spec=importlib.util.spec_from_file_location("oracle",Path(__file__).with_name("verify_p01_plant.py"))
oracle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)
model=oracle.model

def sample():
    # The fixture follows the model declaration, so it cannot drift from it.
    rows=[]; markers=["ZARC-P01-HPC READY runtime=1 zones=2"]
    for grant in model.expected_grants():
        rows.append({"step":grant["step"],"logical_ms":grant["logical_ms"],"hpc_ack":True,
            "samples":[{"role":r,"adc":grant["adc"],"demand":1,"output":grant["output"],
                        "seq":grant["step"],"voltage_uv":grant["voltage_uv"]}
                       for r in ("front","rear")],
            "next_voltage_uv":{"front":grant["next_voltage_uv"],"rear":grant["next_voltage_uv"]}})
        markers.append(f"ZARC-P01-GRANT step={grant['step']} logical_ms={grant['logical_ms']} "
                       f"front={grant['step']} rear={grant['step']} bits={grant['bits']}")
    return rows,markers

def campaign():
    """Grant outputs the shipped Robot keyword applies, read from its own FOR row."""
    text=Path(__file__).with_name("p01-network.robot").read_text(encoding="utf-8")
    row=re.search(r"^([ \t]*)FOR[ \t]+\$\{expected\}[ \t]+IN[ \t]+([01](?:[ \t]+[01])*)$",text,re.M)
    if row is None:
        raise AssertionError("Run Thermal Plant declares no grant FOR row")
    return tuple(int(value) for value in row[2].split())

def verify(rows,markers):
    oracle.verify("\n".join(map(json.dumps,rows)),"\n".join(markers))

class PlantOracleTests(unittest.TestCase):
    def test_valid(self):
        verify(*sample())
    def test_declared_campaign_matches_the_model(self):
        # The scenario and the oracle both have to agree with the model's own
        # declaration; a silent change on either side fails here.
        self.assertEqual(campaign(),model.GRANT_OUTPUTS)
        self.assertEqual(len(model.expected_grants()),len(campaign()))
    def test_missing_grant(self):
        rows,m=sample()
        with self.assertRaises(ValueError): verify(rows,m[:-1])
    def test_short_trace(self):
        rows,m=sample()
        with self.assertRaises(ValueError): verify(rows[:-1],m)
    def test_missing_zone(self):
        rows,m=sample(); rows[0]["samples"].pop()
        with self.assertRaises(ValueError): verify(rows,m)
    def test_wrong_adc(self):
        rows,m=sample(); rows[1]["samples"][0]["adc"]=0
        with self.assertRaises(ValueError): verify(rows,m)
    def test_wrong_feedback(self):
        rows,m=sample(); rows[1]["next_voltage_uv"]["rear"]=0
        with self.assertRaises(ValueError): verify(rows,m)
    def test_wrong_guest_time(self):
        rows,m=sample(); m[2]=m[2].replace("logical_ms=2000","logical_ms=1000")
        with self.assertRaises(ValueError): verify(rows,m)
    def test_unacknowledged(self):
        rows,m=sample(); rows[1]["hpc_ack"]=False
        with self.assertRaises(ValueError): verify(rows,m)
    def test_grant_outside_declared_campaign(self):
        rows,m=sample()
        rows[0]["samples"][0]["output"]=0
        with self.assertRaises(ValueError): verify(rows,m)

if __name__=="__main__":
    unittest.main()
