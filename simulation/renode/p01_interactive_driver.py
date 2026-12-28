"""Runtime harness for the bounded P01 interactive Renode provider."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import runpy
import time
import json

from robot.libraries.BuiltIn import BuiltIn
from engineering.simulation._utilities import require
from engineering.simulation.p01_interactive import (
    SCHEMA, MAX_COMMANDS, MAX_GRANTS, ZONE_BUS, validate_operation, read_message, write_message)
from engineering.simulation.p01_build_inventory import ROLES
from engineering.simulation.p01_vehicle_view import complete_lines, uart_inventory, MAX_LOG


class NativeP01:
    def __init__(self, directory, source, lifetime):
        self.directory = Path(directory)
        self.source = Path(source)
        self.deadline = time.monotonic() + lifetime
        self.sequence = 0
        self.grants = 0
        self.connected = dict.fromkeys(ZONE_BUS, True)
        self.last_sample = dict.fromkeys(ZONE_BUS, 0)
        self.offset = dict.fromkeys(ROLES, 0)
        self.ready = []
        self.leds = {}
        self.samples = {}
        self.events = {}
        self.lifecycle = {}
        thermal = runpy.run_path(str(self.source / "simulation/virtual-lab/models/vehicle-plant/p01_thermal.py"))
        self.loads = {role: thermal["ThermalLoad"]() for role in ZONE_BUS}
        self.adc_counts = thermal["adc_counts"]

    def keyword(self, name, *args):
        return BuiltIn().run_keyword(name, *args)

    def command(self, value):
        # Only constants and validated bounded typed inputs reach this method.
        self.keyword("Execute Command", value)

    def select(self, role):
        self.command('mach set "' + role + '"')

    def boot(self):
        for bus in ZONE_BUS.values():
            self.command('emulation CreateCANHub "' + bus + '"')
        self.command('emulation CreateSwitch "p01switch"')
        self.command('emulation SetGlobalQuantum "0.000025"')
        self.command("emulation SetGlobalSerialExecution True")
        testers = {}
        for role in ROLES:
            self.command('mach create "' + role + '"')
            self.command("machine LoadPlatformDescription @" + str(self.source / "simulation/renode/nucleo_h743zi.repl"))
            self.command("sysbus LoadELF @" + str(self.source / f"build/p01-network/{role}/zephyr/zephyr.elf"))
            bus = "frontbus" if role in ("front", "body") else "rearbus"
            self.command("connector Connect sysbus.fdcan1 " + bus)
            if role in ZONE_BUS:
                self.command("connector Connect sysbus.ethernet p01switch")
                self.command("sysbus.adcM1S2 SetVoltage 0 15")
            self.command("sysbus.usart3 CreateFileBackend @" + str(self.directory / (role + ".uart")) + " true")
            testers[role] = self.keyword("Create Terminal Tester", "sysbus.usart3",
                                         "machine=" + role, "defaultPauseEmulation=true")
            if role in ZONE_BUS:
                self.leds[role] = self.keyword("Create LED Tester", "sysbus.gpioPortB.green", "machine=" + role)
        for role in ROLES:
            self.keyword("Wait For Line On Uart", f"ZARC-P01-NET {role} READY runtime=1",
                         f"testerId={testers[role]}", "timeout=30")
            self.ready.append(role)
        self.capture(False)

    def capture(self, grant):
        """Observe only complete firmware records; stale data cannot become fresh."""
        self.events = {}
        self.lifecycle = {}
        self.samples = {}
        for role in ROLES:
            lines = complete_lines(self.directory / (role + ".uart"), MAX_LOG)
            require(len(lines) >= self.offset[role], "native UART truncated")
            new = lines[self.offset[role]:]
            self.offset[role] = len(lines)
            self.events[role] = [line[:256] for line in new if line.startswith("ZARC-P01-")][-12:]
            self.lifecycle[role] = [line[:256] for line in new if line.startswith(("ZARC-P01-LIFE ", "ZARC-P01-DIAG "))][-12:]
            # uart_inventory also refuses explicit guest failure markers.
            inventory = uart_inventory(lines, role)
            if role not in ZONE_BUS:
                continue
            if not grant:
                if inventory:
                    self.last_sample[role] = max(inventory)
                continue
            fresh = [(seq, values) for seq, values in inventory.items() if seq > self.last_sample[role]]
            if not fresh:
                self.samples[role] = {"quality": "UNAVAILABLE", "reason": "NO_FRESH_NATIVE_SAMPLE",
                                      "plant_update": "NOT RUN"}
                continue
            seq, (adc, demand, output) = fresh[-1]
            self.last_sample[role] = seq
            voltage = self.loads[role].millivolts * 1000
            self.keyword("Assert LED State", "true" if output else "false", f"testerId={self.leds[role]}")
            matched = abs(adc - self.adc_counts(voltage)) <= 2
            # This selected thermal model maps the independently checked enable
            # to nominal duty; it does not measure frequency or PWM duty.
            next_voltage = self.loads[role].step(500 if output else 0) if matched else voltage
            self.samples[role] = {"quality": "NATIVE_UART_AND_GPIO",
                                  "adc_counts": adc, "demand": demand, "enabled": bool(output),
                                  "sample_sequence": seq, "injected_voltage_uv": voltage,
                                  "adc_matches_model": matched, "next_model_voltage_uv": next_voltage,
                                  "plant_update": "MODELED_FROM_NATIVE_ENABLE" if matched else "NOT RUN"}

    def snapshot(self):
        return {"ready_nodes": list(self.ready), "requested_grants": self.grants,
                "requested_grant_ms": self.grants * 1000,
                "clock_scope": "REQUESTED_RUNFOR_ONLY_EXCLUDES_BOOT_AND_TESTER_TIME",
                "confirmed_can_commands": dict(self.connected),
                "samples": self.samples, "uart_delta": self.events,
                "lifecycle_delta": self.lifecycle,
                "uart_capture": {role: {"path": role + ".uart", "complete_lines": self.offset[role]} for role in ROLES},
                "plant_scope": "P01_THERMAL_NOMINAL_DUTY_MODEL",
                "acceptance": "NOT RUN", "physical_timing": "NOT ASSERTED"}

    def reply(self, seq, operation, ok, error=None):
        value = {"schema": SCHEMA, "sequence": seq, "operation": operation, "ok": ok,
                 "observation": self.snapshot() if ok else None, "error": error}
        with (self.directory / "operations.jsonl").open("a", encoding="utf-8") as journal:
            journal.write(json.dumps(value, sort_keys=True, allow_nan=False) + "\n")
        write_message(self.directory / "response.json", value)

    def apply(self, operation, arguments):
        if operation == "step":
            require(self.grants < MAX_GRANTS, "native grant limit reached")
            for role, load in self.loads.items():
                self.select(role)
                self.command("sysbus.adcM1S2 SetVoltage " + str(load.millivolts * 1000) + " 15")
            self.command('emulation RunFor "1.0"')
            self.grants += 1
            self.capture(True)
        elif operation == "native_stimulus":
            self.select(arguments["node_id"])
            self.command("sysbus.gpioPortC.button " + ("Press" if arguments["value"] else "Release"))
            self.capture(False)
        elif operation in ("inject_fault", "restore_fault"):
            role = arguments["node_id"]
            connect = operation == "restore_fault"
            require(self.connected[role] != connect, "fault already in requested state")
            self.select(role)
            self.command("connector " + ("Connect" if connect else "Disconnect")
                         + " sysbus.fdcan1 " + ZONE_BUS[role])
            self.connected[role] = connect
            self.capture(False)
        elif operation == "stop":
            for role in ROLES:
                self.select(role)
                self.command("sysbus.usart3 CloseFileBackend @" + str(self.directory / (role + ".uart")))
            self.capture(False)

    def run(self):
        self.boot()
        self.reply(0, "start", True)
        path = self.directory / "request.json"
        while time.monotonic() < self.deadline and self.sequence < MAX_COMMANDS:
            if not path.exists():
                time.sleep(.025)
                continue
            request = read_message(path)
            require(type(request) is dict and set(request) == {"schema", "sequence", "operation", "arguments"}
                    and request["schema"] == SCHEMA and type(request["sequence"]) is int,
                    "invalid P01 native request")
            seq, op = request["sequence"], request["operation"]
            if seq == self.sequence:
                time.sleep(.025)
                continue
            require(seq == self.sequence + 1, "out-of-order P01 native command")
            self.sequence = seq
            try:
                args = validate_operation(op, request["arguments"])
                self.apply(op, args)
                self.reply(seq, op, True)
            except Exception as error:
                self.reply(seq, op, False, str(error)[:200])
                raise
            if op == "stop":
                return
        raise TimeoutError("P01 interactive lifetime or command budget exhausted")


def run_interactive_p01(control, root, lifetime):
    NativeP01(control, root, int(lifetime)).run()
