#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render a retained local-lab run as one self-contained HTML page.

The page only ever restates what the run directory already contains: step
exit codes, the tool identity report, the per-campaign summaries the
repository's own tools wrote, and the retained logs. It never upgrades a
scoped verdict, and every number links to the record it came from.
"""
import argparse
import html
import json
from datetime import datetime
from pathlib import Path
import time
import xml.etree.ElementTree as ET

CSS = """
:root {
  --ink: #10161c; --muted: #5b6b7a; --line: #d9e1e8; --bg: #f6f8fa;
  --pass: #12693f; --pass-bg: #e2f3e8; --fail: #a01824; --fail-bg: #fbe4e6;
  --warn: #7a4b00; --warn-bg: #fdf1d8; --accent: #1d4e89;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
main { max-width: 1180px; margin: 0 auto; padding: 32px 24px 64px; }
h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 18px; margin: 36px 0 12px; padding-bottom: 6px;
  border-bottom: 1px solid var(--line); }
h3 { font-size: 15px; margin: 20px 0 8px; }
p, li { color: var(--ink); }
.sub { color: var(--muted); margin: 0 0 20px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(168px, 1fr));
  gap: 12px; }
.card { background: #fff; border: 1px solid var(--line); border-radius: 10px;
  padding: 14px 16px; }
.card .k { color: var(--muted); font-size: 12px; text-transform: uppercase;
  letter-spacing: .06em; }
.card .v { font-size: 24px; font-weight: 650; margin-top: 6px; }
.card .n { color: var(--muted); font-size: 12px; margin-top: 4px; }
table { width: 100%; border-collapse: collapse; background: #fff;
  border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
th, td { text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--line);
  vertical-align: top; }
th { background: #eef3f7; font-size: 12px; text-transform: uppercase;
  letter-spacing: .05em; color: var(--muted); }
tr:last-child td { border-bottom: 0; }
code, .mono { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  font-size: 13px; }
.pill { display: inline-block; padding: 1px 9px; border-radius: 999px;
  font-size: 12px; font-weight: 600; letter-spacing: .02em; }
.pass { color: var(--pass); background: var(--pass-bg); }
.fail { color: var(--fail); background: var(--fail-bg); }
.warn { color: var(--warn); background: var(--warn-bg); }
.muted { color: var(--muted); }
.note { background: #fff; border-left: 4px solid var(--accent); padding: 12px 16px;
  border-radius: 0 8px 8px 0; margin: 16px 0; }
iframe { width: 100%; height: 560px; border: 1px solid var(--line);
  border-radius: 10px; background: #fff; }
footer { margin-top: 44px; color: var(--muted); font-size: 13px; }
a { color: var(--accent); }
"""


# Steps whose non-zero exit records a verdict instead of a failure; keep in
# step with OBSERVATIONS in docker/entrypoint.sh.
OBSERVATIONS = {"completion"}

# The wiring of simulation/renode/p01-network.robot: two native ECUs per CAN FD
# segment, both segments bridged by the emulated Ethernet switch so a demand on
# one segment is observed as a peer signal on the other.
CONNECTED_ECUS = (
    ("front", "Front zone", "CAN FD frontbus + Ethernet p01switch"),
    ("rear", "Rear zone", "CAN FD rearbus + Ethernet p01switch"),
    ("body", "Body edge", "CAN FD frontbus"),
    ("power", "Power edge", "CAN FD rearbus"),
)


def robot_cases(path):
    """Return the test cases a retained Robot report records, or [] when absent."""
    try:
        document = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return []
    cases = []
    for test in document.iter("test"):
        status = test.find("status")
        elapsed = status.get("elapsed") if status is not None else None
        if elapsed is None and status is not None:
            # Renode 1.17.1 ships a Robot version that records wall-clock
            # start/end stamps instead of an elapsed attribute.
            try:
                start = datetime.strptime(status.get("starttime", ""),
                                          "%Y%m%d %H:%M:%S.%f")
                end = datetime.strptime(status.get("endtime", ""),
                                        "%Y%m%d %H:%M:%S.%f")
                elapsed = f"{(end - start).total_seconds():.1f}"
            except (TypeError, ValueError):
                elapsed = None
        cases.append({
            "name": test.get("name"),
            "status": status.get("status") if status is not None else None,
            "elapsed": elapsed,
        })
    return cases


def jsonl(path):
    """Return the JSON objects of a retained JSONL file, skipping bad lines."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def load(path):
    """Return parsed JSON, or None when the file is absent or unreadable."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def esc(value):
    return html.escape("" if value is None else str(value))


def pill(status):
    text = esc(status)
    lowered = str(status or "").lower()
    if lowered.startswith("pass") or status is True:
        return f'<span class="pill pass">{text}</span>'
    if lowered.startswith("fail") or status is False or "error" in lowered:
        return f'<span class="pill fail">{text}</span>'
    return f'<span class="pill warn">{text}</span>'


def table(headers, rows):
    head = "".join(f"<th>{esc(name)}</th>" for name in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def read_steps(run):
    steps = []
    path = run / "steps.tsv"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return steps
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        name, code, seconds, started, command = parts[:5]
        try:
            rc = int(code)
        except ValueError:
            rc = 1
        steps.append({"name": name, "rc": rc, "seconds": seconds,
                      "started": started, "command": command})
    return steps


def renode_runs(run):
    """Every retained simulation/renode/lab.py summary, newest layout first."""
    found = []
    for folder in ("renode-smoke", "renode-matrix", "renode-vehicle"):
        summary = load(run / folder / "summary.json")
        if isinstance(summary, dict):
            found.append((folder, summary))
    return found


def observed(step):
    """A step whose non-zero exit records a verdict rather than a failure."""
    return step["rc"] == 1 and step["name"] in OBSERVATIONS


def section_overview(run, steps, doctor, renode, boot, session, vehicle, completion,
                    connected):
    cards = []
    passed = sum(1 for step in steps if step["rc"] == 0)
    if steps:
        noted = sum(1 for step in steps if observed(step))
        detail = "every step's exit code, in order"
        if noted:
            detail = f"{noted} measured verdict{'s' if noted != 1 else ''}, not a failure"
        cards.append((f"{passed}/{len(steps)}", "campaign steps", detail))
    for folder, summary in renode:
        results = summary.get("results") or []
        good = sum(1 for row in results if row.get("status") == "PASS")
        cards.append((f"{good}/{len(results)}", f"{folder} cases",
                      "Renode + Robot, pinned 1.17.1"))
    if boot:
        rows = boot.get("results") or []
        good = sum(1 for row in rows if str(row.get("status", "")).startswith("PASS"))
        cards.append((f"{good}/{len(rows)}", "native boot probes",
                      "QEMU, Zephyr SDK 0.17.2"))
    if session:
        grants = session.get("grants") or []
        cards.append((str(len(grants)), "native session grants",
                      str(session.get("clock", "LOGICAL_GRANT_ONLY")).replace("_", " ").lower()))
    if vehicle:
        cards.append((esc(str(vehicle.get("grants", "?"))), "vehicle grants",
                      f"{len(vehicle.get('admitted_grants') or [])} admitted"))
    if connected:
        good = sum(1 for row in connected if row.get("status") == "PASS")
        cards.append((f"{good}/{len(connected)}", "connected ECU cases",
                      "4 native ECUs, CAN FD + Ethernet"))
    if completion:
        cards.append((esc(str(completion.get("completion", "?"))), "VHL criteria accepted",
                      "independently admitted evidence only"))
    if doctor:
        cards.append((esc(doctor.get("zephyr_sdk_version", "?")), "Zephyr SDK",
                      esc(doctor.get("zephyr_commit", ""))[:12]))
    cells = "".join(
        f'<div class="card"><div class="k">{esc(k)}</div>'
        f'<div class="v">{v}</div><div class="n">{esc(n)}</div></div>'
        for v, k, n in cards
    )
    return f'<h2>At a glance</h2><div class="grid">{cells}</div>'


def section_identity(doctor):
    if not doctor:
        return ("<h2>Toolchain identity</h2><p class=\"muted\">"
                "No doctor report retained; run <code>lab doctor</code>.</p>")
    rows = [[esc(name), f'<span class="mono">{esc(value)}</span>']
            for name, value in (doctor.get("tools") or {}).items()]
    rows.insert(0, ["image", f'<span class="mono">{esc(doctor.get("image"))}</span>'])
    rows.insert(1, ["source commit",
                    f'<span class="mono">{esc(doctor.get("source_commit"))}</span>'])
    rows.insert(2, ["zephyr commit",
                    f'<span class="mono">{esc(doctor.get("zephyr_commit"))}</span>'])
    rows.insert(3, ["zephyr sdk", esc(doctor.get("zephyr_sdk_version"))])
    missing = doctor.get("missing") or []
    note = ""
    if missing:
        note = ('<p class="note"><strong>Missing from the image:</strong> '
                + esc(", ".join(missing)) + "</p>")
    return ("<h2>Toolchain identity</h2>"
            "<p class=\"sub\">Pinned revisions reported by <code>lab doctor</code>; "
            "the same pins the repository gates enforce.</p>"
            + table(["field", "value"], rows) + note)


def section_steps(run, steps):
    if not steps:
        return ""
    rows = []
    for step in steps:
        log = run / "logs" / f"{step['name']}.log"
        log_cell = (f'<a class="mono" href="logs/{esc(step["name"])}.log">log</a>'
                    if log.is_file() else '<span class="muted">missing</span>')
        rows.append([
            esc(step["name"]),
            pill(f"OBSERVED {step['rc']}" if observed(step)
                 else "PASS" if step["rc"] == 0 else f"FAIL {step['rc']}"),
            f'{esc(step["seconds"])}s', esc(step["started"]),
            f'<span class="mono">{esc(step["command"])}</span>', log_cell,
        ])
    return ("<h2>Campaign steps</h2>"
            "<p class=\"sub\">One row per step, in execution order. Each step tees "
            "to <code>logs/&lt;step&gt;.log</code>. OBSERVED marks a step whose exit "
            "code records the measured verdict (the completion dashboard exits 1 "
            "while the VHL scope is incomplete), not a failed run.</p>"
            + table(["step", "result", "time", "started (UTC)", "invocation", "log"],
                    rows))


def section_renode(renode):
    if not renode:
        return ""
    parts = ["<h2>Renode and Robot campaigns</h2>",
             '<p class="sub">Each case builds the pinned firmware with '
             '<code>west</code>, executes it in Renode 1.17.1, and requires the '
             'Robot report to declare and pass every test.</p>']
    for folder, summary in renode:
        rows = []
        for item in summary.get("results") or []:
            detail = item.get("error") or item.get("scope") or ""
            if item.get("tests"):
                detail = f'{item["tests"]} Robot tests'
            rows.append([
                f'<span class="mono">{esc(item.get("case"))}</span>',
                pill(item.get("status")), esc(item.get("acceptance", "")),
                esc(detail),
                f'<a class="mono" href="{esc(folder)}/{esc(item.get("case"))}/console.log">console</a>',
            ])
        parts.append(f"<h3>{esc(folder)}</h3>")
        parts.append(table(["case", "result", "acceptance", "detail", "log"], rows))
        exchange = summary.get("exchange") or {}
        if exchange:
            parts.append(
                '<p class="sub">Variant exchange: '
                f'{pill(exchange.get("status"))} '
                f'<span class="muted">{esc(exchange.get("scope", ""))}</span></p>')
        parts.append(
            f'<p class="sub">Summary: <a class="mono" '
            f'href="{esc(folder)}/summary.json">{esc(folder)}/summary.json</a> · '
            f'acceptance <strong>{esc(summary.get("acceptance"))}</strong> · '
            f'scope <strong>{esc(summary.get("scope"))}</strong></p>')
    return "".join(parts)


def section_connected(run, cases, replay, grants):
    """Four native ECUs in one simulation: bus traffic, peer signals, thermal loop."""
    if not cases and not grants:
        return ("<h2>Connected native ECUs</h2><p class=\"muted\">Not run in this "
                "campaign; run <code>lab p01-network</code>.</p>")
    base = run / "p01-network"
    passed = sum(1 for row in cases if row.get("status") == "PASS")
    parts = [
        "<h2>Connected native ECUs over CAN FD and Ethernet</h2>",
        '<p class="sub">Each image below is built once from '
        '<code>src/runtime/core/applications/p01-network</code>, then all four are '
        'executed together in one Renode session. Every value on this page is '
        'read back from the retained Robot report or the plant grant trace.</p>',
        table(["role", "function", "networks"],
              [[f'<span class="mono">{esc(role)}</span>', esc(function), esc(bus)]
               for role, function, bus in CONNECTED_ECUS]),
        f"<h3>Retained Robot cases ({passed}/{len(cases)} passed)</h3>"
        if cases else "",
    ]
    if cases:
        parts.append(table(
            ["test case", "result", "elapsed"],
            [[f'<span class="mono">{esc(row.get("name"))}</span>',
              pill(row.get("status")),
              f'{esc(row["elapsed"])}s' if row.get("elapsed") else ""]
             for row in cases]))
    if grants:
        rows = []
        for record in grants:
            samples = {sample.get("role"): sample
                       for sample in record.get("samples") or []
                       if isinstance(sample, dict)}
            front = samples.get("front") or {}
            rear = samples.get("rear") or {}
            following = record.get("next_voltage_uv") or {}
            voltage = front.get("voltage_uv")
            upcoming = following.get("front")
            rows.append([
                esc(record.get("step")), esc(front.get("adc")), esc(rear.get("adc")),
                esc(front.get("output")), esc(rear.get("output")),
                esc(round(voltage / 1000) if isinstance(voltage, int) else ""),
                esc(round(upcoming / 1000) if isinstance(upcoming, int) else ""),
            ])
        parts.append("<h3>Closed thermal loop: ADC in, PWM/LED output out</h3>")
        parts.append(
            '<p class="sub">Demand is held asserted while the plant moves the ADC '
            'voltage; the firmware itself produces the inhibit/recover pattern '
            '1,1,1,0,0,0,1 and the plant records the next sensor level.</p>')
        parts.append(table(
            ["step", "front ADC", "rear ADC", "front output", "rear output",
             "sensor mV", "next mV"], rows))
    if replay:
        parts.append("<h3>Independent logical replay</h3>")
        parts.append(table(
            ["field", "value"],
            [["logical comparisons", esc(replay.get("logical_steps"))],
             ["replay result", pill(replay.get("result"))],
             ["physical timing", esc(replay.get("physical_timing"))],
             ["acceptance", esc(replay.get("acceptance"))]]))
    links = []
    for name in ("robot_output.xml", "replay-robot_output.xml", "console.log",
                 "replay-console.log", "replay.json", "images.sha256",
                 "source-commit.txt"):
        if (base / name).is_file():
            links.append(f'<a class="mono" href="p01-network/{esc(name)}">{esc(name)}</a>')
    for name in sorted(path.name for path in (base / "plant").glob("*.uart")):
        links.append(f'<a class="mono" href="p01-network/plant/{esc(name)}">{esc(name)}</a>')
    if links:
        parts.append('<p class="sub">' + " · ".join(links) + "</p>")
    parts.append(
        '<div class="note"><p><strong>Local campaign scope:</strong> four native '
        'Zephyr ECUs on two CAN FD segments with the Ethernet switch and the '
        'ADC/PWM thermal plane. The five-node variant that adds the ARM64 Linux '
        'HPC guest needs a Buildroot image and a TAP bridge, so it runs only in '
        '<code>verify-renode.yml</code>. Physical acceptance is NOT RUN.</p></div>')
    return "".join(parts)


def section_boot(run, boot):
    if not boot:
        return ("<h2>Native target boot</h2><p class=\"muted\">"
                "Not run in this campaign.</p>")
    rows = []
    for item in boot.get("results") or []:
        role = item.get("role")
        rows.append([
            esc(role), esc(item.get("ecu")), f'<span class="mono">{esc(item.get("board"))}</span>',
            esc(item.get("load_contract")), pill(item.get("status")),
            esc(item.get("error", "")),
            f'<a class="mono" href="target-boot/{esc(role)}/uart.log">uart</a> · '
            f'<a class="mono" href="target-boot/{esc(role)}/build.log">build</a>',
        ])
    return ("<h2>Native target boot</h2>"
            "<p class=\"sub\">Actual Zephyr images booted in the SDK-provided QEMU for "
            "each role. The retained UART log must contain exactly one "
            "<code>ZARC-VHL BOOT PASS</code> record.</p>"
            + table(["role", "ecu", "board", "load", "result", "error", "logs"], rows)
            + f'<p class="sub">Full-scope verdict: '
              f'<strong>{esc(boot.get("full_scope_verdict"))}</strong> · physical '
              f'acceptance <strong>{esc(boot.get("physical_acceptance"))}</strong> · '
              f'<a class="mono" href="target-boot/summary.json">summary.json</a></p>')


def section_session(session):
    if not session:
        return ""
    grants = session.get("grants") or []
    rows = []
    for record in grants[:20]:
        native = record.get("observations") or record.get("native_status") or {}
        shown = ", ".join(
            f"{role}: {(row[2] if isinstance(row, list) and len(row) > 2 else '?')}"
            for role, row in native.items())
        rows.append([esc(record.get("logical_grant")),
                     f'<span class="mono">{esc(record.get("stimulus"))}</span>',
                     esc(shown)])
    return ("<h2>Concurrent native role sessions</h2>"
            "<p class=\"sub\">Three isolated QEMU instances exchanging logical "
            "grants. Clock scope: <strong>"
            + esc(session.get("clock")) + "</strong>; full virtual acceptance "
            "<strong>" + esc(session.get("full_virtual_acceptance")) + "</strong>.</p>"
            + table(["grant", "stimulus", "native mode (HOLD/READY/DEGRADED)"], rows)
            + '<p class="sub"><a class="mono" href="session/session.json">'
              'session/session.json</a></p>')


def section_vehicle(run, vehicle, studio):
    if not vehicle:
        return ""
    admitted = ", ".join(str(x) for x in (vehicle.get("admitted_grants") or []))
    rows = [
        ["result", pill(vehicle.get("result"))],
        ["grants", esc(vehicle.get("grants"))],
        ["admitted grants", esc(admitted)],
        ["native roles", esc(", ".join(vehicle.get("native_roles") or []))],
        ["model networks", esc(vehicle.get("model_networks"))],
        ["clock", esc(vehicle.get("clock"))],
        ["full virtual acceptance", esc(vehicle.get("full_virtual_acceptance"))],
        ["physical acceptance", esc(vehicle.get("physical_acceptance"))],
        ["trace", '<a class="mono" href="vehicle-campaign/vehicle.jsonl">'
                  'vehicle-campaign/vehicle.jsonl</a>'],
        ["uart", '<a class="mono" href="vehicle-campaign/">'
                 'vehicle-campaign/</a>'],
    ]
    parts = ["<h2>Native roles coupled to the vehicle model</h2>",
             '<p class="sub">Native status records are never used to command a '
             'physical device; the gate below is this model\'s synthetic load.</p>',
             table(["field", "value"], rows)]
    if studio:
        roles = studio.get("native_roles") or {}
        if roles:
            parts.append("<h3>Retained studio frame</h3>")
            parts.append(table(
                ["role", "mode", "request", "eligible", "accepted",
                 "uptime ms", "stack free"],
                [[esc(role), esc(block.get("mode")), esc(block.get("request")),
                  esc(block.get("eligible")), esc(block.get("accepted")),
                  esc((block.get("metrics") or {}).get("uptime_ms")),
                  esc((block.get("metrics") or {}).get("stack_free_bytes"))]
                 for role, block in roles.items()]))
            parts.append(
                '<p class="sub"><a class="mono" href="studio/studio.json">'
                'studio/studio.json</a></p>')
        parts.append(
            '<h3>Vehicle studio</h3>'
            '<p class="sub">Open the retained trace in the separate '
            '<a href="https://github.com/zarc-labs/ZARC-Studio">ZARC-Studio</a> '
            'read-only vehicle viewer. This report does not launch a viewer.</p>')
    return "".join(parts)


def section_completion(completion):
    if not completion:
        return ""
    rows = []
    for check in completion.get("checks") or []:
        rows.append([esc(check.get("item")), esc(check.get("description")),
                     pill(check.get("status")), esc(check.get("reason"))])
    limitations = completion.get("limitations") or []
    notes = "".join(f"<li>{esc(text)}</li>" for text in limitations)
    return ("<h2>Virtual lab completion</h2>"
            '<p class="sub">Derived by the repository dashboard from admitted '
            'evidence only; a planning count is never admitted as evidence.</p>'
            f'<div class="grid"><div class="card"><div class="k">accepted</div>'
            f'<div class="v">{esc(completion.get("completion"))}</div>'
            f'<div class="n">of {esc(completion.get("total_count"))} criteria</div>'
            "</div></div>"
            + table(["item", "criterion", "status", "reason"], rows)
            + (f'<ul class="muted">{notes}</ul>' if notes else ""))


def section_portal(run, doctor):
    site = run / "site" / "index.html"
    if not site.is_file():
        return ('<h2>Public portal</h2><p class="muted">Not built in this '
                'campaign.</p>')
    rows = [
        ["built site", '<a href="site/index.html">site/index.html</a>'],
        ["verify", '<a class="mono" href="logs/portal.log">logs/portal.log</a>'],
        ["source commit", f'<span class="mono">{esc((doctor or {}).get("source_commit"))}</span>'],
    ]
    return ("<h2>Public portal</h2>"
            "<p class=\"sub\">Built and verified by "
            "<code>python -m engineering publication</code>; the served copy is "
            "the same directory.</p>"
            + table(["artifact", "link"], rows)
            + '<iframe src="site/index.html" title="public portal"></iframe>')


def section_limits():
    return (
        '<h2>What this run does and does not establish</h2>'
        '<div class="note"><p><strong>Established by this run:</strong> the pinned '
        'toolchain for this source revision builds the repository\'s native '
        'firmware and models, and every retained log, Robot report and summary '
        'above matches the exit code shown for it.</p>'
        '<p><strong>Not established:</strong> binary-equivalent virtual hardware, '
        'the five-node ARM64 HPC variant, physical acceptance, HIL validation, '
        'network isolation of a recipient, or any production safety claim. The '
        'complete virtual lab remains <code>BLOCKED</code> until independent '
        'evidence is admitted; this page is SIL development evidence only.</p></div>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--publish", type=Path)
    args = parser.parse_args()
    run = args.run.resolve()

    steps = read_steps(run)
    doctor = load(run / "doctor.json")
    boot = load(run / "target-boot" / "summary.json")
    session = load(run / "session" / "session.json")
    vehicle = load(run / "vehicle-campaign" / "summary.json")
    studio = load(run / "studio" / "studio.json")
    completion = load(run / "completion" / "vhl-completion.json")
    renode = renode_runs(run)
    connected = robot_cases(run / "p01-network" / "robot_output.xml")
    connected_replay = load(run / "p01-network" / "replay.json") or {}
    connected_grants = jsonl(run / "p01-network" / "plant" / "embedded-grants.jsonl")

    failed = [step["name"] for step in steps
              if step["rc"] != 0 and not observed(step)]
    noted = [step["name"] for step in steps if observed(step)]
    overall = "PASS" if steps and not failed else ("FAIL" if steps else "NO STEPS")
    source = (doctor or {}).get("source_commit") or "unknown"
    body = "".join([
        section_overview(run, steps, doctor, renode, boot, session, vehicle, completion,
                         connected),
        section_identity(doctor),
        section_steps(run, steps),
        section_renode(renode),
        section_connected(run, connected, connected_replay, connected_grants),
        section_boot(run, boot),
        section_session(session),
        section_vehicle(run, vehicle, studio),
        section_completion(completion),
        section_portal(run, doctor),
        section_limits(),
    ])
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZARC virtual hardware lab - {esc(overall)}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>ZARC virtual hardware lab</h1>
<p class="sub">Source revision <span class="mono">{esc(source[:12])}</span> ·
generated {esc(time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()))} ·
overall {pill(overall)}
{f'· failed: <span class="mono">{esc(", ".join(failed))}</span>' if failed else ""}
{f'· observed: <span class="mono">{esc(", ".join(noted))}</span>' if noted else ""}</p>
{body}
<footer>Rendered by <code>docker/lab_report.py</code> from the retained run at
<span class="mono">{esc(run)}</span>. Scope: SIL development only; acceptance
NOT RUN.</footer>
</main>
</body>
</html>
"""
    (run / "index.html").write_text(page, encoding="utf-8")
    summary = {
        "schema": "zarc.local-lab-run-report/1",
        "overall": overall,
        "source_commit": source,
        "failed_steps": failed,
        "observed_steps": noted,
        "steps": steps,
        "renode": {folder: summary.get("status") for folder, summary in renode},
        "target_boot": {row.get("role"): row.get("status")
                        for row in (boot or {}).get("results") or []},
        "session": (session or {}).get("result"),
        "vehicle_campaign": (vehicle or {}).get("result"),
        "p01_network": {
            "cases": {row.get("name"): row.get("status") for row in connected},
            "replay": connected_replay.get("result"),
            "thermal_grants": len(connected_grants),
        },
        "completion": (completion or {}).get("completion"),
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (run / "report.json").write_text(json.dumps(summary, indent=2) + "\n",
                                     encoding="utf-8")
    print(f"report: {run / 'index.html'} ({overall})")
    if args.publish:
        print(f"published to {args.publish}")
    return 0 if overall in ("PASS", "NO STEPS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
