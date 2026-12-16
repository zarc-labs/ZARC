# SPDX-License-Identifier: Apache-2.0
"""Stream an independent instrument's normalized edge export into timing pairs."""
import hashlib
from itertools import zip_longest

from .physical_records import digest, integer, require

MAX_LINE = 128


def edge_rows(path, *, start, stop, expected_sha256):
    """Parse bounded canonical ASCII event rows: index,timestamp_ns,event,count.

    BEGIN and END delimit the capture. RELEASE and COMPLETE identify mapped
    marker transitions emitted by the selected target, captured by the independent
    instrument. The count field is zero except END, which records instrument
    losses and must also be zero. Export normalization and marker placement
    must be independently reviewed; this is not an instrument driver or
    authentication of physical origin. The actual input bytes are hashed.
    One outstanding task is supported; overlap or missing edges are refused.
    """
    require(integer(start) and integer(stop) and start < stop
            and digest(expected_sha256), "invalid capture binding")
    require(not path.is_symlink() and path.is_file(), "invalid capture file")
    sha = hashlib.sha256()
    index, pairs = 0, 0
    last, release = None, None
    ended = False
    with path.open("rb") as stream:
        while True:
            raw = stream.readline(MAX_LINE + 1)
            if not raw:
                break
            require(len(raw) <= MAX_LINE and raw.endswith(b"\n"), "invalid capture line length")
            sha.update(raw)
            fields = raw[:-1].decode("ascii").split(",")
            require(len(fields) == 4, "invalid capture fields")
            number, timestamp, event, count = fields
            for value in (number, timestamp, count):
                require(value.isdecimal() and len(value) <= 19
                        and str(int(value)) == value and integer(int(value)),
                        "invalid capture integer")
            number, timestamp, count = int(number), int(timestamp), int(count)
            require(number == index and not ended and (last is None or timestamp >= last),
                    "capture sequence or clock fault")
            if index == 0:
                require(event == "BEGIN" and timestamp == start and count == 0,
                        "capture start mismatch")
            elif event == "RELEASE":
                require(count == 0 and release is None and start <= timestamp < stop,
                        "overlap or out-of-window release")
                release = timestamp
            elif event == "COMPLETE":
                require(count == 0 and release is not None and timestamp >= release,
                        "unpaired completion")
                yield pairs, release, timestamp
                pairs += 1
                release = None
            elif event == "END":
                require(count == 0 and release is None and timestamp >= stop and pairs > 0,
                        "capture loss, incomplete pair or premature end")
                ended = True
            else:
                raise ValueError("unexpected capture event")
            index += 1
            last = timestamp
    require(ended and sha.hexdigest() == expected_sha256, "incomplete capture or digest mismatch")


def reconcile_edges(path, timing_rows, *, start, stop, expected_sha256):
    """Require independent edge-derived rows and declared timing CSV to match.

    The consumer must exhaust the iterator before issuing any verdict.
    """
    missing = object()
    for derived, declared in zip_longest(
            edge_rows(path, start=start, stop=stop, expected_sha256=expected_sha256),
            timing_rows, fillvalue=missing):
        require(derived is not missing and declared is not missing and derived == declared,
                "independent edges and timing rows disagree")
        yield derived
