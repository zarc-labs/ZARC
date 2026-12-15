# SPDX-License-Identifier: Apache-2.0
"""Verify selected native owner-loop observations, not physical WCET."""
import re
ROLES=("front","rear","body","power")
PATTERN=re.compile(r"ZARC-P01-METRIC (front|rear|body|power) generation=(\d+) elapsed_ms=(\d+) pending=(\d+) peak=(\d+) capacity=(\d+) stack_free=(\d+) refused=(\d+) expired=(\d+) dropped=(\d+)")
# Failure markers in these captures are hyphen-joined (STORAGE-FAIL) or end the
# line, so match the token rather than a spaced substring.
FAIL_TOKEN=re.compile(r"(?<![A-Za-z0-9])FAIL(?![A-Za-z0-9])")
def verify(directory):
    report={}
    for role in ROLES:
        p=directory/(role+".uart")
        if not p.is_file() or p.stat().st_size>16*1024*1024:
            raise ValueError(f"{role}: capture absent or oversized")
        text=p.read_text(encoding="utf-8")
        if FAIL_TOKEN.search(text):
            raise ValueError(f"{role}: failure marker in capture")
        rows=[]
        for line in text.splitlines():
            if line.startswith("ZARC-P01-METRIC"):
                m=PATTERN.fullmatch(line)
                if not m or m[1]!=role: raise ValueError(f"{role}: malformed metric")
                g,ms,pending,peak,cap,stack,refused,expired,dropped=map(int,m.groups()[1:])
                if (g<1 or ms>100 or pending!=0 or not 1<=peak<=4 or cap!=4
                    or not 256<=stack<=6144 or (rows and g<=rows[-1]["generation"])):
                    raise ValueError(f"{role}: budget or ordering failure")
                rows.append(dict(generation=g,elapsed_ms=ms,queue_peak=peak,
                                 stack_free=stack,refused=refused,expired=expired,dropped=dropped))
        if not rows or rows[0]["generation"]!=1:
            raise ValueError(f"{role}: no initial native metric")
        report[role]={"samples":len(rows),"max_observed_ms":max(r["elapsed_ms"] for r in rows),
                      "max_queue_peak":max(r["queue_peak"] for r in rows),
                      "min_observed_stack_free":min(r["stack_free"] for r in rows)}
    return report
