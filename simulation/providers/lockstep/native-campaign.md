# Repeated native Renode/SIL Kit grant-barrier campaign (candidate)

IDC-06/08/15/16; WP03/05/06/17/49 partial. Reuse the pinned existing native
`data-exchange.robot` suite and its built Zephyr H743ZI firmware and C++ bridge.
Build the dependencies and fixture at the exact selected commit, provisioning the Zephyr SDK with `simulation/renode/install-sdk.sh`. The former `.github/workflows/verify-synchronized-simulation.yml` gate was withdrawn from the tree, so this is a manual procedure; retain its output with the revision it ran against.
Use a trusted Linux checkout at the exact selected commit, with a portable Renode
installation and provisioned SIL Kit registry; preserve the required library path.
Run inside the existing isolated network namespace with only active loopback and
no routes, under the intended unprivileged user. The runner does not create that
namespace, build or download dependencies, or accept arbitrary Robot scripts.

```sh
PYTHONPATH="$ZARC/src:$ZARC" python -m engineering.simulation.lockstep_native_campaign \
  --source "$ZARC" --commit "$COMMIT" --renode "$RENODE_DIR" \
  --registry "$REGISTRY" --output "$NEW_OUTPUT" --repeats 2
PYTHONPATH=src:. python -m unittest discover -s tests/simulation -t . -p test_lockstep_native_campaign.py -v
```

Each of two to four runs gets its own fresh registry process, capture directory,
Robot result and retained log. The existing Robot `OUT` variable is overridden
for the separate capture directory, and the fixture still reads the source
checkout's prebuilt firmware and bridge. The exact test name, passing result,
firmware and selected executable/model identities are checked before a final
campaign record. The replay verifier independently compares retained captures;
output `evidence/` contains its strict manifest and run inventory. Preserve the
manifest hash independently. Failure leaves diagnostic outputs without a final
completion record. Do not execute simultaneous campaigns in the same namespace.

Selected file digests are not a full dependency closure or attestation, and
must be compared with trusted provisioned tool identities separately. The runner
requires a stable checkout and toolchain. Process-group cleanup is not a security
sandbox. Tests run synthetic host child processes and the actual replay oracle;
namespace admission is unit-tested separately. The real Renode/SIL Kit fixture
and native report layout must still be confirmed in the integrated campaign.
No physical timing or target equivalence, independent acceptance, or general
CAN/SIL Kit adapter conformance is claimed.
