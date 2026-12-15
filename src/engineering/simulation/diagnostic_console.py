"""Offline diagnostic console: synthetic campaign or scoped recorded fixture only."""
# SPDX-License-Identifier: Apache-2.0
import argparse
from html import escape
import json
from pathlib import Path

from .diagnostic_events import EventManager, EventPolicy


def synthetic_report():
    code = "FIXTURE_LIGHT"
    manager = EventManager([EventPolicy(code, 2, 2, 2, 10)],
                           {"lamp_indicator": [code], "independent": []})
    states = [manager.observe(0)]
    for now, failed in enumerate((True, True, False, False, False), 1):
        manager.sample(code, failed=failed, now=now, measurement=7)
        states.append(manager.observe(now))
    return {"schema": "zarc.diagnostic-console/1", "mode": "SYNTHETIC_HOST",
            "states": states, "snapshot": manager.snapshot(5),
            "native_execution": "NOT RUN", "acceptance": "NOT RUN"}


def recorded_report(api, principal, role):
    """The caller supplies an already configured local diagnostic session API."""
    token = api.open(principal, role)
    try:
        queries = {op: api.request(principal, token, op)["payload"]
                   for op in ("catalog", "inventory", "observations", "events", "availability")}
        evidence = api.request(principal, token, "export")
    finally:
        api.close(principal, token)
    return {"schema": "zarc.diagnostic-console/1", "mode": "RECORDED_REPLAY",
            "queries": queries, "evidence": evidence,
            "native_execution": "NOT RUN", "acceptance": "NOT RUN"}


def render(report):
    if report.get("schema") != "zarc.diagnostic-console/1" or report.get("mode") not in (
            "SYNTHETIC_HOST", "RECORDED_REPLAY") or report.get("acceptance") != "NOT RUN":
        raise ValueError("unsupported console report")
    data = escape(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>ZARC local diagnostic console</title><style>body{font:16px system-ui;max-width:70rem;'
            'margin:2rem auto;padding:0 1rem;color:#17233a;background:#f4f6fa}pre{background:white;'
            'padding:1rem;overflow:auto;border:1px solid #ccd3de}h1{font-size:1.6rem}</style>'
            '<h1>ZARC local diagnostic console</h1><p>' + escape(report["mode"]) +
            ' · Acceptance NOT RUN · No live connection or vehicle control.</p>'
            '<p>Recorded or synthetic evidence only. Not a current vehicle health verdict.</p>'
            '<details open><summary>Diagnostic report</summary><pre>' + data + '</pre></details></html>')


def write_report(output, report):
    output = Path(output)
    html = render(report)
    data = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, content in (("index.html", html), ("report.json", data)):
        with (output / name).open("x", encoding="utf-8") as file:
            file.write(content)


def read_json(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("invalid or oversized JSON input")
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("synthetic", "recorded"), default="synthetic")
    for name in ("capture", "topology", "coverage", "pins", "local-policy"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--variant", choices=("baseline", "revised"))
    parser.add_argument("--principal")
    parser.add_argument("--role", choices=("sensor", "gateway", "body", "observer"))
    args = parser.parse_args()
    if args.mode == "synthetic":
        if any((args.capture, args.topology, args.coverage, args.pins, args.local_policy,
                args.variant, args.principal, args.role)):
            parser.error("recorded arguments are not permitted in synthetic mode")
        report = synthetic_report()
    else:
        if not all((args.capture, args.topology, args.coverage, args.pins, args.local_policy,
                    args.variant, args.principal, args.role)):
            parser.error("recorded mode requires all capture and trusted local policy arguments")
        from .diagnostic_session import DiagnosticSessions
        policy = read_json(args.local_policy)
        if type(policy) is not dict or set(policy) != {"grants", "max_sessions", "idle_ms", "lifetime_ms"}:
            parser.error("invalid trusted local policy shape")
        api = DiagnosticSessions(read_json(args.topology), read_json(args.coverage), args.capture,
                                 args.variant, read_json(args.pins), **policy)
        report = recorded_report(api, args.principal, args.role)
    write_report(args.out, report)


if __name__ == "__main__":
    main()
