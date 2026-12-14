# Virtual Hardware Lab Infrastructure Tools

This directory contains tooling that supports the 12-point virtual hardware lab completion checklist.

## Tools

### Binary Identity Verification
**`src/engineering/tooling/evidence/verify_binary_identity.py`**
- Verifies SHA-256 hash matching across build, virtual, and physical deployment paths
- Ensures identical artifacts are deployed to all targets
- Usage: `python -m engineering.tooling.evidence.verify_binary_identity --manifest <manifest.json> --out <report.json>`

### Build Manifest Generation
**`src/engineering/tooling/evidence/generate_build_manifest.py`**
- Generates build manifests for firmware artifacts with identity tracking
- Records SHA-256, size, source commit, and build timestamp
- Usage: `python -m engineering.tooling.evidence.generate_build_manifest --artifacts <definitions.json> --out <manifest.json>`

### Inventory Validation
**`src/engineering/tooling/simulation/validate_vhl_inventory.py`**
- Validates consistency across all virtual lab inventory and topology files
- Checks count accuracy, cross-references, and schema compliance
- Usage: `python -m engineering.tooling.simulation.validate_vhl_inventory --inventory-dir <dir> --topology-dir <dir> --out <report.json>`

### Model Scope Verification
**`src/engineering/tooling/simulation/verify_model_scope.py`**
- Re-derives which files outside `simulation/virtual-lab/models/` reach each subtree and compares that with `models/model-scope.json`
- Reports `HOLD` when a subtree declared unintegrated gains a production importer, when a subtree declared integrated has none, when the documentation-only `models/processors/` directory gains source code, when the CAN stand-in thresholds drift from their declaration, when a `MODEL_SCOPE` designation is removed, or when the recorded ECU instance count (6) or the recorded consumers of `src/engineering/simulation/virtual_lab.py` change
- Excludes generated packaging output from the census (unpack-info directories, `build`/`dist`, cached bytecode and virtual environments), because a build performed in the same tree enumerates authored paths as plain text and would otherwise be counted as a consumer; a scope record that cites such a path is refused by name, so a dirty tree cannot be presented as evidence
- Usage: `python -m engineering.tooling.simulation.verify_model_scope --root .`

### Evidence Collection
**`src/engineering/tooling/evidence/collect_vhl_evidence.py`**
- Collects and organizes execution evidence from virtual lab runs
- Generates evidence manifests with SHA-256 hashes and timestamps
- Usage: `python -m engineering.tooling.evidence.collect_vhl_evidence --evidence-dir <dir> --scenario <id> --out <manifest.json>`

### Verification Traceability
**`src/engineering/tooling/simulation/trace_vhl_verification.py`**
- Traces virtual lab scenarios to SRS requirements
- Reports coverage and identifies uncovered requirements
- Usage: `python -m engineering.tooling.simulation.trace_vhl_verification --scenarios <dir> --out <report.json>`

### Completion Dashboard
**`src/engineering/tooling/simulation/vhl_completion_dashboard.py`**
- Generates comprehensive status dashboard for all 12 checklist items
- Evaluates current state against completion criteria
- Usage: `python -m engineering.tooling.simulation.vhl_completion_dashboard --vhl-dir <dir> --out <dashboard.json>`

## Scenario Framework

### Scenario Schema
**`simulation/virtual-lab/scenarios/scenario-schema.json`**
- JSON Schema for scenario definitions
- Defines required fields: id, name, category, description, requirements
- Supports functional, integration, recovery, resource, and endurance categories

### Scenario Template
**`simulation/virtual-lab/scenarios/scn-func-001-body-switch-pwm.json`**
- Example functional scenario: body controller switch to PWM output
- Demonstrates closed-loop execution without software substitution
- Includes preconditions, execution steps, and observation points

## Checklist Items and Tool Support

| Item | Description | Supporting Tools |
|------|-------------|------------------|
| 1 | Virtual hardware equivalents | `validate_vhl_inventory.py`, inventory files |
| 2 | Deployable artifacts | `generate_build_manifest.py`, inventory files |
| 3 | Binary identity verification | `verify_binary_identity.py`, build manifest |
| 4 | ECU boot verification | `collect_vhl_evidence.py`, boot evidence |
| 5 | Networks connected | `validate_vhl_inventory.py`, topology files |
| 6 | Runtime execution | Capability assessment, inventory files |
| 7 | Closed-loop scenarios | Scenario framework, `collect_vhl_evidence.py` |
| 8 | Fault recovery | Scenario framework, recovery evidence |
| 9 | Time/resource evidence | `collect_vhl_evidence.py`, timing/resource evidence |
| 10 | Requirement traceability | `trace_vhl_verification.py` |
| 11 | Gap documentation | `validate_vhl_inventory.py`, capability assessment |
| 12 | CI campaign evidence | `collect_vhl_evidence.py`, CI evidence |

## Current Status

Run the completion dashboard to see current status:
```bash
python -m engineering.tooling.simulation.vhl_completion_dashboard --vhl-dir simulation/virtual-lab --out build/vhl-dashboard.json
```

Current full-scope completion: **0/12**. Inventory declarations and file presence are not acceptance evidence. The planning dashboard returns nonzero until admitted full-scope criteria exist.

## Next Steps

To advance to 12/12:

1. **Build firmware artifacts** for all 6 ECUs using production toolchains
2. **Create admitted virtual hardware models** in Renode/QEMU
3. **Deploy firmware to virtual hardware** and verify boot
4. **Connect all networks** and verify communication
5. **Integrate complete ZARC runtime** into target deployments
6. **Implement closed-loop scenarios** using scenario framework
7. **Execute scenarios** and collect evidence
8. **Generate traceability reports** linking scenarios to requirements
9. **Run CI campaigns** with evidence retention

The tools provide candidate infrastructure, not independent evidence admission. Actual execution requires firmware builds, simulator setup, and test runs.
