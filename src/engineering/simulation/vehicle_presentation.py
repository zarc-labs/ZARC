"""Render an offline, read-only presentation of a verified vehicle evidence envelope."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from engineering.local_exchange.serialization import load_json, sha256_file
from .provider import ROLES, VARIANTS
from .verification_package import verify


def presentation(bundle: Path, expected_digest: str) -> dict:
    # Reuse the full evidence verifier; never render an unchecked manifest.
    verify(bundle, expected_digest)
    manifest_path = bundle / "manifest.json"
    manifest = load_json(manifest_path)
    if sha256_file(manifest_path) != expected_digest:
        raise ValueError("manifest changed during report generation")
    variants = {}
    for variant in VARIANTS:
        record = manifest["provider_observations"][variant]
        runs = {}
        for run in ("first", "second"):
            nodes = record[run]["nodes"]
            runs[run] = {
                role: {"events": nodes[role]["events"], "sha256": nodes[role]["sha256"],
                       "markers": nodes[role]["markers"]} for role in ROLES
            }
        variants[variant] = {
            "runs": runs, "replay": record["replay"],
            "elfs": manifest["provenance"][variant]["elfs"]
        }
    return {
        "schema": "zarc.vehicle-presentation/1",
        "mode": "RECORDED_REPLAY", "environment": "SIL",
        "acceptance": "NOT RUN", "conformance": "C0",
        "integrity": "PASS", "manifest_sha256": expected_digest,
        "source_commit": manifest["provenance"]["baseline"]["source_commit"],
        "scenario": "DEMO-LIGHT-001", "variants": variants,
        "impact": manifest["impact"],
        "limitations": manifest["limitations"] + [
            "logical sequence alignment is not synchronized device time",
            "lamp is a visualization of the body command, not physical feedback",
            "digest verification does not authenticate producer or establish independence",
            "presentation is a derivative, not the original evidence envelope"
        ]
    }


def render(data: dict) -> str:
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    # Prevent any JSON content from terminating the script element.
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    source = html.escape(data["source_commit"])
    digest = html.escape(data["manifest_sha256"])
    return PAGE.replace("@@SOURCE@@", source).replace("@@DIGEST@@", digest).replace("@@DATA@@", payload)


def export(bundle: Path, expected_digest: str, output: Path) -> None:
    document = render(presentation(bundle, expected_digest))
    # No accidental replacement of existing evidence or links.
    with output.open("x", encoding="utf-8", newline="\n") as target:
        target.write(document)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>ZARC | Virtual vehicle evidence replay</title>
<style>
:root{color-scheme:dark;--bg:#0d1622;--panel:#172638;--ink:#e7f2ff;--muted:#a9bed3;--line:#344b62;--accent:#77e1d3}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1160px;margin:auto;padding:clamp(16px,4vw,48px)}
h1{font-size:clamp(27px,4vw,44px);line-height:1.13;margin:8px 0}h2{font-size:20px;margin-top:30px}
p{margin:8px 0 16px}.muted{color:var(--muted)}.eyebrow{letter-spacing:.13em;color:var(--accent);font-size:12px;font-weight:700}
.status{border:1px solid var(--line);border-radius:8px;padding:12px;display:flex;flex-wrap:wrap;gap:14px;background:var(--panel)}
.controls{display:flex;align-items:end;gap:16px;flex-wrap:wrap;margin:20px 0}
label{display:grid;gap:6px;color:var(--muted)}select,button{padding:10px 12px;border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:7px;font:inherit}
button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid var(--accent)}
input{accent-color:var(--accent)}.scene{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}
.panel{padding:20px;border:1px solid var(--line);border-radius:12px;background:var(--panel)}
.vehicle{width:100%;height:230px}.lamp{fill:#344b62;transition:fill .2s}.lamp.on{fill:#e2fff9}
.track{height:16px;border-radius:4px;background:#293b4e;overflow:hidden}.fill{height:100%;background:var(--accent);width:0;transition:width .25s}
.metric{font-size:36px;font-weight:700;color:var(--accent)}.nodes{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:10px}
.node{border:1px solid var(--line);border-radius:8px;padding:12px;overflow-wrap:anywhere}.node strong{display:block;color:var(--accent)}
.bus{padding:12px;text-align:center;border-top:3px solid var(--accent);margin:18px 0 8px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:9px;border-bottom:1px solid var(--line)}
code{overflow-wrap:anywhere;font-size:12px}.scroll{overflow:auto}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head>
<body><main><div class="eyebrow">ZARC / VIRTUAL ENGINEERING LAB</div>
<h1>Four-ECU vehicle evidence replay</h1>
<p class="muted">Offline presentation of a supplied, digest-verified development envelope. Not live. Not independently authenticated. No reverse command authority.</p>
<div class="status"><strong>Recorded replay</strong><span>Integrity check: PASS</span><span>SIL · C0</span><span>Product acceptance: NOT RUN</span></div>
<div class="controls"><label>Capture variant<select id="variant"><option value="baseline">Baseline</option><option value="revised">Revised</option></select></label>
<label>Native run<select id="run"><option value="first">A</option><option value="second">B</option></select></label>
<label>Logical sequence <input id="sequence" type="range" min="0" max="2" step="1" value="0"></label>
<button id="play" type="button">Play recorded sequence</button>
<output id="step" aria-live="polite"></output></div>
<section class="scene">
<div class="panel"><svg class="vehicle" viewBox="0 0 240 260" role="img" aria-label="Illustrative overhead vehicle, lamp command only">
<rect x="49" y="12" width="142" height="236" rx="43" fill="#435e76" stroke="#90a8be" stroke-width="2"/>
<rect x="65" y="74" width="110" height="117" rx="23" fill="#102238" stroke="#68849e"/>
<path d="M75 91 L165 91 L174 115 L66 115 Z M66 156 L174 156 L164 176 L76 176 Z" fill="#34546f"/>
<rect x="32" y="48" width="18" height="45" rx="6" fill="#080d15"/><rect x="190" y="48" width="18" height="45" rx="6" fill="#080d15"/>
<rect x="32" y="166" width="18" height="45" rx="6" fill="#080d15"/><rect x="190" y="166" width="18" height="45" rx="6" fill="#080d15"/>
<rect class="lamp" x="65" y="27" width="43" height="15" rx="5"/><rect class="lamp" x="132" y="27" width="43" height="15" rx="5"/>
<text x="120" y="141" fill="#e7f2ff" text-anchor="middle" font-size="17">ZARC</text></svg>
<strong id="lamp-text">Commanded lamp</strong><p class="muted">Illustrative body command, not measured lamp output.</p></div>
<div class="panel"><div class="eyebrow">BODY ECU</div><div class="metric" id="duty">—</div><div class="track"><div class="fill" id="duty-fill"></div></div>
<p id="button-state"></p><h2>Gateway observation</h2><p id="rejection"></p><p class="muted">Each ECU retains its own uptime clock.</p></div></section>
<div class="bus">Isolated CAN FD fixture · sequence alignment only</div><section class="nodes" id="nodes"></section>
<h2>Engineering change comparison</h2><p>Observed pressed-state PWM command in run A. Not energy or cost reduction.</p>
<div class="scene"><div class="panel"><strong>Baseline</strong><div class="metric" id="baseline-duty"></div><div class="track"><div class="fill" id="baseline-fill"></div></div></div>
<div class="panel"><strong>Revised</strong><div class="metric" id="revised-duty"></div><div class="track"><div class="fill" id="revised-fill"></div></div></div></div>
<p id="comparison"></p><p id="images"></p><p id="repeat"></p>
<h2>Recorded observations</h2><div class="scroll"><table><thead><tr><th>ECU</th><th>Sequence</th><th>Local uptime (ms)</th><th>Button</th><th>Command (%)</th></tr></thead><tbody id="history"></tbody></table></div>
<h2>Provenance and limitations</h2><p>Source commit: <code>@@SOURCE@@</code></p><p>Expected manifest SHA-256: <code>@@DIGEST@@</code></p><ul id="limitations"></ul>
<noscript>JavaScript is required for interactive replay. The evidence envelope remains the authoritative source.</noscript>
</main><script type="application/json" id="evidence">@@DATA@@</script>
<script>
"use strict";
const data=JSON.parse(document.getElementById("evidence").textContent), $=id=>document.getElementById(id);
const roles=["sensor","gateway","body","observer"];let timer=null;
function text(id,value){$(id).textContent=value}
function cell(row,value){const td=document.createElement("td");td.textContent=value;row.append(td)}
function render(){
 const variant=$("variant").value, run=$("run").value, i=Number($("sequence").value);
 const selected=data.variants[variant], nodes=selected.runs[run], body=nodes.body.events[i];
 text("step","Step "+(i+1)+" of 3 (logical sequence "+i+")");
 text("duty",body.duty+"%");$("duty-fill").style.width=body.duty+"%";
 text("button-state","Observed button: "+(body.button?"pressed":"released"));
 text("lamp-text","Commanded lamp: "+(body.button?"on":"off"));
 document.querySelectorAll(".lamp").forEach(lamp=>lamp.classList.toggle("on",body.button));
 text("rejection",nodes.gateway.markers.includes("ZARC-VEH REJECT gateway malformed")?"Malformed fixture frame rejected in this capture":"Rejection not recorded");
 $("nodes").replaceChildren();$("history").replaceChildren();
 for(const role of roles){
  const e=nodes[role].events[i], card=document.createElement("div"), heading=document.createElement("strong"), desc=document.createElement("div");
  card.className="node";heading.textContent=role+" ECU";desc.textContent="Local uptime "+e.device_uptime_ms+" ms · sequence "+e.sequence+" · button "+Number(e.button);
  card.append(heading,desc);$("nodes").append(card);
  for(const entry of nodes[role].events){const row=document.createElement("tr");for(const v of [role,entry.sequence,entry.device_uptime_ms,Number(entry.button),entry.duty])cell(row,v);$("history").append(row)}
 }
 text("repeat","Run A/B logical state: "+selected.replay.logical_state+"; exact timing: "+selected.replay.exact_timing);
}
function stop(){if(timer!==null){clearInterval(timer);timer=null}text("play","Play recorded sequence")}
for(const id of ["variant","run","sequence"])$(id).addEventListener("input",()=>{stop();render()});
$("play").addEventListener("click",()=>{if(timer!==null){stop();return}$("sequence").value=0;render();text("play","Pause replay");
 timer=setInterval(()=>{let i=Number($("sequence").value);if(i===2){stop();return}$("sequence").value=i+1;render()},1100)});
for(const variant of ["baseline","revised"]){const d=data.variants[variant].runs.first.body.events[1].duty;text(variant+"-duty",d+"%");$(variant+"-fill").style.width=d+"%"}
const a=data.variants.baseline.runs.first.body.events[1].duty,b=data.variants.revised.runs.first.body.events[1].duty;
text("comparison","Observed difference: "+(b-a)+" percentage points. No physical power or savings claim.");
text("images","Identical ELF hashes across variants: "+(data.impact.unchanged_image_hashes.join(", ")||"none")+". Body image changed; old evidence does not apply to the revised configuration.");
for(const limitation of data.limitations){const li=document.createElement("li");li.textContent=limitation;$("limitations").append(li)}
render();
</script></body></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.bundle, args.expected_digest, args.output)


if __name__ == "__main__":
    main()
