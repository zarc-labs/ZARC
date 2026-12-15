# SPDX-License-Identifier: Apache-2.0
"""Selected host process isolation fixture; no vehicle or arbitrary code execution."""
import multiprocessing as mp
from time import monotonic_ns, sleep

MAX_BYTES = 65536
MAX_SERVICES = 8
MAX_DEADLINE_MS = 5000


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _worker(connection, capacity):
    # Each worker owns a real bounded pool in its own address space.
    pool = bytearray(capacity)
    try:
        connection.send("READY")
        while True:
            sequence, operation, units = connection.recv()
            if operation == "hold":
                sleep(10)  # fixed benign deadline-expiry fixture
                continue  # hold: skip work and let the client deadline expire
            if units > len(pool):
                status, value = "RESOURCE_EXHAUSTED", None
            else:
                for i in range(units):
                    pool[i] = i % 256
                status, value = "OK", sum(pool[:units])
            connection.send((sequence, status, value, monotonic_ns()))
    except (EOFError, BrokenPipeError):
        pass
    finally:
        connection.close()


class HostIsolation:
    """One serialized owner, one bounded pending operation per allocated process.

    Pool refusal is cooperative, not proof of OS-wide memory enforcement.
    This selected host fixture does not admit dependent functions or hardware.
    """
    def __init__(self, allocations):
        if not isinstance(allocations, dict) or not 2 <= len(allocations) <= MAX_SERVICES:
            raise ValueError("invalid independent service inventory")
        self._policy = {}
        for name, row in allocations.items():
            if (not isinstance(name, str) or not name.isascii() or not name.isidentifier()
                    or len(name) > 64 or not isinstance(row, dict)
                    or set(row) != {"pool_bytes", "deadline_ms", "max_restarts"}
                    or not _integer(row["pool_bytes"], 1, MAX_BYTES)
                    or not _integer(row["deadline_ms"], 1, MAX_DEADLINE_MS)
                    or not _integer(row["max_restarts"], 0, 8)):
                raise ValueError("invalid isolation allocation")
            self._policy[name] = dict(row)
        self._ctx = mp.get_context("spawn")
        self._generation = dict.fromkeys(self._policy, 0)
        self._sequence = dict.fromkeys(self._policy, 0)
        self._live = {}
        self._pending = {}

    def start(self, name):
        policy = self._policy[name]
        if name in self._live or self._generation[name] >= 1 + policy["max_restarts"]:
            raise ValueError("service active or restart budget exhausted")
        parent, child = self._ctx.Pipe()
        process = self._ctx.Process(target=_worker, args=(child, policy["pool_bytes"]))
        try:
            process.start()
        except BaseException:
            parent.close()
            child.close()
            raise
        child.close()
        self._live[name] = (process, parent)
        self._generation[name] += 1
        try:
            if not parent.poll(5) or parent.recv() != "READY":
                raise ValueError("worker readiness unavailable")
        except (ValueError, EOFError, OSError):
            self._reap(name)
            raise ValueError("worker readiness unavailable") from None
        return self._generation[name]

    def submit(self, name, operation, units):
        if operation not in ("work", "hold") or not _integer(units, 0, MAX_BYTES):
            raise ValueError("unsupported fixture operation")
        if name not in self._live:
            return "UNAVAILABLE"
        if name in self._pending:
            return "RESOURCE_EXHAUSTED"
        self._sequence[name] += 1
        sequence = self._sequence[name]
        begin = monotonic_ns()
        deadline = begin + self._policy[name]["deadline_ms"] * 1000000
        self._pending[name] = (sequence, begin, deadline)
        try:
            self._live[name][1].send((sequence, operation, units))
        except (EOFError, OSError):
            self._reap(name)
            return "UNAVAILABLE"
        return "OK"

    def collect(self, name):
        if name not in self._pending:
            raise ValueError("no pending operation")
        sequence, begin, deadline = self._pending[name]
        process, connection = self._live[name]
        status, value, completed = "TIMEOUT", None, None
        try:
            remaining = max(0, deadline - monotonic_ns()) / 1000000000
            if connection.poll(remaining):
                received, status, value, completed = connection.recv()
                if (received != sequence or status not in ("OK", "RESOURCE_EXHAUSTED")
                        or type(completed) is not int or completed < begin):
                    status, value, completed = "FAILED", None, None
                elif completed > deadline:
                    status, value = "TIMEOUT", None
        except (EOFError, OSError):
            status, value = "FAILED", None
        generation = self._generation[name]
        pid = process.pid
        if status != "OK":
            self._reap(name)
        else:
            del self._pending[name]
        return {"service": name, "generation": generation, "pid": pid,
                "sequence": sequence, "status": status, "value": value,
                "elapsed_ns": None if completed is None else completed - begin,
                "deadline_ns": deadline - begin, "scope": "SYNTHETIC_HOST_PROCESS",
                "acceptance": "NOT RUN"}

    def _reap(self, name):
        process, connection = self._live[name]
        if process.is_alive():
            process.terminate()
            process.join(1)
        if process.is_alive():
            process.kill()
            process.join(1)
        if process.is_alive():
            raise RuntimeError("worker cleanup unconfirmed")
        process.join()
        connection.close()
        process.close()
        del self._live[name]
        self._pending.pop(name, None)

    def close(self):
        for name in tuple(self._live):
            self._reap(name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
