# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
import tempfile
import unittest
import p01_replay
from p01_replay import normalize, verify

GRANTS=p01_replay.model.expected_grants()

def trace(seq_base=0, adc_offset=None):
    """A faithful capture: every retained value is what the plant model predicts.

    The campaign is read from the model rather than restated here, otherwise this
    fixture and the comparator would assert the same transcribed table together.
    """
    rows=[]
    for k,grant in enumerate(GRANTS):
        offset=(adc_offset or {}).get(k,0)
        rows.append(dict(step=grant["step"],logical_ms=grant["logical_ms"],hpc_ack=False,
                         samples=[dict(role=r,seq=seq_base+k+1,
                                       adc=grant["adc"]+offset,voltage_uv=grant["voltage_uv"],
                                       demand=1,output=grant["output"])
                                  for r in ("front","rear")],
                         next_voltage_uv={r:grant["next_voltage_uv"] for r in ("front","rear")}))
    return rows

def write(path,rows):
    path.write_text("\n".join(map(json.dumps,rows)),encoding="utf-8")
    return path

class ReplayTests(unittest.TestCase):
    def test_compare_two_distinct_captures(self):
        with tempfile.TemporaryDirectory() as d:
            a=write(Path(d)/"a",trace())
            b=write(Path(d)/"b",trace())
            self.assertEqual(verify(a,b)["result"],"MATCHED")
            self.assertEqual(verify(a,b)["logical_steps"],len(GRANTS))
            with self.assertRaises(ValueError): verify(a,a)
            write(b,trace(seq_base=5000))
            self.assertEqual(verify(a,b)["result"],"MATCHED")
            rows=trace(); rows[2]["samples"][0]["adc"]=1
            write(b,rows)
            with self.assertRaises(ValueError): verify(a,b)

    def test_divergence_inside_the_tolerance_is_not_a_match(self):
        # Both captures individually satisfy the +/-2 converter band, so a
        # comparator that validates then discards the observed counts reports two
        # disagreeing runs as MATCHED on a comparison that can never be false.
        with tempfile.TemporaryDirectory() as d:
            a=write(Path(d)/"a",trace())
            b=write(Path(d)/"b",trace(adc_offset={3:1}))
            normalize(a); normalize(b)
            self.assertEqual(len(normalize(a)),len(GRANTS))
            with self.assertRaisesRegex(ValueError,"replay mismatch"): verify(a,b)

    def test_expectations_come_from_the_model(self):
        # Repeating the campaign as a literal here would let the model change and
        # this comparator keep accepting the retired trajectory.
        self.assertEqual([g["output"] for g in GRANTS],
                         list(p01_replay.model.GRANT_OUTPUTS))
        with tempfile.TemporaryDirectory() as d:
            a=write(Path(d)/"a",trace())
            self.assertEqual([r[0] for r in normalize(a)],
                             [g["step"] for g in GRANTS])
            self.assertEqual([r[2] for r in normalize(a)],list(GRANTS[k]["output"]
                             for k in range(len(GRANTS))))

    def test_rejects_a_short_or_misframed_capture(self):
        with tempfile.TemporaryDirectory() as d:
            base=write(Path(d)/"a",trace())
            for label,rows in (("truncated",trace()[:-1]),
                               ("relabelled",[dict(trace()[0],logical_ms=7)])):
                with self.subTest(case=label):
                    b=write(Path(d)/"b",rows)
                    with self.assertRaises(ValueError): verify(base,b)
            missing=Path(d)/"absent"
            with self.assertRaises(ValueError): normalize(missing)

if __name__=="__main__": unittest.main()
