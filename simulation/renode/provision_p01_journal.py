# SPDX-License-Identifier: MIT
"""Explicitly provision an empty P01 POSIX journal. Never overwrite media."""
import argparse
import os
from pathlib import Path

SLOT_SIZE = 40
MAX_SLOTS = 1024


def provision(path, slots):
    if type(slots) is not int or not 1 <= slots <= MAX_SLOTS:
        raise ValueError("slots must be in [1, 1024]")
    path = Path(path)
    with path.open("xb") as stream:
        stream.write(b"\xff" * (slots * SLOT_SIZE))
        stream.flush()
        os.fsync(stream.fileno())
    # Persist the new directory entry on the admitted POSIX filesystem.
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--slots", type=int, default=128)
    args = parser.parse_args()
    provision(args.path, args.slots)
