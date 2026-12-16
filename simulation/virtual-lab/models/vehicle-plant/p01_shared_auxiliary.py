# SPDX-License-Identifier: Apache-2.0
"""Shared-battery auxiliary and longitudinal reference simulation.

Uses one logical tick and one electrical supply. Commands are synthetic bench
inputs, not real actuator authorization. The standalone auxiliary battery is
never advanced here; only the existing PoweredVehicle battery owns charge.
"""
from copy import deepcopy
from p01_auxiliary import AuxiliaryPlant
from p01_power import Request
from p01_powered_vehicle import PoweredVehicle


class SharedAuxiliaryVehicle:
    def __init__(self, profile, power=None, initial_soc=1000):
        self.vehicle = PoweredVehicle(profile, power, initial_soc)
        self.auxiliary = AuxiliaryPlant()

    def advance(self, request, commands, auxiliary_commands, switches, obstructions,
                *, ambient_dc=250, actuator_faults=None, sensor_faults=None):
        if not isinstance(request, Request):
            raise ValueError("explicit power request required")
        # Work on copies so an invalid input or load bound cannot advance only
        # part of the shared model.
        vehicle = deepcopy(self.vehicle)
        auxiliary = deepcopy(self.auxiliary)
        domain = deepcopy(vehicle.domain).step(vehicle.tick, request, vehicle.supply)
        load = auxiliary.advance_loads(auxiliary_commands, switches, obstructions,
                                       ambient_dc, powered=domain.ready)
        requested_ma = sum(load["current_ma"].values())
        result = vehicle.advance(request, commands, actuator_faults=actuator_faults,
                                 sensor_faults=sensor_faults, external_load_ma=requested_ma)
        supplied = result["domain"]["ready"] and result["plant"]["auxiliary_powered"]
        if not supplied and domain.ready:
            # Failed electrical admission must not advance commanded movement.
            auxiliary = deepcopy(self.auxiliary)
            load = auxiliary.advance_loads(auxiliary_commands, switches, obstructions,
                                           ambient_dc, powered=False)
        if load["logical_ms"] != result["logical_ms"]:
            raise ValueError("shared logical clock mismatch")
        terminal_mv = result["plant"]["terminal_mv"] if supplied else 0
        load["voltage_mv"] = {
            key: max(0, terminal_mv - current * 10 // 1000)
            for key, current in load["current_ma"].items()
        }
        load["battery_soc_permille"] = result["plant"]["soc_permille"]
        load["requested_load_ma"] = requested_ma
        load["supply_available"] = supplied
        result["auxiliary_plant"] = load
        result["scope"] = "MODEL_ONLY"
        self.vehicle, self.auxiliary = vehicle, auxiliary
        return result
