# SPDX-License-Identifier: Apache-2.0
"""Host contract tests for configurable P01 scenarios, not emulator execution."""
import json
from pathlib import Path
import tempfile
import unittest

from p01_plant import model
from verify_p01_plant import verify


class ConfiguredScenarioTests(unittest.TestCase):
    def plan(self, rows):
        return {"schema": "zarc.p01-demand/1", "demands": rows}

    def test_default_equivalence(self):
        plan = self.plan([{"front": 1, "rear": 1}] * 7)
        grants = model.scenario_grants(plan)
        self.assertEqual([x["bits"] for x in grants], [3*v for v in model.GRANT_OUTPUTS])

    def test_independent_demands_and_oracle(self):
        plan = self.plan([{"front": 1, "rear": 0}] * 7 + [{"front": 0, "rear": 1}])
        rows, markers = [], ["ZARC-P01-HPC READY runtime=1 zones=2"]
        for grant in model.scenario_grants(plan):
            step = grant["step"]
            rows.append({"step": step, "logical_ms": grant["logical_ms"], "hpc_ack": True,
                         "samples": [dict(grant["samples"][role], role=role, seq=step)
                                     for role in ("front", "rear")],
                         "next_voltage_uv": grant["next_voltage_uv"]})
            markers.append(f"ZARC-P01-GRANT step={step} logical_ms={grant['logical_ms']} "
                           f"front={step} rear={step} bits={grant['bits']}")
        self.assertEqual([g["bits"] for g in model.scenario_grants(plan)], [1,1,1,0,0,0,1,2])
        verify("\n".join(map(json.dumps, rows)), "\n".join(markers), plan)
        rows[0]["samples"][1]["demand"] = 1
        with self.assertRaises(ValueError):
            verify("\n".join(map(json.dumps, rows)), "\n".join(markers), plan)

    def test_invalid_scenarios(self):
        for rows in ([], [{"front": True, "rear": 1}], [{"front": 2, "rear": 0}],
                     [{"front": 1, "rear": 1}] * 33):
            with self.assertRaises(ValueError):
                model.validate_scenario(self.plan(rows))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "scenario.json"
            path.write_text('{"schema":"zarc.p01-demand/1","demands":[{"front":0,"front":1,"rear":0}]}')
            with self.assertRaises(ValueError):
                model.read_scenario(path)


if __name__ == "__main__":
    unittest.main()
