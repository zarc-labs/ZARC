"""Bounded local recording of admitted Studio observations; no control authority."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import re
from pathlib import Path
from collections import defaultdict
from html import escape
from importlib.metadata import version, PackageNotFoundError

SCHEMA = "zarc.studio-recording/2"
MAX_BYTES = 128 * 1024 * 1024
MAX_ROWS = 1000000
MAX_LINE = 4096
MAX_QUERY = 10000
REVISION_STATES = ("MEASURED", "PLACEHOLDER")
PLACEHOLDER_REVISION = "0" * 40
CLOCKS = ("DEVICE_UPTIME_MS", "LOGICAL_TICK", "APPLICATION_LOGICAL_MS")
QUALITIES = ("UNVERIFIED_OBSERVATION", "FUNCTIONAL_MODEL", "NATIVE_CAPTURE_MATCHED")
FIELDS = {"source", "provider", "clock", "domain", "tick", "signal", "unit", "value", "quality"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def name(value):
    return type(value) is str and 0 < len(value) <= 128 and all(c.isprintable() for c in value)


def encode(value):
    data = (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")
    require(len(data) <= MAX_LINE, "Recording row too large")
    return data


def observation(row):
    require(type(row) is dict and set(row) == FIELDS, "Invalid observation fields")
    require(all(name(row[k]) for k in ("source", "provider", "domain", "signal", "unit")),
            "Invalid observation identity")
    require(row["clock"] in CLOCKS and row["quality"] in QUALITIES, "Invalid clock or quality")
    require(type(row["tick"]) is int and 0 <= row["tick"] <= 2**63 - 1,
            "Invalid local timestamp")
    require(type(row["value"]) in (int, bool) and -(2**63) <= row["value"] <= 2**63 - 1,
            "Invalid scalar value")
    require((row["provider"] in ("UART_LIVE", "UART_REPLAY") and row["clock"] == "DEVICE_UPTIME_MS"
             and row["quality"] == "UNVERIFIED_OBSERVATION") or
            (row["provider"] == "FUNCTIONAL_MODEL" and row["clock"] == "LOGICAL_TICK"
             and row["quality"] == "FUNCTIONAL_MODEL") or
            (row["provider"] == "P01_GRANT_CAPTURE" and row["clock"] == "APPLICATION_LOGICAL_MS"
             and row["quality"] == "NATIVE_CAPTURE_MATCHED"), "Unsupported provider mapping")
    return dict(row)


class Inventory:
    def __init__(self):
        self.channels = {}
        self.domains = {}

    def admit(self, row):
        domain = (row["source"], row["domain"])
        identity = (row["provider"], row["clock"], row["quality"])
        require(self.domains.get(domain, identity) == identity, "Source clock domain changed")
        key = (*domain, row["signal"])
        signature = (row["provider"], row["clock"], row["unit"], row["quality"], type(row["value"]))
        previous = self.channels.get(key)
        if previous is not None:
            require(previous[0] == signature and previous[1] < row["tick"],
                    "Channel metadata changed or local timestamp did not increase")
        else:
            require(len(self.channels) < 4096, "Channel capacity exceeded")
        self.channels[key] = (signature, row["tick"])
        self.domains[domain] = identity


def revision_identity(revision, revision_state):
    """Validate the source revision and its provenance state as a pair.

    ``MEASURED`` declares a revision actually read from the source checkout
    and forbids the all-zero placeholder; ``PLACEHOLDER`` declares that the
    revision could not be measured and requires the all-zero placeholder, so
    a placeholder value can never travel under a measured label.
    """
    require(type(revision) is str and re.fullmatch(r"[0-9a-f]{40}", revision),
            "Invalid source revision")
    require(type(revision_state) is str and revision_state in REVISION_STATES,
            "Invalid source revision state")
    if revision_state == "MEASURED":
        require(revision != PLACEHOLDER_REVISION,
                "Placeholder revision cannot be declared MEASURED")
    else:
        require(revision == PLACEHOLDER_REVISION,
                "PLACEHOLDER state requires the all-zero placeholder revision")


def record(path, sources, revision, *, revision_state, max_rows=MAX_ROWS, max_bytes=MAX_BYTES):
    """Pull from up to 32 finite or streaming sources, in arrival/pull order.

    A capacity limit or source error leaves an incomplete file, never a successful seal.
    Caller selects a new path for the next recording; no automatic deletion.
    ``revision_state`` is stored in the sealed header so a reader can always
    distinguish a measured revision from a disclosed placeholder.
    """
    revision_identity(revision, revision_state)
    require(type(max_rows) is int and 1 <= max_rows <= MAX_ROWS and
            type(max_bytes) is int and 8192 <= max_bytes <= MAX_BYTES, "Invalid recording capacity")
    require(type(sources) in (tuple, list) and 1 <= len(sources) <= 32, "Invalid source inventory")
    pending = [iter(source) for source in sources]
    path = Path(path)
    header = {"schema": SCHEMA, "source_commit": revision,
              "source_revision_state": revision_state, "acceptance": "NOT RUN",
              "cross_clock_order": "NOT ASSERTED", "reverse_authority": False}
    digest = hashlib.sha256()
    count, size = 0, 0
    inventory = Inventory()
    try:
        with path.open("xb") as stream:
            def write(data):
                nonlocal size
                require(size + len(data) + MAX_LINE <= max_bytes, "Recording byte capacity exceeded")
                stream.write(data)
                digest.update(data)
                size += len(data)
            write(encode(header))
            while pending:
                for source in pending[:]:
                    try:
                        row = observation(next(source))
                    except StopIteration:
                        pending.remove(source)
                        continue
                    require(count < max_rows, "Recording row capacity exceeded")
                    inventory.admit(row)
                    write(encode(dict(row, ordinal=count)))
                    count += 1
            require(count > 0, "Empty recording")
            footer = {"rows": count, "sha256": digest.hexdigest()}
            stream.write(encode(footer))
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        for source in pending:
            close = getattr(source, "close", None)
            if close is not None:
                close()
    return dict(header, **footer, state="SEALED", source_authentication="NOT VERIFIED")


def query(path, *, source=None, signal=None, domain=None, search="", start=None, end=None, limit=1000, offset=0):
    """Validate the entire seal before exposing a bounded result; local time only."""
    require(all(v is None or name(v) for v in (source, signal, domain)), "Invalid query selector")
    require(type(search) is str and len(search) <= 128, "Invalid search")
    require(type(limit) is int and 1 <= limit <= MAX_QUERY and
            type(offset) is int and 0 <= offset <= MAX_ROWS, "Invalid query page")
    require(all(v is None or type(v) is int and 0 <= v <= 2**63 - 1 for v in (start, end)),
            "Invalid timestamp range")
    require((start is None and end is None) or (source is not None and domain is not None),
            "Time filtering requires one source and clock domain")
    require(start is None or end is None or start <= end, "Invalid timestamp range")
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_BYTES,
            "Invalid recording file")
    digest, inventory = hashlib.sha256(), Inventory()
    rows, matched, count, size = [], 0, 0, 0
    with path.open("rb") as stream:
        def line():
            nonlocal size
            data = stream.readline(MAX_LINE + 1)
            size += len(data)
            require(len(data) <= MAX_LINE and size <= MAX_BYTES and data.endswith(b"\n"),
                    "Incomplete or oversized recording")
            value = json.loads(data)
            require(encode(value) == data, "Noncanonical recording row")
            return data, value
        raw, header = line()
        require(type(header) is dict and set(header) == {"schema", "source_commit",
                "source_revision_state", "acceptance", "cross_clock_order",
                "reverse_authority"} and header["schema"] == SCHEMA and
                type(header["source_commit"]) is str and
                type(header["source_revision_state"]) is str and
                header["acceptance"] == "NOT RUN" and header["cross_clock_order"] == "NOT ASSERTED" and
                header["reverse_authority"] is False, "Invalid recording header")
        revision_identity(header["source_commit"], header["source_revision_state"])
        digest.update(raw)
        while True:
            raw, row = line()
            require(type(row) is dict, "Invalid recording row")
            if set(row) == {"rows", "sha256"}:
                require(count > 0 and type(row["rows"]) is int and row["rows"] == count and
                        row["sha256"] == digest.hexdigest() and not stream.read(1), "Invalid recording seal")
                footer = row
                break
            require(count < MAX_ROWS and type(row.get("ordinal")) is int and row["ordinal"] == count,
                    "Invalid arrival ordinal")
            ordinal = row.pop("ordinal")
            inventory.admit(observation(row))
            digest.update(raw)
            count += 1
            if (source is not None and row["source"] != source or signal is not None and row["signal"] != signal
                    or domain is not None and row["domain"] != domain or start is not None and row["tick"] < start
                    or end is not None and row["tick"] > end or search.casefold() not in
                    " ".join(str(v) for v in row.values()).casefold()):
                continue
            matched += 1
            if matched > offset and len(rows) < limit:
                rows.append(dict(row, ordinal=ordinal))
    return {"recording": dict(header, **footer, source_authentication="NOT VERIFIED"),
            "matched": matched, "offset": offset, "truncated": matched > offset + len(rows), "observations": rows}


def compare(first, second, **filters):
    require(Path(first).resolve() != Path(second).resolve(), "Select distinct recordings")
    return {"alignment": "NOT ASSERTED", "acceptance": "NOT RUN",
            "recordings": [query(first, **filters), query(second, **filters)]}


def uart_source(rows, variant, live, source="uart"):
    from .studio_capture_view import CaptureView
    view = CaptureView("LIVE_CAPTURE" if live else "RECORDED_REPLAY", variant)
    for row in rows:
        view.append(row)
        event = row["observation"]
        if event is not None:
            for signal, unit in (("button", "boolean"), ("duty", "%")):
                yield dict(source=source, provider="UART_LIVE" if live else "UART_REPLAY",
                           domain=row["clock_domain"], clock="DEVICE_UPTIME_MS",
                           tick=event["device_uptime_ms"], signal=signal, unit=unit,
                           value=event[signal], quality="UNVERIFIED_OBSERVATION")
    view.finish(True)


def functional_source(session, source="functional"):
    """Step a fresh, explicitly configured functional provider to completion."""
    first = session.observe()
    require(first["provider_mode"] == "functional" and first["state"] == "CONFIGURED",
            "Fresh functional provider required")
    session.start()
    try:
        while session.observe()["provider_observation"]["pending"]:
            raw = session.step()["observation"]["provider_observation"]
            require(raw["clock"] == "LOGICAL_TICK" and raw["mode"] == "FUNCTIONAL_MODEL",
                    "Unexpected functional provider")
            for ecu, ports in raw["values"].items():
                for port, value in ports.items():
                    kind = raw["configuration"][ecu]["peripherals"][port]
                    yield dict(source=source, provider="FUNCTIONAL_MODEL", domain=ecu,
                               clock="LOGICAL_TICK", tick=raw["tick"], signal=port,
                               unit={"gpio": "boolean", "pwm": "0.01%", "adc": "raw", "dac": "raw",
                                     "timer": "count"}[kind], value=value, quality="FUNCTIONAL_MODEL")
    finally:
        session.stop()


def chart_html(results):
    """Offline plots; a separate lane per channel and recording, no shared clock."""
    require(type(results) is list and 1 <= len(results) <= 2, "Select one or two recordings")
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Studio recordings</title>',
             '<h1>Studio recordings</h1><p>Independent local clocks; acceptance NOT RUN. '
             'Samples only, no interpolation or physical timing claim.</p>']
    for index, result in enumerate(results, 1):
        parts.append(f'<h2>Recording {index}: {escape(result["recording"]["sha256"])}</h2>')
        parts.append(f'<p>Showing {len(result["observations"])} of {result["matched"]} matched rows; offset {result["offset"]}.</p>')
        channels = defaultdict(list)
        for row in result["observations"]:
            channels[(row["source"], row["domain"], row["clock"], row["signal"], row["unit"])].append(row)
        require(len(channels) <= 32, "Select at most 32 chart channels")
        for key, rows in channels.items():
            lo, hi = rows[0]["tick"], rows[-1]["tick"]
            bottom, top = min(r["value"] for r in rows), max(r["value"] for r in rows)
            parts.append('<h3>' + escape(' / '.join(key)) + '</h3>')
            parts.append(f'<p>Local range {lo}–{hi}; value range {int(bottom)}–{int(top)}</p>')
            parts.append('<svg viewBox="0 0 720 110" width="100%" style="max-width:900px" role="img" '
                         'aria-label="Local sample plot"><path d="M20 5V95H700" fill="none" stroke="gray"/>')
            for row in rows:
                x = 20 + 680 * (row["tick"] - lo) / max(1, hi - lo)
                y = 95 - 90 * (row["value"] - bottom) / max(1, top - bottom)
                parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2" fill="#287fa1"><title>'
                             f'{row["tick"]}: {int(row["value"])}</title></circle>')
            parts.append('</svg>')
    return '\n'.join(parts) + '\n</html>\n'


MDF_PACKAGE = "8.8.35"


def mdf_profile(path, source, domain):
    """Bounded MDF candidate: one UART uptime domain, no invented tick-to-time mapping."""
    require(name(source) and name(domain), "Select one source and clock domain")
    result = query(path, source=source, domain=domain, limit=MAX_QUERY)
    require(not result["truncated"] and result["observations"], "MDF selection empty or exceeds export bound")
    channels = defaultdict(list)
    for row in result["observations"]:
        require(row["clock"] == "DEVICE_UPTIME_MS" and row["tick"] <= 0xffffffff,
                "MDF candidate requires a device uptime millisecond clock")
        channels[row["signal"]].append(row)
    return result["recording"], dict(channels)


def mdf_retained_metadata(channels):
    """Describe exact retained source rows, not values independently stored in MDF."""
    return {"schema": "zarc.mdf-retained-source/1",
            "clock": {"source_kind": "DEVICE_UPTIME_MS", "resolution_ns": 1000000,
                      "external_mapping": "NOT ASSERTED", "epoch": "NOT RECORDED",
                      "uncertainty_ns": None, "holdover": "NOT RECORDED"},
            "channels": {name: {"provider": rows[0]["provider"],
                                "quality": rows[0]["quality"],
                                "source_rows_sha256": hashlib.sha256(
                                    b"".join(encode(row) for row in rows)).hexdigest()}
                         for name, rows in channels.items()},
            "replay_order": "RETAINED_RECORDING_ONLY",
            "not_in_mdf": ["source/provider identity", "quality", "epoch", "uncertainty",
                           "holdover", "arrival order", "cross-domain synchronization"]}


def export_mdf(path, destination, source, domain):
    metadata, channels = mdf_profile(path, source, domain)
    try:
        installed = version("asammdf")
    except PackageNotFoundError as error:
        raise ValueError("Optional asammdf " + MDF_PACKAGE + " is not installed") from error
    require(installed == MDF_PACKAGE, "Unpinned asammdf version")
    from asammdf import MDF, Signal
    import numpy as np
    destination = Path(destination)
    destination.mkdir(mode=0o700, exist_ok=False)
    output = destination / "measurement.mf4"
    with MDF(version="4.10") as mdf:
        for signal, rows in channels.items():
            # Individual groups prevent implicit resampling of distinct signals.
            samples = np.asarray([r["value"] for r in rows], dtype=np.int64)
            timestamps = np.asarray([r["tick"] for r in rows], dtype=np.float64) / 1000
            mdf.append([Signal(samples=samples, timestamps=timestamps,
                               unit=rows[0]["unit"], name=signal)], common_timebase=True)
        mdf.save(output, overwrite=False)
    with output.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    manifest = {"schema": "zarc.studio-mdf-candidate/2", "version": "4.10",
                "writer": "asammdf==" + installed, "sha256": digest.hexdigest(),
                "recording": metadata, "source": source, "domain": domain,
                "clock": "DEVICE_UPTIME_MS_TO_SECONDS", "retained_source": mdf_retained_metadata(channels), "channels": {
                    signal: {"unit": rows[0]["unit"], "samples": len(rows),
                             "value_type": type(rows[0]["value"]).__name__} for signal, rows in channels.items()},
                "unsupported": ["other domains", "logical ticks", "lifecycle markers", "arrival order in MDF",
                                "source authentication", "independent reader verification"],
                "acceptance": "NOT RUN", "conformance": "NOT ASSERTED"}
    with (destination / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
    return manifest
