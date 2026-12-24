# SPDX-License-Identifier: Apache-2.0
"""Preparation failures in the lab entrypoint must be fatal, step results must not.

`docker/entrypoint.sh` runs every lab step through `run_step`, which deliberately retains a
step's exit code as a measurement: `OBSERVATIONS=(completion)` documents that a measured rc=1
is reported as OBSERVED, not as a failure. That part is correct and is protected here from the
opposite direction -- the runner must keep observing rather than aborting.

The gap this file closes is everything outside the runner. `set -uo pipefail` carries no `-e`,
so a preparation statement that fails silently lets the campaign continue: `main` made
`${LOGS}` unguarded, `campaign` opened the `${STEPS}` ledger unguarded, and `finish` derives
its verdict from `[[ -s "$STEPS" ]]`. With an unusable `${LAB_OUT}` the run therefore recorded
nothing, counted zero failures and exited 0 -- a campaign that reported success with no logs,
no ledger and no evidence. Each such statement is now either a `die()` refusal or part of the
step's own `&&` chain, and the cases below inject a real failure to prove which one runs.

The injection uses a regular file where a directory must be, so `mkdir -p` fails with ENOTDIR
for every user including root: a permission-based injection would silently pass on a runner
that executes as root.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = ROOT / "docker" / "entrypoint.sh"
BASH = shutil.which("bash")
# Statements that prepare the run: they must be guarded, because nothing downstream can
# recover evidence a failed preparation lost.
PREPARATION = re.compile(r'^(?:mkdir|rm -rf|: >)')


def statements(text):
    """Yield (line_number, joined_statement) for every logical line of the script.

    Backslash continuations and multi-line `\\`-quoted argument lists are folded so a guard on
    the closing line counts, which is how the `rm -rf ... &&` site is written.
    """
    buffer, start = [], None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if start is None:
            start = number
        buffer.append(line)
        joined = " ".join(buffer)
        # A statement continues over a line ending in a backslash or in a dangling ||, which
        # is how the two `... || die` guards are wrapped.
        # A statement continues over a trailing backslash and over a dangling `||`, which is
        # how the wrapped die() guards are written.
        complete = not re.search(r"(\\|\|\|)$", joined) and joined.count('"') % 2 == 0
        if complete:
            yield start, joined
            buffer, start = [], None


def run_lab(bash, out, repo, mode="doctor"):
    env = dict(os.environ, LAB_REPO=str(repo), LAB_OUT=str(out),
               LAB_PUBLISH=str(Path(out).parent / "published"))
    return subprocess.run([bash, str(ENTRYPOINT), mode], cwd=str(ROOT), env=env,
                          capture_output=True, text=True, timeout=300)


@unittest.skipUnless(BASH, "bash is not usable on this host")
class LabEntrypointPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = self.base / "checkout"
        self.repo.mkdir()
        # A regular file where the run tree must be: mkdir -p cannot succeed, for any uid.
        self.blocked = self.base / "blocked"
        self.blocked.write_text("not a directory\n", encoding="utf-8")
        self.out = self.blocked / "out"

    def test_an_unusable_run_directory_refuses_before_any_step_is_recorded(self):
        done = run_lab(BASH, self.out, self.repo)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("lab: cannot create the run log directory", done.stderr)
        self.assertNotIn("=====", done.stdout, "a step banner ran after preparation failed")
        self.assertFalse((self.out / "run" / "steps.tsv").exists())

    def test_a_writable_run_directory_still_records_its_steps(self):
        # Positive control: the guards above must not fire on an ordinary run, and the ledger
        # must be the thing `finish` reads, so a recorded row has to exist afterwards.
        out = self.base / "out"
        done = run_lab(BASH, out, self.repo)
        ledger = out / "run" / "steps.tsv"
        self.assertTrue(ledger.is_file(), done.stdout + done.stderr)
        self.assertIn("doctor", ledger.read_text(encoding="utf-8"))
        self.assertNotIn("cannot create", done.stderr)
        self.assertIn("Steps run: 1", done.stdout)

    def test_no_preparation_statement_is_left_unguarded(self):
        unguarded = [f"{ENTRYPOINT.name}:{number}: {statement[:70]}"
                     for number, statement in statements(ENTRYPOINT.read_text(encoding="utf-8"))
                     if PREPARATION.match(statement)
                     and "|| die" not in statement and not statement.endswith("&&")]
        self.assertEqual(unguarded, [],
                         "a preparation statement can fail silently and the run continues")

    def test_the_step_runner_keeps_observing_instead_of_aborting(self):
        # The other half of the rule: a step's non-zero exit is a measurement, so errexit must
        # not be introduced over the runner. `run_step` runs the step as a bare pipeline and
        # `run_steps` calls it as a plain statement, which `set -e` would abort on.
        text = ENTRYPOINT.read_text(encoding="utf-8")
        self.assertIn("set -uo pipefail", text)
        self.assertNotIn("set -euo pipefail", text)
        self.assertIn('    "$@" 2>&1 | tee -a "$log"\n    rc=${PIPESTATUS[0]}', text)
        self.assertIn("OBSERVATIONS=(completion)", text)


if __name__ == "__main__":
    unittest.main()
