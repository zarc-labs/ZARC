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
