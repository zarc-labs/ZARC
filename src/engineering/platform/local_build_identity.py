# SPDX-License-Identifier: MIT
"""Collect PL-024 built-stage identities from actual local artifacts."""
import argparse
import hashlib
import json
from pathlib import Path

from engineering.local_exchange.serialization import sha256_object
from engineering.services.composition import is_valid_identifier
from engineering.services.deployment import valid_digest
from .configuration_identity import MAX_COMPONENTS, _fields, _require, _time, _read_record

MAX_ARTIFACT_BYTES = 128 * 1024 * 1024


def _digest_file(path):
    """Bounded byte acquisition; inaccessible inputs never become known identities."""
    if path is None:
        return None
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_file():
            return None
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if size > MAX_ARTIFACT_BYTES:
                    return None
                digest.update(block)
        return digest.hexdigest() if size else None
    except OSError:
        return None


def collect_built_identity(manifest, *, expected_manifest_sha256, configuration_path,
                           image_path, component_paths, captured_ms, uncertainty_ms):
    """Return one built-stage observation for reconcile_identities.

    The externally pinned manifest allocates source, scope and component IDs.
    Actual digests are computed from local bytes, not copied from the manifest.
    The caller must supply independently obtained observation time and assure
    the artifact set is immutable throughout collection. No deployed/observed
    identity or source authentication is inferred from local build outputs.
    """
    _require(_fields(manifest, ("schema", "controller", "origin", "organization",
                                "scope", "components"))
             and manifest["schema"] == "zarc.local-build-inventory/1"
             and all(is_valid_identifier(manifest[k]) for k in
                     ("controller", "origin", "organization", "scope"))
             and valid_digest(expected_manifest_sha256)
             and sha256_object(manifest) == expected_manifest_sha256,
             "invalid pinned build inventory")
    ids = manifest["components"]
    _require(isinstance(ids, list) and 1 <= len(ids) <= MAX_COMPONENTS
             and all(is_valid_identifier(k) for k in ids)
             and len(ids) == len(set(ids)), "invalid component allocation")
    _require(isinstance(component_paths, dict) and len(component_paths) <= MAX_COMPONENTS
             and all(is_valid_identifier(k) for k in component_paths),
             "invalid actual component inventory")
    _require(_time(captured_ms) and _time(uncertainty_ms), "invalid observation time")
    # Keep unexpected actual components, and preserve explicit inaccessible IDs.
    components = {key: _digest_file(component_paths.get(key))
                  for key in sorted(set(ids) | set(component_paths))}
    _require(len(components) <= MAX_COMPONENTS, "combined inventory exceeds limit")
    return {"controller": manifest["controller"], "stage": "built",
            "origin": manifest["origin"], "organization": manifest["organization"],
            "scope": manifest["scope"], "captured_ms": captured_ms,
            "uncertainty_ms": uncertainty_ms, "quality": "VALID",
            "configuration_sha256": _digest_file(configuration_path),
            "image_sha256": _digest_file(image_path), "components": components}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--component", action="append", default=[], metavar="ID=PATH")
    parser.add_argument("--captured-ms", type=int, required=True)
    parser.add_argument("--uncertainty-ms", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    components = {}
    for pair in args.component:
        key, separator, path = pair.partition("=")
        _require(separator and path and key not in components,
                 "invalid or duplicate component argument")
        components[key] = Path(path)
    record = collect_built_identity(_read_record(args.manifest),
        expected_manifest_sha256=args.manifest_sha256,
        configuration_path=args.configuration, image_path=args.image,
        component_paths=components, captured_ms=args.captured_ms,
        uncertainty_ms=args.uncertainty_ms)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return 0 if all(value is not None for value in
                    (record["configuration_sha256"], record["image_sha256"],
                     *record["components"].values())) else 1


if __name__ == "__main__":
    raise SystemExit(main())
