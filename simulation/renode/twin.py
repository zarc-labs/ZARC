"""Read raw native UART evidence and generate deterministic bench replay."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import re
from pathlib import Path

PATTERN = re.compile(r"^ZARC-TWIN (\d+) (\d+) ([01]) ([01]) (\d+) (\d+)$")
SIGNALS = ("Zarc.Bench.Button", "Zarc.Bench.GreenLed",
           "Zarc.Bench.AdcRaw", "Zarc.Bench.PwmDuty")
EXPECTED = [(0, 0, 0, 32768, 0), (1, 1, 1, 32768, 50), (2, 0, 0, 32768, 0)]


def parse(raw):
    events = []
    for line in raw.decode("utf-8").splitlines():
        if line.startswith("ZARC-TWIN FAIL"):
            raise ValueError(line)
        if not line.startswith("ZARC-TWIN ") or line == "ZARC-TWIN READY":
            continue
        match = PATTERN.fullmatch(line)
        if not match:
            raise ValueError("invalid native UART event")
        seq, tick, button, led, adc, duty = map(int, match.groups())
        events.append({"sequence": seq, "device_uptime_ms": tick,
                       "values": dict(zip(SIGNALS, [bool(button), bool(led), adc, duty]))})
    projection = [(e["sequence"], *(e["values"][s] for s in SIGNALS)) for e in events]
    if projection != EXPECTED:
        raise ValueError("unexpected, incomplete or reordered native evidence")
    if any(b["device_uptime_ms"] <= a["device_uptime_ms"] for a,b in zip(events,events[1:])):
        raise ValueError("non-increasing native uptime")
    return {"schema": "zarc.bench.telemetry/1", "environment": "SIL",
            "source": "native firmware USART3", "acceptance": "NOT RUN",
            "uart_sha256": hashlib.sha256(raw).hexdigest(), "events": events}


def compare(a, b):
    # This compares state and order, not exact event times or emulator-wide determinism.
    if [e["values"] for e in a["events"]] != [e["values"] for e in b["events"]]:
        raise ValueError("state replay mismatch")
    return {"logical_state_replay": "MATCH", "exact_timing_replay": "NOT ASSERTED",
            "first": a, "second": b}


def render(record):
    # Encode markup delimiters while preserving the original JSON values.
    data = json.dumps(record["first"]["events"], separators=(",", ":"), allow_nan=False)
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZARC virtual bench replay</title><style>
body{background:#121923;color:#edf4fc;font:16px system-ui;max-width:920px;margin:auto;padding:2rem}
.scene{height:310px;perspective:700px;display:grid;place-items:center}
.car{width:230px;height:340px;position:relative;transform:rotateX(58deg) rotateZ(-24deg);
transform-style:preserve-3d;background:#39475b;border:5px solid #6b819d;border-radius:52px 52px 36px 36px;
box-shadow:0 12px 0 #233247}
.roof{position:absolute;inset:85px 45px 90px;background:#142b40;border-radius:26px;
transform:translateZ(38px);box-shadow:0 0 0 4px #738ba1}
.wheel{position:absolute;width:37px;height:70px;background:#10151d;border-radius:10px}
.w1{left:-20px;top:48px}.w2{right:-20px;top:48px}.w3{left:-20px;bottom:48px}.w4{right:-20px;bottom:48px}
.lamp{position:absolute;top:8px;width:62px;height:22px;border-radius:9px;background:#29392e}
.l1{left:15px}.l2{right:15px}.on{background:#86f7b3;box-shadow:0 0 25px #55f798}
#bar{height:12px;background:#365069;border-radius:6px;overflow:hidden}#fill{height:100%;background:#76d6c6}
button{padding:.7rem 1rem;margin:.5rem}pre{white-space:pre-wrap;overflow-wrap:anywhere}
</style><h1>ZARC virtual bench — native UART replay</h1>
<p>Illustrative vehicle visualization of bench signals, not measured vehicle state.
SIL evidence only; acceptance NOT RUN. No remote commands or physical control.</p>
<div class="scene"><div class="car"><div class="roof"></div><div class="wheel w1"></div>
<div class="wheel w2"></div><div class="wheel w3"></div><div class="wheel w4"></div>
<div class="lamp l1"></div><div class="lamp l2"></div></div></div>
<p id="time"></p><div id="bar"><div id="fill"></div></div><pre id="details"></pre>
<button id="prev">Previous</button><button id="next">Next</button><button id="play">Replay</button>
<script>const events=""" + data + """;
let n=0,timer=null;function show(){const e=events[n],v=e.values;
document.querySelectorAll('.lamp').forEach(l=>l.classList.toggle('on',v['Zarc.Bench.GreenLed']));
document.getElementById('fill').style.width=v['Zarc.Bench.PwmDuty']+'%';
document.getElementById('time').textContent='Event '+(n+1)+' / '+events.length+' | device uptime '+e.device_uptime_ms+' ms';
document.getElementById('details').textContent=JSON.stringify(v,null,2);}
function move(d){clearTimeout(timer);n=Math.max(0,Math.min(events.length-1,n+d));show();}
document.getElementById('prev').onclick=()=>move(-1);document.getElementById('next').onclick=()=>move(1);
document.getElementById('play').onclick=()=>{clearTimeout(timer);n=0;show();function step(){if(n===events.length-1)return;
const delay=events[n+1].device_uptime_ms-events[n].device_uptime_ms;
timer=setTimeout(()=>{n++;show();step();},Math.max(30,Math.min(5000,delay)));}step();};show();</script></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = compare(parse(args.first.read_bytes()), parse(args.second.read_bytes()))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/"integrated-replay.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    (args.output/"integrated-twin.html").write_text(render(result))


if __name__ == "__main__":
    main()
