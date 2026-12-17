# SPDX-License-Identifier: Apache-2.0
"""Transactional artifact installation for an isolated local virtual unit.

Uses the existing signed admission and deployment journal state machine.
The selected image is data exposed to a separately admitted virtual loader;
this module never executes files, flashes devices or grants boot authority.
SQLite FULL durability assumes a trusted local filesystem and owner.
"""
from contextlib import contextmanager
from dataclasses import asdict

import re
import sqlite3

from engineering.local_exchange.serialization import canonical_bytes, sha256_bytes, sha256_object
from .deployment import State, activate, health
from .deployment_journal import DeploymentJournal, _transition, _validate
from .update_admission import admit_update

MAX_BYTES = 32 * 1024 * 1024


class VirtualArtifactDeployment:
    """One explicitly allocated unit; at most two immutable image payloads."""

    def __init__(self, path, *, unit, configuration_sha256):
        self._journal = DeploymentJournal(
            path, unit=unit, configuration_sha256=configuration_sha256)

    @contextmanager
    def _transaction(self):
        db = self._journal._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS image (digest TEXT PRIMARY KEY, payload BLOB NOT NULL)")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _digest(payload):
        if type(payload) is not bytes or not 1 <= len(payload) <= MAX_BYTES:
            raise ValueError("invalid bounded artifact")
        return sha256_bytes(payload)

    def _image(self, db, digest):
        row = db.execute("SELECT length(payload) FROM image WHERE digest=?", (digest,)).fetchone()
        if row is None or not 1 <= row[0] <= MAX_BYTES:
            raise ValueError("missing or oversized installed artifact")
        payload, = db.execute("SELECT payload FROM image WHERE digest=?", (digest,)).fetchone()
        if self._digest(payload) != digest:
            raise ValueError("installed artifact identity mismatch")
        return payload

    def _read(self, db):
        sequence, state = self._journal._read(db)
        expected = {state.active_digest}
        if state.pending_digest is not None:
            if state.pending_digest == state.active_digest:
                raise ValueError("ambiguous pending artifact identity")
            expected.add(state.pending_digest)
        count, = db.execute("SELECT count(*) FROM image").fetchone()
        if count != len(expected):
            raise ValueError("unexpected installed artifact inventory")
        for digest in expected:
            self._image(db, digest)
        return sequence, state

    def _checkpoint(self, db, sequence, old, new):
        from .composition import is_bounded_integer
        if not is_bounded_integer(sequence + 1) or not _transition(old, new):
            raise ValueError("invalid deployment transition")
        raw = canonical_bytes(asdict(new))
        db.execute("UPDATE checkpoint SET sequence=?, state=?, digest=? WHERE id=1",
                   (sequence + 1, raw, sha256_bytes(raw)))
        return sequence + 1

    def initialize(self, artifact, *, counter):
        state = State(self._digest(artifact), counter)
        _validate(state)
        raw = canonical_bytes(asdict(state))
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM checkpoint").fetchone() or db.execute("SELECT 1 FROM image").fetchone():
                raise ValueError("deployment already initialized or contains residual media")
            db.execute("INSERT INTO image VALUES (?,?)", (state.active_digest, artifact))
            db.execute("INSERT INTO checkpoint VALUES (1,?,?,?,?,?)",
                       (self._journal.unit, self._journal.configuration, 0, raw, sha256_bytes(raw)))
        return 0

    def stage_signed(self, expected_sequence, *, metadata, signature, public_key,
                     artifact, policy, expected_policy_sha256, observed_units,
                     observed_hardware, maintenance_authorized):
        if maintenance_authorized is not True or not isinstance(policy, dict):
            raise ValueError("signed staging requires authorized local maintenance and policy")
        digest = self._digest(artifact)
        with self._transaction() as db:
            sequence, state = self._read(db)
            if type(expected_sequence) is not int or expected_sequence != sequence:
                raise ValueError("stale deployment checkpoint")
            if digest == state.active_digest or policy.get("target") != self._journal.unit:
                raise ValueError("unchanged artifact or wrong deployment unit")
            staged, proof = admit_update(
                state, metadata, signature, public_key, artifact, policy,
                expected_policy_sha256=expected_policy_sha256,
                observed_units=observed_units, observed_hardware=observed_hardware,
                configuration=self._journal.configuration)
            db.execute("INSERT INTO image VALUES (?,?)", (digest, artifact))
            self._image(db, digest)
            next_sequence = self._checkpoint(db, sequence, state, staged)
        return next_sequence, proof

    def select_trial(self, expected_sequence, *, maintenance_authorized):
        if maintenance_authorized is not True:
            raise ValueError("trial selection requires local maintenance authorization")
        with self._transaction() as db:
            sequence, state = self._read(db)
            if type(expected_sequence) is not int or sequence != expected_sequence:
                raise ValueError("stale deployment checkpoint")
            pending = activate(state, state.pending_digest)
            return self._checkpoint(db, sequence, state, pending)

    def selected_artifact(self):
        """Read actual selected bytes. Selection is not proof of guest execution."""
        with self._transaction() as db:
            sequence, state = self._read(db)
            if state.phase == "RECOVERY_BLOCKED":
                raise ValueError("deployment held pending recovery disposition")
            digest = state.pending_digest if state.phase == "HEALTH_PENDING" else state.active_digest
            payload = self._image(db, digest)
            return sequence, state.phase, digest, payload

    def complete_trial(self, expected_sequence, *, observed_artifact, healthy,
                       maintenance_authorized):
        """Accept or roll back a trial using independently supplied observations.

        On failure, retain both images and enter RECOVERY_BLOCKED. Reading the
        prior stored bytes does not establish restored guest identity or health.
        Recovery selection and confirmation are separate explicit operations.
        """
        if maintenance_authorized is not True or type(healthy) is not bool:
            raise ValueError("invalid trial disposition authority")
        observed_digest = self._digest(observed_artifact)
        with self._transaction() as db:
            sequence, state = self._read(db)
            if (type(expected_sequence) is not int or sequence != expected_sequence
                    or state.phase != "HEALTH_PENDING"
                    or observed_digest != state.pending_digest):
                raise ValueError("stale or inapplicable trial observation")
            result = health(state, healthy=healthy, observed_digest=observed_digest)
            next_sequence = self._checkpoint(db, sequence, state, result)
            if result.phase == "READY":
                db.execute("DELETE FROM image WHERE digest<>?", (result.active_digest,))
            return next_sequence

    def recovery_artifact(self, expected_sequence, *, maintenance_authorized):
        """Return the retained prior bytes without accepting a recovered state."""
        if maintenance_authorized is not True:
            raise ValueError("recovery selection requires local maintenance authorization")
        with self._transaction() as db:
            sequence, state = self._read(db)
            if (type(expected_sequence) is not int or sequence != expected_sequence
                    or state.phase != "RECOVERY_BLOCKED"):
                raise ValueError("stale or inapplicable recovery selection")
            return sequence, state.previous_digest, self._image(db, state.previous_digest)

    def confirm_recovery(self, expected_sequence, *, observed_artifact, healthy,
                         maintenance_authorized):
        """Commit recovery only after the external loader observes the prior image."""
        if maintenance_authorized is not True or healthy is not True:
            raise ValueError("recovery requires authorized, healthy observation")
        observed_digest = self._digest(observed_artifact)
        with self._transaction() as db:
            sequence, state = self._read(db)
            if (type(expected_sequence) is not int or sequence != expected_sequence
                    or state.phase != "RECOVERY_BLOCKED"
                    or observed_digest != state.previous_digest
                    or self._image(db, state.previous_digest) != observed_artifact):
                raise ValueError("stale or inapplicable recovery observation")
            restored = State(state.previous_digest, state.previous_counter)
            next_sequence = self._checkpoint(db, sequence, state, restored)
            db.execute("DELETE FROM image WHERE digest<>?", (restored.active_digest,))
            return next_sequence

    def inspect(self):
        """Read-only deployment summary; cannot initialize, stage or mutate the store."""
        path = self._journal.path
        if path.is_symlink() or not path.is_file():
            raise ValueError("existing trusted deployment store required")
        db = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro",
                             uri=True, isolation_level=None, timeout=5)
        try:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            sequence, state = self._read(db)
            return {"unit": self._journal.unit, "sequence": sequence,
                    "phase": state.phase, "accepted_digest": state.active_digest,
                    "pending_digest": state.pending_digest,
                    "artifact_integrity": "PASS",
                    "native_execution": "NOT RUN", "acceptance": "NOT RUN"}
        finally:
            db.close()

    def observation(self, *, source_commit):
        """Export a coherent, integrity-checked local virtual deployment snapshot.

        The trusted owner selects this existing store and declares the source
        revision. The read-only transaction cannot initialize the store, stage,
        activate or confirm recovery. Selected bytes are not observed execution.
        The export contains identities only, never payloads, keys or paths.
        """
        if not isinstance(source_commit, str) or not re.fullmatch(r"[a-f0-9]{40}", source_commit):
            raise ValueError("full declared source revision required")
        path = self._journal.path
        if path.is_symlink() or not path.is_file():
            raise ValueError("existing trusted deployment store required")
        db = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro",
                             uri=True, isolation_level=None, timeout=5)
        try:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            sequence, state = self._read(db)
            selected = (None if state.phase == "RECOVERY_BLOCKED" else
                        state.pending_digest if state.phase == "HEALTH_PENDING" else state.active_digest)
            record = {
                "schema": "zarc.virtual-deployment-observation/1",
                "scope": "LOCAL_VIRTUAL_ARTIFACT_STORE",
                "unit": self._journal.unit,
                "configuration_sha256": self._journal.configuration,
                "declared_source_commit": source_commit,
                "source_identity_verification": "CALLER_DECLARED",
                "sequence": sequence,
                "phase": state.phase,
                "accepted_digest": state.active_digest,
                "accepted_counter": state.active_counter,
                "pending_digest": state.pending_digest,
                "pending_counter": state.pending_counter,
                "selected_digest": selected,
                "artifact_integrity": "PASS",
                "observed_runtime_digest": None,
                "native_execution": "NOT RUN",
                "physical_activation_authority": False,
                "acceptance": "NOT RUN",
            }
            return {"record": record, "record_sha256": sha256_object(record)}
        finally:
            db.close()
