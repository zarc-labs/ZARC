# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re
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


if __name__ == "__main__":
    unittest.main()
