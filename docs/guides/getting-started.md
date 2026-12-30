# Getting Started with ZARC

This guide helps new contributors and external reviewers navigate the ZARC repository effectively.

## Two ways to be here

Everything below this heading is the **source checkout**: a `git clone` of the full history, the
repository documents on disk, and `PYTHONPATH` pointed at the tree. That is what every command in this
guide is, and it is what the verification gates need.

The other way is the **installed distribution**, `pip install zarc-engineering`, which ships the
`engineering` and `website` Python packages and the `zarc` console command and nothing else. It is not
a shorter route to the commands below. Measured on 2026-12-31 by running every command an installed
`zarc list` advertises from a clean environment outside any repository: **2 of 139 completed** — the
offline OAIF authority read — while 40 raised tracebacks against paths they mistook for a repository
root. So: contribute from a checkout, run the gates from a checkout, and read
[Installation and supported surface](installation.md) before treating an installed wheel as a way to
verify anything. The wheel exists, it installs and uninstalls cleanly, and its supported surface is
narrow and deliberate.

## Prerequisites

- **Git** for version control
- **Python 3.10+** for engineering services
- **OpenSSH** for signature verification
- **Poppler** (`pdftotext`) for PDF verification
- **Node.js** (optional) for website development

These four cover the workspace, publication and governance gates only. The virtual-lab campaigns need more and some run on Linux alone: the Renode and P01 campaign needs `bash`, `git`, `ip`, `sudo`, `sha256sum`, `renode`, `renode-test`, `qemu-system-aarch64`, `python3`, SIL Kit 5.0.8, Buildroot and `west`, and the full Python campaign needs a provisioned Linux x86-64 runner. See [Surface prerequisites and platform reach](surface-prerequisites.md).

## Repository Tour

### Key Directories

| Directory | Purpose | Start Here |
|-----------|---------|------------|
| `docs/requirements/` | Controlled requirements baseline | [README](../requirements/README.md) |
| `docs/architecture/` | System architecture package | [README](../architecture/README.md) |
| `docs/design/` | Detailed design documents | [Engineering services](../design/engineering-services/README.md), [Local engineering](../design/local-engineering/README.md) |
| `src/engineering/` | Python engineering services | [Services overview](#engineering-services) |
| `src/runtime/` | Portable C runtime | [Runtime README](../../src/runtime/core/README.md) |
| `simulation/` | Verification fixtures | [Renode README](../../simulation/renode/README.md) |
| `tests/` | Test suite | Run with `python -m unittest discover -s tests -t .` |

### Documentation Hierarchy

```
docs/
├── requirements/     # WHAT must be done (controlled baseline)
├── architecture/     # HOW it's structured (draft)
├── design/                 # Detailed implementation designs
│   ├── local-engineering/  # H0 prototype designs
│   └── engineering-services/
├── overview/               # Plans and status
│   ├── development-plan.md # H0 engineering plan
│   └── project-plan.md     # Overall project plan
├── verification/           # V&V methodology
│   ├── qualification-plan.md
│   └── release-plan.md
├── standards/              # Naming and terminology
└── guides/                 # Operational guides
```

## Quick Verification

Run these commands to verify the workspace. Keep `-t .` on every discovery command and run them from
the repository root: discovering without it puts `tests/` itself first on the module search path,
where `tests/platform` hides the standard library module of that name and the suite fails in a way
the individual test never caused.

```bash
# Set up environment
export PYTHONPATH="$PWD/src:$PWD"  # Linux/macOS
# $env:PYTHONPATH = "$PWD/src;$PWD"  # Windows PowerShell

# Verify requirements baseline
python docs/verify_requirements.py

# Verify architecture consistency
python -m engineering.tooling.architecture.verify_architecture

# Check terminology compliance
python -m engineering.tooling.publication.check_terminology --enforce

# Run full test suite
python -m unittest discover -s tests -t .

# Build engineering portal
python -m engineering.tooling.publication.build_requirements_site --output build/requirements-site
python -m engineering.tooling.publication.verify_site build/requirements-site

# View portal locally
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
# Open http://127.0.0.1:8760/
```

## Explore the Genesis virtual-lab scenario records

With the source checkout and the Python path above, inspect the lab surface and one
committed scenario without installing an emulator:

```bash
python simulation/virtual-lab/surface_report.py
python simulation/virtual-lab/surface_report.py --scenario SCN-FUNC-002
python simulation/virtual-lab/surface_report.py --snapshot SCN-FUNC-002 --snapshot-document
```

The two option names select the same scenario. The first snapshot lists its parameter
identity; the second emits its digest document. These are descriptive records only,
not simulated vehicle runs. Check the separate operation, terminal result, provider
health and frontend display axes before using any report as engineering evidence.
Continue to the [OAIF Genesis demonstration](../oaif-consumption.md#genesis-demonstration-edition-2026-12-28)
for the separately provisioned candidate contract exercise. These commands do not
establish installation, native execution or product acceptance.

## Understanding the Baseline Status

**Critical**: This is a development baseline, not an approved product.

| Status | Meaning |
|--------|---------|
| Requirements **PENDING** | Not yet approved; subject to change |
| Architecture **DRAFT** | Proposed structure; not formally accepted |
| Product acceptance **NOT RUN** | Development verification results are separate; consult the exact-revision CI evidence |
| Conformance **C0** | Candidate level; not qualified |

Never interpret ZARC artifacts as approved requirements, accepted architecture, or executed evidence unless explicitly stated otherwise.

## Engineering Services

The `src/engineering/` package provides Python services for evidence management:

### Local Exchange (`local_exchange/`)
Evidence exchange between producers and recipients:
- Record creation and verification
- Recipient review and decision
- Change impact analysis
- Package integrity

### Verification pipeline (`src/engineering/pipeline/`)
Repository verification pipeline components, reached as `python -m engineering pipeline COMMAND`:
- Test execution recording
- Completion reconciliation
- Implementation register generation

### Platform (`platform/`)
Platform-specific services:
- Virtual mobility evaluation
- Interoperability
- Update review

### Services (`services/`)
Core services:
- Composition and policy
- Trust and signature verification
- Deployment state machine

### Simulation (`simulation/`)
Verification and simulation:
- Diagnostic sessions and events
- Communication protocols
- Provider integration

## Verification Fixtures

ZARC includes candidate verification fixtures using multiple providers:

### Renode (`simulation/renode/`)
Open-source simulation framework for embedded systems:
- Four-ECU topology (sensor, gateway, body, observer)
- CAN FD, SPI, I2C, GPIO peripherals
- Deterministic replay

### QEMU (`simulation/providers/qemu/`)
Processor emulation for cross-platform verification:
- ARM Cortex-M3 and RISC-V targets
- Logical observation comparison

### SIL Kit (`simulation/providers/lockstep/`)
Virtual ECU integration framework:
- Candidate cross-provider clock coordination
- Separate message-bridge experiments

## Making Your First Contribution

### 1. Find an Area of Interest

- **Requirements**: Review traceability and completeness
- **Architecture**: Propose ADRs or view improvements
- **Implementation**: Add tests or fix bugs
- **Documentation**: Improve guides or fix errors

### 2. Understand the Constraints

- Requirements changes require impact analysis and owner approval
- Architecture changes follow the ADR process
- Code changes must pass all verification checks
- All content must follow terminology standards

### 3. Make the Change

```bash
# Create a branch
git checkout -b my-improvement

# Make changes
# ...

# Run verification
python -m engineering.tooling.publication.check_terminology --enforce
python -m unittest discover -s tests -t .

# Commit with clear message
git commit -m "Brief description of change"

# Push and create pull request
git push -u origin my-improvement
gh pr create
```

### 4. Get Review

- At least one maintainer must approve
- CI must pass
- Address feedback promptly

## Common Tasks

### Browse Requirements

Visit the [Engineering Portal](https://zarc-labs.github.io/ZARC/) or read `docs/requirements/requirements.csv`.

### Understand Architecture Decisions

Read ADRs in `docs/architecture/adr/`. Each ADR records:
- Context and problem
- Decision and rationale
- Consequences and status

### Run Specific Tests

```bash
# Run simulation tests
python -m unittest discover -s tests/simulation -t .

# Run engineering services tests
python -m unittest discover -s tests/engineering_services -t .

# Run a specific test file
python -m unittest tests.simulation.test_twin
```

### Check Test Coverage

The number the repository enforces comes from a gate over a **named selection**, not from a discovery
run. Reproduce the gate as CI runs it:

```bash
# Install the hash-pinned toolchain (the lock is the only version authority for coverage.py)
python -m pip install --require-hashes --only-binary=:all: --no-deps -r .github/dependencies/verification-requirements.txt

# Run the gate exactly as the verify-coverage-ratchet job does (PYTHONPATH must include src)
PYTHONPATH=src python -m engineering.tooling.quality.measure_coverage --check
```

What that command measures, and what it does not:

- **Selection.** `SELECTED_TESTS` in `src/engineering/tooling/quality/measure_coverage.py` is a literal
  tuple of nineteen test modules. Nothing else is counted, a selected module that cannot be imported is
  a refusal rather than a skip, and a selection that executes zero tests fails.
- **Floor scope.** The floor in `src/engineering/tooling/quality/coverage-floor.json` is a statement
  about that selection only. As read on 2026-12-24 it holds `status: MEASURED`, `line_floor: 2.6` against
  `python_line_percent: 2.64` — 1,484 of 56,609 statements, 17 modules, 151 tests, coverage.py 7.16.2 on
  CPython 3.12.3, Linux-x86_64, measured at revision `40ff458f`. The floor may rise and may never fall;
  read the file rather than this sentence, because both move with the selection.
- **Clean checkout.** A measurement needs a clean tracked tree: `tests.test_licensing_inventory` errors on
  a dirty one, the gate refuses, and a refused run writes a verdict but no number.
- **Where it is enforced.** The `verify-coverage-ratchet` job of
  `.github/workflows/verify-offline-review-gates.yml` checks out with `fetch-depth: 0`, installs the lock
  with `--require-hashes`, runs `tests/test_coverage_measurement_gate.py`, then enforces the committed floor.
- **Native coverage is a separate question.** That same record states
  `native_gcov_percent: "NOT MEASURED"`: the Python line floor says nothing about the C core. A gcov run
  does exist (`.github/workflows/verify-native-core.yml` compiles with `--coverage`, runs `gcov -b -c` and
  retains the report from that run), but no gcov percentage has been admitted as a floor, so quoting the
  Python number as native coverage is wrong in both directions.

A plain discovery run still works for exploration and measures a larger population than the gate, so its
percentage is **not** comparable with the floor and no gate reads it:

```bash
python -m coverage run -m unittest discover -s tests -t .
python -m coverage report
```

## Getting Help

- **Documentation**: Check `docs/` first
- **Questions**: [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions)
- **Bugs**: [GitHub Issues](https://github.com/zarc-labs/ZARC/issues)
- **Security**: [Private Reporting](https://github.com/zarc-labs/ZARC/security/advisories/new)

## Next Steps

1. **Read the executive summary** for decision-makers
2. **Browse the engineering portal** to understand requirements
3. **Run verification locally** to confirm your environment
4. **Join discussions** to engage with the community
5. **Make your first contribution** starting with documentation or tests

---

*Welcome to ZARC! We appreciate your interest in improving automotive engineering evidence exchange.*
