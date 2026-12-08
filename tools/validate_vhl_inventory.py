"""Validate virtual lab inventory consistency and completeness."""
# SPDX-License-Identifier: MIT
import argparse
import json
from pathlib import Path


def validate_hardware(hardware):
    errors = []
    counts = hardware.get("counts", {})
    groups = hardware.get("hardware_groups", [])

    if counts.get("hardware_groups") != len(groups):
        errors.append(f"hardware_groups count mismatch: {counts.get('hardware_groups')} != {len(groups)}")

    status_counts = {}
    for g in groups:
        status = g.get("status", "UNKNOWN")
        status_counts[status] = status_counts.get(status, 0) + 1

    for status, count in status_counts.items():
        key = status.lower().replace(" ", "_")
        if counts.get(key) != count:
            errors.append(f"Status count mismatch for {status}: expected {count}, got {counts.get(key)}")

    return errors


def validate_ecus(ecus):
    errors = []
    counts = ecus.get("counts", {})
    instances = ecus.get("instances", [])

    if counts.get("total") != len(instances):
        errors.append(f"ECU total count mismatch: {counts.get('total')} != {len(instances)}")

    built = sum(1 for i in instances if i.get("firmware_artifact") != "NOT BUILT")
    if counts.get("firmware_built") != built:
        errors.append(f"firmware_built count mismatch: {counts.get('firmware_built')} != {built}")

    return errors


def validate_networks(networks):
    errors = []
    summary = networks.get("summary", {})
    nets = networks.get("networks", [])

    if summary.get("total") != len(nets):
        errors.append(f"Network total count mismatch: {summary.get('total')} != {len(nets)}")

    return errors


def validate_vehicle(vehicle, ecus, networks):
    errors = []
    ecu_ids = {e["id"] for e in ecus.get("instances", [])}
    net_ids = {n["id"] for n in networks.get("networks", [])}

    for ecu_id in vehicle.get("topology", {}).get("ecus", []):
        if ecu_id not in ecu_ids:
            errors.append(f"Vehicle references unknown ECU: {ecu_id}")

    for net_id in vehicle.get("topology", {}).get("networks", []):
        if net_id not in net_ids:
            errors.append(f"Vehicle references unknown network: {net_id}")

    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-dir", type=Path, required=True,
                        help="Virtual lab inventory directory")
    parser.add_argument("--topology-dir", type=Path, required=True,
                        help="Virtual lab topology directory")
    parser.add_argument("--out", type=Path, required=True,
                        help="Output validation report JSON")
    args = parser.parse_args()

    hardware = json.loads((args.inventory_dir / "hardware.json").read_text(encoding="utf-8"))
    ecus = json.loads((args.inventory_dir / "ecu-instances.json").read_text(encoding="utf-8"))
    capabilities = json.loads((args.inventory_dir / "capabilities.json").read_text(encoding="utf-8"))
    vehicle = json.loads((args.topology_dir / "vehicle.json").read_text(encoding="utf-8"))
    networks = json.loads((args.topology_dir / "networks.json").read_text(encoding="utf-8"))

    errors = []
    errors.extend(validate_hardware(hardware))
    errors.extend(validate_ecus(ecus))
    errors.extend(validate_networks(networks))
    errors.extend(validate_vehicle(vehicle, ecus, networks))

    report = {
        "schema": "zarc.vhl-inventory-validation/1",
        "valid": len(errors) == 0,
        "errors": errors,
        "summary": {
            "hardware_groups": len(hardware.get("hardware_groups", [])),
            "ecu_instances": len(ecus.get("instances", [])),
            "capabilities": len(capabilities.get("capabilities", [])),
            "networks": len(networks.get("networks", []))
        }
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Inventory validation: {'PASS' if report['valid'] else 'FAIL'}, {len(errors)} errors")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
