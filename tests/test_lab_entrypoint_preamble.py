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
that executes as root. The two PATH-shadowing cases use a different mechanism, and that one has
its own host trap -- see `write_stub`, which is why the stubs are made executable and each case
names the stub's own output as the price of believing the injection happened.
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


def bash_path(path):
    """The form this bash reports for `path`.

    Git Bash hands Windows temp directories through as `C:\\...`, which `tar -C` refuses while
    `mkdir` and `[[ -d ]]` accept, so a publication control written that way fails on the host
    and not in the script. Resolving through bash keeps the value POSIX on Linux too.
    """
    done = subprocess.run([BASH, "-c", 'cd "$1" && pwd', "bash-path", str(path)],
                          capture_output=True, text=True, check=True)
    return done.stdout.strip()


def write_stub(bin_dir, name, body):
    """Put an *executable* PATH stub named `name` in `bin_dir` and return its path.

    The mode bit is the load-bearing part, not cosmetics. bash's PATH search skips a candidate
    it cannot exec and keeps looking, so a stub written without the bit is passed over and the
    real program runs -- the injection then never happens and the guard under test reports
    nothing because it was never exercised. Measured in CI: consolidated run 52664436144, job
    162980458631, where the `tar` stub below was created 0644 and ignored, so `publish_run`
    published successfully with the real `tar` and the "was not published" claim could not
    appear. Git Bash honours a shebang without the bit, which is why the same case is green on
    this host and red on Linux -- precisely the permission-dependent-injection trap this module's
    header says the `mkdir`-based cases were written with a regular file to avoid.
    """
    path = bin_dir / name
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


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

    def test_a_failed_publication_reaches_the_run_verdict(self):
        # `finish` advertises ${PUBLISH} as the run's published copy. With a discarded
        # publication status a campaign exited 0 having written nothing there, so the console and
        # the evidence disagreed -- the one thing the file header promises cannot happen. The
        # injection shadows `tar` on PATH; the step verdict itself is not what is under test, so
        # the claim is the named publication failure on stderr, backed by the two facts that make
        # the message mean something: the stub ran, and nothing reached the published copy.
        out = self.base / "pub-out"
        published = self.base / "published"
        published.mkdir()
        out.mkdir()
        bin_dir = self.base / "stub-bin"
        bin_dir.mkdir()
        stub = write_stub(bin_dir, "tar",
                          'echo "stub tar: simulated read-only mount" >&2\nexit 2\n')
        env = dict(os.environ, LAB_REPO=bash_path(self.repo), LAB_OUT=bash_path(out),
                   LAB_PUBLISH=bash_path(published),
                   PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        done = subprocess.run([BASH, str(ENTRYPOINT), "doctor"], cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=300)
        self.assertIn("stub tar: simulated read-only mount", done.stderr,
                      "the tar stub never executed, so the publication path below proves nothing")
        self.assertIn("was not published", done.stderr, done.stdout + done.stderr)
        self.assertEqual(list(published.iterdir()), [],
                         "the guard fired on a run that published anyway, or the stub did not "
                         "shadow the real tar")
        self.assertNotEqual(done.returncode, 0, "a campaign that published nothing exited 0")
        self.assertTrue(stub.is_file())

    def test_an_ordinary_publication_still_delivers_and_does_not_complain(self):
        # Positive control for the case above: with the real `tar`, the same run must copy the
        # ledger out and stay silent about publication, or the guard would be unconditional.
        out = self.base / "good-out"
        published = self.base / "good-published"
        published.mkdir()
        out.mkdir()
        env = dict(os.environ, LAB_REPO=bash_path(self.repo), LAB_OUT=bash_path(out),
                   LAB_PUBLISH=bash_path(published))
        done = subprocess.run([BASH, str(ENTRYPOINT), "doctor"], cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=300)
        self.assertNotIn("was not published", done.stderr)
        self.assertTrue((published / "steps.tsv").is_file(),
                        "the control run did not publish anything, so it proves nothing")

    def test_serve_refuses_to_advertise_an_unrenderable_dashboard(self):
        # The dashboard is the whole product of `lab serve`. Measured before this guard: with
        # `[[ -f "$RUN/index.html" ]] || step_report` the report step exited 2, the banner still
        # printed two URLs, and the container served an empty directory.
        out = self.base / "serve-out"
        bin_dir = self.base / "serve-bin"
        bin_dir.mkdir()
        stub = write_stub(bin_dir, "python3",
                          'echo "stub python3: no lab_report.py here" >&2\nexit 2\n')
        env = dict(os.environ, LAB_REPO=str(self.repo), LAB_OUT=str(out),
                   LAB_PUBLISH=str(self.base / "serve-published"),
                   PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        done = subprocess.run([BASH, str(ENTRYPOINT), "serve"], cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=300)
        # Same reason as the tar case: without the exec bit the stub is skipped and the refusal
        # arrives from the missing /lab path instead, which is a real failure but not the injected
        # one. Naming the stub keeps this test about the guard rather than about the host.
        self.assertIn("stub python3: no lab_report.py here", done.stderr,
                      "the python3 stub never executed, so the refusal below is not the injected "
                      "one: " + done.stderr)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("nothing to serve", done.stderr)
        self.assertNotIn("dashboard       http://", done.stdout,
                         "serve advertised a dashboard URL it could not render")
        self.assertTrue(stub.is_file())


if __name__ == "__main__":
    unittest.main()
