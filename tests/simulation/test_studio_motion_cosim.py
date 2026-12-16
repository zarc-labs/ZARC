# SPDX-License-Identifier: Apache-2.0
import math
import unittest

from engineering.local_exchange.serialization import sha256_object
from engineering.simulation.studio_motion_cosim import PLAN_SCHEMA, run_motion


def command(target=4, steering=0, grade=0):
    return {"target_m_s": target, "steering_rad": steering, "grade_rad": grade}


def plan(commands):
    return {"schema": PLAN_SCHEMA, "commands": commands}


class MotionCosimTests(unittest.TestCase):
    def test_controller_plant_feedback_and_deterministic_replay(self):
        inputs = plan([command()] * 100 + [command(0)] * 100)
        result = run_motion(inputs)
        self.assertEqual(result, run_motion(inputs))
        record = result["record"]
        self.assertEqual(result["record_sha256"], sha256_object(record))
        frames = record["graph_run"]["record"]["frames"]
        self.assertEqual(len(frames), 200)
        self.assertEqual(frames[0]["outputs"]["plant"]["speed_m_s"], 0)
        self.assertEqual(frames[0]["outputs"]["controller"]["drive_n"], 4000)
        self.assertGreater(frames[1]["outputs"]["plant"]["speed_m_s"], 0)
        self.assertGreater(frames[99]["outputs"]["plant"]["speed_m_s"], 3)
        self.assertGreater(frames[100]["outputs"]["controller"]["brake_n"], 0)
        self.assertLess(frames[-1]["outputs"]["plant"]["speed_m_s"], .1)
        for previous, current in zip(frames, frames[1:]):
            self.assertEqual(current["start_ms"], previous["end_ms"])
            self.assertEqual(current["inputs"]["plant"]["drive_n"],
                             previous["outputs"]["controller"]["drive_n"])
            self.assertEqual(current["inputs"]["plant"]["brake_n"],
                             previous["outputs"]["controller"]["brake_n"])
            self.assertEqual(current["inputs"]["controller"]["speed_m_s"],
                             previous["outputs"]["plant"]["speed_m_s"])
        self.assertEqual(record["acceptance"], "NOT RUN")
        self.assertEqual(record["native_execution"], "NOT RUN")

    def test_curvature_and_no_unmodelled_lateral_motion(self):
        frames = run_motion(plan([command(3, .15)] * 100))["record"]["graph_run"]["record"]["frames"]
        state = frames[-1]["outputs"]["plant"]
        radius = 2.7 / math.tan(.15)
        self.assertAlmostEqual(state["heading_rad"], state["distance_m"] / radius)
        self.assertAlmostEqual(state["x_m"], radius * math.sin(state["heading_rad"]))
        self.assertAlmostEqual(state["y_m"], radius * (1-math.cos(state["heading_rad"])))

    def test_refuses_invalid_or_outside_envelope(self):
        for commands in ([], [command(True)], [command(float("nan"))],
                         [command(16)], [command(3, 1)], [command()] * 1001,
                         [command(15, .6)] * 1000):
            with self.subTest(count=len(commands)), self.assertRaises(ValueError):
                run_motion(plan(commands))

if __name__ == "__main__":
    unittest.main()
