#!/usr/bin/env python3
"""Verify ZARC host communication across the selected portable Studio topology."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ctypes
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import re
import shutil
import socket
import struct
import subprocess
import time

from virtual_communication import CORE, HEADER, WIRE, array, digest, load_bridge, read_exact, require

SHIM = Path(__file__).with_name("topology_bridge.c")
PACKET = struct.Struct("!BB16B20s")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,95}")
PIN = re.compile(r"[a-f0-9]{64}")
REV = re.compile(r"[a-f0-9]{40}")


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON member")
        result[key] = value
    return result


def read_json(path, limit=262144):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= limit,
            "Regular bounded JSON required")
    raw = path.read_bytes()
    require(len(raw) <= limit, "JSON exceeds bound")
    return raw, json.loads(raw, object_pairs_hook=unique)


def topology(value, commit):
    """Admit a bounded graph and require a route between every enabled ECU."""
    require(type(value) is dict and set(value) == {"schema", "source_commit", "architecture",
            "kind", "nodes", "services", "links"} and value["schema"] == "zarc.studio-portable-topology/1"
            and value["source_commit"] == commit and REV.fullmatch(commit)
            and value["architecture"] in ("distributed", "domain", "zonal", "centralized", "hybrid")
            and value["kind"] in ("EV", "ICE", "Hybrid", "Commercial"), "Invalid topology identity")
    nodes, services, links = value["nodes"], value["services"], value["links"]
    require(type(nodes) is list and 2 <= len(nodes) <= 16 and type(services) is list
            and 2 <= len(services) <= 128 and type(links) is list and len(links) <= 512,
            "Topology exceeds demonstration bounds")
    node_map, service_map = {}, {}
    for row in nodes:
        require(type(row) is dict and set(row) == {"id", "enabled"} and
                type(row["id"]) is str and IDENTITY.fullmatch(row["id"]) and
                type(row["enabled"]) is bool and row["id"] not in node_map, "Invalid ECU")
        node_map[row["id"]] = row["enabled"]
    enabled = sorted(k for k, v in node_map.items() if v)
    require(len(enabled) >= 2, "At least two enabled ECUs required")
    for row in services:
        require(type(row) is dict and set(row) == {"id", "ecu", "requires"} and
                type(row["id"]) is str and IDENTITY.fullmatch(row["id"]) and
                row["id"] not in service_map and row["ecu"] in node_map and
                type(row["requires"]) is list and len(row["requires"]) <= 127 and
                all(type(x) is str for x in row["requires"]) and
                len(set(row["requires"])) == len(row["requires"]), "Invalid service")
        service_map[row["id"]] = row
    for row in services:
        require(all(dep in service_map and dep != row["id"] for dep in row["requires"]),
                "Invalid service dependency")
        if node_map[row["ecu"]]:
            require(all(node_map[service_map[dep]["ecu"]] for dep in row["requires"]),
                    "Enabled service depends on a disabled ECU")
    done = set()
    for _ in services:
        done.update(k for k, row in service_map.items() if set(row["requires"]) <= done)
    require(done == set(service_map), "Service dependency cycle")
    local = {node: sorted((s for s in services if s["ecu"] == node), key=lambda s: s["id"])
             for node in enabled}
    require(all(1 <= len(rows) <= 8 for rows in local.values()), "Each enabled ECU needs 1..8 services")
    graph = {node: set() for node in enabled}
    seen = set()
    for link in links:
        require(type(link) is dict and set(link) == {"from", "to", "kind"} and
                link["from"] in node_map and link["to"] in node_map and link["from"] != link["to"]
                and link["kind"] in ("network", "power"), "Invalid link")
        a, b = link["from"], link["to"]
        key = (link["kind"], *sorted((a, b)))
        require(key not in seen, "Duplicate link")
        seen.add(key)
        if link["kind"] == "network" and a in graph and b in graph:
            graph[a].add(b)
            graph[b].add(a)
    paths = {}
    for start in enabled:
        found, queue = {start: [start]}, [start]
        for node in queue:
            for other in sorted(graph[node]):
                if other not in found:
                    found[other] = found[node] + [other]
                    queue.append(other)
        require(set(found) == set(enabled), "Enabled ECUs are disconnected")
        paths.update({(start, end): path for end, path in found.items() if end != start})
    return enabled, local, paths


def service_header(rows):
    index = {row["id"]: i for i, row in enumerate(rows)}
    entries = []
    for i, row in enumerate(rows):
        deps = sum(1 << index[d] for d in row["requires"] if d in index)
        entries.append("  {.dependencies=%du,.resources=%du,.mandatory=true,.hardware_ready=true}" %
                       (deps, 1 << i))
    return "static const struct zarc_service topology_services[] = {\n" + ",\n".join(entries) + "\n};\n"


def relay(library, ready, configuration, stop):
    lib = load_bridge(library)
    try:
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(8)
            server.settimeout(.2)
            ready.send(server.getsockname()[1])
            ready.close()
            require(configuration.poll(20), "Missing relay configuration")
            own, ports, routes = configuration.recv()
            configuration.close()
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(20)
                    try:
                        raw = read_exact(conn, PACKET.size)
                        pos, count, *rest = PACKET.unpack(raw)
                        ids, wire = rest[:16], rest[16]
                        if not (2 <= count <= len(ports) and pos < count and ids[pos] == own
                                and all(i < len(ports) for i in ids[:count])
                                and len(set(ids[:count])) == count
                                and routes.get((ids[0], ids[count - 1])) == ids[:count]):
                            conn.sendall(b"\x01" + bytes(WIRE))
                            continue
                        if lib.demo_admit(array(wire)) != 0:
                            conn.sendall(b"\x01" + bytes(WIRE))
                            continue
                        if pos == count - 1:
                            reply = b"\x00" + wire
                        else:
                            packet = PACKET.pack(pos + 1, count, *ids, wire)
                            with socket.create_connection(("127.0.0.1", ports[ids[pos + 1]]), timeout=20) as peer:
                                peer.sendall(packet)
                                reply = read_exact(peer, WIRE + 1)
                        conn.sendall(reply)
                    except OSError:
                        continue
    finally:
        lib.demo_close()


def safe_artifact(root, relative):
    require(type(relative) is str and not Path(relative).is_absolute() and
            ".." not in Path(relative).parts, "Invalid artifact path")
    path = root / relative
    require(path.resolve() == path and path.is_file() and 0 < path.stat().st_size <= 67108864,
            "Missing, redirected or oversized artifact")
    return path


def defined_functions(symbols):
    """Ignore undefined imports and non-function ELF symbols."""
    found = set()
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[3] == "FUNC" and fields[6] != "UND":
            found.add(fields[7])
    return found


def verify_targets(build, raw, commit, enabled, source):
    """Verify retained Zephyr build artifacts; this does not prove target communication."""
    build = Path(build).resolve(strict=True)
    _, report = read_json(safe_artifact(build, "report.json"), 4 * 1024 * 1024)
    pin = hashlib.sha256(raw).hexdigest()
    require(report.get("schema") == "zarc.distributed-topology-build/1"
            and report.get("source_commit") == commit and report.get("topology_sha256") == pin
            and report.get("target_emulation") == "PASS_SCOPED"
            and report.get("native_host_execution") == "PASS_SCOPED"
            and report.get("board") == "nucleo_h743zi", "Matching emulated target build required")
    require(all(report.get("source_sha256", {}).get(name) == digest(source / name)
                for name in (CORE, HEADER)), "Target core source identity mismatch")
    require(digest(safe_artifact(build, "topology.json")) == pin and
            digest(safe_artifact(build, "plan.json")) == report.get("plan_sha256"),
            "Build topology or plan changed")
    nodes = report.get("nodes")
    require(type(nodes) is list and len(nodes) <= 128, "Invalid target inventory")
    by_id = {}
    readelf = shutil.which("readelf")
    require(readelf is not None, "readelf required for target linkage inspection")
    for node in nodes:
        require(type(node) is dict and type(node.get("id")) is str and node["id"] not in by_id,
                "Duplicate or invalid target")
        directory = node.get("directory")
        require(type(directory) is str and re.fullmatch(r"ecu-[0-9]{3}", directory),
                "Invalid target directory")
        artifacts = node.get("artifacts")
        require(type(artifacts) is dict and len(artifacts) <= 16, "Invalid target artifact inventory")
        for name, sha in artifacts.items():
            require(type(sha) is str and PIN.fullmatch(sha) and
                    digest(safe_artifact(build, directory + "/" + name)) == sha, "Target artifact changed")
        by_id[node["id"]] = node
    result = []
    for name in enabled:
        node = by_id.get(name)
        require(node and node.get("firmware") == "EMULATED_PASS_SCOPED", "Missing emulated ECU: " + name)
        require(node.get("observed", {}).get("start") == "READY",
                "Target runtime did not become ready: " + name)
        key = "target/zephyr/zephyr.elf"
        require(key in node["artifacts"], "Missing target ELF identity")
        elf = safe_artifact(build, node["directory"] + "/" + key)
        symbols = subprocess.check_output([readelf, "-Ws", str(elf)], text=True, timeout=30)
        for symbol in ("zarc_compose", "zarc_start", "zarc_stop"):
            require(symbol in defined_functions(symbols), "Target ELF lacks defined ZARC symbol: " + symbol)
        result.append({"ecu": name, "elf_sha256": node["artifacts"][key],
                       "linkage": "ZARC_SYMBOLS_PRESENT", "emulation": "PASS_SCOPED"})
    return result


def run(source, topology_file, topology_sha256, output, target_build=None):
    source = Path(source).resolve(strict=True)
    output = Path(output).resolve()
    require(not output.exists() and output.parent.is_dir() and source != output
            and source not in output.parents, "New output outside source required")
    commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    require(REV.fullmatch(commit), "Exact source revision required")
    raw, selected = read_json(topology_file)
    require(PIN.fullmatch(topology_sha256) and hashlib.sha256(raw).hexdigest() == topology_sha256,
            "Topology digest mismatch")
    enabled, local, paths = topology(selected, commit)
    targets = verify_targets(target_build, raw, commit, enabled, source) if target_build else []
    cc = shutil.which("cc") or shutil.which("gcc")
    require(cc, "C compiler required")
    changed = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain",
                                       "--", CORE, HEADER], text=True)
    require(not changed, "ZARC core must match the committed revision")
    pins = {name: digest(source / name) for name in (CORE, HEADER)}
    pins["topology_bridge.c"] = digest(SHIM)
    output.mkdir()
    (output / "topology.json").write_bytes(raw)
    libraries, artifacts = [], []
    for index, name in enumerate(enabled):
        directory = output / ("ecu-%02d" % index)
        directory.mkdir()
        (directory / "topology_services.h").write_text(service_header(local[name]), encoding="ascii")
        library = directory / ("runtime.dll" if os.name == "nt" else "runtime.so")
        with (directory / "compile.log").open("wb") as log:
            subprocess.run([cc, "-shared", "-fPIC", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-I", str(directory), "-I", str(source / "src/runtime/core/include"),
                            str(source / CORE), str(SHIM), "-o", str(library)],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=60)
        libraries.append(library)
        artifacts.append({"ecu": name, "host_library": str(library.relative_to(output)).replace(os.sep, "/"),
                          "sha256": digest(library),
                          "composition_sha256": digest(directory / "topology_services.h")})
    indices = {name: index for index, name in enumerate(enabled)}
    routes = {(indices[a], indices[b]): [indices[n] for n in route] for (a, b), route in paths.items()}
    ctx = multiprocessing.get_context("spawn")
    workers, controls, ports = [], [], []
    sender = None
    records = []
    try:
        for library in libraries:
            ready, child_ready = ctx.Pipe(duplex=False)
            child_config, config = ctx.Pipe(duplex=False)
            stop = ctx.Event()
            process = ctx.Process(target=relay, args=(library, child_ready, child_config, stop))
            process.start()
            child_ready.close()
            child_config.close()
            workers.append((process, stop))
            controls.append(config)
            try:
                require(ready.poll(20), "ECU process failed to start")
                ports.append(ready.recv())
            finally:
                ready.close()
        for index, config in enumerate(controls):
            config.send((index, ports, routes))
            config.close()
        sender = load_bridge(libraries[0])
        for sequence, ((a, b), route) in enumerate(sorted(routes.items()), 1):
            value = (sequence * 17) % 101
            buf = (ctypes.c_ubyte * WIRE)()
            require(sender.demo_encode(value, sequence, buf) == 0, "ZARC encoding failed")
            wire = bytes(buf)
            padded = route + [0] * (16 - len(route))
            packet = PACKET.pack(0, len(route), *padded, wire)
            begin = time.monotonic_ns()
            with socket.create_connection(("127.0.0.1", ports[a]), timeout=20) as peer:
                peer.sendall(packet)
                reply = read_exact(peer, WIRE + 1)
            elapsed = time.monotonic_ns() - begin
            require(reply == b"\x00" + wire, "Route delivery or payload mismatch")
            records.append({"sequence": sequence, "source": enabled[a], "destination": enabled[b],
                            "path": [enabled[i] for i in route], "value": value,
                            "request_hex": wire.hex(), "reply_hex": reply.hex(), "host_roundtrip_ns": elapsed})
    finally:
        if sender is not None:
            sender.demo_close()
            if os.name == "nt":
                # Windows keeps the generated DLL locked until its handle closes.
                import _ctypes
                _ctypes.FreeLibrary(sender._handle)
            sender = None
        for control in controls:
            control.close()
        for process, stop in workers:
            stop.set()
        for process, _ in workers:
            process.join(5)
            if process.is_alive():
                process.terminate()
                process.join(5)
            require(not process.is_alive(), "ECU process cleanup failed")
    require(pins == {**{name: digest(source / name) for name in (CORE, HEADER)},
                     "topology_bridge.c": digest(SHIM)}, "Core identity changed")
    require(subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"],
                                    text=True).strip() == commit, "Source revision changed")
    report = {"schema": "zarc.topology-communication/1", "source_commit": commit,
              "topology_sha256": topology_sha256, "architecture": selected["architecture"],
              "source_sha256": pins, "host_images": artifacts, "target_images": targets,
              "scope": "HOST_PROCESS_TCP_LOOPBACK", "records": records, "result": "PASS_SCOPED",
              "target_communication": "NOT RUN", "physical_hardware": "NOT RUN", "acceptance": "NOT RUN"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--topology", type=Path, required=True)
    parser.add_argument("--topology-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-build", type=Path, help="Retained distributed Zephyr/Renode build directory")
    args = parser.parse_args()
    try:
        result = run(args.source, args.topology, args.topology_sha256, args.output, args.target_build)
        print(json.dumps({"result": result["result"], "routes": len(result["records"]),
                          "target_images": len(result["target_images"]),
                          "target_communication": result["target_communication"]}))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, "Topology communication refused or failed: " + str(error) + "\n")


if __name__ == "__main__":
    main()
