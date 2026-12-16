"""Generate and execute a native portable-core composition from a Studio topology."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from .lockstep_native_campaign import canonical, check_source, hash_file, require

SCHEMA = "zarc.studio-portable-topology/1"
ARCHITECTURES = ("distributed", "domain", "zonal", "centralized", "hybrid")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}")
DIGEST = re.compile(r"[a-f0-9]{64}")
SOURCE = "src/runtime/core/src/core.c"
HEADER = "src/runtime/core/include/zarc/core.h"
MAX_INPUT = 256 * 1024


def shape(value, fields):
    require(type(value) is dict and set(value) == set(fields), "Unexpected topology fields")


def identities(rows, limit, fields):
    require(type(rows) is list and 1 <= len(rows) <= limit, "Topology inventory exceeds supported bound")
    out = {}
    for row in rows:
        shape(row, fields)
        key = row["id"]
        require(type(key) is str and ID.fullmatch(key) and key not in out, "Invalid topology identity")
        out[key] = row
    return out


def plan(value, revision, *, service_limit=8):
    """Independently validate a declared graph, not an arbitrary firmware project."""
    shape(value, ("schema", "source_commit", "architecture", "kind", "nodes", "services", "links"))
    require(value["schema"] == SCHEMA and type(revision) is str and
            re.fullmatch(r"[a-f0-9]{40}", revision) and value["source_commit"] == revision,
            "Topology revision mismatch")
    require(value["architecture"] in ARCHITECTURES and value["kind"] in ("EV", "ICE", "Hybrid", "Commercial"),
            "Unsupported declared architecture")
    nodes = identities(value["nodes"], 128, ("id", "enabled"))
    require(type(service_limit) is int and 1 <= service_limit <= 256, "Invalid service inventory limit")
    services = identities(value["services"], service_limit, ("id", "ecu", "requires"))
    require(all(type(row["enabled"]) is bool for row in nodes.values()), "Invalid node enabled state")
    graph = {key: set() for key, row in nodes.items() if row["enabled"]}
    links = value["links"]
    require(type(links) is list and len(links) <= 512, "Link inventory exceeds bound")
    seen = set()
    for link in links:
        shape(link, ("from", "to", "kind"))
        a, b, kind = link["from"], link["to"], link["kind"]
        require(type(a) is str and type(b) is str and a in nodes and b in nodes and a != b
                and kind in ("network", "power"), "Invalid declared link")
        key = (kind, *sorted((a, b)))
        require(key not in seen, "Duplicate declared link")
        seen.add(key)
        if kind == "network" and a in graph and b in graph:
            graph[a].add(b)
            graph[b].add(a)
    for service in services.values():
        deps = service["requires"]
        require(type(service["ecu"]) is str and service["ecu"] in nodes
                and type(deps) is list and len(deps) < service_limit
                and all(type(dep) is str and dep in services and dep != service["id"] for dep in deps)
                and len(set(deps)) == len(deps), "Invalid service allocation or dependencies")
    done = set()
    for _ in services:
        done.update(key for key, row in services.items() if set(row["requires"]) <= done)
    require(done == set(services), "Service dependency cycle")
    component = {}
    for first in sorted(graph):
        if first in component:
            continue
        pending = [first]
        component[first] = first
        for node in pending:
            for other in graph[node]:
                if other not in component:
                    component[other] = first
                    pending.append(other)
    ordered = sorted(services)
    index = {name: i for i, name in enumerate(ordered)}
    rows = []
    for key in ordered:
        row = services[key]
        host = row["ecu"]
        # The portable core has one logical host. Treat missing declared routes
        # as an input readiness condition, not as observed network execution.
        ready = host in component and all(
            services[dep]["ecu"] in component and
            component[services[dep]["ecu"]] == component[host] for dep in row["requires"])
        rows.append({"id": key, "ecu": host, "index": index[key],
                     "dependency_mask": sum(1 << index[dep] for dep in row["requires"]),
                     "resource_mask": 1 << index[key], "mandatory": True, "hardware_ready": ready})
    return {"schema": "zarc.portable-topology-plan/1", "source_commit": revision,
            "architecture": value["architecture"], "kind": value["kind"], "services": rows,
            "expected_start": "READY" if all(row["hardware_ready"] for row in rows) else "UNAVAILABLE",
            "scope": "SINGLE_HOST_LOGICAL_SERVICE_COMPOSITION",
            "network_execution": "NOT RUN", "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}


def generate(selected):
    """Only numeric masks and booleans enter C; all project names stay in JSON."""
    entries = []
    for row in selected["services"]:
        entries.append("    {.dependencies=%du,.resources=%du,.mandatory=true,.hardware_ready=%s}," %
                       (row["dependency_mask"], row["resource_mask"],
                        "true" if row["hardware_ready"] else "false"))
    return ('#include "zarc/core.h"\n#include <stdio.h>\n'
            'int main(void) {\n'
            '  struct zarc_runtime rt = {0};\n'
            '  const struct zarc_service services[] = {\n' + "\n".join(entries) +
            '\n  };\n'
            '  const size_t n = sizeof services / sizeof services[0];\n'
            '  if (zarc_compose(&rt, services, n) != ZARC_OK) return 2;\n'
            '  const enum zarc_result result = zarc_start(&rt);\n'
            '  if (result != ZARC_OK && result != ZARC_UNAVAILABLE) return 3;\n'
            '  printf("{\\"start\\":\\"%s\\",\\"ready\\":%s,\\"states\\":[",'
            'result == ZARC_OK ? "READY" : "UNAVAILABLE",zarc_ready(&rt)?"true":"false");\n'
            '  for(size_t i=0;i<n;i++) {\n'
            '    printf("%s%d", i ? "," : "", (int)rt.services[i].state);\n'
            '    if(zarc_owns(&rt,(uint8_t)i,(uint8_t)i)!=(result==ZARC_OK)) return 4;\n'
            '  }\n'
            '  zarc_stop(&rt);\n'
            '  printf("],\\"stopped\\":[");\n'
            '  for(size_t i=0;i<n;i++) printf("%s%d", i ? "," : "", (int)rt.services[i].state);\n'
            '  puts("]}");\n  return 0;\n}\n').encode("ascii")


def read_pinned(path, pin):
    require(type(pin) is str and DIGEST.fullmatch(pin), "Exact topology digest required")
    require(path.is_file() and not path.is_symlink(), "Regular topology input required")
    with path.open("rb") as stream:
        raw = stream.read(MAX_INPUT + 1)
    require(0 < len(raw) <= MAX_INPUT and hashlib.sha256(raw).hexdigest() == pin, "Topology input mismatch")
    def unique(pairs):
        value = {}
        for key, item in pairs:
            require(key not in value, "Duplicate topology field")
            value[key] = item
        return value
    return raw, json.loads(raw, object_pairs_hook=unique)


def execute(source, revision, project, pin, output):
    source, output = Path(source).resolve(strict=True), Path(output).resolve()
    project = Path(project)
    require(output != source and source not in output.parents and output not in source.parents
            and not output.exists() and output.parent.is_dir(), "New output outside source required")
    check_source(source, revision)
    raw, value = read_pinned(project, pin)
    selected = plan(value, revision)
    compiler = shutil.which("cc")
    require(compiler is not None, "Local C compiler unavailable")
    compiler = Path(compiler).resolve()
    inputs = {name: hash_file(source / name) for name in (SOURCE, HEADER)}
    compiler_pin = hash_file(compiler)
    output.mkdir(mode=0o700)
    (output / "topology.json").write_bytes(raw)
    (output / "plan.json").write_bytes(canonical(selected) + b"\n")
    generated = output / "composition.c"
    generated.write_bytes(generate(selected))
    generated_pin = hash_file(generated)
    binary = output / "composition"
    command = [str(compiler), "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
               "-I", str(source / "src/runtime/core/include"), str(source / SOURCE), str(generated), "-o", str(binary)]
    subprocess.run(command, cwd=output, stdin=subprocess.DEVNULL, check=True, timeout=60)
    artifact = hash_file(binary)
    observed = subprocess.check_output([str(binary)], cwd=output, stdin=subprocess.DEVNULL, timeout=10)
    require(len(observed) <= 4096, "Native composition output exceeds bound")
    actual = json.loads(observed)
    n = len(selected["services"])
    ready = selected["expected_start"] == "READY"
    require(actual == {"start": selected["expected_start"], "ready": ready,
                       "states": [int(ready)] * n, "stopped": [0] * n},
            "Native composition disagrees with independently generated plan")
    check_source(source, revision)
    require(inputs == {name: hash_file(source / name) for name in inputs}
            and hash_file(compiler) == compiler_pin and hash_file(binary) == artifact
            and hash_file(generated) == generated_pin and hash_file(output / "topology.json") == pin,
            "Build identity changed")
    (output / "observed.json").write_bytes(observed)
    report = {"schema": "zarc.portable-topology-build/1", "source_commit": revision,
              "topology_sha256": pin, "source_sha256": inputs, "compiler_sha256": compiler_pin,
              "generated_sha256": generated_pin, "artifact_sha256": artifact,
              "plan_sha256": hash_file(output / "plan.json"), "observed_sha256": hash_file(output / "observed.json"),
              "observed": actual, "native_execution": "PASS_SCOPED", "scope": selected["scope"],
              "network_execution": "NOT RUN", "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}
    (output / "report.json").write_bytes(canonical(report) + b"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--project-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = execute(args.source, args.commit, args.project, args.project_sha256, args.output)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print("Portable topology build refused or failed: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
