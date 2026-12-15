# Host resource review projections

Open Automotive Interface Framework (OAIF) consumer review, follow-up to
ZARC #1295 and OAIF #92. This increment adds no runtime dependency on OAIF
and does not replace the current product contract or candidate pin.

The host process producer records elapsed time, CPU and storage deltas,
traced Python allocations and process lifetime resident memory. Only the
traced allocation peak has a direct review projection. The producer does
not supply absolute tracing endpoints, so the caller must separately pin
a declared enclosing interval and clock identity. The report retains the
original scope, source fields and limitations. The enclosure is not an
exact observed interval or calibration evidence. CPU and storage deltas
are not recast as cumulative counters, and lifetime resident memory is
not relabelled as workload memory.

For the whole network interface and whole power domain, the adapter
checks the caller-pinned source report, reuses the existing counter delta
functions, checks sampling intervals and preserves the before and after
raw counter values. It retains source counter reset and calibration
limitations and the original source delta; no process attribution is
inferred. The pair uses an identifier derived from the entire source
record digest, so separate reports cannot be accidentally combined as
one counter stream. The portable interval refers to the snapshot read
window, not an instantaneous counter read. Only network received bytes,
network sent bytes and energy are mapped; packet, error and power
statistics remain in the source report. A source-declared unavailable
domain produces an unavailable observation with no value; its interval
is the requested workload window, not a fictional observation. An
observed out-of-range value refuses rather than being narrowed.

Both adapters preserve input digests, caller clock/epoch context and
source reports for local engineering inspection. Report digests check
integrity, not authenticity. These are not new production schemas,
physical measurements, product acceptance or proof of a counter reset's
absence. Source reports are intended for controlled offline use; they
may include host-specific identifiers. No automatic data publication is
performed.

Run from the checkout with PYTHONPATH=src:.:

    python -m unittest tests.simulation.test_oaif_host_review -v

The new tests exercise synthetic snapshots, source refusal cases and
the existing host process producer. They do not establish physical or
independent qualification. Exact-source OAIF validation and native
numeric/lifecycle/diagnostic collection adapters remain further work.
