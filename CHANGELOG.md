# Changelog

All notable changes to the ZARC project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) for the software package. Requirements baselines use separate revision numbering.

## [Unreleased]

### Added
- Pipeline package (`src/engineering/pipeline/`) consolidating CI/verification modules
- Shared simulation utilities module (`src/engineering/simulation/_utilities.py`)
- Website package promoted to `src/website/`

### Changed
- Inlined `architecture_relationships.py` into `verify_architecture.py`
- Moved Renode tests to `tests/simulation/`
- Updated `.gitignore` with IDE and coverage patterns

### Removed
- Standalone `tools/architecture_relationships.py` (inlined)
- Duplicate utility functions across simulation modules

## [0.1.0] - 2026-12-08

### Added
- Initial public release of ZARC 5.0.0 engineering baseline
- Requirements register with 380 requirements and 46 clauses
- Draft architecture package with 30 chapters and 20 ADRs
- H0 synthetic host prototype implementation
- Engineering services for evidence management
- Portable native runtime (C library)
- Renode, QEMU, and SIL Kit verification fixtures
- Engineering portal static site generator
- Comprehensive CI/CD pipeline with 20 workflows

### Documentation
- Requirements browser at https://zarc-labs.github.io/ZARC/
- Architecture documentation and decision records
- Development plan and detailed design documents
- Verification and qualification plans
- Terminology standard and naming conventions

---

## Requirements Baselines

Requirements baselines are versioned separately from the software package. Each baseline represents a frozen, approved requirements set.

### [5.0.0] - 2026-12-01

**Status**: Pending approval (previous signed release is historical record)

- 380 requirements across H0, H1, and clause scopes
- 46 clauses organized by parent requirements
- Complete traceability to architecture components and interfaces
- 24 controlled views with Mermaid sources
- 20 Architecture Decision Records (ADRs)

**Artifacts**: [requirements-v5.0.0 tag](https://github.com/zarc-labs/ZARC/releases/tag/requirements-v5.0.0)

### Historical Baselines

Previous requirements baselines are preserved as historical records and remain accessible via their respective tags.

---

## Versioning

- **Software package** (`pyproject.toml` version): Follows Semantic Versioning
- **Requirements baseline** (5.0.0, etc.): Separate revision numbering for controlled requirements
- **Architecture baseline**: Versioned with requirements but marked as draft until formal approval

The software version (0.1.0) is independent of the requirements revision (5.0.0).
