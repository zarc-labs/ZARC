"""Local VDC platform dashboard combining scoped engineering observations."""
import argparse
import hashlib
from html import escape
import json
from pathlib import Path
from .interoperability import Binding, FieldMapping, FixtureAdapter
from .mobility_formats import inspect_charging_status, inspect_position
from .oci_layout import read_local
from .platform_report import build_report
from .update_review import VirtualUpdate
from .virtual_mobility import ChargingFixture, evaluate_model, mobility_observation


def build_dashboard(oci_root, inventory_path, status_raw, position_sentence):
    formats = build_report(oci_root, inventory_path)
    status = inspect_charging_status(status_raw)
    position = inspect_position(position_sentence)
    adapter = FixtureAdapter(Binding("SOAFEE", "local-1", "fixture", "observer",
                                     (FieldMapping("speed", "Vehicle.Speed", "km/h"),)))
    adapter.connect(version="local-1", configuration="fixture", authority="observer")
    mapping = adapter.import_observation({"speed": {"value": 20, "unit": "km/h", "quality": "valid"}},
                                         authority="observer", timestamp_ns=1)
    payload = b"virtual fixture only"
    digest = hashlib.sha256(payload).hexdigest()
    update = VirtualUpdate("virtual", 1)
    integrity = update.stage(payload, {"sha256": digest, "target": "virtual", "revision": 2}, digest)
    update.trial()
    rollback = update.finish(False)
    charge = ChargingFixture(1000, 100, 100)
    charge.connect()
    charge.start()
    energy = charge.step(50, 2)
    proximity = mobility_observation({"time_ms": 1, "latitude_e7": None, "longitude_e7": None,
                                      "accuracy_mm": None, "medium": "BLE", "available": False})
    inference = evaluate_model({"version": "fixture-1", "weights": [2], "bias": 1},
                               [{"input": [2], "expected": 5}])
    return {"scope": "local inputs and explicitly synthetic scenarios", "acceptance": "NOT RUN",
            "work_packages": {
                "WP40": {"name": "Platform integration", "results": [mapping, formats["oci"]]},
                "WP41": {"name": "Integrity and identity", "results": [integrity],
                         "tls_in_dashboard": "NOT RUN; separate local TLS regression tests"},
                "WP42": {"name": "Update lifecycle", "results": [rollback]},
                "WP43": {"name": "Supply chain", "results": [formats["inventory"]]},
                "WP44": {"name": "Charging", "results": [status, energy]},
                "WP45": {"name": "Short-range observations", "results": [proximity]},
                "WP46": {"name": "Positioning", "results": [position]},
                "WP47": {"name": "Model evaluation", "results": [inference]},
            }, "native_ecosystem_interoperability": "NOT RUN", "independent_acceptance": "NOT RUN"}


def render_dashboard(report):
    sections = []
    for key, package in report["work_packages"].items():
        heading = escape(key + " - " + package["name"])
        contents = escape(json.dumps(package, indent=2, sort_keys=True, ensure_ascii=True))
        sections.append('<details><summary>' + heading + '</summary><pre>' + contents + '</pre></details>')
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>VDC platform interoperability</title><style>'
            'body{font:16px system-ui;max-width:70rem;margin:2rem auto;padding:1rem;background:#fff;color:#222}'
            'details{border:1px solid #ccc;padding:1rem;margin:.75rem 0;border-radius:6px}'
            'summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere}'
            '</style><h1>VDC platform interoperability</h1>'
            '<p>Local format inspection and synthetic scenarios. Native interoperability and acceptance: NOT RUN.</p>'
            + ''.join(sections) + '</html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("oci", "inventory", "charging", "position", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    raw_status = read_local(args.charging.parent, args.charging.name)
    raw_position = read_local(args.position.parent, args.position.name).decode("ascii")
    report = build_dashboard(args.oci, args.inventory, raw_status, raw_position)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "platform-dashboard.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    with (args.output / "platform-dashboard.html").open("x", encoding="utf-8") as stream:
        stream.write(render_dashboard(report))


if __name__ == "__main__":
    main()
