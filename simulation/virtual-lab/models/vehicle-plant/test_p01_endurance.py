# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from p01_closed_loop import Profile
from p01_power import PowerSpec
from p01_endurance import compare, execute
from test_p01_powered_vehicle import CONFIG

CYCLE = [{"request":"OFF","commands":{}},
         *[{"request":"WAKE","commands":{}}]*4,
         {"request":"WAKE","commands":{"drive":500}},
         {"request":"SLEEP","commands":{"brake":1000}}]

# Runs the campaign in a fresh interpreter under a chosen hash seed and prints
# the rolling trace digest, so a seed-dependent ordering cannot hide in-process.
CHILD = (
    "import json,sys;"
    "sys.path.insert(0, sys.argv[1]);"
    "from p01_closed_loop import Profile;"
    "from p01_power import PowerSpec;"
    "from p01_endurance import execute;"
    "from test_p01_powered_vehicle import CONFIG;"
    "cycle = json.loads(sys.argv[2]);"
    "print(execute(Profile.from_mapping(CONFIG), PowerSpec(), cycle['cycle'],"
    "      cycle['repeats'])['trace_sha256'])"
)


def _digest_from_new_process(hash_seed):
    payload = json.dumps({"cycle": CYCLE, "repeats": 100})
    result = subprocess.run(
        [sys.executable, "-c", CHILD, str(Path(__file__).resolve().parent), payload],
        capture_output=True, text=True,
        env=dict(os.environ, PYTHONHASHSEED=str(hash_seed)),
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


class EnduranceTests(unittest.TestCase):
    def test_repeated_power_cycle(self):
        result=compare(Profile.from_mapping(CONFIG),PowerSpec(),CYCLE,100)
        self.assertEqual(result["run"]["steps"],700)
        self.assertEqual(result["run"]["logical_ms"],70000)
        self.assertEqual(sum(result["run"]["mode_counts"].values()),700)
        self.assertEqual(result["run"]["mode_counts"]["ACTIVE"],200)
        self.assertEqual(result["acceptance"],"NOT RUN")

    def test_bounds_and_unknown_input(self):
        profile=Profile.from_mapping(CONFIG)
        for cycle,repeats in (([],1),([{"request":"OFF","commands":{}}],10001),
                              ([{"request":"OFF","commands":{},"unknown":0}],1)):
            with self.assertRaises(ValueError): compare(profile,PowerSpec(),cycle,repeats)

    def test_trace_digest_reproduces_across_processes(self):
        # compare() runs execute() twice in one interpreter, so it only catches
        # state leaking between calls; a trace that depends on the interpreter's
        # per-process string hash reproduces there and diverges between builds.
        # Both legs are required: an order-independent digest would also pass if
        # the campaign were replaced by a constant.
        first = _digest_from_new_process(1)
        second = _digest_from_new_process(999)
        self.assertEqual(first, second)
        self.assertEqual(first, execute(Profile.from_mapping(CONFIG), PowerSpec(),
                                        CYCLE, 100)["trace_sha256"])

    def test_trace_digest_follows_the_stimuli(self):
        # Guards the leg above against a canned digest.
        baseline = _digest_from_new_process(1)
        shorter = json.dumps({"cycle": CYCLE[:3], "repeats": 100})
        other = subprocess.run(
            [sys.executable, "-c", CHILD, str(Path(__file__).resolve().parent), shorter],
            capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED="1"))
        self.assertEqual(other.returncode, 0, other.stderr)
        self.assertNotEqual(baseline, other.stdout.strip())
        altered = json.dumps({"cycle": [dict(CYCLE[5], commands={"drive": 400}),
                                        *CYCLE[:5], *CYCLE[6:]], "repeats": 100})
        third = subprocess.run(
            [sys.executable, "-c", CHILD, str(Path(__file__).resolve().parent), altered],
            capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED="1"))
        self.assertEqual(third.returncode, 0, third.stderr)
        self.assertNotEqual(baseline, third.stdout.strip())


if __name__=="__main__": unittest.main()
