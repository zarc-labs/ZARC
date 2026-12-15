# SPDX-License-Identifier: Apache-2.0
"""Local diagnostic audit retention; no active ECU or write authority."""
import json
import os
from pathlib import Path
import re
from engineering.local_exchange.serialization import sha256_object


class DiagnosticJournal:
    def __init__(self, directory):
        self._directory = Path(directory)
        if not self._directory.is_dir() or self._directory.is_symlink():
            raise ValueError("Select an existing private local journal directory")

    def retain(self, identity, record):
        if type(identity) is not str or re.fullmatch(r"[a-f0-9]{32}",identity) is None:
            raise ValueError("Invalid journal identity")
        envelope = {"record":record,"record_sha256":sha256_object(record)}
        raw = json.dumps(envelope,sort_keys=True,allow_nan=False).encode("utf-8")
        if len(raw) > 65536:
            raise ValueError("Journal entry exceeds capacity")
        path = self._directory / (identity + ".json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        return envelope["record_sha256"]

    def read(self, identity):
        if type(identity) is not str or re.fullmatch(r"[a-f0-9]{32}",identity) is None:
            raise ValueError("Invalid journal identity")
        path = self._directory / (identity + ".json")
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 65536:
            raise ValueError("Invalid journal file")
        envelope = json.loads(path.read_bytes())
        if (type(envelope) is not dict or set(envelope) != {"record","record_sha256"}
                or sha256_object(envelope["record"]) != envelope["record_sha256"]):
            raise ValueError("Journal integrity mismatch")
        return envelope
