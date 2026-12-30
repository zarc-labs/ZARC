# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import unittest

class DependencySharedProvisioningTests(unittest.TestCase):
    def test_common_workflows_call_shared_script(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("verify-renode", "verify-native-core", "verify-vehicle-demonstrator",
                     "verify-native-binding", "verify-simulator-readiness"):
            with self.subTest(name=name):
                content = (root / ".github/workflows" / (name + ".yml")).read_text(encoding="utf-8")
                self.assertIn("bash .github/scripts/install-native-host-tools.sh", content)
                self.assertNotIn("sudo apt-get install -y cmake ninja-build gperf ccache", content)

    def test_renode_peripheral_replay_runs_after_live_scenario_execution(self):
        root = Path(__file__).resolve().parents[1]
        content = (root / ".github/workflows/verify-renode-peripherals.yml").read_text(encoding="utf-8")
        # c0879aeb/409a4cec pinned this gate as replay-only — "no install-native-host-tools.sh,
        # live Renode is verify-renode.yml's job" — because that is all the post-withdrawal file
        # did: ef59a7b5 had replaced the command sequence with the unit tests of the replay and
        # twin tooling. 8c74e359 restored the real execution, so the file now builds scenario
        # firmware (which needs the shared native toolchain) and runs renode-test per scenario.
        # Asserting the withdrawn shape would have pinned the regression, so what is asserted here
        # is the property that survives the restoration: replay and twin validation still run on
        # the interpreter the job activates, and they run against evidence captured by a scenario
        # that demonstrably executed.
        for command in ("python -m unittest -v tests.simulation.test_replay",
                        "python -m unittest -v tests.simulation.test_twin"):
            self.assertIn(command, content)
            self.assertNotIn("run: " + command, content,
                             "the fixture step is no longer a block scalar with its own pipefail")
        self.assertIn("set -euo pipefail\n          python -m unittest -v tests.simulation.test_replay", content)
        self.assertIn("set -euo pipefail\n          python -m unittest -v tests.simulation.test_twin", content)
        self.assertIn("renode-test --results-dir", content,
                      "the gate no longer executes a scenario in the emulator")
        self.assertLess(content.index("renode-test --results-dir"),
                        content.index("python -m unittest -v tests.simulation.test_replay"),
                        "replay runs before any scenario could have produced evidence")
        self.assertIn("bash .github/scripts/install-native-host-tools.sh", content)
        # The vacuity guard: a leg whose firmware never built or whose robot file matched no
        # keyword must fail, so the step that refuses an empty transcript is load-bearing.
        self.assertIn("no execution transcript for", content)
        self.assertIn("no firmware image for", content)

    def test_west_update_runs_once_through_the_shared_retry_wrapper(self):
        # 2026-12-18: consolidated run 50394881456 lost four jobs and run 50390581454 two
        # more to `ERROR: update failed for project <name>` on four and two different
        # upstream projects inside four minutes, while every one of those upstreams answered
        # `git ls-remote` from the maintainer machine. Thirteen call sites each re-implemented
        # the same unguarded fetch, so one throttled minute reddened a fan-out. The recipe
        # now lives once in .github/scripts/west-update.sh; a bounded retry there is not a
        # weakened check, because the callers keep their own identity assertions.
        root = Path(__file__).resolve().parents[1]
        wrapper = root / ".github" / "scripts" / "west-update.sh"
        self.assertTrue(wrapper.exists(), "the shared west update wrapper vanished")
        text = wrapper.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", text)
        self.assertIn('west update "$@"', text)
        self.assertIn("WEST_UPDATE_ATTEMPTS", text, "the retry must stay capped, not infinite")
        self.assertIn("failed after", text, "the last failure must be reported, not swallowed")

        bare = []
        for workflow in sorted((root / ".github" / "workflows").glob("*.yml")):
            content = workflow.read_text(encoding="utf-8")
            for line in content.splitlines():
                if line.strip() == "west update":
                    bare.append(f"{workflow.name}: {line.strip()}")
        self.assertEqual(bare, [], "these steps run west update without the retry wrapper")

        dockerfile = (root / "docker" / "dockerfile").read_text(encoding="utf-8")
        self.assertNotIn("&& west update", dockerfile,
                         "the image build runs west update without the retry wrapper")
        self.assertIn("COPY --chmod=0755 .github/scripts/west-update.sh", dockerfile)
        self.assertLess(dockerfile.index("COPY --chmod=0755 .github/scripts/west-update.sh"),
                        dockerfile.index("bash /opt/provision/west-update.sh"),
                        "the wrapper must be copied before the build calls it")


    def test_external_git_fetches_run_through_the_retry_wrapper(self):
        # 2026-12-18: consolidated run 50399050395 lost "verify-simulator-readiness / vss"
        # at 22:18:25Z to `fatal: unable to access
        # 'https://github.com/COVESA/vehicle_signal_specification.git/': SSL connection
        # timeout`, exit 128, five minutes into a ten-minute job. The curl calls in the same
        # step carry --retry 3; the git calls carried nothing. A stalled socket was therefore
        # both unrecovered and unrecoverable inside the budget. The same asymmetry held at
        # every remaining external fetch in CI: the two other pinned-catalog clones, the
        # pinned Studio and OAIF trees read by the inventory job, and the Studio pin check's
        # own fetch. Each now goes through .github/scripts/git-fetch.sh, which retries the
        # transport under a per-attempt ceiling so the retries cannot eat the job timeout, and
        # passes a definitive "no such ref" answer (ls-remote exit 2) straight through.
        # This is not a weakened gate: every caller keeps its own assertions, which is what the
        # last group of checks below verifies.
        root = Path(__file__).resolve().parents[1]
        wrapper = root / ".github" / "scripts" / "git-fetch.sh"
        self.assertTrue(wrapper.exists(), "the shared external fetch wrapper vanished")
        script = wrapper.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", script)
        self.assertIn('git "$@"', script)
        self.assertIn("GIT_FETCH_ATTEMPTS", script, "the retry must stay capped, not infinite")
        self.assertIn("GIT_FETCH_ATTEMPT_TIMEOUT", script,
                      "each attempt needs a ceiling inside the job timeout")
        self.assertIn('[ "$rc" -eq 2 ]', script,
                      "a missing ref is an answer and must not be retried")
        self.assertIn("failed after", script, "the last failure must be reported, not swallowed")

        # Whitespace-flattened, with shell line continuations collapsed, so the assertions are
        # about the recipe rather than about line wrapping. The wrapped forms name the upstream
        # as well, because a wrapper pointed at the wrong repository would still be a wrapper.
        sites = {
            "verify-simulator-readiness.yml": [
                ('.github/scripts/git-fetch.sh" clone --branch v5.0 --depth 1 https://github.com/'
                 'COVESA/vehicle_signal_specification.git "$RUNNER_TEMP/vss"'),
                '.github/scripts/git-fetch.sh" ls-remote --exit-code "$repo.git"',
            ],
            "verify-renode.yml": [
                ('.github/scripts/git-fetch.sh" clone --depth 1 --branch 2025.11.3 '
                 'https://github.com/buildroot/buildroot.git "$RUNNER_TEMP/buildroot"'),
                ('.github/scripts/git-fetch.sh" clone --no-checkout '
                 'https://github.com/zarc-labs/ZARC-Studio.git "$RUNNER_TEMP/native-studio"'),
            ],
            "verify-repository-inventory.yml": [
                ('.github/scripts/git-fetch.sh" clone --no-checkout '
                 'https://github.com/zarc-labs/ZARC-Studio.git "$RUNNER_TEMP/audit-studio"'),
                ('.github/scripts/git-fetch.sh" -C "$RUNNER_TEMP/audit-studio" fetch '
                 '--no-tags origin main'),
                ('.github/scripts/git-fetch.sh" clone --no-checkout '
                 'https://github.com/zarc-labs/OAIF.git "$RUNNER_TEMP/migration-oaif"'),
            ],
            "verify-synchronized-simulation.yml": [
                ('.github/scripts/git-fetch.sh" clone --depth 1 --branch v1.17.1 '
                 'https://github.com/renode/renode.git "$RUNNER_TEMP/renode-src"'),
            ],
            # 2026-12-29: added when the dispatch-only S-CORE peer gate landed an unguarded fetch
            # at this revision. It fetches the pinned commit rather than a branch, so the wrapper is
            # the only place its transport can be retried; the literal and the rev-parse check below
            # are unchanged.
            "verify-score-native.yml": [
                ('.github/scripts/git-fetch.sh" -C "$RUNNER_TEMP/score-peer" fetch --depth 1 '
                 'origin 09bad40e9337ce04bee7bcb5753cd6def6f03964'),
            ],
        }
        for name, wrapped in sites.items():
            with self.subTest(workflow=name):
                flat = " ".join((root / ".github" / "workflows" / name)
                                .read_text(encoding="utf-8").replace("\\", " ").split())
                for fragment in wrapped:
                    self.assertIn(fragment, flat)
                for bare in ('git clone --branch v5.0', 'git clone --no-checkout',
                             'git clone --depth 1', 'git ls-remote --exit-code "$repo.git"'):
                    self.assertTrue(bare not in flat, f"unguarded fetch still present: {bare}")

        # The Studio pin check resolves its wrapper beside itself: two callers invoke it through
        # a nested ZARC checkout, so $GITHUB_WORKSPACE would point at the other repository.
        pin = (root / ".github" / "scripts" / "verify-studio-pin.sh").read_text(encoding="utf-8")
        self.assertIn('bash "$(cd "$(dirname "$0")" && pwd)/git-fetch.sh" -C "$dir" fetch', pin)
        # The unshallow fetch stays bare on purpose: a refusal to deepen is an answer the warning
        # branch already handles, and re-asking cannot make a shallow history deepen-able.
        self.assertIn('if ! git -C "$dir" fetch --unshallow', pin)

        # The class guard, not a site list: no external fetch anywhere in CI except the one
        # deliberately-bare unshallow call. Comments are skipped because the wrapper documents
        # the failure it prevents using the very commands it wraps.
        transport = re.compile(r'\bgit\s+(?:-C\s+\S+\s+)?(?:clone|ls-remote|fetch)\b')
        bare = []
        for source in sorted(list((root / ".github" / "workflows").glob("*.yml"))
                             + list((root / ".github" / "scripts").glob("*.sh"))
                             + [root / "docker" / "dockerfile"]):
            if source.name in ("git-fetch.sh",):
                continue
            for line in source.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if transport.search(line) and "--unshallow" not in line:
                    bare.append(f"{source.name}: {stripped[:90]}")
        self.assertEqual(bare, [], "these steps fetch an upstream without the retry wrapper")

        # A wrapper is only an improvement if the checks it carries still decide the verdict.
        vss = " ".join((root / ".github" / "workflows" / "verify-simulator-readiness.yml")
                       .read_text(encoding="utf-8").replace("\\", " ").split())
        self.assertTrue('test "$(git -C "$RUNNER_TEMP/vss" rev-parse HEAD)" = '
                        'f23ba53be78a8bf2b8df2496bbfccb2860913892' in vss,
                        "the pinned-catalog identity assertion must survive the wrapper")
        self.assertTrue('test "$(wc -l < "build/vss-evidence/$tag-ref.txt")" -eq 1' in vss,
                        "the one-line ref assertion must survive the wrapper")
        self.assertIn('git -C "$RUNNER_TEMP/native-studio" checkout --detach '
                      '3dbe794982599fc3d6eacae5e38b927e3cbe7677',
                      (root / ".github" / "workflows" / "verify-renode.yml")
                      .read_text(encoding="utf-8"),
                      "the pinned Studio identity assertion must survive the wrapper")
        self.assertIn('bash "$GITHUB_WORKSPACE/.github/scripts/verify-dependency-source.sh" '
                      '"$RUNNER_TEMP/buildroot" ffbffaea9f3fa08a5bdbad772441ee8e0e506401',
                      (root / ".github" / "workflows" / "verify-renode.yml")
                      .read_text(encoding="utf-8"),
                      "the pinned buildroot source check must survive the wrapper")
        self.assertIn('test "$(git -C "$RUNNER_TEMP/score-peer" rev-parse HEAD)" = '
                      '09bad40e9337ce04bee7bcb5753cd6def6f03964',
                      (root / ".github" / "workflows" / "verify-score-native.yml")
                      .read_text(encoding="utf-8"),
                      "the pinned peer identity assertion must survive the wrapper")


# Driven as one bash script so the stubs are made executable by the same shell that runs
# them, and so all four behaviours are observed in one short process (every case is capped
# at a 1s per-attempt ceiling and a 3s wall by the exported APT_RUN_* values).
_APT_WRAPPER_DRIVER = r"""
set -uo pipefail
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT

printf '#!/usr/bin/env bash\nsleep 30\n' > "$dir/stall"
cat > "$dir/answer" <<'STUB'
#!/usr/bin/env bash
echo $(( $(cat "$CNT") + 1 )) > "$CNT"
echo "E: Unable to locate package zarc-not-a-real-package" >&2
exit 100
STUB
cat > "$dir/flaky" <<'STUB'
#!/usr/bin/env bash
n=$(( $(cat "$CNT") + 1 )); echo "$n" > "$CNT"
if [ "$n" -lt 2 ]; then
  echo "E: Temporary failure resolving 'archive.ubuntu.com'" >&2
  exit 100
fi
exit 0
STUB
mkdir -p "$dir/bin"
cat > "$dir/bin/apt-get" <<'STUB'
#!/usr/bin/env bash
echo "apt-get-args: $*"
exit 0
STUB
chmod +x "$dir/stall" "$dir/answer" "$dir/flaky" "$dir/bin/apt-get"

export APT_RUN_RETRY_DELAY=0 APT_RUN_ATTEMPTS=2 APT_RUN_ATTEMPT_TIMEOUT=1 APT_RUN_DEADLINE=3

start=$SECONDS
APT_RUN_TRANSPORT="$dir/stall" bash "$1" update >"$dir/stall.out" 2>"$dir/stall.err"
echo "stall rc=$? seconds=$((SECONDS - start))"
tail -1 "$dir/stall.err"

echo 0 > "$dir/count"
CNT="$dir/count" APT_RUN_TRANSPORT="$dir/answer" bash "$1" install -y zarc-not-a-real-package \
  >"$dir/answer.err" 2>&1
echo "answer rc=$? calls=$(cat "$dir/count")"
tail -1 "$dir/answer.err"

echo 0 > "$dir/count"
CNT="$dir/count" APT_RUN_TRANSPORT="$dir/flaky" bash "$1" install -y cmake >"$dir/flaky.err" 2>&1
echo "flaky rc=$? calls=$(cat "$dir/count")"
tail -1 "$dir/flaky.err"

echo 0 > "$dir/count"
out=$(cd "$dir" && APT_RUN_TRANSPORT= PATH="$dir/bin:$PATH" bash "$1" update 2>&1)
echo "root rc=$? $out"

bash "$1" >/dev/null 2>&1
echo "usage rc=$?"
"""


class DependencySharedAptTransportTests(unittest.TestCase):
    """The apt layer of CI provisioning is network transport like git and west, and the
    2026-12-30 consolidation showed it was the last unguarded one."""

    def wrapper_text(self):
        root = Path(__file__).resolve().parents[1]
        wrapper = root / ".github" / "scripts" / "apt-run.sh"
        self.assertTrue(wrapper.exists(), "the shared bounded apt wrapper vanished")
        return wrapper.read_text(encoding="utf-8")

    def test_wrapper_bounds_each_attempt_and_the_whole_step(self):
        text = self.wrapper_text()
        self.assertIn("set -euo pipefail", text)
        for knob in ("APT_RUN_ATTEMPTS", "APT_RUN_ATTEMPT_TIMEOUT", "APT_RUN_DEADLINE",
                     "APT_RUN_RETRY_DELAY", "APT_RUN_HTTP_TIMEOUT", "APT_RUN_HTTP_RETRIES"):
            self.assertIn(knob, text, f"{knob} must stay a capped, overridable knob")
        self.assertIn("timeout --preserve-status --kill-after=10", text,
                      "each attempt needs a wall: Acquire::Retries cannot interrupt a "
                      "socket that connects and then stalls")
        self.assertIn("Acquire::Retries=", text)
        self.assertIn("Acquire::http::Timeout=", text)
        self.assertIn("failed after", text, "the last failure must be reported, not swallowed")
        self.assertIn("not retried", text,
                      "apt's 'Unable to locate package' is an answer about the request")
        # The measured defect: an unset transport keeps sudo, an explicitly empty one runs
        # apt-get directly (the container-build case). ":-" would collapse both to sudo.
        self.assertIn('runner="${APT_RUN_TRANSPORT-sudo}"', text)
        self.assertIn('${prefix[@]+"${prefix[@]}"} apt-get', text,
                      "the empty-prefix case must not become an empty argv[0]")

    def test_no_ci_step_calls_apt_get_without_the_wrapper(self):
        # The class guard, in the style of the git-transport guard: apt is not allowed bare
        # anywhere in the workflow or script surface. Comments are skipped because apt-run.sh
        # and the installer document the failure using the very command they bound.
        #
        # docker/dockerfile joined this guard on 2026-12-30. It used to be excluded on the
        # reasoning that a stall there only costs the image-build leg; that reasoning was
        # wrong in kind, not in degree - an unbounded `apt-get update` inside `docker build`
        # has no ceiling of any sort, so a degraded mirror hangs a user's build forever
        # rather than failing it. Routing it needed the wrapper COPYed ahead of the layer,
        # which changes published image content, so it was done as its own change rather than
        # smuggled into the CI edit that introduced the wrapper.
        root = Path(__file__).resolve().parents[1]
        bare = []
        sources = sorted(list((root / ".github" / "workflows").glob("*.yml"))
                         + list((root / ".github" / "scripts").glob("*.sh"))
                         + [root / "docker" / "dockerfile"])
        for source in sources:
            if source.name == "apt-run.sh":
                continue
            for line in source.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if re.search(r"\bapt-get\s+(?:update|install)\b", stripped):
                    bare.append(f"{source.name}: {stripped[:100]}")
        self.assertEqual(bare, [], "these CI steps call apt-get without the bounded wrapper")

        # And every former site must actually reach the wrapper, not merely have lost its line.
        calls = 0
        for source in sources:
            calls += len(re.findall(r"apt-run\.sh[\"']?\s+(?:update|install)\b",
                                    source.read_text(encoding="utf-8")))
        self.assertGreaterEqual(calls, 20,
                                "the shared installer plus the nine provisioning workflows "
                                "and the container recipe must all route through the wrapper")

    def test_the_container_recipe_provisions_apt_through_the_same_wrapper(self):
        # The west recipe got exactly this treatment for exactly this reason (see
        # test_west_update_runs_once_through_the_shared_wrapper): a file CI builds is not a
        # user's private script, and an unbounded transport inside `docker build` has no
        # ceiling of any kind - the layer neither finishes nor errors, it just never returns.
        # CI measured the same shape at consolidated run 52682245390, where one index fetch
        # printed nothing for 19m49s until the runner cancelled the leg.
        root = Path(__file__).resolve().parents[1]
        recipe = (root / "docker" / "dockerfile").read_text(encoding="utf-8")

        copy = "COPY --chmod=0755 .github/scripts/apt-run.sh /opt/provision/apt-run.sh"
        self.assertIn(copy, recipe,
                      "the image build must provision through the repository's own bounded wrapper")
        # BuildKit cannot call a file it has not copied yet, so the COPY has to precede both uses.
        # Match the calls, not every mention: the COPY line names the wrapper twice as a path.
        uses = [(m.group(1), m.start())
                for m in re.finditer(r"bash /opt/provision/apt-run\.sh\s+(update|install)\b", recipe)]
        self.assertEqual([kind for kind, _ in uses], ["update", "install"],
                         "expected exactly the bounded index fetch and the bounded install")
        self.assertLess(recipe.index(copy), min(pos for _, pos in uses),
                        "the wrapper is called before the layer that copies it")

        # apt itself may appear in this file only through the wrapper or inside a comment.
        bare = [line.strip() for line in recipe.splitlines()
                if not line.strip().startswith("#")
                and re.search(r"\bapt-get\s+(?:update|install)\b", line)]
        self.assertEqual(bare, [], "the recipe calls apt-get directly, with no timeout or retry")
        # Positive control, because an empty list above is only a measurement if the pattern
        # can fire: these are the two forms the layer actually used before it was bounded.
        for form in ("RUN apt-get update", "    && apt-get install -y --no-install-recommends \\"):
            self.assertTrue(re.search(r"\bapt-get\s+(?:update|install)\b", form), form)

        # The layer builds as root and ubuntu:24.04 ships no sudo, so the wrapper's default
        # transport aborts the build. This is the case apt-run.sh's ${VAR-default} exists for.
        self.assertRegex(recipe, r'export APT_RUN_TRANSPORT=""',
                         "the wrapper would prefix sudo and the apt layer would fail to start")

        # The cache-cleaning half of the original layer must survive the rewrite, or the fix
        # silently costs ~180 MB per image on the toolchain this repo publishes.
        self.assertIn("rm -rf /var/lib/apt/lists", recipe)

        # Explicit walls beat inherited defaults here: the wrapper's defaults are sized for the
        # 15-minute verification legs, and this recipe belongs to a job with its own bound.
        # Read that bound from the workflow instead of restating it, so tightening the job
        # tightens this assertion rather than quietly falsifying it.
        workflow_path = (root / ".github" / "workflows"
                         / "verify-distribution-packaging.yml")
        lines = workflow_path.read_text(encoding="utf-8").splitlines()
        job = None            # (name, timeout_minutes) of the job that runs the docker build
        current = [None, None]
        for line in lines:
            head = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
            if head:
                current = [head.group(1), None]
            bound = re.match(r"^    timeout-minutes:\s*(\d+)", line)
            if bound:
                current[1] = int(bound.group(1))
            if "-f docker/dockerfile" in line and current[0]:
                self.assertIsNone(job, "two jobs build the image; re-anchor this test per job")
                job = current
        self.assertIsNotNone(job, "no job declares a bound around the image build")
        name, minutes = job
        wall = minutes * 60

        text = self.wrapper_text()
        default_deadline = int(re.search(r"APT_RUN_DEADLINE:-?(\d+)", text).group(1))
        explicit = [int(n) for n in re.findall(r"APT_RUN_DEADLINE=(\d+)", recipe)]
        self.assertEqual(len(explicit), 1,
                         "each wall set here is a judgement about that call, not a global override")
        effective = explicit + [default_deadline] * (len(uses) - len(explicit))
        self.assertEqual(len(effective), len(uses), "a wall was set on a call that does not exist")
        for value in effective:
            self.assertLessEqual(value, wall // 2,
                                 f"a {value}s apt wall in the {name} job leaves less than half "
                                 f"of its own {wall}s bound for the rest of the leg")
        # A per-attempt ceiling larger than the cumulative wall is decorative: the wall is what
        # has to end the layer, so the attempt bound must sit strictly inside it.
        attempts = [int(n) for n in re.findall(r"APT_RUN_ATTEMPT_TIMEOUT=(\d+)", recipe)]
        for value in attempts:
            self.assertLess(value, max(effective),
                            f"an attempt ceiling of {value}s can outlive the {max(effective)}s wall")
        # The sum is the number the layer can actually burn, and it is what the recipe's comment
        # claims. A comment that disagrees with the parsed walls is the defect this test exists
        # to prevent, not documentation.
        total = sum(effective)
        self.assertLessEqual(total, wall * 3 // 4,
                             f"bounded apt can consume {total}s of the {name} job's {wall}s")
        claimed = re.search(r"worst-case ([\d,]+) s of bounded apt against a ([\d,]+) s job wall",
                            recipe)
        self.assertIsNotNone(claimed, "the recipe must state its own ceiling arithmetic")
        self.assertEqual(int(claimed.group(1).replace(",", "")), total,
                         "the recipe documents a different apt ceiling than the walls it sets")
        self.assertEqual(int(claimed.group(2).replace(",", "")), wall,
                         "the recipe documents a job bound that the workflow no longer declares")

    def test_retry_budget_fits_inside_the_tightest_calling_job_bound(self):
        # The bound is what failed on 2026-12-30: the leg's own 20-minute ceiling was consumed
        # by one unbounded step. A retry budget that can outlive its job is the same defect
        # wearing a cap, so the default wall is pinned against the callers, not asserted by hand.
        root = Path(__file__).resolve().parents[1]
        text = self.wrapper_text()
        deadline = int(re.search(r"APT_RUN_DEADLINE:-?(\d+)", text).group(1))
        bounds = []
        for workflow in sorted((root / ".github" / "workflows").glob("*.yml")):
            job_bound = None
            in_job_with_wrapper = False
            for line in workflow.read_text(encoding="utf-8").splitlines():
                if re.match(r"^  [A-Za-z0-9_-]+:\s*$", line):
                    if in_job_with_wrapper and job_bound is not None:
                        bounds.append(job_bound)
                    in_job_with_wrapper = False
                    job_bound = None
                if "apt-run.sh" in line:
                    in_job_with_wrapper = True
                m = re.match(r"^    timeout-minutes:\s*(\d+)", line)
                if m and not in_job_with_wrapper:
                    job_bound = int(m.group(1))
                    in_job_with_wrapper = False
                elif m and in_job_with_wrapper and job_bound is None:
                    job_bound = int(m.group(1))
            if in_job_with_wrapper and job_bound is not None:
                bounds.append(job_bound)
        self.assertTrue(bounds, "no job declares a bound around an apt-run.sh caller")
        tightest = min(bounds) * 60
        # Defaults: every caller is a 15-minute job or larger, so the wall may use at most
        # half of the tightest one and the leg must still have its provisioning ahead of it.
        self.assertLessEqual(deadline, tightest // 2,
                             f"the {deadline}s apt wall exceeds half of the tightest calling "
                             f"job bound ({tightest}s); raise the bound too, do not just retry")

    @unittest.skipUnless(sys.platform.startswith("linux"),
                         "the wrapper provisions Ubuntu runners; its stubs need coreutils "
                         "timeout, mktemp and a POSIX exec bit")
    def test_wrapper_bounds_a_stalled_mirror_and_passes_definitive_answers_through(self):
        root = Path(__file__).resolve().parents[1]
        wrapper = root / ".github" / "scripts" / "apt-run.sh"
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False,
                                         encoding="utf-8") as handle:
            handle.write(_APT_WRAPPER_DRIVER)
            driver = handle.name
        try:
            proc = subprocess.run(["bash", driver, str(wrapper)],
                                  capture_output=True, text=True, timeout=120)
        finally:
            os.unlink(driver)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [line.strip() for line in proc.stdout.splitlines()]

        def find(prefix):
            hits = [line for line in lines if line.startswith(prefix)]
            self.assertEqual(len(hits), 1, f"expected exactly one {prefix!r} line in {lines}")
            return hits[0]

        stall = find("stall rc=")
        fields = dict(token.split("=", 1) for token in stall.split()[1:])
        self.assertEqual(fields["rc"], "1", "a stalled mirror must fail the step, not the job")
        # The unbounded form ran 19m49s here; the capped form must finish inside its own wall.
        self.assertLessEqual(int(fields["seconds"]), 12, stall)
        self.assertIn("failed after 2 attempts", lines[lines.index(stall) + 1])

        answer = find("answer rc=")
        fields = dict(token.split("=", 1) for token in answer.split()[1:])
        self.assertEqual(fields["rc"], "100", "apt's exit code must reach the caller intact")
        self.assertEqual(fields["calls"], "1",
                         "an unresolvable package name must not be retried three times")
        self.assertIn("not retried", lines[lines.index(answer) + 1])

        flaky = find("flaky rc=")
        fields = dict(token.split("=", 1) for token in flaky.split()[1:])
        self.assertEqual(fields["rc"], "0", "a transient mirror failure must recover")
        self.assertEqual(fields["calls"], "2", "the retry must actually re-issue the request")
        self.assertIn("succeeded on attempt 2", lines[lines.index(flaky) + 1])

        root_case = find("root rc=")
        self.assertIn("rc=0", root_case)
        self.assertIn("Acquire::Retries=3", root_case)
        self.assertNotIn("sudo", root_case.split("apt-get-args:")[0],
                         "an explicitly empty transport must not re-add sudo")
        self.assertIn("apt-get-args: -o Acquire::http::Timeout=", root_case)

        self.assertEqual(find("usage rc=").split("=", 1)[1], "2",
                         "calling the wrapper with no subcommand is a usage error")


if __name__ == "__main__":
    unittest.main()
