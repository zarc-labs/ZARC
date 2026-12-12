# ZARC-RT-033 — candidate matched profiling overhead comparison

Compares exactly pinned profiling-on and profiling-off images against a common declared configuration, workload, method, clock and sample inventory. Calculates timing, CPU, RAM, flash and collection bandwidth observations with exact rational bandwidth. Refuses incompatible or malformed evidence. Independent build-diff review, actual selectable native instrumentation and measured uncertainty remain open. No physical or product acceptance claim.

## Normalized capture validation (issue #878)

`engineering.platform.profiling_trace.validate_capture` checks a bounded, already normalized release/completion stream and the original raw capture bytes. It does not decode CTF or any proprietary trace format. The caller supplies independently retained provider identity/version, clock, image, common configuration, workload and raw-byte SHA-256 pins, an exact sample ID inventory and a maximum admitted per-event uncertainty. The normalizer must retain the original capture and produce `zarc.normalized-profiling-trace/1` with these same pins, explicit lost-event count and overflow flag, and an event list with contiguous zero-based sequence, sample ID, release/completion kind, timestamp in nanoseconds and uncertainty in nanoseconds.

The validator refuses unknown or duplicate samples, missing pairs, non-monotonic timestamps, sequence discontinuities, overflow, reported loss, incompatible identities, changed raw bytes and excessive declared uncertainty. It returns elapsed time and the sum of endpoint uncertainty for each pair, in stable sample order. A PASS applies only to normalized inventory consistency; raw translation and instrument calibration remain NOT ASSESSED. The 10,000-pair and 64 MiB limits bound this local candidate, not native capture capacity. Keep complete longer-duration independent timing captures separately.

For the existing matched on/off comparator, use the same predeclared sample inventory and measurement scope. Supply measured CPU, RAM, flash and collection size separately; they cannot be inferred from release/completion timestamps. Actual provider adapters, native instrument execution, measured clock uncertainty, independent build-diff and physical qualification remain open. The primary open CTF path requires a pinned supported Zephyr and Babeltrace/Trace Compass configuration. Optional SystemView/RTT and Percepio snapshot evaluation require separate supported-version, licensing and capture-limit review; no proprietary dependency is required by this validator.

From an exact clean checkout (POSIX shell):

```sh
PYTHONPATH=src:. python -m unittest -v tests.platform.test_profiling_trace tests.platform.test_profiling_comparison
```

Record actual outcomes and limitations without promoting controlled acceptance.
