# OAIF release declaration and typed-value consumption

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2026-12-26. No independent reviewer,
approval, product acceptance or qualification is recorded here.

The new offline consumer implements the published OAIF 4.0.0 declaration dialect
at the exact immutable release revision recorded in
[`authority.json`](../src/engineering/integration/oaif4/authority.json).
It accepts JSON declarations and typed roles, including observation,
notification, calculation requests/results/errors, local action roles and sample
series values. It **does not execute** any interaction, negotiate a transport,
implement a runtime operation or override existing ZARC platform authority.

The source pin records the release, commit, Git tree, file lengths, Git blob
IDs and SHA-256 digests of the normative schema, syntax vocabulary, reference
model, collection index, all 27 declarations and conformance sources. The
Python reference `model.py`, schema, vocabulary and upstream notice are
byte-identical copies from that release; the consumer verifies the local
pinned bytes before importing the checker. The pin is a repository-controlled
trust anchor, not a signature or evidence of source authenticity. No new
third-party runtime dependency is introduced. The release format comes from
the normative schema, not the ZARC product version.

## Local commands

From a source checkout, with `PYTHONPATH=src` (or use the installed `zarc`
entry point):

```sh
python -m engineering oaif contract inspect contract.json
python -m engineering oaif contract canonical contract.json
python -m engineering oaif contract admit contract.json INTERACTION ROLE value.json --declaration-sha256 CANONICAL_DIGEST
```

`inspect` produces the exact source SHA-256, canonical declaration SHA-256 and
typed interaction inventory; `--source-sha256` optionally compares a separately
supplied source digest. `admit` requires the canonical declaration digest and the
exact interaction/role and outputs the validated value and its canonical digest.
No hidden fallback from another dialect, inferred defaults, number coercion or
provider execution. Errors are explicit refusals with a nonzero exit status.

The shared consumer ingress policy is bounded JSON (2 MiB, 128 nesting levels,
200,000 counted nodes/keys, safe structural integer tokens, duplicate-key
rejection and strict Unicode/UTF-8). Domain numbers are exact canonical strings.
These are local resource/representation limits, not new OAIF protocol or
hardware claims. Unsupported input is refused before consumption, never
silently narrowed.

## Reproduce the release campaign

From a **separately obtained and verified exact OAIF release checkout**, generate
the official corpus for all 25 indexed declarations plus the engineering and
study declarations using the release's `conformance.corpus(Contract(...))`
functions. Concatenate their LF-delimited results, preserving case identity and
declaration digests. Both consumers provide a complete coverage checker:

```sh
python -m engineering oaif contract check-release /path/to/OAIF all-cases.jsonl --studio-root /path/to/ZARC-Studio
```

It verifies every pinned source file, validates all 27 declarations, and demands
one accepted and one rejected case for each typed role, no unknown or duplicate
case and exact canonical declaration identity. Missing or modified source
bytes fail closed. The optional Studio root reproduces and compares both generated
Studio modules from the same pin; it writes neither repository. Local focused unit tests also replay the 98 unchanged
upstream study/engineering fixtures from the repository and refuse malformed
and incompatible declarations.

Measured in the delegated implementation workspace: all 27 released
declarations and 918 generated cases passed both ZARC and Studio new offline
consumer paths; all 459 accepted payloads produced identical canonical SHA-256
digests across consumers. The two generated Studio modules matched their
reproduction from the immutable release. Full repository CI, independent implementation qualification,
runtime/device/transport interoperability and consumer cutover were not run
or granted by these tests.

## Authority boundary

The original 2.0 candidate code and read-only review paths retain their
historical dialect enforcement. They are **not** retargeted by editing a version
token; a different grammar cannot express the same remote lifecycle,
operation, streaming, security or timing assumptions. Existing ZARC runtime
contracts, local-engineering schemas and platform policies remain authoritative
for their current admitted product uses. A coordinated later migration must
resolve all shared-record, remote-interaction, binding, field-bound and
qualification deviations. No consumer cutover is implied.
