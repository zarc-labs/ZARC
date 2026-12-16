"""Durable host-only state transitions for the synthetic deployment model."""
# SPDX-License-Identifier: Apache-2.0
from dataclasses import asdict
import sqlite3
from pathlib import Path
from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes
from engineering.platform.oci_layout import json_object
from .composition import is_valid_identifier, is_bounded_integer
from .deployment import State, valid_digest

FIELDS = set(State.__dataclass_fields__)


def _validate(s):
    if not isinstance(s, State) or not valid_digest(s.active_digest) or not is_bounded_integer(s.active_counter):
        raise ValueError("invalid active deployment state")
    for d, c in ((s.pending_digest, s.pending_counter), (s.previous_digest, s.previous_counter)):
        if (d is None) != (c is None) or (d is not None and
                (not valid_digest(d) or not is_bounded_integer(c))):
            raise ValueError("invalid deployment identity pair")
    if s.phase == "READY":
        if s.pending_digest is not None or s.previous_digest is not None:
            raise ValueError("unexpected pending deployment")
    elif s.phase == "STAGED":
        if s.pending_digest is None or s.previous_digest is not None:
            raise ValueError("invalid staged deployment")
    elif s.phase in ("HEALTH_PENDING", "RECOVERY_BLOCKED"):
        if (s.pending_digest is None or s.previous_digest != s.active_digest
                or s.previous_counter != s.active_counter):
            raise ValueError("invalid recovery identity")
    else:
        raise ValueError("unknown deployment phase")
    if s.pending_counter is not None and s.pending_counter <= s.active_counter:
        raise ValueError("non-increasing pending counter")


def _transition(old, new):
    _validate(old)
    _validate(new)
    old_pair = (old.active_digest, old.active_counter)
    new_pair = (new.active_digest, new.active_counter)
    pending = (old.pending_digest, old.pending_counter)
    if old.phase == "READY":
        return new.phase == "STAGED" and new_pair == old_pair
    if old.phase == "STAGED":
        return (new.phase == "HEALTH_PENDING" and new_pair == old_pair
                and (new.pending_digest, new.pending_counter) == pending)
    if old.phase == "HEALTH_PENDING":
        return ((new.phase == "READY" and new_pair in (old_pair, pending)) or
                (new.phase == "RECOVERY_BLOCKED" and new_pair == old_pair
                 and (new.pending_digest, new.pending_counter) == pending))
    return new.phase == "READY" and new_pair == old_pair


class DeploymentJournal:
    """Trusted local directory and single allocated deployment unit; no flash I/O."""
    def __init__(self, path, *, unit, configuration_sha256):
        if not is_valid_identifier(unit) or not valid_digest(configuration_sha256):
            raise ValueError("invalid journal allocation")
        path = Path(path)
        if path.is_symlink() or not path.parent.is_dir():
            raise ValueError("untrusted journal path")
        self.path, self.unit, self.configuration = path, unit, configuration_sha256

    def _connect(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY CHECK(id=1), "
                   "unit TEXT NOT NULL, config TEXT NOT NULL, sequence INTEGER NOT NULL, "
                   "state BLOB NOT NULL, digest TEXT NOT NULL)")
        return db

    def _read(self, db):
        row = db.execute("SELECT unit,config,sequence,state,digest FROM checkpoint WHERE id=1").fetchone()
        if row is None:
            raise ValueError("journal uninitialized")
        unit, config, sequence, raw, digest = row
        if (unit != self.unit or config != self.configuration or not is_bounded_integer(sequence)
                or not isinstance(raw, bytes) or sha256_bytes(raw) != digest):
            raise ValueError("journal identity or integrity mismatch")
        item = json_object(raw)
        if set(item) != FIELDS:
            raise ValueError("invalid journal schema")
        state = State(**item)
        _validate(state)
        return sequence, state

    def initialize(self, state):
        _validate(state)
        if state.phase != "READY":
            raise ValueError("initial state must be accepted")
        raw = canonical_bytes(asdict(state))
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM checkpoint").fetchone():
                raise ValueError("journal already initialized")
            db.execute("INSERT INTO checkpoint VALUES (1,?,?,?,?,?)",
                       (self.unit, self.configuration, 0, raw, sha256_bytes(raw)))
            db.commit()
        finally:
            db.close()

    def load(self):
        db = self._connect()
        try:
            return self._read(db)
        finally:
            db.close()

    def commit(self, expected_sequence, next_state):
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            sequence, old = self._read(db)
            if (type(expected_sequence) is not int or sequence != expected_sequence
                    or not is_bounded_integer(sequence + 1) or not _transition(old, next_state)):
                raise ValueError("stale or invalid deployment transition")
            raw = canonical_bytes(asdict(next_state))
            db.execute("UPDATE checkpoint SET sequence=?, state=?, digest=? WHERE id=1",
                       (sequence + 1, raw, sha256_bytes(raw)))
            db.commit()
            return sequence + 1
        finally:
            db.close()

    def reconcile_restart(self, observed_digest):
        sequence, state = self.load()
        # A caller-supplied actual identity is required; absence never implies health.
        if not valid_digest(observed_digest):
            disposition = "UNAVAILABLE"
        elif state.phase == "READY" and observed_digest == state.active_digest:
            disposition = "ACCEPTED_IDENTITY_OBSERVED"
        elif state.phase == "STAGED" and observed_digest == state.active_digest:
            disposition = "STAGED_RECOVERABLE"
        elif state.phase in ("STAGED", "HEALTH_PENDING") and observed_digest == state.pending_digest:
            disposition = "TRIAL_HEALTH_PENDING"
        elif state.phase in ("HEALTH_PENDING", "RECOVERY_BLOCKED") and observed_digest == state.previous_digest:
            disposition = "RECOVERY_IDENTITY_OBSERVED_REVIEW_REQUIRED"
        else:
            disposition = "UNAVAILABLE"
        return {"unit": self.unit, "configuration_sha256": self.configuration, "sequence": sequence,
                "phase": state.phase, "observed_digest": observed_digest if valid_digest(observed_digest) else None,
                "disposition": disposition, "physical_activation_authority": False, "acceptance": "NOT RUN"}
