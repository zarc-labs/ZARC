"""Require successful execution of exactly the selected virtual lab suites."""
# SPDX-License-Identifier: Apache-2.0
import argparse

SUITES = ("smoke", "vehicle", "peripherals", "ecosystem", "synchronized")
CAMPAIGNS = {
    "smoke": ("smoke",),
    "vehicle": ("vehicle",),
    "peripherals": ("peripherals",),
    "ecosystem": ("ecosystem", "synchronized"),
    "full": SUITES,
}


def require_success(campaign, results):
    """Refuse invalid selections, incomplete results and unexpected execution."""
    if campaign not in CAMPAIGNS:
        raise ValueError("unsupported virtual lab campaign")
    if set(results) != set(SUITES):
        raise ValueError("incomplete or unexpected suite inventory")
    selected = CAMPAIGNS[campaign]
    mismatches = []
    for suite in SUITES:
        expected = "success" if suite in selected else "skipped"
        if results[suite] != expected:
            mismatches.append(f"{suite}: expected {expected}, got {results[suite]}")
    if mismatches:
        raise ValueError("; ".join(mismatches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", choices=tuple(CAMPAIGNS))
    for suite in SUITES:
        parser.add_argument(suite)
    args = parser.parse_args()
    try:
        require_success(args.campaign, {suite: getattr(args, suite) for suite in SUITES})
    except ValueError as exc:
        parser.error(str(exc))
    print("Selected SIL development suites passed; acceptance remains NOT RUN.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
