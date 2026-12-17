# SPDX-License-Identifier: Apache-2.0
"""Fail before full discovery when a declared verification pin is absent or wrong."""
from importlib import metadata
from pathlib import Path
import re
import sys

_PIN = re.compile(r"([a-z0-9][a-z0-9-]*)==([A-Za-z0-9.!+_-]+)(?: --hash=sha256:[0-9a-f]{64})*")


def check_pins(paths):
    """Check every direct pin; wheel identity is verified by offline provisioning."""
    expected = {}
    for path in paths:
        for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            match = _PIN.fullmatch(line)
            if match is None:
                raise ValueError(f"Unsupported verification pin at {path}:{number}")
            name, version = match.groups()
            if name in expected and expected[name] != version:
                raise ValueError(f"Conflicting verification pins for {name}")
            expected[name] = version
    if not expected:
        raise ValueError("No verification pins declared")
    errors = []
    for name, version in sorted(expected.items()):
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            errors.append(f"{name}=={version}: not installed")
            continue
        if actual != version:
            errors.append(f"{name}=={version}: installed {actual}")
    return errors


def main(argv):
    errors = check_pins(argv)
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
