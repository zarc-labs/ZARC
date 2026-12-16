"""Bounded local QMP pause/resume for a coordinator-owned QEMU fixture."""
# SPDX-License-Identifier: Apache-2.0
import json
import os
import socket
import time

from ._utilities import require

MAX_REPLY = 65536
MAX_MESSAGES = 32
TIMEOUT = 2.0


def available():
    return os.name == "posix" and hasattr(socket, "AF_UNIX")


def change(path, operation):
    """Return only a QMP-confirmed VM state. No arbitrary monitor commands."""
    require(available(), "local QMP requires a POSIX Unix socket")
    require(operation in ("pause", "resume"), "unsupported QMP operation")
    deadline = time.monotonic() + TIMEOUT
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        pending = bytearray()

        def remaining():
            left = deadline - time.monotonic()
            require(left > 0, "QMP response timed out")
            connection.settimeout(left)

        def message():
            while b"\n" not in pending:
                remaining()
                data = connection.recv(4096)
                require(bool(data), "QMP disconnected")
                pending.extend(data)
                require(len(pending) <= MAX_REPLY, "QMP reply exceeds bound")
            index = pending.index(b"\n")
            raw = bytes(pending[:index])
            del pending[:index+1]
            value = json.loads(raw)
            require(type(value) is dict, "invalid QMP message")
            return value

        def request(name, identity):
            remaining()
            connection.sendall(json.dumps({"execute": name, "id": identity}).encode() + b"\n")
            for _ in range(MAX_MESSAGES):
                reply = message()
                if "event" in reply:
                    continue
                require(reply.get("id") == identity and "error" not in reply
                        and "return" in reply, "QMP command refused or malformed")
                return reply["return"]
            raise ValueError("QMP event inventory exceeded")

        def status(identity):
            value = request("query-status", identity)
            require(type(value) is dict and type(value.get("running")) is bool
                    and type(value.get("status")) is str, "invalid VM status")
            if value["running"] and value["status"] == "running":
                return "RUNNING"
            if not value["running"] and value["status"] in ("paused", "prelaunch"):
                return "PAUSED"
            raise ValueError("VM state does not admit pause or resume")

        remaining()
        connection.connect(os.fspath(path))
        require("QMP" in message(), "missing QMP greeting")
        request("qmp_capabilities", 1)
        before = status(2)
        target = "PAUSED" if operation == "pause" else "RUNNING"
        if before != target:
            request("stop" if operation == "pause" else "cont", 3)
        require(status(4) == target, "requested VM state not confirmed")
        return target
