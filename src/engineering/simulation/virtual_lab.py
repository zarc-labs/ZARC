"""Deterministic functional virtual ECU lab; no native firmware or timing claim."""
# SPDX-License-Identifier: MIT
from copy import deepcopy
from heapq import heappop, heappush

LIMITS = {"gpio": 1, "adc": 65535, "dac": 65535, "pwm": 10000, "timer": 2147483647}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def valid_name(value):
    return type(value) is str and 0 < len(value) <= 64


class FunctionalVehicleLab:
    """Integer logical ticks, explicitly declared resources, no CPU emulation."""

    def __init__(self):
        self._state = "UNCONFIGURED"
        self._configuration = None
        self._values = {}
        self._queue = []
        self._tick = self._sequence = 0

    def configure(self, configuration):
        require(self._state != "RUNNING", "stop before configuring")
        require(type(configuration) is list and 0 < len(configuration) <= 64,
                "invalid ECU inventory")
        ecus = {}
        for ecu in configuration:
            require(type(ecu) is dict and set(ecu) == {"id", "isa", "memory_bytes", "peripherals"},
                    "invalid ECU configuration fields")
            name = ecu["id"]
            require(valid_name(name) and name not in ecus, "invalid or duplicate ECU identity")
            require(type(ecu["isa"]) is str and ecu["isa"] in ("arm", "riscv"), "unsupported ISA label")
            require(integer(ecu["memory_bytes"], 1, 2**40), "invalid declared memory")
            ports = ecu["peripherals"]
            require(type(ports) is dict and 0 < len(ports) <= 128, "invalid peripheral allocation")
            for port, kind in ports.items():
                require(valid_name(port) and type(kind) is str and kind in LIMITS,
                        "unsupported peripheral allocation")
            ecus[name] = deepcopy(ecu)
        self._configuration = ecus
        return self.reset()

    def start(self):
        require(self._state in ("CONFIGURED", "STOPPED"), "start not admitted")
        self._state = "RUNNING"
        return self.observe()

    def stop(self):
        require(self._state == "RUNNING", "stop not admitted")
        self._state = "STOPPED"
        return self.observe()

    def reset(self):
        require(self._configuration is not None and self._state != "RUNNING", "reset not admitted")
        self._tick = self._sequence = 0
        self._queue = []
        self._values = {name: dict.fromkeys(ecu["peripherals"], 0)
                        for name, ecu in self._configuration.items()}
        self._state = "CONFIGURED"
        return self.observe()

    def schedule(self, tick, ecu, port, value):
        require(self._state in ("CONFIGURED", "RUNNING", "STOPPED"), "schedule not admitted")
        require(integer(tick, self._tick + 1, 2**63 - 1), "event must be in future logical time")
        require(valid_name(ecu) and ecu in self._configuration, "unknown ECU")
        ports = self._configuration[ecu]["peripherals"]
        require(valid_name(port) and port in ports, "unallocated peripheral")
        require(integer(value, 0, LIMITS[ports[port]]), "invalid peripheral value")
        require(len(self._queue) < 65536, "event queue capacity exceeded")
        heappush(self._queue, (tick, self._sequence, ecu, port, value))
        self._sequence += 1

    def step(self):
        require(self._state == "RUNNING", "step not admitted")
        require(bool(self._queue), "no scheduled event")
        tick = self._queue[0][0]
        applied = []
        while self._queue and self._queue[0][0] == tick:
            _, sequence, ecu, port, value = heappop(self._queue)
            self._values[ecu][port] = value
            applied.append({"sequence": sequence, "ecu": ecu, "port": port, "value": value})
        self._tick = tick
        return {"observation": self.observe(), "applied": applied}

    def observe(self):
        return deepcopy({"state": self._state, "mode": "FUNCTIONAL_MODEL", "clock": "LOGICAL_TICK",
                         "tick": self._tick, "configuration": self._configuration, "values": self._values,
                         "pending": len(self._queue), "native_execution": "NOT RUN", "acceptance": "NOT RUN"})
