"""STM32H743 native case adapter using retained images and pinned Robot oracles."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from ._utilities import require
from .native_ecu import inspect_image, _windows, MAX_ELF
from .qemu_native_evidence import file_identity, hex_value
from .virtual_lab import FunctionalVehicleLab
from .native_ecu_scenario import (MAX_CAPTURE, default_scenario, observations, plan_tsv,
                                  validate_scenario)

_PROFILE = {"isa": "arm", "cpu": "cortex-m7", "board": "nucleo_h743zi",
            "elf_machine": 40, "memory": {"flash": [0x08000000, 2 * 1024**2],
            "dtcm": [0x20000000, 128 * 1024], "ram": [0x24000000, 512 * 1024],
            "sram1": [0x30000000, 288 * 1024], "sram4": [0x38000000, 64 * 1024]}}
_CASES = {"gpio": {"button": "gpio", "led": "gpio"},
          "adc-voltage": {"adc15": "adc"},
          "dac": {"dac1": "dac"},
          "pwm-duty": {"pwm-led": "pwm"},
          "watchdog": {"watchdog": "timer"},
          "smoke": {"wake": "timer"},
          "io-control": {"button": "gpio", "led": "gpio", "adc15": "adc",
                         "dac1": "dac", "pwm-led": "pwm", "wake": "timer"}}
_MODEL = "simulation/renode/nucleo_h743zi.repl"
_UPSTREAM = ("platforms/cpus/stm32h743.repl", "platforms/cpus/stm32h7.repl")
# Evidence bases an origin label may claim: admitted artifact location, size bound and the exact
# provenance fields. ROBOT_RESULT is a suite outcome, never the provenance of a reported value.
_CAPTURE_FIELDS = ("basis", "artifact", "artifact_sha256")
_BASES = {"OBSERVED_ROWS": ("build/matrix-evidence/", 1024, _CAPTURE_FIELDS),
          "GUEST_UART_CAPTURE": ("build/matrix-evidence/", MAX_CAPTURE, _CAPTURE_FIELDS),
          "ROBOT_RESULT": ("robot_output.xml", 32 * 1024**2, ("basis", "artifact"))}
_VALUE_BASES = ("OBSERVED_ROWS", "GUEST_UART_CAPTURE")
# Declared origin vocabulary: label -> bases that may back it. A new case or label has to be
# registered here before any record can assert a capture, so a capture-flavoured origin cannot
# be attached to numbers no retained artifact carries (ZARC-REV-000002).
_ORIGINS = {"RENODE_GPIO_UART": ("OBSERVED_ROWS",),
            "RENODE_LED_ASSERTION": ("OBSERVED_ROWS", "GUEST_UART_CAPTURE"),
            "RENODE_DAC_OUTPUT_REGISTER_ASSERTION": ("OBSERVED_ROWS", "GUEST_UART_CAPTURE"),
            "GUEST_ADC_READ": ("GUEST_UART_CAPTURE",),
            "GUEST_GPIO_READ": ("GUEST_UART_CAPTURE",),
            "GUEST_PWM_COMMAND_AND_RENODE_LED_ASSERTION": ("GUEST_UART_CAPTURE",),
            "GUEST_THREAD_STACK_SPACE": ("GUEST_UART_CAPTURE",),
            "GUEST_UPTIME_OBSERVATION": ("GUEST_UART_CAPTURE",),
            "GUEST_UART_ASSERTION": ("OBSERVED_ROWS", "ROBOT_RESULT"),
            "RENODE_LED_TIMING_ASSERTION": ("ROBOT_RESULT",),
            "RENODE_LOG_AND_UART_ASSERTION": ("ROBOT_RESULT",)}


def renode_profile():
    return {**deepcopy(_PROFILE), "cases": deepcopy(_CASES),
            "dac": "12-bit channel 1 output register only", "physical_equivalence": "NOT ASSERTED"}


def _suite(case):
    return "simulation/renode/smoke.robot" if case == "smoke" else (
        "simulation/renode/peripherals/" + case + ".robot")


def _image(case):
    return "build/renode/zephyr/zephyr.elf" if case == "smoke" else (
        "build/renode-matrix/" + case + "/zephyr/zephyr.elf")


def _source(root, commit, relative):
    data = subprocess.check_output(["git", "show", commit + ":" + relative], cwd=root,
                                   timeout=15)
    require(0 < len(data) <= 1024**2, "invalid pinned fixture source")
    return data


def _observed_tsv(root, name, oracle):
    """Digest one fixture-recorded observation table and require it to match the case oracle."""
    relative = _BASES["OBSERVED_ROWS"][0] + name + "-observed.tsv"
    path = root / relative
    digest = file_identity(path, _BASES["OBSERVED_ROWS"][1])[0]
    rows = path.read_text().splitlines()
    require(digest and rows == oracle, f"{name.upper()} observations do not match oracle")
    return relative, digest, rows


def _rows_provenance(relative, digest):
    return {"basis": "OBSERVED_ROWS", "artifact": relative, "artifact_sha256": digest}


def _robot_provenance(robot):
    """Bind an assertion-only record to the Robot report identity of the run that produced it."""
    require(type(robot) is tuple and len(robot) == 2 and robot[0] == _BASES["ROBOT_RESULT"][0]
            and hex_value(robot[1], 64), "digested Robot report identity required")
    return {"basis": "ROBOT_RESULT", "artifact": robot[0]}


def _bound(records, provenance):
    """Attach one digested run artifact to every observation record derived from it."""
    return {name: {**record, "provenance": dict(provenance)} for name, record in records.items()}


def validate_samples(samples, root, robot=None):
    """Require every native observation record to name an artifact digested from this run.

    ZARC-REV-000002: an origin label that asserts a guest or model capture is only admissible
    with the retained artifact that carries those values. The gate re-digests the named artifact
    under an admitted location, so a record cannot cite a file the run never produced or one that
    changed afterwards. A Robot PASS is an oracle outcome rather than value provenance, therefore
    a record bound to ROBOT_RESULT must report no samples, and a record that reports samples needs
    a value-bearing artifact. Undeclared origins, unknown bases, unmapped locations and digests
    that no longer match are refused, which also covers cases and labels added later.
    """
    require(type(samples) is dict and samples, "native observation records required")
    for name, record in samples.items():
        require(type(record) is dict, f"{name}: invalid native observation record")
        origin = record.get("origin")
        require(type(origin) is str and origin in _ORIGINS,
                f"{name}: undeclared observation origin")
        provenance = record.get("provenance")
        require(type(provenance) is dict,
                f"{name}: origin {origin} asserts a capture with no digested artifact")
        basis = provenance.get("basis")
        require(basis in _BASES and basis in _ORIGINS[origin],
                f"{name}: evidence basis {basis!r} does not admit origin {origin}")
        prefix, limit, fields = _BASES[basis]
        require(set(provenance) == set(fields),
                f"{name}: {basis} provenance must carry exactly {list(fields)}")
        artifact = provenance.get("artifact")
        require(type(artifact) is str and (artifact == prefix or artifact.startswith(prefix)),
                f"{name}: artifact {artifact!r} outside the admitted location for {basis}")
        if basis == "ROBOT_RESULT":
            require(record.get("samples") is None,
                    f"{name}: a Robot PASS is not value provenance for {origin}")
            require(robot is not None and robot[0] == artifact and robot[1] ==
                    file_identity(root / artifact, limit)[0], f"{name}: Robot report not digested")
            continue
        require(record.get("samples") is None or basis in _VALUE_BASES,
                f"{name}: {origin} reports samples without a value-bearing artifact")
        digest = provenance.get("artifact_sha256")
        require(hex_value(digest, 64) and file_identity(root / artifact, limit)[0] == digest,
                f"{name}: {origin} cites an artifact that was not digested from this run")
    return samples


def _case_records(case, root, robot=None):
    """Distinguish retained assertions from nominal values and unobserved metrics."""
    if case == "gpio":
        relative, digest, rows = _observed_tsv(root, "gpio", ["0\t0\t0", "1\t1\t1", "2\t0\t0"])
        provenance = _rows_provenance(relative, digest)
        return {"button": {"samples": [int(row.split("\t")[1]) for row in rows],
                           "origin": "RENODE_GPIO_UART", "provenance": provenance},
                "led": {"samples": [int(row.split("\t")[2]) for row in rows],
                        "origin": "RENODE_LED_ASSERTION", "provenance": provenance}}
    if case == "dac":
        relative, digest, rows = _observed_tsv(root, "dac", ["0\t0", "1\t2048", "2\t4095"])
        codes = [int(row.split("\t")[1]) for row in rows]
        return {"dac1": {"raw_codes": codes, "resolution_bits": 12,
                         "samples": [(value * 65535 + 2047) // 4095 for value in codes],
                         "origin": "RENODE_DAC_OUTPUT_REGISTER_ASSERTION",
                         "provenance": _rows_provenance(relative, digest)}}
    if case == "adc-voltage":
        relative, digest, rows = _observed_tsv(root, "adc", ["0\t0", "1\t32768", "2\t65535"])
        return {"adc15": {"samples": [int(row.split("\t")[1]) for row in rows],
                          "origin": "GUEST_UART_ASSERTION",
                          "provenance": _rows_provenance(relative, digest)}}
    if case == "pwm-duty":
        return {"pwm-led": {"samples": None, "asserted_duty_basis_points": 5000,
                            "origin": "RENODE_LED_TIMING_ASSERTION",
                            "provenance": _robot_provenance(robot)}}
    if case == "smoke":
        return {"wake": {"samples": None, "asserted_wake_sequence": [1, 2, 3],
                         "origin": "GUEST_UART_ASSERTION", "provenance": _robot_provenance(robot)}}
    require(case == "watchdog", f"native case {case} declares no observation oracle")
    return {"watchdog": {"samples": None, "reset_event": "OBSERVED",
                         "origin": "RENODE_LOG_AND_UART_ASSERTION",
                         "provenance": _robot_provenance(robot)}}


def _case_samples(case, root, robot=None):
    """One peripheral case as gated observation records.

    Every branch of ``_case_records`` passes through validate_samples here, so a case added later
    cannot report a captured value or assertion that no digested artifact in ``root`` backs.
    """
    return validate_samples(_case_records(case, root, robot), root, robot)


class RenodeECU:
    """One native case, with independently assigned unchanged image and fresh-run reset.

    Existing exact native case oracles establish only the named model capabilities.
    A case PASS is not a continuous signal stream or arbitrary firmware oracle.
    """

    def __init__(self, configuration):
        fields = {"cpu", "board", "case", "functional", "memory", "port_map"}
        require(type(configuration) is dict and set(configuration) in (fields, fields | {"scenario"}),
                "invalid Renode ECU configuration")
        configuration = deepcopy(configuration)
        case = configuration["case"]
        require(type(case) is str and case in _CASES and configuration["cpu"] == _PROFILE["cpu"]
                and configuration["board"] == _PROFILE["board"], "unsupported Renode target or case")
        if case == "io-control":
            configuration["scenario"] = validate_scenario(configuration.get("scenario", default_scenario()))
        else:
            require("scenario" not in configuration, "scenario only admitted for io-control")
        lab = FunctionalVehicleLab()
        lab.configure([configuration["functional"]])
        self.windows = _windows(_PROFILE, configuration["memory"])
        functional = configuration["functional"]
        require(functional["isa"] == "arm" and functional["memory_bytes"] <=
                sum(size for _, size in self.windows.values()), "functional/native allocation mismatch")
        mapping = configuration["port_map"]
        require(type(mapping) is dict and set(mapping) == set(functional["peripherals"]),
                "every functional port requires an explicit mapping")
        used = []
        for name, channel in mapping.items():
            if channel is not None:
                require(type(channel) is str and _CASES[case].get(channel) ==
                        functional["peripherals"][name], "unsupported Renode channel")
                used.append(channel)
        require(len(used) == len(set(used)), "duplicate channel mapping")
        self.configuration = deepcopy(configuration)
        self._assignment = None
        self._state, self._generation, self._report = "CONFIGURED", 0, None

    def assign(self, image, source_root, runner, metadata):
        require(self._state != "RUNNING", "ECU running")
        require(type(metadata) is dict and set(metadata) ==
                {"source_commit", "image_sha256", "runner_sha256", "models", "toolchain",
                 "board", "cpu", "case"}, "invalid Renode build metadata")
        require(hex_value(metadata["source_commit"], 40) and
                hex_value(metadata["image_sha256"], 64) and hex_value(metadata["runner_sha256"], 64),
                "invalid artifact identity")
        require(all(metadata[k] == self.configuration[k] for k in ("board", "cpu", "case")) and
                type(metadata["toolchain"]) is str and 0 < len(metadata["toolchain"]) <= 512,
                "firmware target or toolchain mismatch")
        image, root, runner = map(Path, (image, source_root, runner))
        require(not image.is_symlink() and not runner.is_symlink(), "symlink artifact refused")
        image, root, runner = (p.resolve() for p in (image, root, runner))
        static = inspect_image(image, _PROFILE, self.windows)
        require(static["sha256"] == metadata["image_sha256"] and os.access(runner, os.X_OK) and
                runner.name == "renode-test" and
                file_identity(runner, 128 * 1024**2)[0] == metadata["runner_sha256"],
                "Renode image or runner identity mismatch")
        models = metadata["models"]
        require(type(models) is dict and set(models) == set(_UPSTREAM) and
                all(hex_value(x, 64) for x in models.values()), "invalid upstream model inventory")
        for model in _UPSTREAM:
            require(file_identity(runner.parent / model, MAX_ELF)[0] == models[model],
                    "Renode upstream model mismatch")
        case = self.configuration["case"]
        paths = (_MODEL, _suite(case))
        if case in ("dac", "io-control"):
            paths += ("simulation/renode/peripherals/dac-extension.repl",)
        sources = {p: _source(root, metadata["source_commit"], p) for p in paths}
        self._assignment = (image, runner, static, deepcopy(metadata), sources)
        self._state, self._report = "LOADED", None
        return self.observe()

    def run(self, output):
        require(self._state == "LOADED", "fresh loaded Renode ECU required")
        output = Path(output).resolve()
        require(not output.exists(), "output directory must be new")
        image, runner, static, metadata, sources = self._assignment
        case = self.configuration["case"]
        self._state = "RUNNING"
        self._report = None
        try:
            output.mkdir(parents=True, exist_ok=False)
            staged = output / _image(case)
            staged.parent.mkdir(parents=True)
            shutil.copyfile(image, staged)
            require(inspect_image(staged, _PROFILE, self.windows) == static,
                    "staged Renode firmware mismatch")
            for path, data in sources.items():
                target = output / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            evidence = output / "build/matrix-evidence"
            evidence.mkdir(parents=True, exist_ok=True)
            plan = None
            if case == "io-control":
                plan = plan_tsv(self.configuration["scenario"])
                (evidence / "io-plan.tsv").write_bytes(plan)
            from simulation.renode.lab import run_command, robot_result, robot_case_names

            def identities():
                require(file_identity(runner, 128 * 1024**2)[0] == metadata["runner_sha256"],
                        "Renode runner changed")
                for model, sha in metadata["models"].items():
                    require(file_identity(runner.parent / model, MAX_ELF)[0] == sha,
                            "Renode model changed")
                require(inspect_image(staged, _PROFILE, self.windows) == static,
                        "Renode image changed")
                require(all((output / path).read_bytes() == data for path, data in sources.items()),
                        "Renode fixture source changed")

            identities()
            suite = output / _suite(case)
            run_command([str(runner), "--results-dir", str(output / "results"), str(suite)],
                        output, dict(os.environ), output / "console.log", 180)
            identities()
            report = output / "robot_output.xml"
            tests = robot_result(report, robot_case_names(suite))
            robot = (_BASES["ROBOT_RESULT"][0], file_identity(report, _BASES["ROBOT_RESULT"][1])[0])
            scenario_report = None
            if case == "io-control":
                require((evidence / "io-plan.tsv").read_bytes() == plan, "scenario plan changed during run")
                capture = evidence / "io-native.uart"
                captured_hash = file_identity(capture, 1024**2)[0]
                scenario_report = observations(self.configuration["scenario"], capture.read_bytes())
                require(captured_hash == scenario_report["uart_sha256"], "scenario capture changed")
                records = validate_samples(_bound(dict(
                    scenario_report["ports"],
                    runtime_memory=scenario_report["runtime_memory"]), {
                    "basis": "GUEST_UART_CAPTURE", "artifact": capture.relative_to(output).as_posix(),
                    "artifact_sha256": captured_hash}), output, robot)
                samples = {name: records[name] for name in scenario_report["ports"]}
                scenario_report["runtime_memory"] = records.pop("runtime_memory")
            else:
                samples = _case_samples(case, output, robot)
            self._report = {"schema": "zarc.renode-ecu-run/1", "configuration": self.configuration,
                            "generation": self._generation, "build": metadata, "image": static,
                            "source_sha256": {p: hashlib.sha256(d).hexdigest() for p, d in sources.items()},
                            "robot_sha256": robot[1], "tests": tests,
                            "mapped_ports": {name: {"channel": channel, "status": "CASE_ORACLE_PASS",
                                                    **deepcopy(samples[channel])} if channel is not None else
                                             {"channel": None, "status": "UNAVAILABLE",
                                              "origin": None, "samples": None}
                                             for name, channel in self.configuration["port_map"].items()},
                            "runtime_memory": scenario_report["runtime_memory"] if scenario_report else "NOT MEASURED",
                            "native_result": "PASS", "acceptance": "NOT RUN"}
            if scenario_report is not None:
                self._report["scenario_evidence"] = scenario_report
            with (output / "native-ecu.json").open("x", encoding="utf-8") as target:
                json.dump(self._report, target, indent=2, sort_keys=True)
                target.write("\n")
            self._state = "COMPLETED"
            return self.observe()
        except BaseException:
            self._report, self._state = None, "FAILED"
            raise

    def reset(self):
        require(self._state in ("LOADED", "COMPLETED", "FAILED"), "reset not admitted")
        self._generation += 1
        self._state, self._report = "LOADED", None
        return self.observe()

    def observe(self):
        return {"state": self._state, "generation": self._generation,
                "configuration": deepcopy(self.configuration),
                "assignment": deepcopy(self._assignment[3]) if self._assignment else None,
                "report": deepcopy(self._report), "acceptance": "NOT RUN"}
