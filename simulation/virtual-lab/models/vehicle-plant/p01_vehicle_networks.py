# SPDX-License-Identifier: Apache-2.0
"""Selected vehicle communication model integration.

Reuses the existing logical CAN FD/Ethernet session, LIN cluster, FlexRay
static schedule and TSN gate. Endpoints not allocated in the full inventory
are explicit candidate bench allocations, never approved production roles.
No wire, native controller, physical timing or interoperability claims.
"""
from copy import deepcopy
import struct
from engineering.simulation.communication_session import CommunicationSession, Link
from engineering.simulation.lin import FrameProfile, ChecksumMode
from engineering.simulation.lin_cluster import ClusterBinding, LinCluster
from engineering.simulation.communication_flexray import Slot, StaticSchedule
from engineering.simulation.tsn_gate import Entry, GateSchedule

BODY = "ECU-BODY-001"
POWER = "ECU-PWR-001"
FRONT = "ECU-ZONAL-001"
REAR = "ECU-ZONAL-002"
HPC = "ECU-HPC-001"
OBSERVER = "ECU-SAF-001"
LIN_PEER = "BENCH-LIN-SWITCH"
CAN_FRONT = "NET-CANFD-001"
CAN_REAR = "NET-CANFD-002"
ETH = "NET-ETH-001"
FLEX = "NET-FR-001"
LIN = "NET-LIN-001"
LINKS = (CAN_FRONT, CAN_REAR, ETH, FLEX, LIN)
TICK_NS = 100_000_000


def field(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("observation field outside selected range")
    return value


class VehicleNetworks:
    def __init__(self):
        self.session = CommunicationSession((
            Link(CAN_FRONT,"canfd",(BODY,FRONT)),
            Link(CAN_REAR,"canfd",(POWER,REAR)),
            Link(ETH,"ethernet",(FRONT,REAR,HPC)),
        ))
        self.session.start()
        self.lin = LinCluster(BODY,(BODY,LIN_PEER),(
            ClusterBinding(FrameProfile(16, 2, ChecksumMode.ENHANCED),LIN_PEER,(BODY,)),
        ))
        self.flexray = StaticSchedule((Slot(1,"A",0,1,8),))
        self.tsn = GateSchedule((Entry(1,50_000_000),Entry(0,50_000_000)),
                                classes=1,base_ns=0,rate_bps=100_000_000)
        self.tick = 0
        self.available = dict.fromkeys(LINKS, True)

    def advance(self, vehicle, *, availability=None, synchronized=False):
        if type(vehicle) is not dict or vehicle.get("scope") != "MODEL_ONLY":
            raise ValueError("explicit model observation required")
        if type(synchronized) is not bool:
            raise ValueError("explicit logical time quality required")
        availability = {} if availability is None else availability
        if type(availability) is not dict or not set(availability)<=set(LINKS) or any(type(v) is not bool for v in availability.values()):
            raise ValueError("invalid link availability")
        tick = self.tick + 1
        if vehicle.get("logical_ms") != tick * 100:
            raise ValueError("observation does not match next logical grant")
        plant, aux = vehicle["plant"],vehicle["auxiliary_plant"]
        if type(aux.get("supply_available")) is not bool:
            raise ValueError("unknown electrical supply quality")
        supply = aux["supply_available"]
        switches = aux["switches"]
        if set(switches)!={f"switch_{i}" for i in range(1,9)} or any(type(v) is not bool for v in switches.values()):
            raise ValueError("invalid switch observation inventory")
        bits = sum(int(switches[f"switch_{i}"]) << (i-1) for i in range(1,9))
        speed = field(plant["speed_mm_s"],2**32-1)
        soc = field(plant["soc_permille"],1000)
        front_mv = field(aux["voltage_mv"]["front"],65535)
        rear_mv = field(aux["voltage_mv"]["rear"],65535)
        # Work on copies so an invalid scenario cannot leave a partial grant.
        session,lin = deepcopy(self.session),deepcopy(self.lin)
        up = dict(self.available, **availability)
        for link in (CAN_FRONT,CAN_REAR,ETH):
            session.set_link(link,up[link])
        records = []
        if up[CAN_FRONT] and supply:
            session.send(CAN_FRONT,BODY,FRONT,struct.pack("<BH",bits,front_mv))
        if up[CAN_REAR] and supply:
            session.send(CAN_REAR,POWER,REAR,struct.pack("<HH",soc,rear_mv))
        gate = self.tsn.admit(0,(tick-1)*TICK_NS,64,synchronized=synchronized)
        if up[ETH] and supply and gate=="ADMITTED":
            for zone,mv in ((FRONT,front_mv),(REAR,rear_mv)):
                session.send(ETH,zone,HPC,struct.pack("<IH",speed,mv))
        records.extend(session.step())
        # Keep LIN slot time advancing even when the response is absent.
        # A link-down or unpowered peer yields NO_RESPONSE, never cached data.
        if up[LIN] and supply:
            lin.publish(LIN_PEER,16,bytes((bits,1)))
        delivery = lin.run_slot(BODY,16,TICK_NS)
        lin_record = {"link":LIN,"publisher":LIN_PEER,
                      "status":delivery.result.status.value,
                      "subscribers":list(delivery.subscribers),
                      "payload":None if delivery.result.payload is None else delivery.result.payload.hex(),
                      "start_ns":delivery.result.start_ns}
        flex_payload = self.flexray.observe("A",1,(tick-1)%64,
                                            struct.pack("<IHH",speed,front_mv,rear_mv),
                                            valid=up[FLEX] and supply)
        flex_record = {"link":FLEX,"publisher":FRONT,"subscriber":OBSERVER,
                       "status":"VALID_LOGICAL_ONLY" if flex_payload is not None else "UNAVAILABLE",
                       "payload":None if flex_payload is None else flex_payload.hex()}
        self.session,self.lin,self.available,self.tick = session,lin,up,tick
        return {"logical_ms":tick*100,"deliveries":records,"lin":lin_record,
                "flexray":flex_record,"tsn_gate":gate,"availability":up,
                "time_quality":"LOGICAL_SYNCHRONIZED" if synchronized else "UNAVAILABLE",
                "scope":"MODEL_ONLY","native_execution":"NOT RUN","acceptance":"NOT RUN"}
