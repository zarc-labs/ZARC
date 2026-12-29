# SPDX-License-Identifier: Apache-2.0
"""Exact native CAPI echo challenge transcript verification."""
import re
import sys
from pathlib import Path


def verify_capture(raw, nonce):
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise ValueError("expected 32 lowercase hexadecimal challenge characters")
    want = [f"ZARC_ADAPTIVE_RUNNING {nonce}"]
    want += [f"ZARC_ADAPTIVE_ECHO ZARC-{nonce}-{i}" for i in range(3)]
    want += ["ZARC_ADAPTIVE_COMPLETE"]
    if raw != ("\n".join(want) + "\n").encode("ascii"):
        raise ValueError("missing, stale or mismatched native CAPI transcript")


if __name__ == "__main__":
    path = Path(sys.argv[1])
    with path.open("rb") as stream:
        verify_capture(stream.read(4097), sys.argv[2])
    print("Selected CAPI execution state and method challenge: PASS; acceptance NOT RUN")
