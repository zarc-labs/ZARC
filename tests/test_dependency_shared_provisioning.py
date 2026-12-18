# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
