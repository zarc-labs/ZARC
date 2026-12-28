"""Independent reader check for the scoped Studio MDF 4.10 export."""
# SPDX-License-Identifier: Apache-2.0
import hashlib
from importlib.metadata import version, PackageNotFoundError
import json
import math
from pathlib import Path

from . import studio_recording as rec

PEER = "mdfreader"
PEER_VERSION = "4.8.1"


def digest(path):
    rec.require(path.is_file() and not path.is_symlink() and path.stat().st_size <= rec.MAX_BYTES,
                "Invalid MDF file")
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            rec.require(size <= rec.MAX_BYTES, "MDF file exceeds bound")
            h.update(chunk)
    return h.hexdigest()


def check_channels(channels, reader):
    """Check independent-reader results, without resampling or conversion of the master clock."""
    masters = set(reader.masterChannelList)
    rec.require(set(reader) - masters == set(channels), "MDF channel inventory mismatch")
    checked = {}
    for signal, expected in channels.items():
        channel = reader[signal]
        master = channel["master"]
        rec.require(master in masters and signal in reader.masterChannelList[master],
                    "MDF channel master mismatch")
        rec.require(channel["unit"] == expected[0]["unit"] and
                    reader[master]["unit"] == "s" and reader[master]["masterType"] == 1,
                    "MDF units or master clock mismatch")
        values = reader.get_channel_data(signal)
        timestamps = reader.get_channel_data(master)
        rec.require(getattr(values.dtype, "kind", None) in ("i", "u", "b") and
                    values.ndim == timestamps.ndim == 1 and len(values) == len(timestamps) == len(expected),
                    "MDF scalar type or sample count mismatch")
        previous = None
        for value, stamp, row in zip(values, timestamps, expected):
            rec.require(previous is None or float(stamp) > previous,
                        "MDF master timestamps must strictly increase")
            previous = float(stamp)
            rec.require(int(value) == int(row["value"]) and math.isfinite(float(stamp)) and
                        math.isclose(float(stamp), row["tick"] / 1000, rel_tol=0, abs_tol=1e-8),
                        "MDF scalar or local timestamp mismatch")
        checked[signal] = {"samples": len(expected), "unit": channel["unit"], "master_unit": "s"}
    return checked


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        rec.require(key not in result, "Duplicate MDF manifest key")
        result[key] = value
    return result


def verify(recording, folder):
    """Run a separate pinned MDF implementation on a Studio-generated local export."""
    folder = Path(folder)
    path, manifest_path = folder / "measurement.mf4", folder / "manifest.json"
    rec.require(folder.is_dir() and not folder.is_symlink() and manifest_path.is_file()
                and not manifest_path.is_symlink(), "Invalid MDF export folder")
    with manifest_path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    rec.require(len(raw) <= 1024 * 1024, "MDF manifest too large")
    manifest = json.loads(raw, object_pairs_hook=_unique_pairs)
    rec.require(type(manifest) is dict and manifest.get("schema") in ("zarc.studio-mdf-candidate/1", "zarc.studio-mdf-candidate/2")
                and manifest.get("version") == "4.10" and manifest.get("writer") == "asammdf==" + rec.MDF_PACKAGE
                and manifest.get("clock") == "DEVICE_UPTIME_MS_TO_SECONDS"
                and manifest.get("acceptance") == "NOT RUN" and manifest.get("conformance") == "NOT ASSERTED",
                "Invalid MDF export manifest")
    metadata, channels = rec.mdf_profile(recording, manifest.get("source"), manifest.get("domain"))
    expected = {signal: {"unit": rows[0]["unit"], "samples": len(rows),
                         "value_type": type(rows[0]["value"]).__name__} for signal, rows in channels.items()}
    rec.require(manifest.get("recording") == metadata and manifest.get("channels") == expected,
                "MDF manifest does not describe this recording")
    retained = rec.mdf_retained_metadata(channels)
    if manifest["schema"] == "zarc.studio-mdf-candidate/2":
        rec.require(manifest.get("retained_source") == retained,
                    "MDF retained-source metadata mismatch")
    else:
        rec.require("retained_source" not in manifest, "Unexpected metadata in historical MDF manifest")
    initial = digest(path)
    rec.require(initial == manifest.get("sha256"), "MDF file digest mismatch")
    with path.open("rb") as stream:
        header = stream.read(64)
    rec.require(header[:8] == b"MDF     " and header[8:16].strip() == b"4.10",
                "MDF version header mismatch")
    try:
        installed = version(PEER)
    except PackageNotFoundError as error:
        raise ValueError("Optional independent mdfreader==" + PEER_VERSION + " is not installed") from error
    rec.require(installed == PEER_VERSION, "Unpinned independent MDF reader")
    from mdfreader import Mdf
    reader = Mdf(str(path))
    checked = check_channels(channels, reader)
    rec.require(digest(path) == initial, "MDF file changed during verification")
    with manifest_path.open("rb") as stream:
        rec.require(not manifest_path.is_symlink() and stream.read(len(raw) + 1) == raw,
                    "MDF manifest changed during verification")
    return {"schema": "zarc.studio-mdf-peer-check/1", "reader": PEER + "==" + installed,
            "writer": manifest["writer"], "mdf_sha256": initial, "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "recording_sha256": metadata["sha256"], "channels": checked,
            "selected_profile_verdict": "PASS", "independent_review": "NOT RUN",
            "retained_source": retained if manifest["schema"].endswith("/2") else None,
            "quality_verified_from_mdf": False, "synchronized_replay": "NOT RUN",
            "acceptance": "NOT RUN", "conformance": "NOT ASSERTED"}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.recording, args.folder), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
