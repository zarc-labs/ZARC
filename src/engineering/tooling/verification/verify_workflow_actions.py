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
# The dispatch-only workflow surface. This register moved here from `aggregate_verification.py`
# on 2026-12-29 (lane rel6-l2-ledger) when `6da2d1cf` declared the three native gates that landed
# undeclared and the generator passed the 1,269-line ceiling `tests/test_module_size_ledger.py`
# records as "a ceiling, not an invitation, so extract the claim data or the seam instead". The
# extraction is the remedy that sentence names: the same ten filenames and the same set difference
# moved verbatim, and `aggregate_verification` re-exports both names, so no consumer changed.
#
# Installed native campaigns are separate explicit manual operations, not consolidated gates.
# Five of the manual-only files are single-selection wrappers of
# `verify-offline-review-gates.yml`, so their shape is constrained by the aggregate gate:
# `verify-free-quota-gate.yml`, `verify-hosting-capacity.yml`, `verify-outreach-review.yml`,
# `verify-physical-readiness-inventory.yml` and `verify-profiling-capture-integration.yml`.
# Six are not wrappers and are excluded by name, and the enumeration below is those six:
# `publish-engineering-portal.yml` publishes, and
# `shared-free-quality-review.yml` delegates to an organisation-owned reusable workflow that
# `_calls` cannot resolve as a local gate and that reports advisory findings and can gate nothing;
# neither may be called from the consolidated graph, because admitting either would let an external
# page publish or an upstream edit decide this repository's verdict. `verify-adaptive-native.yml`,
# `verify-score-native.yml` and `verify-xil-native.yml` are excluded because each is dispatched on
# its own against a provisioned host the consolidated run does not have. Measured 2026-12-29 in
# this lane rather than assumed: each of the three declares `on: workflow_dispatch` and nothing
# else and contains no `uses: ./.github/workflows/verify-offline-review-gates.yml` line, while
# `verify-free-quota-gate.yml` and `verify-hosting-capacity.yml` each carry that call with a
# `selection:` input.
# `virtual-communication-demo.yml` is the sixth of those six, not a seventh name: measured at this
# revision it declares no `uses:` call to the offline gate wrapper, so classifying it as a
# wrapper would assert a delegation that its own file does not make. An earlier sentence here
# said "two are not wrappers", which the three native declarations made stale, and then said
# the sets themselves were unchanged; adding this workflow to MANUAL_ONLY_WORKFLOWS above
# supersedes that. Measured at this revision: 11 manual-only names, 5 wrappers, 6 excluded.
MANUAL_ONLY_WORKFLOWS = {
    "publish-engineering-portal.yml", "shared-free-quality-review.yml", "verify-free-quota-gate.yml",
    "verify-hosting-capacity.yml", "verify-outreach-review.yml",
    "verify-physical-readiness-inventory.yml", "verify-profiling-capture-integration.yml",
    "verify-adaptive-native.yml", "verify-score-native.yml", "verify-xil-native.yml",
    "virtual-communication-demo.yml",
}

OFFLINE_GATE_WRAPPERS = MANUAL_ONLY_WORKFLOWS - {
    "publish-engineering-portal.yml", "shared-free-quality-review.yml",
    "verify-adaptive-native.yml", "verify-score-native.yml", "verify-xil-native.yml",
    "virtual-communication-demo.yml",
}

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
