# SPDX-License-Identifier: Apache-2.0
"""One-battery, one-clock simulation of power and longitudinal vehicle I/O.

The domain sees the previous completed electrical observation. Commands
are synthetic inputs, not native firmware or physical actuator authority.
A brownout is latched by PowerDomain; a new command is required after
power loss. The mechanical brake is independently modeled in this fixture.
"""
from dataclasses import asdict
from p01_closed_loop import Profile
from p01_io import Actuator, ActuatorFault, Sensor, SensorFault
from p01_power import PowerDomain, PowerSpec, Request
from p01_vehicle import VehiclePlant, Command, STEP_MS, bounded


class PoweredVehicle:
    def __init__(self, profile, power=None, initial_soc=1000):
        if not isinstance(profile, Profile):
            raise TypeError("expected Profile")
        spec = PowerSpec() if power is None else power
        self.domain = PowerDomain(spec)
        # Reject a configuration whose maximum total auxiliary allocation
        # could fail after a participant has already advanced its state.
        if profile.auxiliary.nominal_current_ma + max(
                spec.startup_ma, spec.active_ma, spec.sleep_ma) > 100000:
            raise ValueError("combined auxiliary allocation exceeds plant bound")
        self.plant = VehiclePlant(profile.battery, initial_soc)
        self.actuators = {n: Actuator(getattr(profile, n)) for n in ("drive", "brake", "auxiliary")}
        self.sensors = {n: Sensor(getattr(profile, n)) for n in ("speed", "voltage")}
        self.tick = 0
        self.supply = None

    def advance(self, request, commands, *, actuator_faults=None, sensor_faults=None, external_load_ma=0):
        if not isinstance(request, Request):
            raise ValueError("explicit power request required")
        actuator_faults = {} if actuator_faults is None else actuator_faults
        sensor_faults = {} if sensor_faults is None else sensor_faults
        for supplied, known in ((commands,self.actuators),(actuator_faults,self.actuators),
                                (sensor_faults,self.sensors)):
            if not isinstance(supplied,dict) or not set(supplied)<=set(known):
                raise ValueError("unknown I/O channel")
        for value in commands.values():
            bounded("command",value,0,1000)
        af = {name: ActuatorFault(value) for name,value in actuator_faults.items()}
        sf = {name: SensorFault(value) for name,value in sensor_faults.items()}
        spec = self.domain.spec
        bounded("external_load_ma",external_load_ma,0,
                100000-self.actuators["auxiliary"].spec.nominal_current_ma-
                max(spec.startup_ma,spec.active_ma,spec.sleep_ma))

        domain = self.domain.step(self.tick,request,self.supply)
        states = {}
        for name, actuator in self.actuators.items():
            command = commands.get(name)
            if name != "brake" and not domain.ready:
                # The electrical output is inhibited immediately. The selected
                # actuator's modeled mechanical position may decay or stick.
                actuator.requested = 0
                actuator.command_tick = -1
                command = None
            states[name] = actuator.advance(self.tick,command,af.get(name,ActuatorFault.NONE))
        drive = states["drive"].position if domain.ready else 0
        auxiliary = states["auxiliary"].current_ma if domain.ready else 0
        plant = self.plant.step(Command(drive,states["brake"].position,
                              auxiliary+domain.requested_load_ma+external_load_ma))
        self.supply = plant.terminal_mv if plant.auxiliary_powered else 0
        physical = {"speed":plant.speed_mm_s,"voltage":plant.terminal_mv}
        sensors = {}
        for name, sensor in self.sensors.items():
            fault = sf.get(name,SensorFault.NONE)
            if not domain.ready or not plant.auxiliary_powered:
                fault = SensorFault.DISCONNECTED
            sensors[name] = asdict(sensor.observe(self.tick,physical[name],fault))
        result = {"tick":self.tick,"logical_ms":(self.tick+1)*STEP_MS,
                  "domain":asdict(domain),"plant":asdict(plant),
                  "actuators":{name:asdict(s) for name,s in states.items()},
                  "effective_drive_permille":drive,"effective_auxiliary_ma":auxiliary,
                  "sensors":sensors,"scope":"MODEL_ONLY","acceptance":"NOT RUN"}
        self.tick += 1
        return result
