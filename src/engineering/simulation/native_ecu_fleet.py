"""Provider-neutral inventory and independent execution for WP04 native ECUs."""
# SPDX-License-Identifier: Apache-2.0
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from ._utilities import require
from .native_ecu import NativeECU, profiles
from .native_ecu_live import LiveECU, live_profiles
from .native_ecu_renode import RenodeECU, renode_profile


_PROVIDERS = {"qemu-fixture": NativeECU, "qemu-live": LiveECU, "renode-case": RenodeECU}


def provider_profiles():
    return {"qemu-fixture": profiles(), "qemu-live": live_profiles(),
            "renode-case": {"stm32h743": renode_profile()}}


class NativeECUFleet:
    """One validated inventory across native backends.

    Batch concurrency uses independent processes, not synchronized simulation time.
    Live sessions are independently controlled through their LiveECU object.
    """

    def __init__(self, configurations):
        require(type(configurations) is list and 0 < len(configurations) <= 64,
                "invalid native fleet inventory")
        self._instances = {}
        self._providers = {}
        for record in configurations:
            require(type(record) is dict and set(record) == {"provider", "configuration"} and
                    type(record["provider"]) is str and record["provider"] in _PROVIDERS,
                    "invalid native fleet provider")
            configuration = record["configuration"]
            instance = _PROVIDERS[record["provider"]](configuration)
            name = instance.observe()["configuration"]["functional"]["id"]
            require(name not in self._instances, "duplicate native ECU identity")
            self._instances[name] = instance
            self._providers[name] = record["provider"]

    def ecu(self, name):
        require(type(name) is str and name in self._instances, "unknown native ECU")
        return self._instances[name]

    def assign(self, name, **parameters):
        """Forward only to the selected provider's explicit assignment contract."""
        return self.ecu(name).assign(**parameters)

    def run_batches(self, names, output, jobs=1):
        """Execute isolated native cases with a fresh evidence directory per ECU."""
        require(type(names) is list and 0 < len(names) <= 64 and
                all(type(n) is str and n in self._instances and
                    self._providers[n] != "qemu-live" for n in names) and
                len(set(names)) == len(names), "invalid batch ECU inventory")
        require(type(jobs) is int and 1 <= jobs <= min(4, len(names)), "invalid parallel job count")
        require(all(self.ecu(name).observe()["state"] == "LOADED" for name in names),
                "all selected batch ECUs must be loaded")
        output = Path(output).resolve()
        require(not output.exists(), "fleet output must be new")
        output.mkdir(parents=True, exist_ok=False)
        # Use fixed numeric directory names rather than untrusted ECU identifiers.
        def execute(index, name):
            destination = output / ("%02d" % index)
            try:
                result = self.ecu(name).run(destination)
                return {"id": name, "directory": destination.name, "result": result,
                        "execution_status": "COMPLETED"}
            except Exception as error:
                return {"id": name, "directory": destination.name, "result": self.ecu(name).observe(),
                        "execution_status": "FAILED", "error": str(error)}
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futures = [pool.submit(execute, index, name) for index, name in enumerate(names)]
            rows = [future.result() for future in futures]
        return {"runs": rows, "execution_scope": "INDEPENDENT_NATIVE_BATCHES",
                "status": "COMPLETED" if all(row["execution_status"] == "COMPLETED" for row in rows)
                else "FAILED", "acceptance": "NOT RUN"}

    def observe(self):
        return {"ecus": {name: {"provider": self._providers[name], **deepcopy(instance.observe())}
                         for name, instance in self._instances.items()},
                "clock": "INDEPENDENT_PROVIDER_TIME", "acceptance": "NOT RUN"}

    def close(self):
        errors = []
        for name, instance in self._instances.items():
            if self._providers[name] == "qemu-live":
                try:
                    instance.close()
                except Exception as error:
                    errors.append(name + ": " + str(error))
        require(not errors, "native fleet cleanup failed: " + "; ".join(errors))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
