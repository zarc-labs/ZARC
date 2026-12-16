# SPDX-License-Identifier: Apache-2.0
"""Require real guest observations of both independent zones, in order."""
import re
import sys
from pathlib import Path

def verify(raw):
    if len(raw)>16*1024*1024 or "ZARC-P01-HPC FAIL" in raw:
        raise ValueError("invalid or failed guest log")
    if raw.count("ZARC-P01-HPC READY runtime=1 zones=2") != 1:
        raise ValueError("missing or duplicate guest readiness")
    seen={role:[] for role in ("front","rear")}
    for line in raw.splitlines():
        if line.startswith("ZARC-P01-HPC ") and " STATE " in line:
            m=re.fullmatch(r"ZARC-P01-HPC (front|rear) STATE ([01]) seq=([1-9][0-9]*) delivered=([1-9][0-9]*)",line)
            if not m:
                raise ValueError("malformed guest observation")
            role,v,seq,delivered=m.groups()
            seen[role].append((int(v),int(seq),int(delivered)))
    for role,rows in seen.items():
        if [r[0] for r in rows] != [0,1,0] or any(
            b[1]<=a[1] or b[2]<=a[2] for a,b in zip(rows,rows[1:])):
            raise ValueError(f"{role}: incomplete or unordered native guest sequence")

if __name__=="__main__":
    verify(Path(sys.argv[1]).read_text(encoding="utf-8",errors="strict"))
