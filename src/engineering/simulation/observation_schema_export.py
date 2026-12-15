"""Reproducible artifacts for the selected typed observation fixture."""
# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from . import typed_observation as wire


# The native fixture has one closed flat layout. A field/type/tag change is
# a compatibility review, not an automatic expansion of the native decoder.
_LAYOUT = (("version", 1, "uint32"), ("producer", 2, "string"),
           ("epoch", 3, "uint32"), ("generation", 4, "uint32"),
           ("tick", 5, "uint32"), ("value", 6, "sint32"),
           ("quality", 7, "uint32"), ("origin", 8, "string"))
# The native decoder carries this pinned token vocabulary. Changing the codec
# enum without reviewing the handwritten C table must fail closed here.
_ORIGINS = ("runtime", "simulated", "fixture", "demo")
_ORIGIN_RULES = {"enum": list(_ORIGINS), "minLength": min(len(t) for t in _ORIGINS),
                 "maxLength": max(len(t) for t in _ORIGINS)}


def render_artifacts():
    if tuple((name, tag, kind) for name, tag, kind, _ in wire.FIELDS) != _LAYOUT:
        raise ValueError("NATIVE_LAYOUT_REVIEW_REQUIRED")
    rules = {name: constraints for name, _, _, constraints in wire.FIELDS}
    # Native widths, producer alphabet and uint bounds are part of the closed
    # fixture. Do not silently generate an incompatible native API.
    if (rules["producer"] != {"pattern": r"^[A-Za-z0-9_-]+(?![\s\S])", "minLength": 1, "maxLength": 32}
            or rules["origin"] != _ORIGIN_RULES
            or any(rules[name] != {"minimum": 0, "maximum": wire.U32} for name in ("generation", "tick"))
            or rules["epoch"] != {"minimum": 1, "maximum": wire.U32}
            or rules["value"] != {"minimum": -2**31, "maximum": 2**31-1}
            or rules["version"] != {"const": 1} or rules["quality"] != {"enum": [0, 1, 2]}
            or wire.MAX_WIRE != 512):
        raise ValueError("NATIVE_CONSTRAINT_REVIEW_REQUIRED")
    proto = ['// Generated from typed_observation.FIELDS; do not edit.', 'syntax = "proto2";',
             'package zarc.fixture;', '', 'message Observation {']
    proto.extend(f'  required {kind} {name} = {tag};' for name, tag, kind, _ in wire.FIELDS)
    proto.append('}')
    header = ['/* Generated from typed_observation.FIELDS; do not edit. */',
              '/* SPDX-License-Identifier: MIT */', '#ifndef ZARC_OBS_GENERATED_CONTRACT_H',
              '#define ZARC_OBS_GENERATED_CONTRACT_H',
              f'#define ZARC_OBS_WIRE_MAX {wire.MAX_WIRE}u',
              f'#define ZARC_OBS_FIELD_COUNT {len(wire.FIELDS)}u',
              f'#define ZARC_OBS_VERSION_VALUE {rules["version"]["const"]}u',
              f'#define ZARC_OBS_EPOCH_MIN {rules["epoch"]["minimum"]}u',
              f'#define ZARC_OBS_PRODUCER_MIN {rules["producer"]["minLength"]}u',
              f'#define ZARC_OBS_PRODUCER_MAX {rules["producer"]["maxLength"]}u',
              f'#define ZARC_OBS_QUALITY_MAX {max(rules["quality"]["enum"])}u',
              f'#define ZARC_OBS_ORIGIN_COUNT {len(_ORIGINS)}u',
              f'#define ZARC_OBS_ORIGIN_MAX_LENGTH {_ORIGIN_RULES["maxLength"]}u',
              # Origin identities start at 1 so a zero-initialized native
              # record is refused instead of silently claiming a live origin.
              '/* Origin identities are 1-based; zero is never an admissible origin. */']
    for index, token in enumerate(_ORIGINS, start=1):
        header.append(f'#define ZARC_OBS_ORIGIN_{token.upper()} {index}u')
        header.append(f'#define ZARC_OBS_ORIGIN_{token.upper()}_TEXT "{token}"')
        header.append(f'#define ZARC_OBS_ORIGIN_{token.upper()}_LENGTH {len(token)}u')
    header.extend(f'#define ZARC_OBS_TAG_{name.upper()} {(tag << 3) | (2 if kind == "string" else 0)}u'
                  for name, tag, kind, _ in wire.FIELDS)
    header.append('#endif')
    return {"observation.proto": ("\n".join(proto) + "\n").encode("utf-8"),
            "observation.schema.json": (json.dumps(wire.json_schema(), sort_keys=True, indent=2) + "\n").encode("utf-8"),
            "observation_contract.h": ("\n".join(header) + "\n").encode("utf-8")}


def reconcile(directory, *, write=False):
    """Return exact missing/stale names; only explicit write changes files."""
    directory = Path(directory)
    artifacts = render_artifacts()
    stale = []
    for name, expected in artifacts.items():
        path = directory / name
        if path.is_file() and path.read_bytes() == expected:
            continue
        stale.append(name)
        if write:
            directory.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)
    return tuple(stale)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--write", action="store_true", help="explicitly regenerate candidate artifacts")
    args = parser.parse_args(argv)
    stale = reconcile(args.directory, write=args.write)
    if stale:
        print(("regenerated: " if args.write else "stale or missing: ") + ", ".join(stale))
    else:
        print("generated contract artifacts match")
    return 0 if args.write or not stale else 1


if __name__ == "__main__":
    raise SystemExit(main())
