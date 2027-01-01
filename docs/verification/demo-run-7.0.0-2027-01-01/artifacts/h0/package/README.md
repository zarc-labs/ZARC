# ZARC H0 exchange package

Commit pin: 3405d0461864b96f803c1029a6dc201d7c90207f
Stated at the revision the run executed against, per `../run-manifest.json` (`zarc_revision`); the tree moved while this lane ran, so the pin is the measured revision and not the commit that recorded the file.

Package: `PKG-H0-53414C1F484F`
Configuration: `CFG-H0-001`
Conformance: `C0` (no product verdict is asserted).

## Contents

| Artifact | Role | SHA-256 |
| --- | --- | --- |
| `artifacts/inventory.json` | inventory | `7bbe76ee7c24404afa3b045eed89a49ae8c22273d44294f41681a4321ac5764f` |
| `artifacts/validation.json` | validation | `17fbbd100ff43eb2b880547fcacef932cb4b82d88d3099f214db6ba65ec7328a` |
| `artifacts/traceability.json` | traceability | `b6d6194c6d847790f6e10dfd896a3e0a2acb13b2cac8d054285c826fa0b557ef` |
| `artifacts/impact.json` | impact | `36dbe0b7cc1b28853081d83cf6b167d0e46008c9190a129cfc47b7b4bd539ce6` |
| `artifacts/source-evidence.json` | source_evidence | `e1a7f728a9798f943f50154a3cc111f8159a580faefdb347af98b64871977637` |
| `artifacts/change-request.json` | change_request | `bdebc01b372103eb2f799c0cab53ea030cf5eb3fbdae56484dafd1d2b21b74e4` |
| `artifacts/conformance.json` | conformance | `e8b4501461c552705d58813602d997f1d519fc4cd6a91ce55a1aca5e9cdee798` |
| `artifacts/view-internal-review.json` | view | `384765338cbb826028f8248f9fa49de96738ff50780f70186fd30f65abb12578` |
| `artifacts/view-supplier-export.json` | view | `cab152e1610e70560d2f657b898275d60863d146d789ff56799399ae06b85c7b` |
| `artifacts/audit-internal-review.json` | audit | `4d32ac51b14fb0b0b2d3785a42ce61cc1c76d7910e968cfef4f76b267ef5a3a1` |
| `artifacts/audit-supplier-export.json` | audit | `1ec8c56f1c168b260113f01171f23390fd74b7d1d3414b7805db87ed9cdbbcb0` |
| `schemas/change-request.schema.json` | schema | `bbb9cc7915bb7f44c3246eb2ff837cc25011e2364c9afa41fc6e4eccf4659873` |
| `schemas/conformance.schema.json` | schema | `16192e4689bb2e0c81c00752d3c0d1f807c7d96be869e3cd4c242850f5a40079` |
| `schemas/design.schema.json` | schema | `fdf3a60ac318bb6bec4191d01130e927ab2413cf040127640f7f934d3bd67939` |
| `schemas/evidence.schema.json` | schema | `12e885729b169153ff281a0859aa4e4eba76d1e97c0c360de4be6e7e427bcc85` |
| `schemas/exchange-package.schema.json` | schema | `e7fbea3a5316e77d8d95fe85c1ba65c1b69ff4481a02837f5afa18a9ff8cfcbb` |
| `schemas/inventory.schema.json` | schema | `0b55db423a4a42ad0d5507fd23367b5c80a07306995cfbeca20eaf2c88d8e008` |
| `schemas/needs.schema.json` | schema | `3e1323d7457c0edd629f19ee3ae15e14f17635747cc70c775891f8e5ff1cd620` |
| `schemas/permissions.schema.json` | schema | `2dba237c65a3cc78755e4bc00a021dcfd322a67bb12fc39ced7206fe39007988` |
| `schemas/requirements.schema.json` | schema | `6e0df6dfbb2c939ab6d262c76c10f49fa850b341ea7d227d0f5291acd8f20abf` |
| `schemas/verification.schema.json` | schema | `19c06cd153741ec3596411f201bdbce7c0a4a5babe15d4669ab8f7eff52728a8` |
| `schemas/workspace.schema.json` | schema | `d519a8bcb6b34909693b46a4b9148079f9a25ae35f95f30ff0af8159cb8e2d5e` |

## Open items

- `REQ-COMMS-001` (REQUIREMENT): APPLICABILITY_UNKNOWN:VER-COMMS-001; EVIDENCE_NOT_PASS:EVD-COMMS-001
- `REQ-DIAG-001` (REQUIREMENT): EVIDENCE_MISSING:VER-DIAG-001
- `EVD-COMMS-001` (EVIDENCE): APPLICABILITY_UNKNOWN

## Held or invalidated evidence

- `EVD-CHARGE-001`: INVALIDATED (DEPENDS_ON_CHANGED_FACT); source verdict unchanged.
- `EVD-COMMS-001`: HELD (APPLICABILITY_UNKNOWN); source verdict unchanged.

## Limitations

- Synthetic H0 fixture only; not a supplier export.
- No independent recipient decision is recorded.
- No physical, SIL or HIL evidence is present.
- System acceptance remains NOT RUN.

Verify offline with:

```sh
python -m engineering.local_exchange verify-package --package <this directory>
```
