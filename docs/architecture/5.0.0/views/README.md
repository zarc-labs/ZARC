# Architecture views

Status: draft. All 24 views rendered 2026-12-05.

## 1. What is normative

The `.mmd` source is normative. The `.svg` is a rendered artifact and must not be edited by hand. If a view changes, edit the source and re-render.

## 2. Render command

Use the digest-pinned [Mermaid CLI container](https://github.com/mermaid-js/mermaid-cli) for new renders. The image includes Mermaid CLI 11.12.0 and its renderer dependencies.

```sh
views="$PWD/docs/architecture/5.0.0/views"
renderer=ghcr.io/mermaid-js/mermaid-cli/mermaid-cli@sha256:bad64c9d9ad917c8dfbe9d9e9c162b96f6615ff019b37058638d16eb27ce7783
for source in "$views"/VIEW-*.mmd; do
  file=${source##*/}
  docker run --rm --network none -u "$(id -u):$(id -g)" -v "$views:/data" "$renderer" \
    -i "$file" -o "${file%.mmd}.svg" -b transparent
done
python -m engineering.tooling.architecture.verify_architecture
```

Run the command from the repository root in a POSIX shell. Pull the digest before going offline.

## 3. View register

| View | Source | Rendered | Stakeholders | Concerns |
| --- | --- | --- | --- | --- |
| VIEW-001 | VIEW-001-context.mmd | yes | S1-S11 | boundary, actors, authority |
| VIEW-002 | VIEW-002-stakeholder-concerns.mmd | yes | S1-S11 | concern coverage |
| VIEW-003 | VIEW-003-capabilities.mmd | yes | S3,S7,S8 | capability ownership |
| VIEW-004 | VIEW-004-scopes-profiles.mmd | yes | S1,S7,S9 | scopes, profiles, gates |
| VIEW-005 | VIEW-005-functions.mmd | yes | S3,S6,S8 | functions and allocation |
| VIEW-006 | VIEW-006-components.mmd | yes | S3,S4,S8 | components and dependencies |
| VIEW-007 | VIEW-007-contracts.mmd | yes | S1,S2,S3 | typed contracts, bindings |
| VIEW-008 | VIEW-008-deployment.mmd | yes | S1,S3,S10 | MCU, zonal, HPC, SIL |
| VIEW-009 | VIEW-009-hardware.mmd | yes | S3,S4 | board, electrical, isolation |
| VIEW-010 | VIEW-010-network.mmd | yes | S1,S3,S5 | CAN, Ethernet, SOME/IP |
| VIEW-011 | VIEW-011-evidence-lifecycle.mmd | yes | S1,S6,S11 | evidence provenance and reuse |
| VIEW-012 | VIEW-012-security.mmd | yes | S5,S9 | trust zones, controls |
| VIEW-013 | VIEW-013-safety.mmd | yes | S4,S6 | supervision, reactions |
| VIEW-014 | VIEW-014-update-diagnostics.mmd | yes | S5,S10 | staged update, diagnostics |
| VIEW-015 | VIEW-015-simulation-twin.mmd | yes | S3,S6 | SIL/HIL, twin, fidelity |
| VIEW-016 | VIEW-016-ai-boundary.mmd | yes | S4,S5,S9 | proposals, policy gate |
| VIEW-017 | VIEW-017-traceability.mmd | yes | S1,S6,S7 | requirement to evidence |
| VIEW-018 | VIEW-018-variability.mmd | yes | S3,S7,S8 | manifest selection |
| VIEW-019 | VIEW-019-timing.mmd | yes | S4,S6,S8 | deadlines, headroom, queues |
| VIEW-020 | VIEW-020-gates.mmd | yes | S1,S7,S9 | gates G0-G5 |
| VIEW-021 | VIEW-021-exchange.mmd | yes | S1,S2,S11 | adapters, packages, provenance |
| VIEW-022 | VIEW-022-states.mmd | yes | S4,S10 | boot, fault, shutdown |
| VIEW-023 | VIEW-023-zonal-hpc-topology.mmd | yes | S1,S3,S4,S8 | central, zonal, HPC boundaries |
| VIEW-024 | VIEW-024-ai-data-loop.mmd | yes | S4,S5,S9 | external data loop, advisory authority |

## 4. Consistency rules

1. Every component ID in a view exists in `../components.csv`.
2. Every capability ID exists in `../capabilities.csv`.
3. Every interface ID exists in `../interfaces.csv`.
4. No view renames an element or implies authority ZARC does not have.
5. Simulated and physical paths are labelled in the view text.

The architecture validator compares the source and rendered label inventories for each view. It checks flowchart endpoints and marker styles, sequence message and state transition counts, and SVG fragment links. This comparison permits renderer-dependent coordinates and IDs. Review the rendered arrangement, readability, and the endpoints and directions of sequence messages and state transitions visually before recording an approval.
