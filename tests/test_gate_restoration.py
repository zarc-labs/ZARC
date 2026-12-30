# SPDX-License-Identifier: Apache-2.0
"""Refuse the silent re-thinning of the nine restored aggregate gates.

ef59a7b5 withdrew every workflow file, and the restoration that followed kept only a
fraction of the command sequence in eight gates while their headers asserted a faithful
port. Two of those gates executed nothing but unit tests about a tool instead of the
tool, and four lost the virtual-CAN provisioning that made their kernel selectors run at
all, so they reported green while asserting nothing. `aggregate_verification.py` keys the
admitted verdict on each gate's display name, so a gate cannot be made honest by renaming
it; it has to stay honest. These assertions are the cheap, static half of that; the other
half is that the guards asserted here are executed against an empty selection so each one
has a demonstrated fail path rather than a passing-by-accident one.
"""
import ast
import csv
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# Gate file -> (display name, run-step floor). The floor is the number of `run` steps the
# gate executed before ef59a7b5 withdrew it, measured by parsing jobs.*.steps[*].run over
# `git show ef59a7b5^:<path>` with PyYAML: renode 7, zephyr 4, canopen 3, canxl 3, isobus 3,
# j1939 3, priority-batch 6, local-engineering 6, signed-records 2. A restoration may exceed
# a floor but never fall below it. Names are pinned here because
# aggregate_verification.GATE_WORKFLOWS maps the display name to the workflow file, so a
# rename silently drops the gate from the verdict.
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

# Each transport gate must provision its own bus, prove it through the same seam the
# selector uses, and refuse a prerequisite skip. The variable name is the one the
# corresponding test reads before choosing self.fail() over self.skipTest(); a typo here
# restores the silent-skip defect exactly. The device name and MTU are the values
# communication_socketcan.INTERFACE/FD.size and communication_canxl.INTERFACE/MTU demand,
# asserted against those objects below rather than trusted as literals.
VCAN_GATES = {
    "verify-canopen-virtual.yml": ("vcan-zarc", 72, "ZARC_REQUIRE_CANOPEN"),
    "verify-isobus-virtual.yml": ("vcan-zarc", 72, "ZARC_REQUIRE_ISOBUS"),
    "verify-j1939-virtual.yml": ("vcan-zarc", 72, "ZARC_REQUIRE_J1939"),
    "verify-canxl-virtual.yml": ("vcan-zarc-xl", 2060, "ZARC_REQUIRE_CANXL"),
}

# The selector each transport gate exists to execute, as a strict dotted path. A guard step
# that only counts cases still passes when the one case it was written for is renamed away,
# so each gate names it; the guards use the trailing Class.method form that the recorded
# identities end with, so both spellings are asserted below against the loaded path.
NATIVE_SELECTORS = {
    "verify-canopen-virtual.yml":
        "tests.simulation.test_communication_canopen.CANopenTests"
        ".test_native_virtual_heartbeat_and_pdo",
    "verify-isobus-virtual.yml":
        "tests.simulation.test_isobus_gateway.GatewayTests.test_native_virtual_gateway",
    "verify-j1939-virtual.yml":
        "tests.simulation.test_communication_j1939.J1939Tests.test_native_virtual_datagrams",
    "verify-canxl-virtual.yml":
        "tests.simulation.test_communication_canxl.CanXLTests.test_native_virtual_records",
}


def short_selector(dotted):
    return ".".join(dotted.split(".")[-2:])

PINNED = re.compile(r"[\w./-]+@[0-9a-f]{40}")
UNPINNED = re.compile(r"uses:\s*[\w./-]+@(?![0-9a-f]{40})\S+")
HEREDOC = re.compile(r"python - <<'PY'\n(.*?)\nPY", re.S)
GUARD = re.compile(r"len\(cases\) == 0|len\(discovered\) == 0|len\(selected\) == 0|"
                   r"len\(c[^\n]*\) == 0")


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def run_bodies(document):
    return [step["run"] for job in document["jobs"].values()
            for step in (job.get("steps") or []) if "run" in step]


def whole(document):
    return "\n".join(run_bodies(document))


def commands(document):
    """Command lines actually executed, so a mention in a comment never counts as one."""
    lines = []
    for body in run_bodies(document):
        for raw in body.splitlines():
            text = raw.strip()
            if text and not text.startswith("#") and text != "PY":
                lines.append(text)
    return lines


def guard_bodies(name):
    """The embedded inventories that are supposed to refuse a vacuous selection."""
    return [block for block in HEREDOC.findall(whole(load(name))) if "discovered_test_ids" in block]


def steps(document):
    return [step for job in document["jobs"].values() for step in (job.get("steps") or [])]


def step_env(document):
    """Variables the workflow really exports, read from parsed `env:` maps rather than prose."""
    env = dict(document.get("env") or {})
    for job in document["jobs"].values():
        env.update(job.get("env") or {})
        for step in job.get("steps") or []:
            env.update(step.get("env") or {})
    return env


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

    def test_the_pin_pattern_refuses_an_unpinned_action_reference(self):
        # Without this, the assertion above could pass because the pattern stopped matching
        # anything at all. The negative case is the gate's demonstrated fail path.
        self.assertIsNotNone(UNPINNED.search("        uses: actions/checkout@v4"))
        self.assertIsNotNone(UNPINNED.search("      - uses: org/action@main"))
        self.assertIsNone(UNPINNED.search("        uses: actions/checkout@" + "1" * 40))

    def test_the_command_scanner_ignores_a_comment_mention(self):
        # Proves `commands()` cannot be satisfied by prose, which is what the fragment
        # assertions below depend on.
        document = {"jobs": {"j": {"steps": [{"run": "# renode-test --results-dir nowhere\n"
                                                  "echo safe\n"}]}}}
        self.assertEqual(commands(document), ["echo safe"])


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

    def test_pinned_mtu_is_derived_from_the_fixture_predicate(self):
        # The tuples above are not guesses: the same objects the selectors consult define
        # them, so a codec change that moves the requirement turns this red instead of
        # leaving the workflow provisioning a link the fixture will refuse.
        from engineering.simulation import communication_canxl, communication_socketcan
        self.assertEqual(communication_socketcan.FD.size, 72)
        self.assertEqual(communication_socketcan.INTERFACE, "vcan-zarc")
        self.assertEqual(communication_canxl.MTU, 2060)
        self.assertEqual(communication_canxl.HEADER.size + communication_canxl.MAX_DATA, 2060)
        self.assertEqual(communication_canxl.INTERFACE, "vcan-zarc-xl")
        for name, (device, mtu, _) in VCAN_GATES.items():
            with self.subTest(gate=name):
                source = (communication_canxl if device.endswith("-xl")
                          else communication_socketcan)
                self.assertEqual(device, source.INTERFACE)
                self.assertEqual(mtu, getattr(source, "MTU", None) or source.FD.size)

    def test_bus_is_read_back_through_the_same_seam_the_selector_uses(self):
        for name, (_, _, _) in VCAN_GATES.items():
            body = whole(load(name))
            with self.subTest(gate=name):
                self.assertIn("virtual_interface()", body)
                module = ("communication_canxl" if name == "verify-canxl-virtual.yml"
                          else "communication_socketcan")
                self.assertIn(f"engineering.simulation.{module}", body)

    def test_require_flag_is_declared_as_environment_not_conditionally_exported(self):
        # A flag behind a runtime branch is the silent-skip defect with extra steps: the
        # branch can be false and the gate still goes green. All four transport gates must
        # carry the flag in a parsed `env:` mapping so the selector fails closed.
        for name, (_, _, variable) in VCAN_GATES.items():
            document = load(name)
            with self.subTest(gate=name):
                self.assertIn(variable, step_env(document),
                              f"{name} must set {variable} in an env mapping; without it the "
                              "kernel selector turns a missing bus into self.skipTest and "
                              "the gate reports green")
                self.assertIn(str(step_env(document)[variable]), ("1", "True"),
                              f"{name} sets {variable} to something the selector reads as off")
                self.assertNotIn(f"export {variable}=1", whole(document),
                                 f"{name} hides {variable} behind a shell branch")

    def test_j1939_loads_its_kernel_module_and_capability_seam(self):
        body = whole(load("verify-j1939-virtual.yml"))
        self.assertIn("sudo modprobe can-j1939", body)
        self.assertIn("require('CAN_J1939'", body)

    def test_priority_batch_loads_can_isotp_without_swallowing_the_failure(self):
        # `|| true` here only relocates the failure, because the gate sets
        # ZARC_REQUIRE_ISOTP=1; refusing it keeps the pre-withdrawal contract.
        self.assertIn("sudo modprobe can-isotp\n", whole(load("verify-priority-batch.yml")))

    def test_every_gate_that_loads_can_isotp_refuses_a_failed_load(self):
        # Same rule, now over every loader in the estate. Two of the three carried
        # `sudo modprobe can-isotp || true` while their own comments declared the fixture
        # mandatory: in `native-review.yml` the gap was real, because nothing there sets
        # ZARC_REQUIRE_ISOTP, so an unmaskable ISO-TP module left the selector self-skipping
        # and the job green. Measured with a stub returning 1: masked the step exited 0,
        # unmasked it exited 1.
        gates = [p.name for p in (ROOT / ".github" / "workflows").glob("*.yml")
                 if "modprobe can-isotp" in p.read_text(encoding="utf-8")]
        self.assertEqual(len(gates), 3, f"the ISO-TP loader set moved: {sorted(gates)}")
        for name in gates:
            with self.subTest(gate=name):
                self.assertIn("sudo modprobe can-isotp\n", whole(load(name)),
                              f"{name} masks the kernel ISO-TP module load, so the bus can be "
                              "absent and the gate still reports green")


class VacuousGuardTests(unittest.TestCase):
    def test_every_inventory_guard_refuses_an_empty_selection(self):
        # Executing the workflow's own guard code is the only way to know the refusal is in
        # the logic and not merely in the prose above it. Two fail paths are required: the
        # repository helper rejecting the empty suite, and the step rejecting it even if
        # that helper were ever loosened to tolerate an empty list.
        import engineering.pipeline.record_unit_execution as record_unit_execution
        for name in list(VCAN_GATES) + ["verify-signed-records.yml"]:
            guards = guard_bodies(name)
            with self.subTest(gate=name):
                self.assertTrue(guards, f"{name} has no embedded inventory guard")
                for source in guards:
                    self.assertTrue(GUARD.search(source),
                                    f"{name} prints a selection size without refusing zero")
                    namespace = {"__name__": "guard"}
                    empty = unittest.TestSuite()
                    with mock.patch.object(unittest.defaultTestLoader, "discover",
                                           return_value=empty), \
                            mock.patch.object(unittest.defaultTestLoader, "loadTestsFromNames",
                                              return_value=empty), \
                            mock.patch.object(record_unit_execution, "discovered_test_ids",
                                              lambda suite: []):
                        with mock.patch("builtins.print"):
                            # SystemExit is a BaseException, so an ordinary assertRaises
                            # would report a refusal as a pass-through of nothing.
                            with self.assertRaises(BaseException) as loose:
                                exec(compile(source, f"{name}:guard", "exec"), namespace)
                    self.assertIn("REFUSING", str(loose.exception),
                                  f"{name} refuses an empty selection only because the "
                                  "repository helper happens to raise")
                    namespace = {"__name__": "guard"}
                    with mock.patch.object(unittest.defaultTestLoader, "discover",
                                           return_value=empty), \
                            mock.patch.object(unittest.defaultTestLoader, "loadTestsFromNames",
                                              return_value=empty), \
                            mock.patch("builtins.print"):
                        with self.assertRaises(BaseException) as strict:
                            exec(compile(source, f"{name}:guard", "exec"), namespace)
                    self.assertEqual(type(strict.exception).__name__, "ValueError",
                                     "the repository helper no longer rejects an empty "
                                     "discovery, so a pattern change alone would go green")
                    self.assertIn("empty", str(strict.exception))

    def test_inventory_guard_still_refuses_a_missing_native_selector(self):
        # A renamed selector leaves a non-empty inventory, so a count-only guard passes.
        # Each transport gate must name the selector it exists for and refuse without it.
        for name, dotted in NATIVE_SELECTORS.items():
            guard = "\n".join(guard_bodies(name))
            with self.subTest(gate=name):
                self.assertIn(short_selector(dotted), guard,
                              f"{name} no longer pins the selector it exists to execute")
                self.assertIn("is absent", guard)

    def test_native_selector_names_exist_in_the_repository(self):
        # The pinned names are proven by loading them, not by grepping a document: a loader
        # failure or a renamed class shows up here instead of in a green CI run.
        from engineering.pipeline.record_unit_execution import discovered_test_ids
        for name, dotted in NATIVE_SELECTORS.items():
            with self.subTest(gate=name):
                suite = unittest.defaultTestLoader.loadTestsFromNames([dotted])
                ids = discovered_test_ids(suite)
                self.assertEqual(ids, [dotted],
                                 f"{dotted} does not resolve to exactly one case")
                self.assertNotIn("_FailedTest", repr(suite))

    def test_zephyr_gate_refuses_a_partially_executed_twister_run(self):
        body = HEREDOC.findall(whole(load("verify-zephyr-runtime-virtual.yml")))
        guard = [block for block in body if "twister" in block]
        self.assertTrue(guard, "the Zephyr gate no longer audits its twister summary")
        for block in guard:
            self.assertIn("raise SystemExit", block)
            self.assertIn("fixtures", block)

    def test_priority_batch_host_groups_still_hard_fail_on_any_non_pass(self):
        body = whole(load("verify-priority-batch.yml"))
        self.assertIn("raise SystemExit(0 if passed else 1)", body)
        self.assertIn("checkout changed during verification", body)

    def test_priority_batch_drives_spawn_cases_from_a_file_not_from_stdin(self):
        """A spawn-based selection cannot be fed to `python -`.

        Nine cases in the diagnostics and service_interfaces groups hand their peer to
        `multiprocessing.get_context("spawn")`, which reconstructs the parent's
        `__main__` from its file path. Reading the driver from stdin leaves that path
        as `<stdin>`, the child dies with `OSError: [Errno 22] Invalid argument`, and
        the parent reports an unrelated-looking socket timeout. So two things must
        hold at once: the driver must be a file, and importing that file must be
        inert, because the child does import it.
        """
        body = whole(load("verify-priority-batch.yml"))
        self.assertNotIn("build/priority-venv/bin/python - <<'PY'", body,
                         "the priority driver is back on stdin, which silently kills "
                         "every spawn-based peer in the selection")
        match = re.search(r"cat > (\S+priority-driver\.py) <<'PY'\n(.*?)\nPY\n"
                          r"\s*build/priority-venv/bin/python \1", body, re.S)
        self.assertTrue(match, "the driver is not written to and executed as the same file")
        tree = ast.parse(match.group(2))
        shapes = {type(node).__name__ for node in tree.body}
        self.assertEqual(shapes, {"Import", "ImportFrom", "Assign", "FunctionDef", "If"},
                         f"module level of the driver is {sorted(shapes)}; a spawned child "
                         "re-imports it, so only imports, the selection table, main() and "
                         "the __main__ guard may sit there")
        self.assertEqual(len([node for node in tree.body if isinstance(node, ast.If)]), 1)
        guard = [node for node in tree.body if isinstance(node, ast.If)][0]
        self.assertEqual(ast.unparse(guard.test).replace('"', "'"), "__name__ == '__main__'")
        self.assertEqual([ast.unparse(stmt) for stmt in guard.body], ["main()"])


class HeavyGateCapabilityTests(unittest.TestCase):
    def test_renode_peripherals_executes_renode_rather_than_only_testing_it(self):
        executed = commands(load("verify-renode-peripherals.yml"))
        for prefix in ("renode-test ", "bash \"$GITHUB_WORKSPACE/simulation/renode/peripherals/build.sh\"",
                       "python simulation/renode/replay.py", "python simulation/renode/twin.py",
                       "bash \"$GITHUB_WORKSPACE/simulation/renode/install-sdk.sh\"",
                       "curl --fail --location --retry 3 https://github.com/renode/renode/"
                       "releases/download/v1.17.1/renode-1.17.1.linux-portable.tar.gz"):
            with self.subTest(fragment=prefix):
                self.assertTrue(any(prefix in line for line in executed),
                                f"{prefix} is not executed by any step")
        self.assertIn("echo 'ac94177678f0ad8f76f0a95bb1b8ad666b448d9a71545b1a06c80b3a847f8d9c"
                      "  renode.tar.gz' | sha256sum -c -", executed)

    def test_every_renode_scenario_maps_to_a_robot_file_and_a_build_recipe(self):
        document = load("verify-renode-peripherals.yml")
        legs = next(job["strategy"]["matrix"]["leg"] for job in document["jobs"].values()
                    if "strategy" in job)
        recipe = (ROOT / "simulation/renode/peripherals/build.sh").read_text(encoding="utf-8")
        # A single `case` label may list several alternatives separated by `|`, so the label
        # is split rather than matched whole; matching the whole line only ever captures the
        # last alternative and reports every other scenario as unbuildable.
        built = set()
        for line in recipe.split("esac")[0].splitlines():
            label = re.match(r"^([A-Za-z0-9._| -]+)\)\s", line.strip())
            if label:
                built |= {name for name in label.group(1).split("|") if name}
        seen = set()
        for leg in legs:
            for scenario in leg["scenarios"].split():
                with self.subTest(scenario=scenario):
                    seen.add(scenario)
                    self.assertTrue((ROOT / "simulation/renode/peripherals" /
                                     f"{scenario}.robot").is_file(),
                                    f"{scenario} has no Renode scenario to run")
                    if scenario == "ethernet":
                        self.assertTrue({"ethernet-server", "ethernet-client"} <= built,
                                        "the ethernet leg lost its two build targets")
                    else:
                        self.assertIn(scenario, built,
                                      f"build.sh has no case for {scenario}")
        self.assertGreater(len(seen), 8, "the peripheral matrix lost its breadth")

    def test_renode_peripherals_declares_a_parallel_matrix(self):
        jobs = load("verify-renode-peripherals.yml")["jobs"]
        matrix = next(job["strategy"]["matrix"] for job in jobs.values() if "strategy" in job)
        legs = matrix["leg"]
        self.assertGreater(len(legs), 1, "the gate is named for parallel execution")
        scenarios = " ".join(leg["scenarios"] for leg in legs).split()
        for scenario in ("gpio", "integrated", "can", "canfd", "ethernet", "spi", "flash"):
            with self.subTest(scenario=scenario):
                self.assertIn(scenario, scenarios)

    def test_renode_peripherals_keeps_its_revision_scoped_concurrency(self):
        document = yaml.safe_load((WORKFLOWS / "verify-renode-peripherals.yml").read_text(
            encoding="utf-8"))
        concurrency = document.get("concurrency")
        self.assertIsInstance(concurrency, dict, "the four-provisioning matrix lost its dedup guard")
        self.assertIn("renode-peripherals-", concurrency["group"])
        self.assertNotIn("github.workflow", concurrency["group"])
        self.assertFalse(concurrency["cancel-in-progress"])

    def test_zephyr_runtime_actually_runs_twister_and_reconciles(self):
        executed = commands(load("verify-zephyr-runtime-virtual.yml"))
        for prefix in ("west twister ", "bash .github/scripts/install-native-host-tools.sh"
                       " virtual-runtime", "west init ",
                       "bash \"$GITHUB_WORKSPACE/.github/scripts/west-update.sh\"",
                       "python -m engineering.platform.generate_runnable_allocations"):
            with self.subTest(fragment=prefix):
                self.assertTrue(any(prefix in line for line in executed),
                                f"{prefix} is not executed by any step")

    def test_zephyr_fixture_floor_matches_the_declared_fixtures(self):
        declared = sorted((ROOT / "src/runtime/core/zephyr-tests").glob("*/testcase.yaml"))
        self.assertTrue(declared, "the virtual runtime fixture tree vanished")
        for path in declared:
            with self.subTest(fixture=path.name):
                self.assertIn("native_sim", path.read_text(encoding="utf-8"))
        source = (WORKFLOWS / "verify-zephyr-runtime-virtual.yml").read_text(encoding="utf-8")
        # The refusal counts fixtures on the runner, so the prose floor must not drift above
        # or below the tree it claims to measure.
        self.assertEqual(len(declared), 12, "the Zephyr fixture count changed; re-measure")
        self.assertIn(f"{len(declared)} fixture packages", source)
        self.assertIn("total < fixtures", whole(load("verify-zephyr-runtime-virtual.yml")))

    def test_priority_batch_restores_native_build_and_zero_skip_groups(self):
        executed = commands(load("verify-priority-batch.yml"))
        for prefix in ("cmake -S src/runtime/core/tests", "ctest --test-dir build/priority-native",
                       "python -m engineering.tooling.verification.check_ctest_scope"):
            with self.subTest(fragment=prefix):
                self.assertTrue(any(prefix in line for line in executed),
                                f"{prefix} is not executed by any step")
        document = load("verify-priority-batch.yml")
        body = whole(document)
        for fragment in ("ZARC_NATIVE_PROTOBUF_PEER=ON", "native-verification-requirements.txt",
                         "RecordedResult", "ip link add dev vcan-zarc type vcan"):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, body)
        # Read from the parsed mappings: a flag that only appears in prose or in a shell
        # branch is the silent-skip defect again. ZARC_REQUIRE_ISOTP is what makes
        # tests.simulation.test_communication_isotp fail closed instead of skipping, and
        # ZARC_REQUIRE_PROTOBUF is what the Protobuf wire-binding selector reads.
        for variable in ("ZARC_REQUIRE_PROTOBUF", "ZARC_REQUIRE_ISOTP"):
            with self.subTest(variable=variable):
                self.assertEqual(str(step_env(document).get(variable)), "1")
                self.assertNotIn(f"export {variable}=1", body)
        for selector in ("tests.simulation.test_communication_isotp",
                         "tests.simulation.test_transport_contracts"):
            with self.subTest(selector=selector):
                self.assertIn(selector, body)

    def test_priority_batch_review_inputs_are_verified_not_just_generated(self):
        # The withdrawal left this job as three generator calls that assert nothing.
        document = load("verify-priority-batch.yml")
        job = document["jobs"]["review-inputs"]
        bodies = [step["run"] for step in job["steps"] if "run" in step]
        self.assertGreaterEqual(len(bodies), 2, "the review-inputs job generates without verifying")
        audit = "\n".join(bodies)
        self.assertIn("REGISTER_ROWS + CLAUSE_ROWS", audit)
        self.assertIn("raise SystemExit", audit)

    def test_priority_batch_evidence_fails_closed_when_absent(self):
        # Every artifact carried `if-no-files-found: error` before the withdrawal; a warning
        # lets an empty evidence directory report green. The set is pinned by name rather than
        # by count because the Genesis host campaign (85281d94) moved a third artifact into this
        # workflow, and a bare count would have been the thing that broke instead of the fact
        # that the new upload kept the fail-closed setting.
        document = load("verify-priority-batch.yml")
        uploads = [step for step in steps(document)
                   if str(step.get("uses", "")).startswith("actions/upload-artifact@")]
        self.assertEqual({step["with"]["name"] for step in uploads}, {
            "priority-execution-evidence-${{ github.run_id }}",
            "unsigned-review-and-discovery-inputs-${{ github.run_id }}",
            "oaif6-genesis-main-host-reference",
        }, "this workflow's upload names are a closed set; a fourth or renamed one is a "
           "review item, and dropping one silently removes an upload the gate was checking")
        for step in uploads:
            with self.subTest(name=step["with"]["name"]):
                self.assertEqual(step["with"]["if-no-files-found"], "error")
                self.assertIn("if", step, "an evidence upload must survive the step that failed")
                self.assertEqual(str(step["if"]), "always()")

    def test_local_engineering_restores_demo_package_and_determinism(self):
        executed = commands(load("verify-local-engineering.yml"))
        for prefix in ("python -m engineering.local_exchange demo",
                       "python -m engineering.local_exchange verify-package --package build/h0/package",
                       "python -m engineering.local_exchange validate",
                       "diff -qr build/h0/package build/h0-repeat/package",
                       "sudo unshare --mount --net --propagation private"):
            with self.subTest(fragment=prefix):
                self.assertTrue(any(prefix in line for line in executed),
                                f"{prefix} is not executed by any step")
        self.assertIn('assert result["network_attempts"] == 0', whole(load("verify-local-engineering.yml")))

    def test_signed_records_restores_the_provider_probe(self):
        executed = commands(load("verify-signed-records.yml"))
        for prefix in ("command -v openssl", "openssl version"):
            with self.subTest(fragment=prefix):
                self.assertTrue(any(line == prefix for line in executed),
                                f"{prefix} is not executed by any step")
        self.assertIn("engineering.services.trust.openssl",
                      (WORKFLOWS / "verify-signed-records.yml").read_text(encoding="utf-8"))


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

    def test_no_gate_lost_its_python_path_to_the_repository_root(self):
        # Every restored gate resolves `engineering.*` and `tests.*` from the checkout root.
        for name in RESTORED:
            with self.subTest(gate=name):
                env = load(name).get("env") or {}
                self.assertIn("github.workspace", str(env.get("PYTHONPATH", "")))
                self.assertTrue(str(env["PYTHONPATH"]).endswith("github.workspace }}"))

    def test_the_gate_tests_themselves_parse_the_published_csv_contract(self):
        # Control for the review-input audit's reader: a BOM-prefixed header turns every key
        # lookup into a KeyError, and a reader opened without newline="" corrupts quoted rows.
        # The negative half proves the control can actually fail.
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "review-input.csv"
            path.write_bytes(b"\xef\xbb\xbfid,kind\na,requirement\n")
            with path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([row["id"] for row in rows], ["a"])
            self.assertEqual([row["kind"] for row in rows], ["requirement"])
            with path.open(encoding="utf-8", newline="") as handle:
                raw_keys = list(csv.DictReader(handle))[0].keys()
            self.assertNotIn("id", raw_keys,
                             "the BOM is no longer mangling a naive reader, so the "
                             "utf-8-sig half of the guard has stopped proving anything")
            self.assertEqual(json.loads('{"a": 1}'), {"a": 1})


if __name__ == "__main__":
    unittest.main()
