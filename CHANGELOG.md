# Changelog

Development changes and requirements baselines are tracked separately. The authoritative history is the repository commit and release history.

## Unreleased development changes

- Added source quality gates, bounded parallel screening, and regression tests.
- Consolidated canonical serialization and shared simulation helpers.
- Added runtime and simulation robustness corrections.
- Moved Renode regression tests to `tests/simulation/`, retaining existing coverage.
- Moved the website generator to `src/website/` and the verification pipeline to `src/engineering/pipeline/`, retaining compatibility entry points.
- Retained the independently testable architecture relationship checker and added regression coverage.
- Restated the `src/engineering/` package layering as measured: the audit-found claim of an enforced dependency direction was replaced by a generated import census with an exhaustive edge allowlist, the reciprocal package pairs recorded as acknowledged debt, and a CI gate that fails when the tree and the documentation disagree (ARCH-REV-000005). No import direction was reordered.
- Added external-facing documentation and repository guidance.
- Added the work-package closure register: a checked status for each of the 323 recorded activities across the 18 work packages, with the repository evidence behind each status and every external blocker named with the authority that owns it.
- Added a runtime header surface status gate: every header under `src/runtime/core/include/zarc/` now records `consumed`, `candidate` or `retired` in a machine-readable `ZARC-SURFACE:` marker that is cross-checked against the tree, and a header with no consumers and no marker fails. The six unconsumed safety-adjacent Zephyr supervision headers from audit finding ARCH-REV-000003 are designated candidate against their existing requirement links; none is installed SDK surface and no target behaviour is claimed.
- Added the connected four-ECU campaign (CAN FD segments, Ethernet peer signals, ADC/PWM thermal replay) to the container virtual hardware lab.
- Added a closed provenance `origin` field (tag 8) to the WP33 typed observation record in every binding: the host codec, the generated Protobuf/JSON Schema/C header artifacts and the handwritten native peer. `runtime`, `simulated`, `fixture` and `demo` are the only admissible tokens, a record without one is refused by name instead of defaulted, and the receiver view reports the retained token so a synthetic value cannot be presented as a live capture. The delivered runtime codec in `src/runtime/core/include/zarc/native_observation.h` still has no provenance field and is recorded as an open item, not as fixed. The native peer also puts its standard streams in binary mode on Windows, where the C runtime previously rewrote wire bytes, and the two host-stream cases now report a stated skip on a host that cannot attach a socket to a child instead of failing as if the codec were wrong.
- Added a live 3D view of the running virtual vehicle: a read-only loopback page that renders the newest campaign grant, with wheels, window glass, lamps, battery charge and network links reacting to the modeled state, beside a raw signal table and an event log.
- Published the provider-bridge protocol advertisement as a versioned file at `interfaces/schemas/studio-bridge/provider-protocol.json`, so ZARC-Studio negotiates a provider protocol version that ZARC states instead of one either side stamps locally. The coverage manifest records the file, its digests and a new defect IFC-DEF-006 for the fact that Studio still reads it by path from the checkout rather than from a byte-pinned vendored copy; no protocol compatibility, transport security or product acceptance is claimed.
- Made the simulation evidence-claim register repairable without weakening it: a documentation edit above a claim now relocates the recorded lines with `--refresh-lines` instead of leaving `verify-renode-host` red until someone counts lines by hand. The refresh writes a line only for an anchor that still matches exactly one detected claim, never edits prose, and never rewrites a classification, so a reworded or removed claim still fails the gate; the strict line check itself is unchanged. Seventeen relocated lines in the shipped register were corrected this way, and negative fixtures cover the move, the refusal and the laundering case.
- Registered the three tooling modules that had been added to `src/engineering/tooling/` without a catalog entry (`verification/free_quota_gate.py`, `verification/hosting_capacity.py`, `governance/outreach_gate.py`), which is what `tests.test_tooling_layout.test_inventory` had been failing on since those merges. Each is recorded `executable=False` because none of them defines a command entry point; their workflows invoke them as libraries through their own test modules, so routing and aliases are unchanged and no gate was relaxed to make the inventory agree.

These development merges are not a software release or acceptance record. Complete CI, independent review and formal quality assessment remain outstanding.

## Requirements and software versioning

The active 5.0.0 terminology revision contains 380 requirements and 46 clauses. The owner recorded an engineering-deliverable review decision on 2026-12-08; formal requirements signing, independent review and freeze remain outstanding. See the [requirements register](docs/requirements/5.0.0/README.md) and [maintainer decision](docs/architecture/5.0.0/baseline.json). The previous signed [requirements-v5.0.0 release](https://github.com/zarc-labs/ZARC/releases/tag/requirements-v5.0.0) is historical. Product acceptance remains NOT RUN and conformance C0.

The software package version in `pyproject.toml` is independent of the requirements revision. No new release or tag is implied by this changelog.
