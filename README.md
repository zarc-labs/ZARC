# ZARC

**Vendor-neutral engineering evidence exchange for automotive suppliers and recipients.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![REUSE compliant](https://img.shields.io/badge/reuse-compliant-green.svg)](https://reuse.software/)
[![ZARC 5.0.0](https://img.shields.io/badge/baseline-5.0.0-orange.svg)](docs/requirements/5.0.0/README.md)

---

## What is ZARC?

ZARC defines a standardized way for automotive suppliers and OEMs to exchange engineering evidence—test results, verification records, and compliance artifacts—using their existing tools. It provides:

- **Controlled requirements register** with traceability to architecture
- **Draft system architecture** with component and interface definitions
- **Portable runtime** for cross-platform verification
- **Evidence management services** for secure artifact handling
- **Verification fixtures** using Renode, QEMU, and SIL Kit

## Who is this for?

| Audience | What you'll find |
|----------|------------------|
| **OEM Engineers** | Requirements, architecture, and evidence schemas for supplier integration |
| **Supplier Engineers** | Conformance requirements and verification methodologies |
| **Quality Managers** | Traceability matrices and evidence integrity controls |
| **System Architects** | Component allocation, interfaces, and design decisions |
| **Reviewers & Auditors** | Controlled baselines, approval records, and verification status |

## Current Status

> **Important**: This repository contains development artifacts. Requirements approval is **PENDING**, architecture is **DRAFT**, and product acceptance is **NOT RUN**. Evidence status is **C0** (candidate). See [Integration Status](docs/verification/integration-status.md) for details.

## Quick Start

### Browse Requirements and Architecture

Visit the [Engineering Portal](https://zarc-labs.github.io/ZARC/) to browse:
- 380 requirements with traceability
- 46 clauses organized by parent requirements
- System architecture views and decisions
- Verification status and evidence plans

### Run Verification Locally

```bash
# Clone with full history
git clone --depth 1 https://github.com/zarc-labs/ZARC.git
cd ZARC

# Set up environment
export PYTHONPATH="$PWD/src:$PWD"

# Verify requirements baseline
python docs/verify_requirements_5.py

# Verify architecture consistency
python tools/verify_architecture.py

# Run test suite
python -m unittest discover -s tests -t .

# Build and view the engineering portal
python tools/build_requirements_site.py --output build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
# Open http://127.0.0.1:8760/
```

**Prerequisites**: Python 3.10+, Git, OpenSSH, Poppler (for PDF verification)

## Repository Structure

```
ZARC/
├── docs/                    # Requirements, architecture, and documentation
│   ├── requirements/5.0.0/  # Controlled requirements baseline
│   ├── architecture/5.0.0/  # Draft architecture package
│   ├── design/              # Detailed design documents
│   └── verification/        # Verification and qualification plans
├── src/                     # Source code
│   ├── engineering/         # Python engineering services
│   │   ├── local_exchange/  # Evidence exchange and management
│   │   ├── pipeline/        # CI/verification pipeline
│   │   ├── platform/        # Platform services
│   │   ├── services/        # Core services (composition, policy, trust)
│   │   └── simulation/      # Simulation and verification
│   ├── runtime/             # Portable C runtime
│   └── website/             # Static site generator
├── simulation/              # Verification fixtures
│   ├── renode/              # Renode simulation models
│   ├── providers/           # QEMU and SIL Kit providers
│   └── vehicle/             # Vehicle-level scenarios
├── tests/                   # Test suite
├── tools/                   # Verification and build scripts
└── interfaces/              # Schema definitions
```

## Documentation

| Document | Purpose |
|----------|---------|
| [Requirements Baseline](docs/requirements/5.0.0/README.md) | Controlled requirements register and approval status |
| [Architecture Package](docs/architecture/5.0.0/README.md) | System architecture, components, and interfaces |
| [Development Plan](docs/overview/development-plan.md) | H0 engineering plan and scope |
| [Detailed Design](docs/design/local-engineering/README.md) | Implementation design documents |
| [Verification Plan](docs/verification/qualification-plan.md) | Qualification methodology |
| [Website Guide](docs/guides/website-guide.md) | Operating the engineering portal |
| [Glossary](docs/glossary.md) | Key terms and definitions |
| [Terminology Standard](docs/standards/terminology.md) | Naming conventions |

## Engineering Standards

All contributions must follow:

- [Terminology Standard](docs/standards/terminology.md)
- [Naming Conventions](docs/standards/naming-conventions.md)
- [Glossary](docs/glossary.md)

Run `python tools/check_terminology.py --enforce` to verify compliance.

## For Suppliers and Partners

ZARC is designed for multi-organization collaboration:

- **Evidence Exchange**: Standardized schemas for sharing verification results
- **Integrity Controls**: Cryptographic digests and signature verification
- **Scope Boundaries**: Clear separation of producer and recipient authority
- **Configuration Tracking**: Exact revision and configuration identification

See [Candidate Exchange Contract](docs/design/local-engineering/candidate-exchange-contract.md) for technical details.

## Contributing

We welcome contributions! Please see:

- [Contributing Guide](CONTRIBUTING.md) — How to contribute
- [Code of Conduct](CODE_OF_CONDUCT.md) — Community standards
- [Governance](GOVERNANCE.md) — Decision-making process
- [Support](SUPPORT.md) — Getting help

## Security

Report security issues via [private vulnerability reporting](https://github.com/zarc-labs/ZARC/security/advisories/new). See [SECURITY.md](SECURITY.md) for details.

## License

ZARC is distributed under the [MIT License](LICENSE).

## Citation

If you use ZARC in academic research, please cite:

```
ZARC Labs. (2026). ZARC: Vendor-Neutral Engineering Evidence Exchange (Version 5.0.0).
https://github.com/zarc-labs/ZARC
```

## Contact

- **Questions**: [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions)
- **Bug Reports**: [GitHub Issues](https://github.com/zarc-labs/ZARC/issues)
- **Security**: [Private Reporting](https://github.com/zarc-labs/ZARC/security/advisories/new)
- **General**: conduct@zarc-labs.org
