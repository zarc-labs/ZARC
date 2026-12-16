# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
from p01_replay import verify

def trace():
    v=0
    rows=[]
    for i,o in enumerate((1,1,1,0,0,0,1),1):
        n=max(0,min(3300000,v+(800000 if o else -600000)))
        rows.append(dict(step=i,logical_ms=i*1000,hpc_ack=False,
                         samples=[dict(role=r,seq=i,adc=round(v*65535/3300000),
                                       voltage_uv=v,demand=1,output=o) for r in ("front","rear")],
                         next_voltage_uv={"front":n,"rear":n}))
        v=n
    return rows

class ReplayTests(unittest.TestCase):
    def test_compare_two_distinct_captures(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/"a",Path(d)/"b"
            rows=trace()
            a.write_text("\n".join(map(json.dumps,rows)))
            b.write_text(a.read_text())
            self.assertEqual(verify(a,b)["result"],"MATCHED")
            with self.assertRaises(ValueError): verify(a,a)
            rows[2]["samples"][0]["adc"]=1
            b.write_text("\n".join(map(json.dumps,rows)))
            with self.assertRaises(ValueError): verify(a,b)

if __name__=="__main__": unittest.main()
