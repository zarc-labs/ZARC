"""Check live SSE transport against the corresponding raw body UART capture."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path
from engineering.simulation.provider import VARIANTS, parse_capture, read_capture

def verify_stream(folder: Path, variant: str):
    raw = read_capture(folder / "live.sse").decode("utf-8").replace("\r\n", "\n")
    if not raw.endswith("\n\n"):
        raise ValueError("incomplete SSE record")
    events, done = [], 0
    for record in raw.split("\n\n"):
        if not record: continue
        if record == "event: done\ndata: {}":
            done += 1
            continue
        if record == "event: invalid\ndata: {}":
            # The producer writes exactly this when events() raises ValueError or OSError part-way
            # through the stream (src/engineering/simulation/telemetry.py:149-151). It is a failure,
            # so it still refuses the run, but naming it is the difference between a red job that
            # says "unexpected SSE record" -- which reads as a format defect in the verifier's own
            # input -- and one that says the capture producer failed. verify_multi_stream.py:15-20
            # already distinguishes the two for the four-ECU stream; this file was the only one that
            # collapsed them.
            raise ValueError("capture producer failed: telemetry.py emitted event: invalid")
        if not record.startswith("data: ") or done:
            raise ValueError("unexpected SSE record")
        value = json.loads(record[6:])
        if type(value) is not dict:
            raise ValueError("SSE payload must be an object")
        if (value.get("mode") != "LIVE_CAPTURE" or
            value.get("environment") != "SIL" or
            value.get("quality") != "UNVERIFIED_OBSERVATION" or
            value.get("acceptance") != "NOT RUN"):
            raise ValueError("unexpected telemetry classification")
        if not all(key in value for key in ("role","sequence","device_uptime_ms","button","duty")):
            raise ValueError("telemetry event missing required keys")
        events.append({key:value[key] for key in ("role","sequence","device_uptime_ms","button","duty")})
    expected = parse_capture(read_capture(folder / "a/body.uart"), "body", variant)["events"]
    if done != 1 or events != expected:
        raise ValueError("live stream differs from native UART observations")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant",choices=VARIANTS)
    parser.add_argument("folder",type=Path)
    args=parser.parse_args()
    verify_stream(args.folder,args.variant)
    print("SSE payload matches native UART; acceptance NOT RUN")

if __name__ == "__main__":
    main()
