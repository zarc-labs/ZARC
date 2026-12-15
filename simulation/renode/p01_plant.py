# SPDX-License-Identifier: Apache-2.0
"""Robot-side plant and application-time grant client; no firmware replacement."""
import importlib.util
import json
from pathlib import Path
import re
import socket
import struct
import sys
import time

model_path=Path(__file__).resolve().parents[1]/"virtual-lab/models/vehicle-plant/p01_thermal.py"
spec=importlib.util.spec_from_file_location("p01_thermal",model_path)
model=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=model
spec.loader.exec_module(model)
PATTERN=re.compile(r"ZARC-P01-PLANT (front|rear) adc=([0-9]+) demand=([01]) output=([01]) seq=([1-9][0-9]*)")
# Firmware failure markers are hyphen-joined (STORAGE-FAIL) or end the line, so a
# literal " FAIL " substring is not a sound oracle. Match the token instead.
FAIL_TOKEN=re.compile(r"(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])")

class P01Plant:
    ROBOT_LIBRARY_SCOPE="TEST"
    def start_plant(self, evidence):
        self.loads={r:model.ThermalLoad() for r in ("front","rear")}
        self.step=0
        self.seq={"front":0,"rear":0}
        self.observed={}
        self.valid=True
        self.grant_started_ns=None
        self.grant_elapsed_ns=[]
        self.path=Path(evidence)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.path.open("x",encoding="utf-8"):
            pass

    def begin_grant_timing(self):
        # Called after all four firmware-ready markers, before the first
        # application grant. No boot time or post-run oracle time is counted.
        if not self.valid or self.step or self.grant_started_ns is not None:
            raise ValueError("invalid grant timing start")
        self.grant_started_ns=time.monotonic_ns()

    def sensor_voltage(self, role):
        return self.loads[role].millivolts*1000

    def observe_sample(self, role, log, demand, output):
        # Read actual UART backend, not a host-generated expected result.
        if not self.valid or role not in self.loads:
            raise ValueError("invalid plant session or role")
        self.observed.pop(role,None)
        path=Path(log)
        if path.stat().st_size>16*1024*1024:
            raise ValueError("firmware capture exceeds bound")
        text=path.read_text(encoding="utf-8",errors="strict")
        if FAIL_TOKEN.search(text):
            raise ValueError("invalid firmware capture")
        rows=[m.groups() for line in text.splitlines()
              if (m:=PATTERN.fullmatch(line)) and m[1]==role]
        if not rows:
            raise ValueError("missing native ADC observation")
        # Validate every retained row, not only the newest one: a retained row that
        # repeats or goes back on the observation sequence contradicts the session.
        prior=0
        for row in rows:
            candidate=int(row[4])
            if not 0<candidate<=0xffffffff or candidate<=prior:
                raise ValueError(f"{role}: retained native sequence did not advance: {candidate}")
            prior=candidate
        _,counts,d,v,seq=rows[-1]
        counts,d,v,seq=map(int,(counts,d,v,seq))
        expected=round(self.loads[role].millivolts*65535/3300)
        if abs(counts-expected)>2 or d!=int(demand) or v!=int(output) or not self.seq[role]<seq<=0xffffffff:
            raise ValueError(f"{role}: native sample disagrees with grant input/output")
        sample={"role":role,"adc":counts,"demand":d,"output":v,"seq":seq,
                "voltage_uv":self.sensor_voltage(role)}
        self.observed[role]=sample.copy()
        return sample

    def commit_grant(self, front, rear, hpc=False):
        if not self.valid:
            raise ValueError("invalid plant session")
        if type(hpc) is not bool:
            raise ValueError("explicit HPC participation required")
        for role,s in (("front",front),("rear",rear)):
            if (type(s) is not dict or set(s)!=set(self.observed.get(role,{}))
                or any(type(v) is not type(self.observed[role][k]) or v!=self.observed[role][k]
                       for k,v in s.items()) or role not in self.observed
                or s["seq"]<=self.seq[role]):
                raise ValueError("unobserved, modified or stale zone sample")
        # A partial external grant is not safely retryable after failure.
        # Mark invalid until the complete transition and capture succeed.
        self.valid=False
        target=self.step+1
        bits=front["output"]|(rear["output"]<<1)
        if hpc:
            packet=struct.pack("!BBBBIII",0x47,1,1,bits,target,front["seq"],rear["seq"])
            expected=packet[:2]+b"\x02"+packet[3:]
            # Only the disposable lab bridge owns this address.
            deadline=time.monotonic()+8
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.bind(("192.0.2.9",42001))
                while True:
                    remaining=deadline-time.monotonic()
                    if remaining<=0:
                        raise TimeoutError("native HPC grant not acknowledged")
                    sock.settimeout(min(0.25,remaining))
                    sock.sendto(packet,("192.0.2.10",42001))
                    try:
                        response,peer=sock.recvfrom(64)
                    except TimeoutError:
                        continue
                    if peer==("192.0.2.10",42001) and response==expected:
                        break
        for s in (front,rear):
            self.seq[s["role"]]=s["seq"]
            self.loads[s["role"]].step(500 if s["output"] else 0)
        self.step=target
        row={"step":target,"logical_ms":target*model.STEP_MS,"hpc_ack":bool(hpc),
             "samples":[front,rear],"next_voltage_uv":{r:self.sensor_voltage(r) for r in self.loads}}
        with self.path.open("a",encoding="utf-8") as f:
            f.write(json.dumps(row,sort_keys=True)+"\n")
        if self.grant_started_ns is not None:
            elapsed=time.monotonic_ns()-self.grant_started_ns
            if elapsed <= (self.grant_elapsed_ns[-1] if self.grant_elapsed_ns else 0):
                raise ValueError("grant host monotonic timing did not advance")
            self.grant_elapsed_ns.append(elapsed)
        self.observed.clear()
        self.valid=True
        return row

    def finish_plant(self, expected_steps):
        if not self.valid or self.step!=int(expected_steps):
            raise ValueError("incomplete plant campaign")
        if self.grant_started_ns is not None:
            if len(self.grant_elapsed_ns)!=self.step:
                raise ValueError("incomplete grant timing")
            with self.path.with_name("grant-host-timing.json").open("x",encoding="utf-8") as f:
                json.dump({"schema":"zarc.p01-grant-host-timing/1","clock":"HOST_MONOTONIC_NS",
                           "grant_elapsed_ns":self.grant_elapsed_ns},f,separators=(",",":"))
                f.write("\n")
# Robot can import this library by filename as a module. Reset its owned
# instance at scenario start; no state is shared between scenario runs.
_plant = None
def start_plant(evidence):
    global _plant
    _plant = P01Plant()
    return _plant.start_plant(evidence)

def begin_grant_timing():
    return _plant.begin_grant_timing()

def sensor_voltage(role):
    return _plant.sensor_voltage(role)

def observe_sample(role, log, demand, output):
    return _plant.observe_sample(role, log, demand, output)

def commit_grant(front, rear, hpc=False):
    return _plant.commit_grant(front, rear, hpc)

def finish_plant(expected_steps):
    return _plant.finish_plant(expected_steps)



def configured_grants(path):
    return model.scenario_grants(model.read_scenario(path))
