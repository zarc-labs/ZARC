"""One facade for existing functional, recorded and native batch providers."""
# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy
from pathlib import Path

from ._utilities import require


CAPABILITIES = {
    "functional": {"clock": "LOGICAL_TICK", "step": True, "stimulus": True, "batch": False,
                   "observation_origin": "FUNCTIONAL_MODEL", "fidelity": "logical peripheral values",
                   "device_coverage": ["gpio", "adc", "dac", "pwm", "timer"],
                   "limitations": ["no CPU or firmware execution", "no physical or synchronized time"]},
    "recorded": {"clock": "LOGICAL_SEQUENCE", "step": True, "stimulus": False, "batch": False,
                 "observation_origin": "RECORDED_REPLAY", "fidelity": "recorded logical observations",
                 "device_coverage": ["four-role vehicle fixture", "button state", "commanded duty"],
                 "limitations": ["no live execution or stimulus", "no physical or synchronized time"]},
    "renode-native": {"clock": "PROVIDER_NATIVE", "step": False, "stimulus": False, "batch": True,
                      "observation_origin": "NATIVE_BATCH", "fidelity": "native firmware fixture",
                      "device_coverage": ["four-role vehicle fixture", "button state", "commanded duty"],
                      "limitations": ["no live control through this facade", "no physical timing",
                                      "no cross-provider synchronization", "PWM command not physical measurement"]},
    "qemu-native": {"clock": "PROVIDER_NATIVE", "step": False, "stimulus": False, "batch": True,
                    "observation_origin": "NATIVE_BATCH", "fidelity": "native firmware logical fixture",
                    "device_coverage": ["qemu_cortex_m3", "qemu_riscv32", "button and duty logic"],
                    "limitations": ["no live control through this facade", "no hardware peripheral equivalence",
                                    "no physical timing or cross-provider synchronization"]},
}


def exact(record, fields):
    require(type(record) is dict and set(record) == set(fields), "invalid provider configuration")


class ProviderSession:
    """Explicitly separate batch execution from step-wise observation."""

    def __init__(self):
        self._mode = None
        self._session = None
        self._batch_config = None
        self._batch_state = "UNCONFIGURED"
        self._report = None

    @staticmethod
    def capabilities():
        return deepcopy(CAPABILITIES)

    def configure(self, mode, configuration):
        require(self.observe()["state"] != "RUNNING", "stop session before configuration")
        require(type(mode) is str and mode in CAPABILITIES, "unsupported provider mode")
        session = None
        batch = None
        if mode == "functional":
            from .virtual_lab import FunctionalVehicleLab
            exact(configuration, ("ecus",))
            session = FunctionalVehicleLab()
            session.configure(configuration["ecus"])
        elif mode == "recorded":
            from .replay_session import RecordedVehicleSession
            exact(configuration, ("topology", "coverage", "capture", "variant", "expected_digests"))
            session = RecordedVehicleSession()
            session.configure(**configuration)
        elif mode == "qemu-native":
            from .qemu_provider import BOARD, BOARDS, COMMIT
            paths = ("source_root", "zephyr_workspace", "sdk", "binary", "output")
            require(type(configuration) is dict, "invalid provider configuration")
            exact(configuration, (*paths, "source_commit", "board") if "board" in configuration else (*paths, "source_commit"))
            board = configuration.get("board", BOARD)
            require(type(board) is str and board in BOARDS, "unsupported QEMU board")
            commit = configuration["source_commit"]
            require(type(commit) is str and COMMIT.fullmatch(commit), "invalid source revision")
            for key in paths:
                require(isinstance(configuration[key], (str, Path)) and bool(str(configuration[key])),
                        "invalid native path")
            batch = {key: Path(configuration[key]).resolve() for key in paths}
            batch.update(source_commit=commit, board=board)
        else:
            from .provider import VARIANTS
            from .topology import validate_topology
            exact(configuration, ("topology", "coverage", "variant", "source_root", "zephyr_workspace", "output_dir"))
            topology = validate_topology(configuration["topology"], configuration["coverage"])
            variant = configuration["variant"]
            require(type(variant) is str and variant in VARIANTS, "unsupported variant")
            for key in ("source_root", "zephyr_workspace", "output_dir"):
                require(isinstance(configuration[key], (str, Path)) and bool(str(configuration[key])),
                        "invalid native path")
            batch = {key: Path(configuration[key]).resolve() for key in ("source_root", "zephyr_workspace", "output_dir")}
            batch.update(scenario=topology["scenario"], variant=variant)
        # Never replace the previous session until the new configuration is admitted.
        self._mode, self._session, self._batch_config = mode, session, batch
        self._batch_state, self._report = "CONFIGURED", None
        return self.observe()

    def _step_session(self):
        require(self._session is not None, "operation requires a step-wise provider")
        return self._session

    def start(self):
        self._step_session().start()
        return self.observe()

    def stop(self):
        self._step_session().stop()
        return self.observe()

    def step(self):
        result = self._step_session().step()
        return {"observation": self.observe(), "step_result": deepcopy(result)}

    def reset(self):
        self._step_session().reset()
        return self.observe()

    def schedule(self, tick, ecu, port, value):
        require(self._mode == "functional", "provider does not admit stimulus")
        self._session.schedule(tick, ecu, port, value)
        return self.observe()

    def live_stimulus(self, ecu, port, value):
        """Apply an operator input on the next logical tick of a running model."""
        require(self._mode == "functional" and self.observe()["state"] == "RUNNING",
                "live stimulus requires a running functional model")
        tick = self._session.observe()["tick"] + 1
        self._session.schedule(tick, ecu, port, value)
        return self.step()

    def run_batch(self):
        require(self._mode in ("renode-native", "qemu-native") and self._batch_state == "CONFIGURED",
                "native batch requires a fresh native configuration")
        self._batch_state = "RUNNING"
        try:
            if self._mode == "qemu-native":
                from .qemu_provider import execute
                result = execute(**self._batch_config)
            else:
                from engineering.services.planner import NativeRenodeProvider, execute_native
                result = execute_native(NativeRenodeProvider(), **self._batch_config)
            require(type(result) is dict and result.get("acceptance") == "NOT RUN",
                    "invalid native batch report or unsupported acceptance claim")
            self._report = deepcopy(result)
            self._batch_state = "COMPLETED"
            return self.observe()
        except BaseException:
            # Preserve a recoverable state even if report retention or an interrupt fails.
            self._report = None
            self._batch_state = "FAILED"
            raise

    def observe(self):
        raw = self._session.observe() if self._session is not None else None
        return {"schema": "zarc.provider-session/1", "provider_mode": self._mode,
                "state": raw["state"] if raw is not None else self._batch_state,
                "capabilities": deepcopy(CAPABILITIES.get(self._mode)),
                "provider_observation": deepcopy(raw), "batch_report": deepcopy(self._report),
                "acceptance": "NOT RUN"}
