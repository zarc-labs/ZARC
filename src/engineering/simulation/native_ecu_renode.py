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
from .native_ecu_scenario import default_scenario, validate_scenario, plan_tsv, observations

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


def _case_samples(case, root):
    """Distinguish retained assertions from nominal values and unobserved metrics."""
    if case == "gpio":
        path = root / "build/matrix-evidence/gpio-observed.tsv"
        require(file_identity(path, 1024)[0] and path.read_text().splitlines() ==
                ["0\t0\t0", "1\t1\t1", "2\t0\t0"], "GPIO observations do not match oracle")
        return {"button": {"samples": [0, 1, 0], "origin": "RENODE_GPIO_UART"},
                "led": {"samples": [0, 1, 0], "origin": "RENODE_LED_ASSERTION"}}
    if case == "dac":
        path = root / "build/matrix-evidence/dac-observed.tsv"
        require(file_identity(path, 1024)[0] and path.read_text().splitlines() ==
                ["0\t0", "1\t2048", "2\t4095"], "DAC observations do not match oracle")
        codes = [0, 2048, 4095]
        return {"dac1": {"raw_codes": codes, "resolution_bits": 12,
                         "samples": [(value * 65535 + 2047) // 4095 for value in codes],
                         "origin": "RENODE_DAC_OUTPUT_REGISTER_ASSERTION"}}
    if case == "adc-voltage":
        path = root / "build/matrix-evidence/adc-observed.tsv"
        require(file_identity(path, 1024)[0] and path.read_text().splitlines() ==
                ["0\t0", "1\t32768", "2\t65535"], "ADC observations do not match oracle")
        return {"adc15": {"samples": [int(line.split("\t")[1]) for line in
                                      path.read_text().splitlines()],
                          "origin": "GUEST_UART_ASSERTION"}}
    if case == "pwm-duty":
        return {"pwm-led": {"samples": None, "asserted_duty_basis_points": 5000,
                            "origin": "RENODE_LED_TIMING_ASSERTION"}}
    if case == "smoke":
        return {"wake": {"samples": None, "asserted_wake_sequence": [1, 2, 3],
                         "origin": "GUEST_UART_ASSERTION"}}
    return {"watchdog": {"samples": None, "reset_event": "OBSERVED",
                         "origin": "RENODE_LOG_AND_UART_ASSERTION"}}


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
            scenario_report = None
            if case == "io-control":
                require((evidence / "io-plan.tsv").read_bytes() == plan, "scenario plan changed during run")
                capture = evidence / "io-native.uart"
                captured_hash = file_identity(capture, 1024**2)[0]
                scenario_report = observations(self.configuration["scenario"], capture.read_bytes())
                require(captured_hash == scenario_report["uart_sha256"], "scenario capture changed")
                samples = scenario_report["ports"]
            else:
                samples = _case_samples(case, output)
            self._report = {"schema": "zarc.renode-ecu-run/1", "configuration": self.configuration,
                            "generation": self._generation, "build": metadata, "image": static,
                            "source_sha256": {p: hashlib.sha256(d).hexdigest() for p, d in sources.items()},
                            "robot_sha256": file_identity(report, 32 * 1024**2)[0], "tests": tests,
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
