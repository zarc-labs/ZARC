# Dependency monitoring and distribution review


Commit pin: 50a3a07a072a710e9459ade365c0da20dde19f0d
Use the [draft dependency register](../architecture/5.0.0/25-dependencies-licensing.md) to identify the relevant technical role. NewtonRedRing owns follow-up in the repository. Review dependencies before accepting an update, before approving a distribution, and on receipt of a material upstream security, licence, support or compatibility notice. For an active release candidate, review unresolved items at each release readiness checkpoint.

For a selected revision or distribution, record the upstream identity, exact version or digest, usage and redistribution scope, maintained upstream source, licence text, notices, known obligations, advisory and support status, and owner. Preserve the observed date and links. Review dependency and toolchain changes against affected configurations, licences, schema and runtime behavior, and relevant qualification evidence. Keep upstream-only references separate from tooling and shipped content. Verify the changed configurations before relying on a new pin.

## Open distribution decisions

| Item | Evidence required before approval |
| --- | --- |
| DEP-003, Zephyr SDK | Inventory and notices for the SDK components and libraries present in the selected build and distributed outputs. |
| DEP-008, CARLA and Unreal | Terms and asset obligations for the selected commercial configuration. |
| DEP-022, optional NPU runtime | Provider-specific licence and redistribution evidence for the selected hardware and runtime. |
| DEP-026, OpenSSL | Distribution package identity, applicable notices and provider module inventory. |
| DEP-027, AAOS and optional Google services | Configuration-specific AOSP obligations and applicable service agreement. |
| Public GT-R model and poster | The portal uses a supplied GLB and a render derived from it. Record the original source, creator and applicable redistribution terms. The model metadata identifies the exporter only. |

The website distributes Three.js and its GLTFLoader with the [MIT notice](../../website/vendor/three-license.txt). A product release requires a resolved inventory for that exact deliverable. Assemble its NOTICE from the applicable original notices and upstream attribution, and preserve the inputs and resulting digest with the release evidence. Items still awaiting scope or rights evidence remain open in [#372](https://github.com/zarc-labs/ZARC/issues/372) and block the applicable [release decision](release-plan.md).
