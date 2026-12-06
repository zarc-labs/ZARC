"""Standalone local VDC report for selected platform exchange formats."""
import argparse
from html import escape
import json
from pathlib import Path
from .oci_layout import inspect_layout, read_local
from .platform_inventory import inspect_inventory


def build_report(oci_root, inventory_path):
    inventory_path = Path(inventory_path)
    return {"scope": "virtual read-only inspection", "oci": inspect_layout(oci_root),
            "inventory": inspect_inventory(read_local(inventory_path.parent, inventory_path.name)),
            "native_platform_interoperability": "NOT RUN", "acceptance": "NOT RUN"}


def render_report(report):
    body = escape(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True))
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>VDC platform interoperability</title><style>'
            'body{font:16px system-ui;max-width:70rem;margin:2rem auto;padding:1rem}'
            'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eee;padding:1rem}'
            '</style><h1>VDC platform interoperability</h1>'
            '<p>Local read-only inspection. Native interoperability and acceptance: NOT RUN.</p>'
            '<pre>' + body + '</pre></html>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oci", required=True, type=Path)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = build_report(args.oci, args.inventory)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "platform-report.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    with (args.output / "platform-report.html").open("x", encoding="utf-8") as stream:
        stream.write(render_report(report))


if __name__ == "__main__":
    main()
