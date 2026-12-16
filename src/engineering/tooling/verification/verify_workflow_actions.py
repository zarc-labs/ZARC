"""Require immutable references for external GitHub Actions dependencies.

The check reads workflow files line by line and inspects every `uses` key it can
see, in block and flow mapping form. It states what it inspected, and an empty
inventory is a rejection rather than a pass: a scan of nothing proves nothing.
"""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github/workflows"
USES = re.compile(r"^\s*(?:-\s+)?(?:\{\s*)?uses\s*:\s*(?P<value>[^#}]+)")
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


def inspect(directory=WORKFLOWS):
    """Workflow files examined and the mutable references among them."""
    directory = Path(directory)
    workflows = sorted(path for path in directory.iterdir()
                       if path.suffix in {".yml", ".yaml"}) if directory.is_dir() else []
    if not workflows:
        raise ValueError(f"empty workflow inventory: {directory}")
    findings = []
    for path in workflows:
        findings.extend(f"{path.name}:{line}: mutable action reference {reference}"
                        for line, reference in mutable_references(path.read_text(encoding="utf-8")))
    return workflows, findings


def main():
    try:
        workflows, findings = inspect()
    except ValueError as error:
        print(f"REJECTED: {error}")
        return 2
    for message in findings:
        print(message)
    if not findings:
        print(f"PASS: {len(workflows)} workflow(s) inspected; external action references use "
              "immutable commit or image digests")
    return int(bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
