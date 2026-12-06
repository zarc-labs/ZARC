"""Interactive offline Studio diagnostic view over authorized recorded fixture evidence."""
# SPDX-License-Identifier: MIT
import argparse
import base64
import hashlib
from html import escape
import json
import re
from pathlib import Path

from engineering.local_exchange.serialization import sha256_object
from .diagnostic_console import read_json
from .diagnostic_session import DiagnosticSessions
from .diagnostic_workflow import READS, SCHEMA as WORKFLOW_SCHEMA, run_sequence
from .provider import ROLES

SCHEMA = "zarc.diagnostic-dashboard/1"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def build(api, principal, roles):
    """Export only explicitly selected roles authorized by the existing session API."""
    require(type(roles) in (list, tuple) and 0 < len(roles) <= len(ROLES)
            and all(type(r) is str and r in ROLES for r in roles)
            and len(set(roles)) == len(roles), "invalid role selection")
    results = [run_sequence(api, principal, role,
                           {"schema": WORKFLOW_SCHEMA, "steps": list(READS)})
               for role in ROLES if role in roles]
    record = {"schema": SCHEMA, "mode": "RECORDED_REPLAY", "clock": "LOGICAL_SEQUENCE",
              "roles": results, "native_execution": "NOT RUN", "acceptance": "NOT RUN",
              "conformance": "C0"}
    envelope = {"record": record, "record_sha256": sha256_object(record)}
    project(envelope, envelope["record_sha256"])
    return envelope


def verified(envelope, pin):
    require(type(envelope) is dict and set(envelope) == {"record", "record_sha256"}
            and type(envelope["record"]) is dict and type(pin) is str
            and sha256_object(envelope["record"]) == envelope["record_sha256"] == pin,
            "diagnostic report digest mismatch")
    return envelope["record"]


def project(envelope, expected_sha256):
    """Reconcile every displayed observation with the sealed session export."""
    record = verified(envelope, expected_sha256)
    require(record.get("schema") == SCHEMA and record.get("mode") == "RECORDED_REPLAY"
            and record.get("clock") == "LOGICAL_SEQUENCE" and record.get("acceptance") == "NOT RUN"
            and record.get("native_execution") == "NOT RUN" and record.get("conformance") == "C0",
            "unexpected dashboard scope")
    require(type(record.get("roles")) is list and 0 < len(record["roles"]) <= len(ROLES),
            "invalid dashboard inventory")
    roles, common = {}, None
    for item in record["roles"]:
        workflow = verified(item, item["record_sha256"])
        require(workflow.get("schema") == WORKFLOW_SCHEMA and workflow.get("mode") == "RECORDED_REPLAY"
                and workflow.get("native_execution") == "NOT RUN" and workflow.get("acceptance") == "NOT RUN"
                and workflow.get("conformance") == "C0"
                and workflow.get("sequence") == {"schema": WORKFLOW_SCHEMA, "steps": list(READS)},
                "invalid workflow scope")
        evidence = workflow["evidence"]
        session = verified(evidence, evidence["record_sha256"])
        identity = session["identity"]
        role = identity["source"]
        require(role in ROLES and role not in roles and session.get("mode") == "RECORDED_REPLAY"
                and session.get("acceptance") == "NOT RUN" and session.get("native_execution") == "NOT RUN",
                "invalid session scope")
        scope = {k: identity[k] for k in ("provider", "scenario", "variant", "configuration_sha256")}
        require(common is None or common == scope, "mixed capture configuration")
        common = scope
        outputs = [{"operation": "inventory", "payload": {"role": role, "identity": identity}}]
        outputs += [{"operation": op, "payload": session[op]} for op in READS[1:]]
        require(workflow["outputs"] == outputs, "workflow and session evidence disagree")
        obs = session["observations"]
        require(type(obs) is list and len(obs) == 3 and all(
            o["logical_sequence"] == i and o["source"] == role
            and o["capture_sha256"] == identity["capture_sha256"]
            and o["configuration_sha256"] == identity["configuration_sha256"]
            and o["mode"] == "RECORDED_REPLAY" for i, o in enumerate(obs)), "invalid replay sequence")
        require(session["availability"]["current_health"] == "UNKNOWN"
                and session["availability"]["live_ecu"] == "UNAVAILABLE", "unexpected availability")
        roles[role] = {"identity": identity, "observations": obs, "events": session["events"],
                       "availability": session["availability"], "evidence_sha256": evidence["record_sha256"]}
    return {"scope": common, "roles": roles, "report_sha256": expected_sha256}


def link_scene(envelope, expected_sha256, scene, expected_scene_sha256):
    """Associate authorized observations with the existing glTF metadata contract.

    This is not a geometry validator, source authentication or live twin binding.
    No unselected role observations or geometry are copied into the sidecar.
    """
    data = project(envelope, expected_sha256)
    require(type(scene) is dict and type(expected_scene_sha256) is str
            and sha256_object(scene) == expected_scene_sha256, "scene digest mismatch")
    extra = scene.get("extras", {})
    require(scene.get("asset", {}).get("version") == "2.0"
            and extra.get("schema") == "zarc.vehicle-scene/1"
            and extra.get("scenario") == data["scope"]["scenario"]
            and extra.get("variant") == data["scope"]["variant"]
            and extra.get("run") in ("first", "second")
            and extra.get("environment") == "SIL" and extra.get("mode") == "RECORDED_REPLAY"
            and extra.get("reverse_authority") is False and extra.get("acceptance") == "NOT RUN"
            and extra.get("conformance") == "C0", "scene scope mismatch")
    require(all(type(extra.get(k)) is str and re.fullmatch(pattern, extra[k])
                for k, pattern in (("source_commit", r"[0-9a-f]{40}"),
                                   ("manifest_sha256", r"[0-9a-f]{64}"))), "invalid scene provenance")
    rows = extra.get("observations")
    require(type(rows) is list and len(rows) <= 64 and all(type(r) is dict for r in rows),
            "invalid scene observations")
    matched = []
    for role, item in data["roles"].items():
        for obs in item["observations"]:
            index = obs["logical_sequence"]
            signals = [("Zarc.Bench.Button", obs["button"], "boolean", None)]
            if role == "body":
                signals.append(("Zarc.Bench.PwmDutyCommand", obs["duty_command_percent"], "uint8", "percent"))
            for identifier, value, datatype, unit in signals:
                candidates = [r for r in rows if r.get("role") == role and r.get("sequence") == index
                              and r.get("identifier") == identifier]
                require(len(candidates) == 1, "missing or duplicate scene observation")
                row = candidates[0]
                require(type(row.get("value")) is type(value) and row["value"] == value
                        and row.get("datatype") == datatype and row.get("unit") == unit
                        and row.get("device_uptime_ms") == obs["monotonic_timestamp_ms"]
                        and row.get("capture_sha256") == obs["capture_sha256"]
                        and row.get("clock_domain") == role + ".device-uptime"
                        and row.get("freshness") == "HISTORICAL" and row.get("mode") == "RECORDED_REPLAY"
                        and row.get("reverse_authority") is False and row.get("acceptance") == "NOT RUN"
                        and all(row.get(k) == extra[k] for k in ("source_commit", "manifest_sha256", "variant", "run", "environment")),
                        "scene observation mismatch")
                matched.append({"role": role, "sequence": index, "identifier": identifier})
    record = {"schema": "zarc.diagnostic-scene-link/1", "dashboard_sha256": expected_sha256,
              "scene_canonical_sha256": expected_scene_sha256, "matched": matched,
              "mode": "RECORDED_REPLAY", "clock": "LOGICAL_SEQUENCE", "reverse_authority": False,
              "build_identity_comparison": "UNAVAILABLE", "acceptance": "NOT RUN"}
    return {"record": record, "record_sha256": sha256_object(record)}


SCRIPT = '''"use strict";
const data=JSON.parse(document.getElementById("payload").textContent);
const select=document.getElementById("role"), step=document.getElementById("step");
for(const role of Object.keys(data.roles)){const option=document.createElement("option");option.value=role;option.textContent=role;select.append(option);}
function show(){
 const index=Number(step.value), role=select.value, item=data.roles[role], observation=item.observations[index];
 document.getElementById("index").textContent=String(index);
 document.querySelectorAll("[data-role]").forEach(node=>{const entry=data.roles[node.dataset.role];node.classList.toggle("selected",node.dataset.role===role);node.querySelector("span").textContent=entry?"Recorded step "+index:"Not included";});
 document.getElementById("uptime").textContent=observation.monotonic_timestamp_ms+" ms (local ECU clock)";
 document.getElementById("button").textContent=observation.button?"On":"Off";
 document.getElementById("duty").textContent=role==="body"?observation.duty_command_percent+"% command":"Not applicable";
 document.getElementById("health").textContent=item.availability.current_health;
 document.getElementById("events").textContent=item.events.length?JSON.stringify(item.events,null,2):"No recorded event; current health unknown.";
 document.getElementById("provenance").textContent=JSON.stringify({identity:item.identity,evidence_sha256:item.evidence_sha256},null,2);
}
step.addEventListener("input",show);select.addEventListener("change",show);show();'''


def render(envelope, expected_sha256):
    data = project(envelope, expected_sha256)
    payload = escape(json.dumps(data, sort_keys=True, allow_nan=False))
    script_hash = base64.b64encode(hashlib.sha256(SCRIPT.encode()).digest()).decode()
    nodes = "".join(f'<div class="node" data-role="{role}"><b>{role}</b><span></span></div>' for role in ROLES)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{script_hash}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>ZARC Studio | Diagnostic replay</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f1f5f9;color:#19283b;font:16px/1.5 system-ui,sans-serif}}header{{padding:1.5rem;background:#17283f;color:white}}main{{max-width:66rem;margin:auto;padding:1rem}}section{{background:white;border:1px solid #cbd5e1;border-radius:12px;padding:1rem;margin-bottom:1rem}}.nodes{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;background:#e2e8f0;border-radius:40px;padding:1.5rem;max-width:36rem;margin:1rem auto}}.node{{padding:1rem;background:white;border:2px solid #94a3b8;border-radius:12px;text-align:center}}.node.selected{{border-color:#2563eb}}.node span{{display:block;font-size:.85rem}}label{{display:block;margin:.5rem 0}}input,select{{font:inherit;max-width:100%}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.85rem}}code{{overflow-wrap:anywhere}}dt{{font-weight:600}}dd{{margin:0 0 .75rem}}[hidden]{{display:none}}</style></head>
<body><header><h1>ZARC Studio — Diagnostic replay</h1><p>RECORDED REPLAY · Acceptance NOT RUN · No live connection or control</p></header><main>
<section><h2>Fixture topology and logical replay</h2><p>Illustrative four-role layout; not a 3D or physical vehicle model. ECU clocks are not synchronized.</p><div class="nodes">{nodes}</div>
<label>ECU <select id="role"></select></label><label>Logical sequence <output id="index">0</output> <input id="step" type="range" min="0" max="2" value="0" step="1"></label></section>
<section><h2>Selected observation</h2><dl><dt>Device uptime</dt><dd id="uptime"></dd><dt>Button observation</dt><dd id="button"></dd><dt>Body PWM command</dt><dd id="duty"></dd><dt>Current health</dt><dd id="health"></dd></dl><h3>Historical events (not synchronized to replay step)</h3><pre id="events"></pre></section>
<section><h2>Evidence and provenance</h2><p>Local digest binding, not independent source authentication.</p><p>Report SHA-256: <code>{escape(expected_sha256)}</code></p><pre id="provenance"></pre><p><a href="report.json" download>Export diagnostic evidence JSON</a></p></section>
<pre id="payload" hidden>{payload}</pre><script>{SCRIPT}</script></main></body></html>'''


def write(output, envelope, expected_sha256, scene=None, expected_scene_sha256=None):
    require((scene is None) == (expected_scene_sha256 is None), "scene and pin must be paired")
    html = render(envelope, expected_sha256)
    link = None if scene is None else link_scene(envelope, expected_sha256, scene, expected_scene_sha256)
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = [("index.html", html), ("report.json", json.dumps(envelope, indent=2, sort_keys=True) + "\n")]
    if link is not None:
        files.append(("scene-link.json", json.dumps(link, indent=2, sort_keys=True) + "\n"))
    for name, value in files:
        with (output / name).open("x", encoding="utf-8") as file:
            file.write(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("capture", "topology", "coverage", "pins", "local-policy", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--variant", choices=("baseline", "revised"), required=True)
    parser.add_argument("--scene", type=Path)
    parser.add_argument("--scene-sha256")
    parser.add_argument("--principal", required=True)
    parser.add_argument("--roles", nargs="+", choices=ROLES, required=True)
    args = parser.parse_args()
    policy = read_json(args.local_policy)
    require(type(policy) is dict and set(policy) == {"grants", "max_sessions", "idle_ms", "lifetime_ms"},
            "invalid local policy")
    api = DiagnosticSessions(read_json(args.topology), read_json(args.coverage), args.capture,
                             args.variant, read_json(args.pins), **policy)
    envelope = build(api, args.principal, args.roles)
    write(args.out, envelope, envelope["record_sha256"],
          None if args.scene is None else read_json(args.scene), args.scene_sha256)


if __name__ == "__main__":
    main()
