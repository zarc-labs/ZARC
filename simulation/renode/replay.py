"""Replay independently asserted GPIO observations; not raw UART or physical evidence."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import html
import json
from pathlib import Path

EXPECTED = [(0, 0, 0), (1, 1, 1), (2, 0, 0)]


def replay(raw: bytes) -> dict:
    rows = []
    for line in raw.decode("ascii").splitlines():
        fields = line.split("\t")
        if len(fields) != 3 or not all(f.isdecimal() for f in fields):
            raise ValueError("invalid observation row")
        rows.append(tuple(map(int, fields)))
    if rows != EXPECTED:
        raise ValueError("missing, reordered, unexpected or mismatched observation")
    return {
        "schema": "zarc.fixture.gpio-observation/1",
        "environment": "SIL",
        "source": "Robot assertions, not raw UART",
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "acceptance": "NOT RUN",
        "events": [
            {"sequence": seq, "button": bool(button), "green_led": bool(led)}
            for seq, button, led in rows
        ],
    }


def render(record: dict) -> str:
    rows = "".join(
        f"<tr><td>{e['sequence']}</td><td>{int(e['button'])}</td>"
        f"<td>{int(e['green_led'])}</td></tr>" for e in record["events"]
    )
    return (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>ZARC GPIO replay</title><style>"
        "body{font:16px system-ui;max-width:760px;margin:2rem auto;padding:1rem}"
        "table{border-collapse:collapse;width:100%}td,th{padding:.75rem;"
        "border-bottom:1px solid #bbb;text-align:left}code{overflow-wrap:anywhere}"
        "</style><h1>ZARC virtual GPIO replay</h1>"
        "<p>SIL fixture only. Acceptance NOT RUN. Logical sequence, not time.</p>"
        "<table><thead><tr><th>Sequence</th><th>Button</th><th>Green LED</th>"
        "</tr></thead><tbody>" + rows + "</tbody></table><p>Observation SHA-256: "
        "<code>" + html.escape(record["input_sha256"]) + "</code></p></html>"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    record = replay(args.observations.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "gpio-replay.json").write_text(
        json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "gpio-replay.html").write_text(render(record), encoding="utf-8")


if __name__ == "__main__":
    main()
