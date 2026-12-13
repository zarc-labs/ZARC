# Issues #877 and #878 — open-first tool and trace disposition

RT-033 comparison and normalized trace source reviewed at dc4eb4506ed887630a243dbcc34a31e1e9bd425d: profiling_comparison.py blob 6945b286437ca887a0f85cda3f8674ebc43cbac5; profiling_trace.py blob 408c749e694078017e6c3ad90c92e16ff75b7dfa. New integration regression passes two synthetic normalized provider captures through the existing comparator and refuses loss, overflow, missing events, clock reversal and changed raw digest before comparison. CPU/RAM/flash fixture numbers are synthetic. No measured build overhead or raw native decoder claimed.

| Candidate | Scope | Disposition |
|---|---|---|
| Zephyr CTF + Babeltrace/Trace Compass | primary open trace path | exact versions, event normalization, loss and license review pending |
| GDB + OpenOCD / ST-LINK | virtual/owned lab debug baseline | exact board, SDK, probe firmware and version pending |
| pyOCD / CMSIS-DAP / probe-rs | alternative open tooling | target support and firmware terms pending |
| SEGGER RTT / SystemView target | separately review source revision and notices | HOLD |
| SEGGER SystemView desktop / Ozone / J-Link server / OB | distinct desktop, firmware and hardware restrictions | HOLD; no SFL inference |
| Percepio TraceRecorder | target-side source separately reviewed | HOLD exact revision |
| Percepio View/Profile/Tracealyzer | separate desktop terms, eligibility and activation | HOLD; no registration, keys or paid dependency |

Sources for next exact-version review: https://docs.zephyrproject.org/latest/services/tracing/index.html ; https://studio.segger.com/license-sfl.htm ; https://kb.segger.com/J-Link_OB ; https://github.com/SEGGERMicro/RTT ; https://github.com/SEGGERMicro/SystemView ; https://percepio.com/eula/ ; https://traceviewer.io/feature-comparison/ . These links identify review targets, not verified legal grants. No desktop EULA or telemetry/marketing consent accepted. Keep mandatory CI vendor-neutral. Do not equate an optional snapshot with complete capture; halt/read perturbation, wrap, loss, capture limits and conversion fidelity need separate evidence. For matched builds retain exact images, common configuration excluding only the declared option, independent build diff, raw trace and measured overhead for all RT-033 metrics. At 10ms period, 24h implies 8,640,000 release/completion pairs (17,280,000 events), not inferred from deadline. The bounded 10,000-sample comparator is not capture capacity. Keep full independent timing record and review sampling separately. No WCET, physical or acceptance claim.
