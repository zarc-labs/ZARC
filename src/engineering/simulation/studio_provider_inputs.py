# SPDX-License-Identifier: MIT
"""Explicit owner-selected, bounded provider and database observations."""
from hashlib import sha256
from pathlib import Path
import re


def pinned_bytes(path, expected_sha256, maximum=65536):
    p = Path(path)
    if not p.is_file() or p.is_symlink() or p.stat().st_size > maximum:
        raise ValueError("invalid provider input file")
    raw = p.read_bytes()
    if len(raw) > maximum or sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("provider input digest mismatch")
    return raw


def ldf_observations(path, expected_sha256):
    from .ldf import import_ldf
    from .lin import SlotStatus
    model = import_ldf(pinned_bytes(path, expected_sha256), expected_sha256=expected_sha256)
    rows = []
    frames = {binding.profile.frame_id: (name, binding, positions, initial)
              for name, (binding, positions, initial) in model["frames"].items()}
    for schedule, slots in model["schedules"].items():
        for slot in slots:
            name, binding, positions, initial = frames[slot.profile.frame_id]
            cluster = model["cluster"]
            cluster.publish(binding.publisher, slot.profile.frame_id, initial)
            delivery = cluster.run_slot(model["controller"], slot.profile.frame_id, slot.duration_ns)
            if delivery.result.status is not SlotStatus.RECEIVED:
                raise ValueError("LDF selected schedule failed")
            value = int.from_bytes(delivery.result.payload, "little")
            rows.append({"schedule": schedule, "message": name, "frame_id": slot.profile.frame_id,
                         "source": binding.publisher, "destinations": list(delivery.subscribers),
                         "logical_ns": delivery.result.start_ns, "payload_hex": delivery.result.payload.hex(),
                         "signals": {signal: (value >> offset) & ((1 << model["signals"][signal][0])-1)
                                     for signal, offset in positions.items()}})
    return {"database_sha256": expected_sha256, "scope": "SELECTED_LDF_2_2_FUNCTIONAL",
            "clock": "LIN_LOGICAL_NS", "observations": rows, "physical_verification": "NOT RUN"}


def dbc_database(path, expected_sha256):
    """Strict small DBC subset: VERSION, BU_, BO_, little-endian integer SG_.
    Reject unsupported declarations instead of silently dropping them.
    """
    raw = pinned_bytes(path, expected_sha256)
    name = r"[A-Za-z_][A-Za-z_0-9]{0,63}"
    messages = {}
    nodes = set()
    current = None
    version = False
    for line in raw.decode("ascii").splitlines():
        line = line.strip()
        if not line:
            continue
        if re.fullmatch(r'VERSION "[^"\r\n]{0,80}"', line) and not version and not nodes and not messages:
            version = True
            continue
        m = re.fullmatch(r"BU_:\s+("+name+r"(?:\s+"+name+r")*)", line)
        if m and not nodes and not messages:
            entries = m[1].split()
            if len(entries) != len(set(entries)) or len(entries) > 64:
                raise ValueError("invalid DBC nodes")
            nodes = set(entries)
            continue
        m = re.fullmatch(r"BO_ (\d{1,4}) ("+name+r"): (\d{1,2}) ("+name+r")", line)
        if m:
            ident, label, size, owner = int(m[1]), m[2], int(m[3]), m[4]
            if (ident > 2047 or not 1 <= size <= 8 or owner not in nodes or ident in messages
                    or any(v["name"] == label for v in messages.values()) or len(messages) >= 128):
                raise ValueError("unsupported DBC message")
            current = {"name": label, "size": size, "source": owner, "signals": {}}
            messages[ident] = current
            continue
        m = re.fullmatch(r'SG_ ('+name+r')\s*:\s*(\d{1,2})\|(\d{1,2})@1([+-])\s*\(1,0\)\s*\[(-?\d{1,20})\|(-?\d{1,20})\]\s*"([^"]{0,32})"\s+('+name+r'(?:,'+name+r')*)', line)
        if not m or current is None:
            raise ValueError("unsupported DBC grammar")
        signal, start, width, sign, lo, hi, unit, receivers = m.groups()
        start, width, lo, hi = map(int, (start, width, lo, hi))
        subs = receivers.split(",")
        if (not 1 <= width <= 64 or start + width > 8 * current["size"]
                or signal in current["signals"] or len(subs) != len(set(subs))
                or not set(subs) <= nodes or current["source"] in subs):
            raise ValueError("invalid DBC signal allocation")
        lower = -(1 << (width-1)) if sign == "-" else 0
        upper = (1 << (width-(sign == "-")))-1
        if not lower <= lo <= hi <= upper:
            raise ValueError("invalid DBC range")
        bits = set(range(start, start+width))
        if any(bits & set(range(s["start"], s["start"]+s["width"])) for s in current["signals"].values()):
            raise ValueError("overlapping DBC signals")
        current["signals"][signal] = {"start": start, "width": width, "signed": sign == "-",
                                      "minimum": lo, "maximum": hi, "unit": unit, "destinations": subs}
    if not nodes or not messages or any(not v["signals"] for v in messages.values()):
        raise ValueError("empty DBC inventory")
    return messages


def decode_dbc(messages, identifier, payload):
    if type(identifier) is not int or identifier not in messages or type(payload) is not bytes:
        raise ValueError("unallocated DBC observation")
    message = messages[identifier]
    if len(payload) != message["size"]:
        raise ValueError("DBC payload size mismatch")
    data = int.from_bytes(payload, "little")
    values = {}
    for name, s in message["signals"].items():
        value = (data >> s["start"]) & ((1 << s["width"])-1)
        if s["signed"] and value & (1 << (s["width"]-1)):
            value -= 1 << s["width"]
        if not s["minimum"] <= value <= s["maximum"]:
            raise ValueError("DBC decoded range exceeded")
        values[name] = value
    return values


def native_lin():
    import os
    import tty
    from .lin import FrameProfile, ChecksumMode
    from .lin_peer_quality import Monitor, capture
    master, slave = os.openpty()
    try:
        tty.setraw(slave)
        os.set_blocking(slave, False)
        monitor = Monitor({1: 10})
        profile = FrameProfile(1, 1, ChecksumMode.ENHANCED)
        os.write(master, bytes.fromhex("c10539"))
        value = capture(slave, profile, start_ns=1, tick=2, monitor=monitor)
        os.write(master, bytes.fromhex("c10538"))
        try:
            capture(slave, profile, start_ns=3, tick=4, monitor=monitor)
        except ValueError:
            pass
        else:
            raise RuntimeError("invalid LIN checksum admitted")
        if value != b"\x05" or monitor.status(1, 4) is not None:
            raise RuntimeError("LIN observation mismatch")
        return {"payload_hex": value.hex(), "checksum_refusal": True, "transport": "POSIX_PTY_NOT_LIN_WIRE"}
    finally:
        os.close(slave)
        os.close(master)


def native_tsn():
    from .tsn_gate import GateSchedule, Entry
    from .tsn_linux import observe
    schedule = GateSchedule((Entry(1, 1000000), Entry(2, 1000000)),
                            classes=2, base_ns=0, rate_bps=10**9)
    if not observe("zarc-tsn0", schedule, (0, 1)+(0,)*14, ((0, 1), (1, 1))):
        raise RuntimeError("allocated TAPRIO fixture absent or mismatch")
    return {"scope": "LINUX_TAPRIO_CONFIGURATION_READBACK", "cycle_ns": schedule.cycle,
            "synchronization": "NOT ASSERTED"}


def native_flexray(path, expected_sha256):
    """Run only an explicitly pinned locally built existing isolated fixture."""
    import subprocess
    p = Path(path).resolve()
    if p.name != "zarc-flexray-event-probe":
        raise ValueError("expected existing FlexRay fixture executable")
    pinned_bytes(p, expected_sha256, 64*1024*1024)
    result = subprocess.run([str(p)], capture_output=True, timeout=75, check=False)
    if (result.returncode != 0 or len(result.stdout) > 1024*1024
            or b"ZARC FLEXRAY SILKIT STATIC EVENT PASS" not in result.stdout.splitlines()):
        raise RuntimeError("FlexRay fixture failed")
    pinned_bytes(p, expected_sha256, 64*1024*1024)
    return {"scope": "SILKIT_EVENT_FIXTURE", "binary_sha256": expected_sha256,
            "stdout_sha256": sha256(result.stdout).hexdigest(), "fixture_verdict": "PASS",
            "physical_verification": "NOT RUN"}
