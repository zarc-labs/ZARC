#!/usr/bin/env python3
"""Local virtual ECU communication using the actual ZARC portable core."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import ctypes
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time

WIRE = 20
CORE = "src/runtime/core/src/core.c"
HEADER = "src/runtime/core/include/zarc/core.h"
BRIDGE = Path(__file__).with_name("demo_bridge.c")
SCHEMA = "zarc.virtual-communication-demo/1"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_exact(sock, count):
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise OSError("Truncated local frame")
        data.extend(chunk)
    return bytes(data)


def load_bridge(path):
    lib = ctypes.CDLL(str(path))
    buf = ctypes.POINTER(ctypes.c_ubyte)
    lib.demo_encode.argtypes = [ctypes.c_ubyte, ctypes.c_uint, buf]
    lib.demo_admit.argtypes = [buf]
    lib.demo_close.restype = None
    require(lib.demo_open() == 0, "ZARC runtime failed to start")
    return lib


def array(data):
    return (ctypes.c_ubyte * WIRE).from_buffer_copy(data)


def exchange(port, wire, timeout=5):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.sendall(wire)
        return read_exact(sock, WIRE + 1)


def worker(library, role, upstream, ready, stop, requested_port):
    lib = load_bridge(library)
    try:
        with socket.socket() as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", requested_port))
            server.listen(4)
            server.settimeout(0.2)
            ready.send(server.getsockname()[1])
            ready.close()
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(2)
                    try:
                        wire = read_exact(conn, WIRE)
                        if lib.demo_admit(array(wire)) != 0:
                            reply = b"\x01" + bytes(WIRE)
                        elif role == "gateway":
                            try:
                                reply = exchange(upstream, wire, timeout=1)
                            except OSError:
                                reply = b"\x02" + bytes(WIRE)
                        else:
                            reply = b"\x00" + wire
                        conn.sendall(reply)
                    except OSError:
                        continue
    finally:
        lib.demo_close()


def start_worker(ctx, library, role, upstream=0, port=0):
    parent, child = ctx.Pipe(duplex=False)
    stop = ctx.Event()
    process = ctx.Process(target=worker, args=(library, role, upstream, child, stop, port))
    process.start()
    child.close()
    try:
        require(parent.poll(10), role + " did not start")
        actual_port = parent.recv()
    except (EOFError, ValueError):
        stop.set()
        process.join(3)
        if process.is_alive():
            process.terminate()
            process.join()
        raise
    finally:
        parent.close()
    return process, stop, actual_port


def stop_worker(handle):
    if handle is None:
        return
    process, stop, _ = handle
    stop.set()
    process.join(4)
    if process.is_alive():
        process.terminate()
        process.join(4)
    require(not process.is_alive(), "Worker cleanup failed")


def run(source, output):
    source = Path(source).resolve(strict=True)
    output = Path(output).resolve()
    require(not output.exists() and output.parent.is_dir(), "Output must be a new directory")
    require(source not in output.parents and output != source, "Output must be outside source")
    require(os.name in ("posix", "nt"), "Unsupported host")
    cc = shutil.which("cc") or shutil.which("gcc")
    require(cc is not None, "C compiler required")
    revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    changed = subprocess.check_output(
        ["git", "-C", str(source), "status", "--porcelain", "--", CORE, HEADER], text=True)
    require(not changed, "Core source must match the committed revision")
    pins = {name: digest(source / name) for name in (CORE, HEADER)}
    pins["demo_bridge.c"] = digest(BRIDGE)
    output.mkdir()
    library = output / ("bridge.dll" if os.name == "nt" else "bridge.so")
    with (output / "compile.log").open("wb") as log:
        subprocess.run([cc, "-shared", "-fPIC", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", str(source / "src/runtime/core/include"), str(source / CORE),
                        str(BRIDGE), "-o", str(library)], stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=60)
    ctx = multiprocessing.get_context("spawn")
    receiver = gateway = None
    records = []
    lib = load_bridge(library)
    try:
        receiver = start_worker(ctx, library, "receiver")
        gateway = start_worker(ctx, library, "gateway", receiver[2])

        def encoded(value, number):
            buf = (ctypes.c_ubyte * WIRE)()
            require(lib.demo_encode(value, number, buf) == 0, "Encoding failed")
            return bytes(buf)

        def observe(name, wire, expected):
            begin = time.monotonic_ns()
            reply = exchange(gateway[2], wire)
            elapsed = time.monotonic_ns() - begin
            require(reply[0] == expected, name + " returned unexpected status")
            if expected == 0:
                require(reply[1:] == wire, name + " payload changed")
            else:
                require(reply[1:] == bytes(WIRE), name + " leaked a payload")
            records.append({"case": name, "request_hex": wire.hex(), "reply_hex": reply.hex(),
                            "status": reply[0], "host_roundtrip_ns": elapsed})

        observe("value-17", encoded(17, 1), 0)
        observe("value-83", encoded(83, 2), 0)
        observe("repeat", encoded(83, 2), 0)
        bad = bytearray(encoded(12, 3))
        bad[0] = 2
        observe("incompatible-version", bytes(bad), 1)
        port = receiver[2]
        stop_worker(receiver)
        receiver = None
        observe("receiver-offline", encoded(42, 3), 2)
        receiver = start_worker(ctx, library, "receiver", port=port)
        observe("receiver-restarted", encoded(42, 3), 0)
    finally:
        lib.demo_close()
        try:
            stop_worker(gateway)
        finally:
            stop_worker(receiver)
    require(pins == {**{name: digest(source / name) for name in (CORE, HEADER)},
                     "demo_bridge.c": digest(BRIDGE)}, "Source changed during run")
    require(subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
            == revision, "Source revision changed")
    report = {"schema": SCHEMA, "source_commit": revision, "source_sha256": pins,
              "bridge_sha256": digest(library), "transport": "TCP_LOOPBACK",
              "execution": "LOCAL_PROCESSES", "records": records, "result": "PASS_SCOPED",
              "target_firmware": "NOT RUN", "physical_hardware": "NOT RUN",
              "acceptance": "NOT RUN"}
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.source, args.output), indent=2))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        import traceback
        traceback.print_exc()
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
