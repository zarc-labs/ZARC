# SPDX-License-Identifier: MIT
import importlib.util
import json
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("oracle",Path(__file__).with_name("verify_p01_plant.py"))
oracle=importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)

def sample():
    rows=[]; markers=["ZARC-P01-HPC READY runtime=1 zones=2"]
    for i,(v,uv) in enumerate(zip([1,1,1,0,0,0,1],[0,800000,1600000,2400000,1800000,1200000,600000]),1):
        next_uv=max(0,min(3300000,uv+(800000 if v else -600000)))
        rows.append({"step":i,"logical_ms":1000*i,"hpc_ack":True,
            "samples":[{"role":r,"adc":round(uv*65535/3300000),"demand":1,
                        "output":v,"seq":i,"voltage_uv":uv} for r in ("front","rear")],
            "next_voltage_uv":{"front":next_uv,"rear":next_uv}})
        markers.append(f"ZARC-P01-GRANT step={i} logical_ms={1000*i} front={i} rear={i} bits={3*v}")
    return rows,markers

def verify(rows,markers):
    oracle.verify("\n".join(map(json.dumps,rows)),"\n".join(markers))

class PlantOracleTests(unittest.TestCase):
    def test_valid(self):
        verify(*sample())
    def test_missing_grant(self):
        rows,m=sample()
        with self.assertRaises(ValueError): verify(rows,m[:-1])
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

if __name__=="__main__":
    unittest.main()
