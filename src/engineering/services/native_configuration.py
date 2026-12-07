"""Build-time native configuration derived from the existing service manifest."""
# SPDX-License-Identifier: MIT
import argparse
import json
import re
from pathlib import Path

from engineering.services.composition import (
    BUDGETS, CompositionRejection, has_unique_identifiers, is_bounded_integer,
    resolve_service_configuration, sort_dependencies, validate_exact_fields,
)
from engineering.local_exchange.serialization import sha256_object

MODES = {"native-sil": 1, "isolated-host": 2}
MAX_SERVICES = 8
MAX_RESOURCES = 16
MAX_ROUTES = 16

# This generator is currently bound to the existing native SIL application.
# Do not infer platform authority from the configuration being admitted.
# Additional targets require an explicitly reviewed target inventory.
NATIVE_FIXTURE_TARGET = "candidate-native-app"
NATIVE_FIXTURE_CAPABILITIES = {"native": True, "physical": False}
NATIVE_FIXTURE_MANDATORY = {"source", "sink"}


def reject(where, reason):
    raise CompositionRejection(where, reason)


def mask(values, mapping):
    return sum(mapping[value] for value in values)


def allocation(value):
    return "{" + ",".join(f"{value[key]}u" for key in BUDGETS) + "}"


def render_native_configuration(manifest):
    """Reject invalid graph, placement and bindings before emitting any C.

    Allocations describe the fixture and do not establish measured timing.
    The emitted configuration is also checked by the native runtime.
    """
    validate_exact_fields(manifest, ("composition", "bindings", "resource_ids", "routes", "controller_placement"))
    composition = manifest["composition"]
    resolved = resolve_service_configuration(composition)
    if composition["environment"] != "SIL":
        reject("composition.environment", "native fixture requires a SIL target")
    if composition["target"] != NATIVE_FIXTURE_TARGET:
        reject("composition.target", "target outside the admitted native fixture inventory")
    if composition["capabilities"] != NATIVE_FIXTURE_CAPABILITIES:
        reject("composition.capabilities", "capability inventory or availability differs from the native fixture")
    services = {item["id"]: item for item in composition["services"]}
    if len(services) > MAX_SERVICES or any(
        not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", sid) for sid in services
    ):
        reject("composition.services", "unsupported native service inventory")
    if not NATIVE_FIXTURE_MANDATORY <= set(services) or any(
        not services[sid]["mandatory"] or not services[sid]["selected"]
        for sid in NATIVE_FIXTURE_MANDATORY
    ):
        reject("composition.services", "mandatory native fixture services cannot be removed or downgraded")
    # Include disabled entries in the declared dependency graph.
    sort_dependencies({sid: item["dependencies"] for sid, item in services.items()})
    capabilities = composition["capabilities"]
    if len(capabilities) > 32:
        reject("composition.capabilities", "native feature mask capacity exceeded")
    features = {name: 1 << i for i, name in enumerate(sorted(capabilities))}
    available = mask([key for key, enabled in capabilities.items() if enabled], features)
    bindings = manifest["bindings"]
    validate_exact_fields(bindings, services, "bindings")
    resource_ids = manifest["resource_ids"]
    resource_names = {resource for item in services.values() for resource in item["resources"]}
    validate_exact_fields(resource_ids, resource_names, "resource_ids")
    if len(resource_ids) > MAX_RESOURCES or any(
        not is_bounded_integer(value, MAX_RESOURCES - 1) for value in resource_ids.values()
    ) or len(set(resource_ids.values())) != len(resource_ids):
        reject("resource_ids", "invalid or overlapping native resource index")
    resources = {name: 1 << value for name, value in resource_ids.items()}
    service_ids = {}
    for sid, item in services.items():
        b = bindings[sid]
        validate_exact_fields(b, ("id", "deadline_ms", "forbidden", "allowed_modes"), f"bindings.{sid}")
        if item["version"] != "1" or not is_bounded_integer(b["id"], 2**32-1) or not b["id"]:
            reject(f"bindings.{sid}.id/version", "invalid native identity or ABI")
        if b["id"] in service_ids.values():
            reject(f"bindings.{sid}.id", "duplicate native service identity")
        service_ids[sid] = b["id"]
        if not is_bounded_integer(b["deadline_ms"], 2**32-1) or not b["deadline_ms"]:
            reject(f"bindings.{sid}.deadline_ms", "invalid native deadline")
        if not has_unique_identifiers(b["forbidden"]) or not set(b["forbidden"]) <= set(features):
            reject(f"bindings.{sid}.forbidden", "unknown capability predicate")
        if set(item["requires"]) & set(b["forbidden"]):
            reject(f"bindings.{sid}.forbidden", "contradictory capability predicate")
        if not has_unique_identifiers(b["allowed_modes"]) or not b["allowed_modes"] or not set(b["allowed_modes"]) <= set(MODES):
            reject(f"bindings.{sid}.allowed_modes", "unknown execution mode")
        if item["selected"] and (composition["execution_mode"] not in b["allowed_modes"] or
                                 mask(b["forbidden"], features) & available):
            reject(f"bindings.{sid}", "unsupported selected capability or mode")
    placement = manifest["controller_placement"]
    validate_exact_fields(placement, ("known", "local", "services"), "controller_placement")
    known = placement["known"]
    local = placement["local"]
    if not has_unique_identifiers(known) or not 1 <= len(known) <= 32:
        reject("controller_placement.known", "invalid controller inventory")
    if not isinstance(local, str) or local not in known or local != composition["target"]:
        reject("controller_placement.local", "local controller must match the admitted target")
    controller_bits = {name: 1 << i for i, name in enumerate(sorted(known))}
    selected_services = resolved["selected_versions"]
    validate_exact_fields(placement["services"], selected_services, "controller_placement.services")
    placement_rows = []
    for sid, allowed in sorted(placement["services"].items()):
        if not has_unique_identifiers(allowed) or not allowed or not set(allowed) <= set(known):
            reject(f"controller_placement.services.{sid}", "unknown or empty controller predicate")
        if local not in allowed:
            reject(f"controller_placement.services.{sid}", "selected service forbidden on local controller")
        placement_rows.append((service_ids[sid], mask(allowed, controller_bits)))
    routes = manifest["routes"]
    if not isinstance(routes, list) or len(routes) > MAX_ROUTES:
        reject("routes", "invalid native route inventory")
    route_rows = []
    for route in routes:
        validate_exact_fields(route, ("source", "destination", "resource"), "routes")
        source, destination, resource = (route[k] for k in ("source", "destination", "resource"))
        if not all(isinstance(value, str) for value in (source, destination, resource)):
            reject("routes", "invalid route identity")
        if source not in resolved["selected_versions"] or destination not in resolved["selected_versions"] or resolved["resources"].get(resource) != source:
            reject("routes", "route does not have selected source ownership and destination")
        row = (service_ids[source], service_ids[destination], resource_ids[resource])
        if row in route_rows:
            reject("routes", "duplicate route")
        route_rows.append(row)

    lines = [
        "/* Generated native fixture configuration; do not edit. */",
        "#ifndef ZARC_GENERATED_NATIVE_CONFIGURATION_H",
        "#define ZARC_GENERATED_NATIVE_CONFIGURATION_H",
        '#include "zarc/native_selection.h"',
        f'#define ZARC_GENERATED_CONFIGURATION_SHA256 "{sha256_object(manifest)}"',
        f"#define ZARC_GENERATED_COUNT {len(services)}u",
        f"#define ZARC_GENERATED_ALLOWED {sum(resources.values())}u",
        f"#define ZARC_GENERATED_ROUTE_COUNT {len(route_rows)}u",
        f"#define ZARC_GENERATED_KNOWN_CONTROLLERS {sum(controller_bits.values())}u",
        f"#define ZARC_GENERATED_LOCAL_CONTROLLER {controller_bits[local]}u",
        f"#define ZARC_GENERATED_PLACEMENT_COUNT {len(placement_rows)}u",
    ]
    for sid in sorted(services):
        item, b = services[sid], bindings[sid]
        key = "ZARC_GENERATED_" + sid.upper()
        dependencies = ",".join(f"{service_ids[dep]}u" for dep in item["dependencies"]) or "0u"
        mandatory = str(item["mandatory"]).lower()
        selected = str(item["selected"]).lower()
        lines.append(
            f"#define {key}_DESCRIPTOR .id={b['id']}u,.abi=1u,.deadline_ms={b['deadline_ms']}u,"
            f'.producer="{sid}",.resources={mask(item["resources"], resources)}u,.mandatory={mandatory},'
            f'.dependency_count={len(item["dependencies"])}u,.dependencies={{{dependencies}}}'
        )
        lines.append(
            f"#define {key}_SELECTION .required_features={mask(item['requires'], features)}u,"
            f".forbidden_features={mask(b['forbidden'], features)}u,"
            f".allowed_modes={mask(b['allowed_modes'], MODES)}u,.allocation={allocation(item['allocation'])},"
            f".selected={selected},.allocation_declared=true"
        )
    lines.append(
        "static const struct zarc_native_selection_target zarc_generated_target={"
        f".known_features={sum(features.values())}u,.available_features={available}u,"
        f".known_modes={sum(MODES.values())}u,.mode={MODES[composition['execution_mode']]}u,"
        f".budget={allocation(composition['budgets'])}" + "};"
    )
    lines.append("static const struct zarc_native_placement zarc_generated_placements[]={")
    lines.extend(f"    {{{sid}u,{allowed}u}}," for sid, allowed in placement_rows)
    lines.append("};")
    lines.append("static const struct zarc_native_route zarc_generated_routes[]={")
    lines.extend(f"    {{{source}u,{destination}u,{resource}u}}," for source, destination, resource in route_rows)
    if not route_rows:
        lines.append("    {0u,0u,0u},")
    lines.extend(["};", "#endif", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rendered = render_native_configuration(json.loads(args.manifest.read_text(encoding="utf-8")))
    args.output.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
