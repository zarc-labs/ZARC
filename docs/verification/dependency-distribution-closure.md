# Dependency distribution closure


Commit pin: ef61368c647b05075d59f55e043d1385710bee16
Status: HOLD for affected distribution; no legal or supplier approval asserted. Tracks #372, ARC-025, ZARC-VER-003 and ZARC-VER-021.

| Item | Owner role | Required evidence | Disposition |
| --- | --- | --- | --- |
| Zephyr SDK | Toolchain | Actual linked and bundled component inventory, notices, exceptions | HOLD |
| CARLA / Unreal | Verification / legal | Engine and asset terms for selected commercial use | HOLD if selected |
| Vendor NPU | AI / legal | Exact firmware/runtime, deployment and redistribution grant | HOLD if selected |
| OpenSSL | Security / legal | Distribution package identity, provider modules, notices | HOLD |
| AAOS / Google services | Host / legal | Selected AOSP inventory and separate service agreement | HOLD if selected |
| COVESA VSS | Data / legal | Exact schema and generator export, covered files and notices | HOLD |
| Three.js / GLTFLoader | Website / legal | Exact vendored version, upstream notice and delivered paths | HOLD |
| GT-R GLB and derivative poster | Website / legal | Removed from the current tree; existing procedural model substitutes. Original author, provenance, licence and permission remain required before any reinstatement | EXCLUDED; historical rights unresolved |
| SOAFEE / OCI | Host / legal | Actual selected components and guest distribution scope | HOLD if selected |

Before a public distribution, reconcile shipped files with a resolved SBOM, obtain owner and legal disposition, retain original licence texts and notices, and bind the review and generated NOTICE to exact artifact hashes. If rights for an asset cannot be established, replace it with an independently created or explicitly licensed asset and verify portal references. Optional unused items must have a documented exclusion rather than an invented approval. Review before publishing a new affected artifact. No frozen requirement is changed.
