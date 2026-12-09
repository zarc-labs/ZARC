"""Require immutable references for external GitHub Actions dependencies."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re

WORKFLOWS = Path(__file__).resolve().parents[4] / ".github/workflows"
USES = re.compile(r"^\s*(?:-\s+)?uses\s*:\s*(?P<value>[^#]+)")
COMMIT = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def mutable_references(source):
    for number, line in enumerate(source.splitlines(), 1):
        match = USES.match(line)
        if match is None:
            continue
        reference = match["value"].strip().strip("\"'")
        if reference.startswith("./"):
            continue
        pattern = DIGEST if reference.startswith("docker://") else COMMIT
        if "@" not in reference or not pattern.fullmatch(reference.rsplit("@", 1)[1]):
            yield number, reference


def main():
    errors = []
    for path in sorted(WORKFLOWS.iterdir()):
        if path.suffix not in {".yml", ".yaml"}:
            continue
        errors.extend(f"{path.name}:{line}: mutable action reference {reference}"
                      for line, reference in mutable_references(path.read_text(encoding="utf-8")))
    for message in errors:
        print(message)
    if not errors:
        print("PASS: external action references use immutable commit or image digests")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
