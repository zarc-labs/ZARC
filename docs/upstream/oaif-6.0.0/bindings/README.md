# Declarative bindings

`catalog.json` contains the binding mappings shipped with OAIF 5.0.0. Each row
states the target name, the mapped OAIF profile, the supported subset, and its
limitations.

These are contract declarations only. They do not include protocol stacks,
drivers, native libraries, generated SDKs, device access, or interoperability
evidence. Realization repositories may consume a row and must independently
qualify their implementation.

## Additional projection rules

`projections.json` defines partial, one-way design mappings. Each source requires the stated metadata. Refuse the projection when a refusal condition holds or a listed loss affects a mandatory obligation. These rows grant no wire profile, native support or interoperability claim.

Target editions identify design inputs for review. The DBC subset is locally defined. No target is admitted for protocol conformance or rights clearance by this table.

## Fidelity and evidence

Classification applies only to the named source subset in the declared direction. CONDITIONAL requires the stated preconditions and excludes any mandatory feature named in the limitation. LOSSY identifies information outside the mapping. Refuse a mapping if that information is required. No reverse mapping is authorized by a one-way declaration.

The embedded metadata schemas describe OAIF design inputs. Their numeric domains are local bounds for these subsets. Contract identity and the source selector identify the input to review. Derived declarations such as overlap, exceeds_mtu and encoding_compatible must be checked against the actual source and target by the realization owner. A successful metadata case establishes structural admission only. It cannot verify a declared fact about a device or peer.
