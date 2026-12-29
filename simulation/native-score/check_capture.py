# SPDX-License-Identifier: Apache-2.0
"""Selected native peer capture correlation; not middleware qualification."""
import re
import sys
from pathlib import Path


def sequences(path, prefix):
    raw = Path(path).read_bytes()
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("capture must contain 1..1048576 bytes")
    return [int(value) for value in re.findall(prefix + rb"(\d+)", raw)]


def verify(sent, received):
    if sent != list(range(30)) or len(received) < 5 or len(received) != len(set(received)):
        raise ValueError("invalid send inventory or receive count")
    if received != sorted(received) or not set(received) <= set(sent):
        raise ValueError("receive sequence does not match sent inventory")


def main():
    a, b, c, d = sys.argv[1:]
    verify(sequences(a, rb"Sending sample: "), sequences(b, rb"ZARC_SCORE_RX "))
    verify(sequences(c, rb"ZARC_SCORE_TX "), sequences(d, rb"Received sample: "))
    print("Selected bidirectional native sequence correlation: PASS; acceptance NOT RUN")


if __name__ == "__main__":
    main()
