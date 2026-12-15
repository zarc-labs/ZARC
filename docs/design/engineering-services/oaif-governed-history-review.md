# Governed lifecycle history replay — offline engineering review

Refs ZARC #1304, OAIF #95, ZARC-SVC-001/011/028. The tool reuses the
existing pinned OAIF governed-service review implementation. The native
runtime and its compatibility preview are unchanged.

A separately pinned raw UTF-8 JSON transcript declares configuration,
local clock domain and epoch, bounded descriptors and expected request
outcomes, states and changes. The replay starts from a newly created
STOPPED registry. Each accepted request must append exactly one immutable
event with the expected ordered state changes, including cascaded
degradation; refused requests must preserve the same registry, history
and accepted completion. The inspection report distinguishes the input
attempt sequence from accepted event history. Clock identity is a caller
declaration, not calibration. Digest equality is not authenticity.

The campaign uses the existing OAIF golden history and a separate
three-service recovery/cancellation/cascade history, plus empty history,
bad claims, malformed bytes and bounded-input refusals. It checks all four
pinned source/vector blobs before executing the three known OAIF modules
in a fresh interpreter. No code is downloaded or deployed.

    python src/engineering/tooling/verification/check_oaif_governed_history.py ../OAIF

The exact clean checkout guard is required by the CLI. This is not a
native state-machine implementation or migration of actual service
history. STARTING/FAILED states, cancellation and cascades must not be
silently translated to native descriptor operations. No hardware control,
live registry mutation, authority change, acceptance or release claim.

## Executed isolated evidence — 2026-12-15

The new ZARC replay module and campaign script match Git blobs
4f956fadf4cb52887116464db6eb627e296d951f and
c6aaca75bf549fa1c23c937722421b88d3194540. The three OAIF source
modules and the original golden vector match all four pinned Git blobs.
The exact authored campaign function executed locally against those
reconstructed source bytes: three histories, 32 requests (21 accepted,
11 expected refusals) and 17 invalid transcript refusals passed.
The 24-step recovery history was replayed twice with identical output.
The actual accepted history includes cancellation, explicit recovery,
inclusive deadline and multi-level degradation; restoration of one
service does not promote its dependents automatically.

Trace SHA-256 identities:
- Golden: abca9f303bc2923b631e905301ab7305b573b23c05191846ce1b45396c929324
- Recovery: 837f66afd4422aef5281e5461f632e86077e4c8ae8f8d587a334b84b78aa452a
- Empty: 0dd3dac981b584f89c2ed73e45277a5a40d3889faef4e191a7fd36dab2b8b845

The full-checkout CLI guard was not exercised; the local run called
the same campaign function directly, including its blob checks.
This is isolated review evidence, not native execution or complete
three-repository verification. The combined runner now invokes this
campaign in its own interpreter before the consumer comparisons.
