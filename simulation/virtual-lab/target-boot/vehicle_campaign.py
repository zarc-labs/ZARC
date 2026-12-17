# SPDX-License-Identifier: Apache-2.0
"""Connect actual native role observations to the virtual vehicle reference.

Only the isolated QEMU UART sessions are native participants. CAN FD,
LIN, FlexRay, Ethernet/TSN, mechanical and electrical paths are model-level
here. Native role status is not a production safety or actuator permission.
"""
import argparse
from contextlib import ExitStack
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from aggregate import probe
from session import NativeSession, command_for, parse_status


def _load_local(name):
    """Import the module that sits next to this file, resolved by absolute path.

    A bare ``from run import ...`` resolves through sys.path and sys.modules,
    so under a repository-wide pytest collection it can pick up a different
    simulation directory's module with the same basename (for example
    simulation/hardware-validation/run.py, which defines no PROFILES).
    Deriving the path from __file__ keeps the import deterministic whether
    this file is run as a script, imported by a test, or collected from the
    repository root. See issue #1368; same pattern as session.py and
    aggregate.py.
    """
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_target_boot_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load_local("run")
PROFILES, ZEPHYR, capture, digest, verify_identity = (
    run.PROFILES, run.ZEPHYR, run.capture, run.digest, run.verify_identity)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT / "src"))
sys.path.insert(0,str(ROOT / "simulation/virtual-lab/models/vehicle-plant"))
from p01_auxiliary import OUTPUTS,SWITCHES,WINDOWS
from p01_closed_loop import Profile,read_json
from p01_power import PowerSpec,Request
from p01_vehicle_lab import VehicleLab
from p01_vehicle_networks import LIN,FLEX,CAN_REAR

# Selected bench stimuli. The requested window movement is only a simulated
# load. No physical actuator or actual automotive network is connected.
SCENARIO = (
    ("OFF",0,False,True),("WAKE",0,False,True),
    ("WAKE",0,False,True),("WAKE",0,False,True),
    ("WAKE",0,False,True),("WAKE",0,False,True),
    ("WAKE",1000,False,True),("WAKE",1000,True,True),
    ("WAKE",1000,False,True),("WAKE",0,False,True),
    ("WAKE",1000,False,True),("WAKE",1000,False,False),
    ("WAKE",1000,False,False),("WAKE",1000,False,True),
    ("WAKE",0,False,True),("WAKE",1000,False,True),
    ("OFF",0,False,True),
)


def inputs(previous, role, seq, demand, maintenance):
    valid,voltage=False,0
    if previous is not None:
        vehicle,network=previous["vehicle"],previous["networks"]
        aux=vehicle["auxiliary_plant"]
        voltage=vehicle["plant"]["terminal_mv"]
        valid=aux["supply_available"]
        if role=="body":
            valid=valid and network["lin"]["status"]=="received"
        elif role=="power":
            valid=valid and any(row["link"]==CAN_REAR for row in network["deliveries"])
        else:
            valid=valid and network["flexray"]["status"]=="VALID_LOGICAL_ONLY"
    return (seq,voltage,int(valid),int(bool(demand)),int(maintenance))


def check_status(role,sample,record):
    actual=parse_status(record)
    if actual[0]!=role or actual[1]!=sample[0] or actual[3]!=sample[3] or actual[5]!=1:
        raise ValueError(f"{role}: wrong role, grant or request observation")
    if actual[4] and (role=="safety" or not sample[2] or sample[4] or actual[2]!=1 or not sample[3]):
        raise ValueError(f"{role}: inconsistent bench eligibility")
    return actual


def campaign(targets,workspace,sdk,out,commit,profile):
    out.mkdir(parents=True)
    model=VehicleLab(profile,PowerSpec(startup_ticks=2))
    previous=None
    sessions,hashes={},{}
    rows=[]
    with ExitStack() as stack:
        for role in PROFILES:
            target=targets/role
            probe(target,role,commit)
            hashes[role]=capture(target/"build/zephyr")
            log=stack.enter_context((out/(role+".uart")).open("xb"))
            session=NativeSession(command_for(role,target,sdk),workspace,log)
            stack.callback(session.close)
            sessions[role]=session
        for role,session in sessions.items():
            if session.read_record()!=f"ZARC-VHL BOOT PASS role={role} codec=1 runtime=1 timer=1":
                raise ValueError("unexpected boot marker")
            if session.read_record()!=f"ZARC-VHL SESSION READY role={role}":
                raise ValueError("missing session-ready marker")
        previous_position=0
        with (out/"vehicle.jsonl").open("x",encoding="utf-8") as trace:
            for seq,(request,demand,maintenance,lin_available) in enumerate(SCENARIO,1):
                samples={role:inputs(previous,role,seq,demand,maintenance) for role in PROFILES}
                for role,session in sessions.items():
                    session.send("VHL SAMPLE "+" ".join(map(str,samples[role])))
                status={role:check_status(role,samples[role],session.read_record()) for role,session in sessions.items()}
                metrics={role:session.read_metric(role,status[role][1]) for role,session in sessions.items()}
                admitted=bool(status["body"][4] and status["power"][4] and lin_available and request=="WAKE")
                # Only this model's synthetic load is gated. Native UART status
                # is never used to control a physical device.
                loads=dict.fromkeys(OUTPUTS,0)
                loads["window_fl"]=demand if admitted else 0
                switches=dict.fromkeys(SWITCHES,False)
                switches["switch_1"]=bool(demand)
                previous=model.advance(Request(request),{},loads,switches,dict.fromkeys(WINDOWS,False),
                                       synchronized=True,availability={LIN:lin_available,FLEX:True})
                position=previous["vehicle"]["auxiliary_plant"]["position_permille"]["window_fl"]
                if not admitted and position!=previous_position:
                    raise ValueError("inhibited virtual window moved")
                if admitted and position<=previous_position:
                    raise ValueError("admitted virtual window did not move")
                previous_position=position
                row={"grant":seq,"native_samples":samples,"native_status":status,"native_metrics":metrics,
                     "model_demand_admitted":admitted,"model":previous}
                trace.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n")
                trace.flush()
                rows.append(admitted)
        # Expected movement only after a fresh zero, never through hold or
        # communication loss. Check the actual role outputs, not a host replay.
        expected_grants={7,11,16}
        if {i for i,admitted in enumerate(rows,1) if admitted}!=expected_grants:
            raise ValueError("native/model recovery scenario mismatch")
        for session in sessions.values():
            session.send("VHL STOP")
        for role,session in sessions.items():
            if session.read_record()!=f"ZARC-VHL SESSION STOP role={role}":
                raise ValueError("native stop not observed")
    for role,expected in hashes.items():
        verify_identity(expected,targets/role/"build/zephyr")
    return {"schema":"zarc.vhl-native-vehicle-observation/1","source_commit":commit,
            "result":"PASS_SCOPED","native_roles":list(PROFILES),
            "model_networks":"REFERENCE_ONLY","clock":"LOGICAL_GRANT_ONLY",
            "grants":len(rows),"admitted_grants":sorted(expected_grants),
            "trace_sha256":digest(out/"vehicle.jsonl"),
            "uart_sha256":{role:digest(out/(role+".uart")) for role in PROFILES},
            "full_virtual_acceptance":"BLOCKED","physical_acceptance":"NOT RUN"}


def load_vehicle_profile():
    """Load the vehicle model's canonical P01 profile, independent of working directory."""
    return Profile.from_mapping(read_json(ROOT / "simulation/virtual-lab/models/vehicle-plant/p01-profile.json"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("targets","workspace","sdk","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--commit",required=True)
    args=parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}",args.commit):
        raise SystemExit("invalid commit")
    if subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()!=args.commit:
        raise SystemExit("checkout mismatch")
    if subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain","--untracked-files=no"],text=True).strip():
        raise SystemExit("tracked source modifications refused")
    targets,workspace,sdk,out=(p.resolve() for p in (args.targets,args.workspace,args.sdk,args.out))
    if out.exists():
        raise SystemExit("new evidence directory required")
    if subprocess.check_output(["git","-C",str(workspace/"zephyr"),"rev-parse","HEAD"],text=True).strip()!=ZEPHYR:
        raise SystemExit("incorrect Zephyr revision")
    os.environ["ZEPHYR_SDK_INSTALL_DIR"]=str(sdk)
    os.environ["ZEPHYR_BASE"]=str(workspace/"zephyr")
    try:
        profile=load_vehicle_profile()
        report=campaign(targets,workspace,sdk,out,args.commit,profile)
        code=0
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
        report={"result":"FAIL","source_commit":args.commit,"error":str(error),"full_virtual_acceptance":"BLOCKED"}
        # The retained report carries the reason; the console has to carry it
        # too, or a failing gate leaves no trace in a CI or container log.
        print(f"native vehicle campaign failed: {error}",file=sys.stderr)
        code=1
    out.mkdir(parents=True,exist_ok=True)
    with (out/"summary.json").open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2)
        stream.write("\n")
    return code


if __name__=="__main__":
    raise SystemExit(main())
