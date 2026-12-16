# SPDX-License-Identifier: Apache-2.0
"""Durable, selected local calibration-data deployment; no executable loading.

The owning application must supply observed data and a health decision. File
identity is not hardware readback, production trust or independent acceptance.
A trusted, provisioned POSIX directory and SQLite journal are prerequisites.
"""
import os
from pathlib import Path
import stat
import tempfile

from engineering.local_exchange.serialization import sha256_bytes
from engineering.platform.oci_layout import json_object
from .composition import is_bounded_integer
from .deployment import State, activate, health, valid_digest
from .deployment_journal import DeploymentJournal
from .update_admission import admit_update

MAX_DATA = 4096
MAX_ARTIFACTS = 64
TARGET = "bench-calibration"


def decode_calibration(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_DATA:
        raise ValueError("invalid calibration data size")
    value = json_object(raw)
    if (type(value) is not dict or set(value) != {"schema", "scale_permille", "offset_mv"}
            or value["schema"] != "zarc.bench-calibration/1"
            or type(value["scale_permille"]) is not int
            or not 1 <= value["scale_permille"] <= 2000
            or type(value["offset_mv"]) is not int
            or not -1000 <= value["offset_mv"] <= 1000):
        raise ValueError("unadmitted calibration schema or range")
    return value


class CalibrationStore:
    def __init__(self, directory, *, configuration_sha256):
        self.root = Path(directory)
        if self.root.is_symlink() or not self.root.is_dir():
            raise ValueError("trusted existing data directory required")
        self.journal = DeploymentJournal(self.root / "deployment.sqlite",
            unit=TARGET, configuration_sha256=configuration_sha256)
        self.configuration = configuration_sha256

    def _path(self, digest):
        if not valid_digest(digest):
            raise ValueError("invalid data identity")
        return self.root / (digest + ".data")

    def read(self, digest):
        fd = os.open(self._path(digest), os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= MAX_DATA:
                raise ValueError("invalid retained artifact")
            raw = stream.read(MAX_DATA + 1)
        if sha256_bytes(raw) != digest:
            raise ValueError("retained artifact digest mismatch")
        decode_calibration(raw)
        return raw

    def _retain(self, raw):
        decode_calibration(raw)
        digest = sha256_bytes(raw)
        path = self._path(digest)
        if path.exists() or path.is_symlink():
            self.read(digest)
            return digest
        if sum(1 for _ in self.root.glob("*.data")) >= MAX_ARTIFACTS:
            raise ValueError("artifact retention budget exhausted")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                # Publish without replacing an existing content identity.
                os.link(temporary, path)
            except FileExistsError:
                self.read(digest)
            try:
                fd = os.open(self.root, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except (PermissionError, OSError):
                pass  # Directory fsync is not supported on all platforms
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self.read(digest)
        return digest

    def initialize(self, accepted_data, accepted_counter):
        if not is_bounded_integer(accepted_counter):
            raise ValueError("invalid accepted counter")
        digest = self._retain(accepted_data)
        self.journal.initialize(State(digest, accepted_counter))

    def stage(self, metadata, signature, public_key, data, policy, *,
              expected_policy_sha256, observed_units, observed_hardware,
              maintenance_authorized):
        if maintenance_authorized is not True:
            raise ValueError("explicit local maintenance admission required")
        decode_calibration(data)
        sequence, state = self.journal.load()
        self.read(state.active_digest)
        if sha256_bytes(data) == state.active_digest:
            raise ValueError("unchanged artifact identity")
        candidate, proof = admit_update(state, metadata, signature, public_key,
            data, policy, expected_policy_sha256=expected_policy_sha256,
            observed_units=observed_units, observed_hardware=observed_hardware,
            configuration=self.configuration)
        if proof["target"] != TARGET:
            raise ValueError("artifact outside allocated data target")
        digest = self._retain(data)
        if candidate.pending_digest != digest:
            raise ValueError("staged artifact identity mismatch")
        self.journal.commit(sequence, candidate)
        return proof

    def trial(self):
        sequence, state = self.journal.load()
        if state.phase not in ("STAGED", "HEALTH_PENDING"):
            raise ValueError("no admitted trial")
        self.read(state.active_digest)
        raw = self.read(state.pending_digest)
        if state.phase == "STAGED":
            self.journal.commit(sequence, activate(state, sha256_bytes(raw)))
        # Caller may inspect/load these data; no arbitrary code is executed.
        return raw

    def accepted(self):
        _, state = self.journal.load()
        if state.phase != "READY":
            raise ValueError("deployment not in accepted state")
        return self.read(state.active_digest)

    def recovery_data(self):
        _, state = self.journal.load()
        if state.phase not in ("HEALTH_PENDING", "RECOVERY_BLOCKED"):
            raise ValueError("no pending recovery")
        return self.read(state.previous_digest)

    def resolve(self, observed_data, *, healthy, observed_recovery=None):
        sequence, state = self.journal.load()
        decode_calibration(observed_data)
        digest = sha256_bytes(observed_data)
        if state.phase != "HEALTH_PENDING" or self.read(state.pending_digest) != observed_data:
            raise ValueError("trial data identity mismatch")
        recovery_digest = None
        if observed_recovery is not None:
            decode_calibration(observed_recovery)
            if healthy is not False or self.read(state.previous_digest) != observed_recovery:
                raise ValueError("recovery data identity mismatch")
            recovery_digest = sha256_bytes(observed_recovery)
        next_state = health(state, healthy=healthy, observed_digest=digest,
                            recovery_digest=recovery_digest)
        self.journal.commit(sequence, next_state)
        return next_state.phase

    def confirm_recovery(self, observed_data):
        sequence, state = self.journal.load()
        if state.phase != "RECOVERY_BLOCKED" or self.read(state.previous_digest) != observed_data:
            raise ValueError("unconfirmed recovery data")
        self.journal.commit(sequence, State(state.previous_digest, state.previous_counter))
        return "READY"
