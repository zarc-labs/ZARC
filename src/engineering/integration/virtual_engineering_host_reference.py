# SPDX-License-Identifier: Apache-2.0
"""Portable, fictional media-library reference calculation; no vehicle integration."""
from __future__ import annotations

import platform
import sys
from .virtual_engineering_project import _fields, _require
from ..local_exchange.serialization import sha256_object

SPECIMEN = "zarc.media-library-reference/1"


def summarize_tracks(tracks):
    _require(type(tracks) is list and len(tracks) <= 4096, "track count")
    ids = set()
    total = known = 0
    for track in tracks:
        _fields(track, "id durationMs", "track")
        key, duration = track["id"], track["durationMs"]
        _require(type(key) is str and 0 < len(key) <= 128 and key not in ids, "track identity")
        ids.add(key)
        _require(duration is None or (type(duration) is int and 0 <= duration <= 86_400_000),
                 "track duration")
        if duration is not None:
            total += duration
            known += 1
    return {"tracks": len(tracks), "knownDurations": known, "missingDurations": len(tracks) - known,
            "totalKnownDurationMs": total}


def observe_local_reference():
    tracks = [{"id": "fiction-a", "durationMs": 120_000},
              {"id": "fiction-b", "durationMs": 0},
              {"id": "fiction-c", "durationMs": None},
              {"id": "fiction-d", "durationMs": 45_500}]
    expected = {"tracks": 4, "knownDurations": 3, "missingDurations": 1,
                "totalKnownDurationMs": 165_500}
    actual = summarize_tracks(tracks)
    return {"format": SPECIMEN, "host": {"system": platform.system(), "release": platform.release(),
                                         "python": platform.python_version(),
                                         "implementation": sys.implementation.name},
            "inputDigest": sha256_object(tracks), "expected": expected, "actual": actual,
            "result": "PASS" if actual == expected else "FAIL",
            "scope": "local Python media-library calculation only",
            "independentQualification": "NOT RUN"}
