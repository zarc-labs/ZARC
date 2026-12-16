"""Validate virtual lab inventory consistency and completeness."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path


def unique_ids(rows):
    ids = [row.get("id") for row in rows]
    return all(isinstance(i, str) and i.strip() for i in ids) and len(ids) == len(set(ids))


def validate_hardware(hardware):
    errors = []
    counts = hardware.get("counts", {})
    groups = hardware.get("hardware_groups", [])

    if counts.get("hardware_groups") != len(groups):
        errors.append(f"hardware_groups count mismatch: {counts.get('hardware_groups')} != {len(groups)}")

    if not unique_ids(groups):
        errors.append("Missing or duplicate hardware IDs")
    status_counts = {}
    for g in groups:
        status = g.get("status", "UNKNOWN")
        status_counts[status] = status_counts.get(status, 0) + 1

    for key in counts:
        if key != "hardware_groups" and counts[key] != status_counts.get(key.upper().replace("_", " "), 0):
            errors.append(f"Unmatched hardware count: {key}")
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

    if not unique_ids(instances):
        errors.append("Missing or duplicate ECU IDs")
    if any(i.get("firmware_artifact") not in {"BUILT", "NOT BUILT"} for i in instances):
        errors.append("Unknown or absent firmware status")
    built = sum(i.get("firmware_artifact") == "BUILT" for i in instances)
    for field, status, key in (("binary_identity", "VERIFIED", "identity_verified"),
                               ("deployment_status", "DEPLOYED", "deployed")):
        actual = sum(i.get(field) == status for i in instances)
        if key in counts and counts[key] != actual:
            errors.append(f"{key} count mismatch")
        if any(i.get(field) == status and i.get("firmware_artifact") != "BUILT" for i in instances):
            errors.append(f"{field} asserted without build")
    if counts.get("firmware_built") != built:
        errors.append(f"firmware_built count mismatch: {counts.get('firmware_built')} != {built}")

    return errors


def validate_networks(networks):
    errors = []
    summary = networks.get("summary", {})
    nets = networks.get("networks", [])

    if summary.get("total") != len(nets):
        errors.append(f"Network total count mismatch: {summary.get('total')} != {len(nets)}")

    if not unique_ids(nets):
        errors.append("Missing or duplicate network IDs")
    established = sum(n.get("status") == "ESTABLISHED" for n in nets)
    if summary.get("established") != established:
        errors.append("Established network count mismatch")
    for n in nets:
        endpoints = n.get("connected_ecus", [])
        if len(endpoints) != len(set(endpoints)):
            errors.append(f"Duplicate endpoints: {n.get('id')}")
        if n.get("status") == "ESTABLISHED" and len(endpoints) < 2:
            errors.append(f"Established network lacks endpoints: {n.get('id')}")
    return errors


def validate_vehicle(vehicle, ecus, networks):
    errors = []
    ecu_ids = {e["id"] for e in ecus.get("instances", [])}
    net_ids = {n["id"] for n in networks.get("networks", [])}

    for n in networks.get("networks", []):
        for endpoint in n.get("connected_ecus", []):
            if endpoint not in ecu_ids:
                errors.append(f"Unknown network endpoint: {endpoint}")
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
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Inventory validation: {'PASS' if report['valid'] else 'FAIL'}, {len(errors)} errors")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
