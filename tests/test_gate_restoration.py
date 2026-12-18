# SPDX-License-Identifier: Apache-2.0
"""Refuse the silent re-thinning of the eight restored aggregate gates.

ef59a7b5 withdrew every workflow file, and the restoration that followed kept only a
fraction of the command sequence in eight gates while their headers asserted a faithful
port. Two of those gates executed nothing but unit tests about a tool instead of the
tool, and four lost the virtual-CAN provisioning that made their kernel selectors run at
all, so they reported green while asserting nothing. `aggregate_verification.py` keys the
admitted verdict on each gate's display name, so a gate cannot be made honest by renaming
it; it has to stay honest. These assertions are the cheap, static half of that.
"""
from pathlib import Path
import re
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# Gate file -> (display name, run-step floor). The floor is the number of `run` steps the
# gate executed before ef59a7b5 withdrew it; a restoration may exceed it but never fall
# below it. Names are pinned here because aggregate_verification.GATE_WORKFLOWS maps the
# display name to the workflow file, so a rename silently drops the gate from the verdict.
RESTORED = {
    "verify-renode-peripherals.yml": ("Verify parallel Renode peripherals", 7),
    "verify-zephyr-runtime-virtual.yml": ("Verify virtual Zephyr runtime", 4),
    "verify-canopen-virtual.yml": ("Verify isolated native CANopen", 3),
    "verify-canxl-virtual.yml": ("Verify isolated native CAN XL", 3),
    "verify-isobus-virtual.yml": ("Verify isolated native ISOBUS gateway", 3),
    "verify-j1939-virtual.yml": ("Verify isolated native J1939", 3),
    "verify-priority-batch.yml": ("Verify priority host and virtual regressions", 6),
    "verify-local-engineering.yml": ("Verify local engineering workflow", 6),
    "verify-signed-records.yml": ("Verify signed records and update validation", 2),
}

# Each transport gate must provision its own bus and refuse a prerequisite skip. The
# variable name is the one the corresponding test reads before choosing self.fail() over
# self.skipTest(); a typo here restores the silent-skip defect exactly.
VCAN_GATES = {
    "verify-canopen-virtual.yml": ("vcan-zarc", "72", "ZARC_REQUIRE_CANOPEN"),
    "verify-isobus-virtual.yml": ("vcan-zarc", "72", "ZARC_REQUIRE_ISOBUS"),
    "verify-j1939-virtual.yml": ("vcan-zarc", "72", "ZARC_REQUIRE_J1939"),
    "verify-canxl-virtual.yml": ("vcan-zarc-xl", "2060", "ZARC_REQUIRE_CANXL"),
}

PINNED = re.compile(r"[\w./-]+@[0-9a-f]{40}")
UNPINNED = re.compile(r"uses:\s*[\w./-]+@(?![0-9a-f]{40})\S+")


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def run_bodies(document):
    return [step["run"] for job in document["jobs"].values()
            for step in (job.get("steps") or []) if "run" in step]


def whole(document):
    return "\n".join(run_bodies(document))


class RestoredGateShapeTests(unittest.TestCase):
    def test_every_restored_gate_parses_and_keeps_its_pinned_name(self):
        for name, (display, _) in RESTORED.items():
            with self.subTest(gate=name):
                self.assertEqual(load(name).get("name"), display)

    def test_no_gate_fell_below_its_pre_withdrawal_run_step_count(self):
        for name, (_, floor) in RESTORED.items():
            with self.subTest(gate=name):
                self.assertGreaterEqual(len(run_bodies(load(name))), floor,
                                        f"{name} lost verification steps against its "
                                        f"pre-withdrawal shape ({floor})")

    def test_every_action_reference_is_commit_pinned(self):
        for name in RESTORED:
            source = (WORKFLOWS / name).read_text(encoding="utf-8")
            for line in source.splitlines():
                if UNPINNED.search(line) and not PINNED.search(line.strip() + " "):
                    self.fail(f"{name} uses a mutable action reference: {line.strip()}")


class VirtualCanGateTests(unittest.TestCase):
    def test_bus_is_provisioned_and_torn_down(self):
        for name, (device, mtu, _) in VCAN_GATES.items():
            body = whole(load(name))
            with self.subTest(gate=name):
                self.assertIn("sudo modprobe vcan", body)
                self.assertIn(f"ip link add dev {device} type vcan", body)
                self.assertIn(f"ip link set dev {device} mtu {mtu}", body)
                self.assertIn(f"ip link set dev {device} up", body)
                self.assertIn(f"ip link del dev {device}", body)

    def test_require_flag_is_set_for_the_gate_own_suite(self):
        # Three gates can require the bus unconditionally. CAN XL cannot: SocketCAN XL
        # transport needs a kernel this repository does not pin, so the flag is bound to a
        # recorded provisioning probe instead. Either way the gate must not be able to go
        # green without the kernel selector either passing or being audited.
        for name, (_, _, variable) in VCAN_GATES.items():
            document = load(name)
            body = whole(document)
            source = (WORKFLOWS / name).read_text(encoding="utf-8")
            declared = {key for job in document["jobs"].values() for step in (job.get("steps") or [])
                        for key in (step.get("env") or {})}
            with self.subTest(gate=name):
                self.assertIn(variable, source)
                if variable == "ZARC_REQUIRE_CANXL":
                    self.assertIn(f"export {variable}=1", body)
                    self.assertIn("native-bus-available.txt", body)
                    self.assertIn('"SKIPPED"', body)
                else:
                    self.assertIn(variable, declared,
                                  f"{name} must set {variable} in a step env; without it the "
                                  "kernel selector turns a missing bus into self.skipTest and "
                                  "the gate reports green")
                    self.assertIn(f"{variable}: '1'", source)

    def test_j1939_loads_its_kernel_module(self):
        self.assertIn("sudo modprobe can-j1939", whole(load("verify-j1939-virtual.yml")))

    def test_discovery_is_guarded_against_an_empty_selection(self):
        # `unittest discover` exits 0 when its pattern matches nothing, so a renamed or
        # deleted selector would reduce coverage without turning the gate red.
        for name, (_, _, _) in VCAN_GATES.items():
            body = whole(load(name))
            with self.subTest(gate=name):
                self.assertIn("discovered_test_ids", body)


class HeavyGateCapabilityTests(unittest.TestCase):
    def test_renode_peripherals_executes_renode_rather_than_only_testing_it(self):
        body = whole(load("verify-renode-peripherals.yml"))
        for fragment in ("renode-test", "peripherals/build.sh", "replay.py", "twin.py",
                         "install-sdk.sh", "renode-1.17.1.linux-portable.tar.gz",
                         "413b789deb391d3a37d06b463288a5fe765ee57e"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_renode_peripherals_declares_a_parallel_matrix(self):
        jobs = load("verify-renode-peripherals.yml")["jobs"]
        matrix = next(job["strategy"]["matrix"] for job in jobs.values() if "strategy" in job)
        legs = matrix["leg"]
        self.assertGreater(len(legs), 1, "the gate is named for parallel execution")
        scenarios = " ".join(leg["scenarios"] for leg in legs).split()
        for scenario in ("gpio", "integrated", "can", "canfd", "ethernet", "spi", "flash"):
            with self.subTest(scenario=scenario):
                self.assertIn(scenario, scenarios)

    def test_zephyr_runtime_actually_runs_twister_and_reconciles(self):
        body = whole(load("verify-zephyr-runtime-virtual.yml"))
        for fragment in ("west twister", "install-native-host-tools.sh virtual-runtime",
                         "west init", "generate_runnable_allocations"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_priority_batch_restores_native_build_and_zero_skip_groups(self):
        body = whole(load("verify-priority-batch.yml"))
        for fragment in ("cmake -S src/runtime/core/tests", "ZARC_NATIVE_PROTOBUF_PEER=ON",
                         "ctest --test-dir build/priority-native", "check_ctest_scope",
                         "native-verification-requirements.txt", "RecordedResult",
                         "ip link add dev vcan-zarc type vcan"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_local_engineering_restores_demo_package_and_determinism(self):
        body = whole(load("verify-local-engineering.yml"))
        for fragment in ("engineering.local_exchange demo", "verify-package --package build/h0/package",
                         "unshare --mount --net", "diff -qr build/h0/package build/h0-repeat/package"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)

    def test_signed_records_restores_the_provider_probe(self):
        self.assertIn("openssl version", whole(load("verify-signed-records.yml")))


class RepositoryWorkflowInvariantsTests(unittest.TestCase):
    def test_discovery_resolves_from_the_repository_root(self):
        for name in RESTORED:
            for statement in (line for body in run_bodies(load(name)) for line in body.splitlines()
                              if "unittest discover" in line):
                with self.subTest(gate=name):
                    self.assertIn("-t .", statement)

    def test_jobs_running_simulation_discovery_carry_full_history(self):
        # Evidence-claim resolution needs the recorded revisions present in the checkout;
        # a depth-1 checkout makes an unresolvable claim look like a content defect.
        for name in RESTORED:
            document = load(name)
            for job_name, job in document["jobs"].items():
                steps = job.get("steps") or []
                discovers = any("discover -s tests/simulation" in (s.get("run") or "") for s in steps)
                if not discovers:
                    continue
                checkout = next(s for s in steps
                                if str(s.get("uses", "")).startswith("actions/checkout@"))
                with self.subTest(gate=name, job=job_name):
                    self.assertEqual((checkout.get("with") or {}).get("fetch-depth"), 0)


if __name__ == "__main__":
    unittest.main()
