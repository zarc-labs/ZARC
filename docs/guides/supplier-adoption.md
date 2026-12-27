# ZARC Adoption Guide for Suppliers

This guide helps suppliers understand how to integrate with ZARC for engineering evidence exchange.

## Overview

ZARC enables suppliers to:
- Receive standardized requirements from OEMs
- Generate evidence in a controlled format
- Exchange verification records with cryptographic integrity
- Maintain clear scope boundaries between producer and recipient

## OAIF interface transition

For offline declaration and exact typed-value review use the [release-pinned OAIF consumer](../oaif-consumption.md). It reads one pinned upstream revision, refuses unsupported syntax, and states no conformance claim; ZARC runtime and engineering authority remain separate from that contract until a coordinated cutover is authorized.

The [Open Automotive Interface Framework (OAIF)](https://github.com/zarc-labs/OAIF) is a proposed independent upstream authority for reviewed public automotive interface specifications. The existing ZARC contracts remain authoritative until the [controlled transition](https://github.com/zarc-labs/ZARC/issues/1231) authorizes a cutover. The earlier [OAIF 2.0.0 frozen review candidate](https://github.com/zarc-labs/OAIF/tree/932cdee7d47ff94adbf844ca27daca90bb932a30/specification) is referenced at the immutable revision `932cdee7d47ff94adbf844ca27daca90bb932a30`, never at a floating branch, and it is not a production or normative release. ZARC's per-path migration dispositions are recorded in the [cross-repository migration register](../governance/oaif-200-candidate-migration-register-2026-12-19.md).

For a proposed consumer migration, record the current contract and source revision, exact immutable candidate version and digest, authorized scope, offline integrity and compatibility results, and rollback procedure. Do not change production pins or retire existing authoring authority merely because the candidate can be read or tested. Both ZARC and [ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio) must meet the applicable cutover gates; recipient acceptance remains a separate decision.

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
   - Development execution results and recipient acceptance are separate; product acceptance remains NOT RUN

### Step 2: Set Up Your Environment

```bash
# Clone ZARC repository
git clone https://github.com/zarc-labs/ZARC.git
cd ZARC

# Set up Python environment
export PYTHONPATH="$PWD/src:$PWD"

# Verify baseline integrity
python docs/verify_requirements.py
python -m engineering.tooling.architecture.verify_architecture
```

### Step 3: Generate Evidence

#### Create a Verification Record

The following is a synthetic record example, not a test execution or a recipient acceptance decision. Start with an existing directory containing only the two named observations. Record the actual result and configuration after execution; this example deliberately records NOT RUN.

```python
from pathlib import Path
import subprocess
from engineering.services.evidence import record
from engineering.local_exchange.serialization import write_json

root = Path("my-verification")
revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
result = record(
    root,
    identity="supplier-a-component-x",
    configuration={"fixture": "example", "environment": "synthetic"},
    observations=["test-results.json", "coverage-report.html"],
    source_commit=revision,
    environment="SYNTHETIC_HOST",
    state="NOT RUN",
)
write_json(root / "record.json", result)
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
| `source_result` | `PASS`, `FAIL`, `MISSING`, `INCONCLUSIVE`, or `NOT RUN` |
| `artifacts` | Inventory of files with digests |
| `acceptance` | Always `"NOT RUN"` (recipient decides) |
| `conformance` | Always `"C0"` (candidate level) |

### Step 4: Exchange Evidence

#### Package for Delivery

The current H0 package implementation works with the supplied workspace and fixture schemas. It is not a generic wrapper for arbitrary verification records. From the repository root, use a fresh output directory for the candidate demonstration:

```sh
python -m engineering.local_exchange package --out build/supplier-example
python -m engineering.local_exchange verify-package --package build/supplier-example
```

The generated package contains `manifest.json`, `README.md`, `artifacts/` and `schemas/`. The manifest identifies the exact artifact inventory, digests, configuration, limitations and decision authority. Consult the [H0 detailed design](../design/local-engineering/README.md) before substituting a supplier workspace. Package integrity does not establish recipient acceptance.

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

Use the pinned provisioning instructions and supported commands in the [Renode virtual lab](../../simulation/renode/virtual-lab.md) and [cross-provider time authority](../../simulation/providers/lockstep/README.md). Select the relevant workflow in [GitHub Actions](https://github.com/zarc-labs/ZARC/actions) and retain the actual revision, configuration, logs and limitations.

These fixtures demonstrate the expected evidence format and scope boundaries.

## Reference integration and handoff checklist

Use this candidate checklist for ZARC-ADOPT-040 and the independent H1 handoff. The integrator owns the result and must record the actual configuration and limitations; the author of the checklist does not supply the recipient decision.

| Stage | Required record | Exit |
| --- | --- | --- |
| Entry | Supplier and recipient organizations, authorized export, disclosure scope, agreed contract and native tool versions | Both parties confirm scope and data authority |
| Configuration | Full Git source revision, requirements manifest identity, selected profile, schema versions, exact fixture and independently derived expected observations | Immutable identities and applicable interface contracts are available |
| Baseline | Native comparison task, toolchain, inputs, agreed measurement method and acceptance criteria | Reproducible starting configuration |
| Development fixture | Run the [workspace checks](../../README.md#verify-the-workspace) and candidate H0 package/verification commands above | Record exact command, tool versions, result, raw artifact locations and digest |
| Independent receiver | Verify the selected contract without relying on producer-only internals; exercise valid, refused, missing and unsupported inputs | Record separate result, limitations and unresolved claims |
| Controlled change | Record affected, unaffected and unknown evidence; test substitution, migration and exit | No automatic acceptance or evidence reuse |
| Decision | Named independent recipient, review scope, evidence identifiers and signed decision | Accept, reject or defer only within allocated authority |

### Candidate integration evidence record

Copy the following fields into a controlled participant record; blank fields are unresolved, not passes. Do not commit proprietary exports or credentials.

| Field | Value to record |
| --- | --- |
| Participant organizations and roles | |
| Authorized scope and permission reference | |
| Source commit and configuration digest | |
| Requirements, clauses and interface identities | |
| Contract/schema versions and tool versions | |
| Input/oracle identities and deciding criteria | |
| Command, raw evidence and artifact digests | |
| Actual result and limitations | |
| Affected evidence and re-verification | |
| Recipient decision, authority, date and signature reference | |

The actual independent deployment exercise remains NOT RUN. See [H1 entry and acceptance tracking](https://github.com/zarc-labs/ZARC/issues/319) and the [interface design worklists](../design/engineering-services/implementation-assessment.md). A successful local candidate package is not an independent handoff or a product verdict.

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
