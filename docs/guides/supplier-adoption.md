# ZARC Adoption Guide for Suppliers

This guide helps suppliers understand how to integrate with ZARC for engineering evidence exchange.

## Overview

ZARC enables suppliers to:
- Receive standardized requirements from OEMs
- Generate evidence in a controlled format
- Exchange verification records with cryptographic integrity
- Maintain clear scope boundaries between producer and recipient

## Understanding Your Obligations

### As an Evidence Producer

When you generate evidence for an OEM recipient:

1. **You control the evidence generation process**
   - Your tools, your environment, your verification
   - You record the exact configuration and revision

2. **You cannot claim acceptance**
   - Only the recipient decides whether to accept
   - Your role is to provide truthful, complete evidence

3. **You must preserve integrity**
   - Cryptographic digests ensure artifacts aren't tampered
   - Configuration tracking ensures reproducibility

### As an Evidence Recipient

When you receive evidence from a supplier:

1. **You control the acceptance decision**
   - Review the evidence against your requirements
   - Decide whether to accept, reject, or request changes

2. **You verify integrity independently**
   - Check digests match the claimed artifacts
   - Verify signatures if provided

3. **You maintain your own records**
   - Your acceptance decision is separate from the producer's evidence
   - You track your own configuration and scope

## Integration Steps

### Step 1: Understand the Requirements

1. **Obtain the requirements baseline**
   - Download from the OEM or access via Engineering Portal
   - Identify requirements applicable to your scope

2. **Review traceability**
   - Each requirement links to architecture components
   - Understand which clauses apply to your deliverables

3. **Note the status**
   - Requirements may be PENDING approval
   - Evidence status is NOT RUN until you execute verification

### Step 2: Set Up Your Environment

```bash
# Clone ZARC repository
git clone https://github.com/zarc-labs/ZARC.git
cd ZARC

# Set up Python environment
export PYTHONPATH="$PWD/src:$PWD"

# Verify baseline integrity
python docs/verify_requirements_5.py
python tools/verify_architecture.py
```

### Step 3: Generate Evidence

#### Create a Verification Record

```python
from engineering.services.evidence import record
from pathlib import Path

# Define your evidence
root = Path("my-verification")
result = record(
    root,
    identity="SUPPLIER-A-COMPONENT-X",
    configuration={"tool_version": "1.0", "environment": "lab"},
    observations=["test-results.json", "coverage-report.html"],
    source_commit="abc123...",  # ZARC commit used
    environment="SIL",
    state="PASS"
)

# result contains the verification record
# Save to root / "record.json"
```

#### Evidence Schema

A verification record includes:

| Field | Purpose |
|-------|---------|
| `schema` | Must be `"zarc.verification-record/1"` |
| `identity` | Your unique identifier for this evidence |
| `configuration_sha256` | Digest of configuration used |
| `source_commit` | ZARC revision this evidence addresses |
| `environment` | `SIL` or `SYNTHETIC_HOST` |
| `source_result` | `PASS`, `FAIL`, `MISSING`, or `INCONCLUSIVE` |
| `artifacts` | Inventory of files with digests |
| `acceptance` | Always `"NOT RUN"` (recipient decides) |
| `conformance` | Always `"C0"` (candidate level) |

### Step 4: Exchange Evidence

#### Package for Delivery

```python
from engineering.local_exchange.package import create

# Create delivery package
package = create(
    records=[verification_record],
    source_commit="abc123...",
    configuration=configuration_dict
)

# Package includes:
# - manifest.json with digests
# - All artifact files
# - Schema definitions
```

#### Delivery Contents

A ZARC delivery package contains:

```
delivery/
├── manifest.json          # Package identity and artifact list
├── records/
│   └── record.json        # Verification record
├── artifacts/
│   ├── test-results.json  # Your test outputs
│   └── coverage-report.html
└── schemas/
    └── delivery.json      # Schema definitions
```

### Step 5: Recipient Review

The OEM recipient will:

1. **Verify package integrity**
   - Check manifest digests
   - Validate schema conformance

2. **Review evidence**
   - Assess test coverage
   - Evaluate results against requirements

3. **Make acceptance decision**
   - Accept: Evidence satisfies requirements
   - Reject: Evidence insufficient or incorrect
   - Defer: Additional evidence needed

## Security and Integrity

### Cryptographic Controls

ZARC uses SHA-256 digests to ensure:

- **Artifact integrity**: Files haven't been modified
- **Configuration identity**: Exact environment tracked
- **Revision binding**: Evidence linked to specific requirements

### Signature Verification (Optional)

For high-assurance scenarios:

```python
from engineering.services.trust import verify_detached

# Verify detached signature
result = verify_detached(
    data=record_bytes,
    signature=signature_bytes,
    public_pem=public_key_bytes,
    trusted_key_digest=expected_key_hash
)
```

### Scope Boundaries

**Critical principle**: Producer authority ≠ Recipient authority

- You (producer) control evidence generation
- Recipient controls acceptance decision
- Neither can claim the other's authority

## Common Scenarios

### Scenario 1: Component Verification

You supply an ECU component. The OEM requires evidence that your component meets ZARC-ENG-001.

1. Generate test results in your environment
2. Create verification record with your configuration
3. Package with artifacts and deliver
4. OEM reviews and decides acceptance

### Scenario 2: Integration Testing

Multiple suppliers contribute to a system. Each provides evidence for their scope.

1. Each supplier generates evidence for their component
2. OEM aggregates evidence across suppliers
3. System-level verification uses combined evidence
4. Acceptance decisions made per-requirement

### Scenario 3: Change Impact

Requirements change. You must assess impact on existing evidence.

1. Review new requirements baseline
2. Identify affected evidence
3. Re-execute verification if needed
4. Deliver updated evidence with new revision

## Best Practices

### Do

- ✅ Use exact configuration tracking
- ✅ Preserve all artifacts with digests
- ✅ Document limitations explicitly
- ✅ Link evidence to specific requirements
- ✅ Maintain your own acceptance records

### Don't

- ❌ Claim acceptance on behalf of recipient
- ❌ Reuse evidence from different configurations
- ❌ Omit failed or inconclusive results
- ❌ Modify artifacts after digest calculation
- ❌ Share proprietary information in public channels

## Tool Integration

### Adapting Existing Tools

Your existing test tools can integrate with ZARC by:

1. **Output standard formats**
   - JSON for structured results
   - Include configuration metadata
   - Generate coverage reports

2. **Track configuration**
   - Record tool versions
   - Capture environment details
   - Note any assumptions

3. **Preserve integrity**
   - Calculate digests before packaging
   - Don't modify artifacts after creation
   - Keep original results immutable

### Using ZARC Verification Fixtures

ZARC provides reference fixtures you can use:

```bash
# Run Renode simulation
cd simulation/renode
./run-demo.sh

# Run QEMU verification
cd simulation/providers/qemu
python run.py

# Run SIL Kit scenarios
cd simulation/providers/lockstep
./run-isolated.sh
```

These fixtures demonstrate the expected evidence format and scope boundaries.

## Support and Feedback

- **Technical questions**: [GitHub Discussions](https://github.com/zarc-labs/ZARC/discussions)
- **Integration issues**: [GitHub Issues](https://github.com/zarc-labs/ZARC/issues)
- **Private consultations**: Contact maintainers directly
- **Security concerns**: [Private Reporting](https://github.com/zarc-labs/ZARC/security/advisories/new)

## Next Steps

1. **Review requirements** applicable to your scope
2. **Set up local environment** using the Getting Started guide
3. **Run reference fixtures** to understand evidence format
4. **Plan integration** with your existing tools
5. **Engage with community** for questions and feedback

---

*This guide is for informational purposes. Actual integration requirements are determined by your contractual agreements with OEM partners.*
