# Changelog

Development changes and requirements baselines are tracked separately. The authoritative history is the repository commit and release history.

## Unreleased development changes

- Added source quality gates, bounded parallel screening, and regression tests.
- Consolidated canonical serialization and shared simulation helpers.
- Added runtime and simulation robustness corrections.
- Moved Renode regression tests to `tests/simulation/`, retaining existing coverage.
- Moved the website generator to `src/website/` and the verification pipeline to `src/engineering/pipeline/`, retaining compatibility entry points.
- Retained the independently testable architecture relationship checker and added regression coverage.
- Added external-facing documentation and repository guidance.
- Added the connected four-ECU campaign (CAN FD segments, Ethernet peer signals, ADC/PWM thermal replay) to the container virtual hardware lab.

These development merges are not a software release or acceptance record. Complete CI, independent review and formal quality assessment remain outstanding.

## Requirements and software versioning

The active 5.0.0 terminology revision contains 380 requirements and 46 clauses. The owner recorded an engineering-deliverable review decision on 2026-12-08; formal requirements signing, independent review and freeze remain outstanding. See the [requirements register](docs/requirements/5.0.0/README.md) and [maintainer decision](docs/architecture/5.0.0/baseline.json). The previous signed [requirements-v5.0.0 release](https://github.com/zarc-labs/ZARC/releases/tag/requirements-v5.0.0) is historical. Product acceptance remains NOT RUN and conformance C0.

The software package version in `pyproject.toml` is independent of the requirements revision. No new release or tag is implied by this changelog.
