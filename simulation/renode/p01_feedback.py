# SPDX-License-Identifier: Apache-2.0
"""Robot-side feedback runner: reads actual native UART after pin assertions."""
import importlib.util
import json
from pathlib import Path
import re
import sys
model_path=Path(__file__).resolve().parents[1]/"virtual-lab/models/vehicle-plant/p01_feedback_loads.py"
spec=importlib.util.spec_from_file_location("p01_feedback_loads",model_path)
model=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=model
spec.loader.exec_module(model)
PATTERN=re.compile(r"ZARC-P01-PLANT front adc=(\d+) demand=([01]) output=([01]) seq=([1-9][0-9]*)")
# Firmware failure markers are hyphen-joined (STORAGE-FAIL) or end the line, so a
# literal " FAIL " substring is not a reliable oracle. Match the whole token.
FAIL_TOKEN=re.compile(r"(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])")
_state=None

def start_feedback(profile, path):
    global _state
    p=Path(path)
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("x"):
        pass
    _state={"profile":profile,"plant":model.create(profile),"path":p,"step":0,"seq":0}

def applied_voltage_uv(requested_uv):
    """Renode's selected ADC input uses whole millivolts."""
    if type(requested_uv) is not int or not 0<=requested_uv<=3300000:
        raise ValueError("invalid plant sensor voltage")
    return requested_uv//1000*1000

def feedback_voltage():
    return applied_voltage_uv(_state["plant"].sensor_uv)

def commit_feedback(log, expected):
    s=_state
    p=Path(log)
    if not p.is_file() or p.stat().st_size>16*1024*1024:
        raise ValueError("missing or oversized native capture")
    raw=p.read_text(encoding="utf-8")
    if FAIL_TOKEN.search(raw):
        raise ValueError("native failure")
    rows=[m.groups() for line in raw.splitlines() if (m:=PATTERN.fullmatch(line))]
    if not rows:
        raise ValueError("native ADC sample missing")
    # Every retained row must advance the observation sequence; the newest row is
    # not the only one the campaign relies on.
    prior=0
    for row in rows:
        candidate=int(row[3])
        if not 0<candidate<=0xffffffff or candidate<=prior:
            raise ValueError(f"repeated or out-of-order retained native sequence {candidate}")
        prior=candidate
    adc,demand,output,seq=map(int,rows[-1])
    i=s["step"]
    if i>=len(model.SEQUENCES[s["profile"]]) or output!=model.SEQUENCES[s["profile"]][i] or output!=int(expected):
        raise ValueError("unexpected physical output observation")
    uv=feedback_voltage()
    expected_adc=round(uv*65535/3300000)
    if abs(adc-expected_adc)>2 or demand!=1 or seq<=s["seq"]:
        raise ValueError(f"wrong or stale native feedback: adc={adc}, expected={expected_adc}, "
                         f"applied_uv={uv}, demand={demand}, seq={seq}, prior={s['seq']}")
    requested_uv=s["plant"].sensor_uv
    next_uv=s["plant"].step(output*500)
    row={"profile":s["profile"],"step":i+1,"adc":adc,"demand":demand,
         "output":output,"seq":seq,"voltage_uv":requested_uv,
         "applied_voltage_uv":uv,"next_voltage_uv":next_uv}
    with s["path"].open("a",encoding="utf-8") as stream:
        stream.write(json.dumps(row,sort_keys=True)+"\n")
    s["seq"]=seq
    s["step"]=i+1

def finish_feedback():
    if _state["step"]!=len(model.SEQUENCES[_state["profile"]]):
        raise ValueError("incomplete feedback campaign")
