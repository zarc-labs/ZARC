# SPDX-License-Identifier: Apache-2.0
"""Bounded redundant host storage for one explicitly allocated persistent block."""
from copy import deepcopy
from contextlib import contextmanager
import stat
import json
import os
from pathlib import Path
import re
import tempfile

from engineering.local_exchange.serialization import canonical_bytes, sha256_object

MAX_PAYLOAD = 65536
MAX_RECORD = 2 * MAX_PAYLOAD + 2048
MAX_GENERATION = (1 << 31) - 1


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)



def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _exact(value, fields):
    return type(value) is dict and set(value) == set(fields)


def _decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate record field")
            result[key] = value
        return result
    return json.loads(raw.decode("ascii"), object_pairs_hook=pairs)


class PersistentBlock:
    """Two data slots with cooperative advisory locking in a trusted private POSIX directory.

    Integrity detects accidental corruption, not malicious alteration or
    rollback. An external generation floor may restrict admitted recovery.
    No filesystem power-loss or target endurance qualification is inferred.
    """

    def __init__(self, directory, policy, *, expected_policy_sha256):
        _check(_exact(policy, ("schema", "identity", "versions", "default_version",
                              "default_hex", "transitions", "write_budget"))
               and policy["schema"] == "zarc.persistent-block-policy/1"
               and isinstance(policy["identity"], str)
               and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", policy["identity"])
               and sha256_object(policy) == expected_policy_sha256, "invalid or unpinned policy")
        versions = policy["versions"]
        _check(type(versions) is dict and 1 <= len(versions) <= 16
               and all(isinstance(k, str) and re.fullmatch(r"[1-9][0-9]{0,5}", k)
                       and _integer(v, 1, MAX_PAYLOAD) for k, v in versions.items()),
               "invalid schema inventory")
        _check(isinstance(policy["default_version"], str) and policy["default_version"] in versions,
               "unknown default schema")
        default = policy["default_hex"]
        _check(isinstance(default, str) and len(default) <= 2*versions[policy["default_version"]]
               and re.fullmatch(r"(?:[a-f0-9]{2})*", default), "invalid default bytes")
        edges = policy["transitions"]
        _check(type(edges) is list and len(edges) <= 64
               and all(type(edge) is list and len(edge) == 2
                       and all(isinstance(v, str) and v in versions for v in edge)
                       and edge[0] != edge[1] for edge in edges)
               and len({tuple(edge) for edge in edges}) == len(edges), "invalid transition inventory")
        _check(_integer(policy["write_budget"], 1, MAX_GENERATION), "invalid write budget")
        self._directory = Path(directory)
        _check(os.name == "posix" and self._directory.is_dir() and not self._directory.is_symlink(),
               "selected storage requires a private POSIX directory")
        self._policy = deepcopy(policy)
        self._policy_sha256 = expected_policy_sha256
        self._busy = False

    @property
    def policy(self):
        """Return a detached allocation, not mutable admitted state."""
        return deepcopy(self._policy)

    @property
    def policy_sha256(self):
        return self._policy_sha256

    @property
    def directory(self):
        return self._directory

    def _path(self, index):
        return self._directory / ("block-%s-%d.json" % (self._policy["identity"], index))

    def _record(self, generation, version, payload):
        _check(isinstance(version, str) and version in self._policy["versions"]
               and type(payload) is bytes and len(payload) <= self._policy["versions"][version],
               "payload outside schema allocation")
        body = {"schema": "zarc.persistent-block/1", "policy_sha256": self._policy_sha256,
                "generation": generation, "version": version, "payload_hex": payload.hex()}
        return canonical_bytes({**body, "integrity_sha256": sha256_object(body)})

    def _read_slot(self, index):
        path = self._path(index)
        try:
            if path.is_symlink():
                return "CORRUPT", None
            if not path.exists():
                return "MISSING", None
            if not path.is_file():
                return "CORRUPT", None
            with path.open("rb") as stream:
                raw = stream.read(MAX_RECORD + 1)
            _check(0 < len(raw) <= MAX_RECORD, "invalid record size")
            data = _decode(raw)
            _check(_exact(data, ("schema", "policy_sha256", "generation", "version",
                                 "payload_hex", "integrity_sha256")), "record shape")
            digest = data.pop("integrity_sha256")
            _check(data["schema"] == "zarc.persistent-block/1"
                   and data["policy_sha256"] == self._policy_sha256
                   and _integer(data["generation"], 1, self._policy["write_budget"])
                   and sha256_object(data) == digest, "record integrity or identity")
            version, payload = data["version"], data["payload_hex"]
            _check(isinstance(version, str) and version in self._policy["versions"]
                   and isinstance(payload, str) and len(payload) <= 2*self._policy["versions"][version]
                   and re.fullmatch(r"(?:[a-f0-9]{2})*", payload), "invalid payload")
            return "VALID", {"generation": data["generation"], "version": version,
                             "payload": bytes.fromhex(payload), "slot": index}
        except (OSError, ValueError, UnicodeError, TypeError, RecursionError):
            return "CORRUPT", None

    @contextmanager
    def _locked(self, *, exclusive):
        # The private directory must be managed by the storage owner. Do not
        # unlink the lock file during service lifetime: its inode is the lock.
        import fcntl
        path = self._directory / ("block-%s.lock" % self._policy["identity"])
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0), 0o600)
        try:
            _check(stat.S_ISREG(os.fstat(fd).st_mode), "invalid block lock")
            try:
                fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("persistent block busy") from exc
            yield
        finally:
            os.close(fd)

    def read(self, *, minimum_generation=0):
        with self._locked(exclusive=False):
            return self._read(minimum_generation=minimum_generation)

    def _read(self, *, minimum_generation=0):
        _check(_integer(minimum_generation, 0, MAX_GENERATION), "invalid generation floor")
        slots = [self._read_slot(i) for i in range(2)]
        statuses = [state for state, _ in slots]
        valid = sorted((value for state, value in slots if state == "VALID"),
                       key=lambda item: item["generation"], reverse=True)
        result = {"status": "UNAVAILABLE", "reason": None, "generation": None,
                  "version": None, "payload": None, "slot": None, "slots": statuses,
                  "policy_sha256": self._policy_sha256, "acceptance": "NOT RUN"}
        if not valid:
            if statuses == ["MISSING", "MISSING"] and minimum_generation == 0:
                result.update(status="DEFAULT_UNCOMMITTED", generation=0,
                              version=self._policy["default_version"],
                              payload=bytes.fromhex(self._policy["default_hex"]))
            else:
                result["reason"] = "no admitted persistent copy"
            return result
        newest = valid[0]
        if len(valid) == 2 and valid[1]["generation"] != newest["generation"] - 1:
            result["reason"] = "conflicting or nonconsecutive generations"
            return result
        if newest["generation"] < minimum_generation:
            result["reason"] = "generation below external recovery floor"
            return result
        result.update(newest)
        result["status"] = "VALID" if len(valid) == 2 or (
            newest["generation"] == 1 and "CORRUPT" not in statuses) else "RECOVERED_DEGRADED"
        return result

    def _persist(self, index, raw):
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self._directory, delete=False) as stream:
                temp = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self._path(index))
            try:
                descriptor = os.open(self._directory, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            except (PermissionError, OSError):
                pass  # Directory fsync is not supported on all platforms
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def write(self, payload, *, expected_generation, authorized, recovery_authorized=False):
        if self._busy:
            raise ValueError("reentrant block operation")
        _check(authorized is True and _integer(expected_generation, 0, MAX_GENERATION),
               "write not authorized")
        with self._locked(exclusive=True):
            state = self._read(minimum_generation=expected_generation)
            return self._commit(state, state["version"], payload, expected_generation, recovery_authorized)

    def migrate(self, target_version, transform, *, expected_generation, authorized,
                recovery_authorized=False):
        if self._busy:
            raise ValueError("reentrant block operation")
        _check(authorized is True and _integer(expected_generation, 1, MAX_GENERATION)
               and callable(transform), "migration not authorized")
        with self._locked(exclusive=True):
            state = self._read(minimum_generation=expected_generation)
            _check(state["status"] in ("VALID", "RECOVERED_DEGRADED")
                   and state["generation"] == expected_generation
                   and (state["status"] != "RECOVERED_DEGRADED" or recovery_authorized is True)
                   and expected_generation < self._policy["write_budget"]
                   and [state["version"], target_version] in self._policy["transitions"],
                   "unsupported or stale schema transition")
            self._busy = True
            try:
                payload = transform(state["payload"])
            finally:
                self._busy = False
            return self._commit(state, target_version, payload, expected_generation, recovery_authorized)

    def _commit(self, state, version, payload, expected_generation, recovery_authorized):
        _check(state["generation"] == expected_generation
               and state["status"] in ("DEFAULT_UNCOMMITTED", "VALID", "RECOVERED_DEGRADED")
               and (state["status"] != "RECOVERED_DEGRADED" or recovery_authorized is True),
               "block recovery or generation conflict")
        generation = expected_generation + 1
        _check(generation <= self._policy["write_budget"], "logical write budget exhausted")
        raw = self._record(generation, version, payload)
        index = 0 if state["slot"] is None else 1 - state["slot"]
        self._busy = True
        try:
            try:
                self._persist(index, raw)
            except OSError:
                # The rename may have completed before a later failure. Never
                # assert success or blindly retry; caller reopens and reconciles.
                return {"status": "COMPLETION_UNKNOWN", "generation": None,
                        "acceptance": "NOT RUN"}
            recovered = self._read(minimum_generation=generation)
            if (recovered["generation"] != generation or recovered["version"] != version
                    or recovered["payload"] != payload):
                return {"status": "COMPLETION_UNKNOWN", "generation": None,
                        "acceptance": "NOT RUN"}
            return {**recovered, "write_result": "HOST_SYNC_AND_READBACK"}
        finally:
            self._busy = False
