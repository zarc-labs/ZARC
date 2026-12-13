# Native FlexRay SIL Kit event adapter

Trace: ZARC-NET-005.

MODEL_SCOPE: behavioural-approximation, not protocol-conformant. The fixture is an
event injector, not a FlexRay protocol provider. It emits on a 1 ms SIL Kit
simulation-step grid and supplies `cycleCount` as a synthetic label (2 for the
2–4 ms frames, 4 at 5 ms) to exercise the observer's cycle-repetition rule; no
cycle, macrotick, minislot, static/dynamic segment or startup timing is computed.

An optional C++ observer admits an explicitly allocated static slot with channel, cycle repetition and payload word size. Native SIL Kit FlexRay controller callbacks deliver POC and frame observations. Normal-active POC, regular valid-payload indicator, selected schedule, bounded copy and monotonic timestamp are required; null payload, halt or expired observations are unavailable. A separate network-simulation participant injects fixed valid, null and mismatched events through the actual upstream SIL Kit network-simulator API. The coordinated receiver checks actual callback results. The workflow reuses the repository's existing SHA-256-pinned SIL Kit 5.0.8 Linux package.

This is event-level software-in-the-loop, not a physical controller, waveform simulator, full FlexRay protocol engine, startup/synchronization implementation, independent network stack or CRC verification. Controller configuration and external physical network allocation remain outside this fixture. The SDK was not locally available and CI execution is pending; acceptance NOT RUN.

Upstream API reference: https://github.com/vectorgrp/sil-kit/tree/v5.0.8/SilKit/include/silkit/services/flexray and https://github.com/vectorgrp/sil-kit/blob/v5.0.8/SilKit/IntegrationTests/ITest_NetSimFlexRay.cpp.
