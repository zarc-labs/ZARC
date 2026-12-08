# Incident reproduction exchange — candidate implementation

Scope: ZARC-ENG-015, ZARC-ENG-016 and independently scoped ZARC-ENG-016.1.
Architecture allocations: CMP-025 / INT-021 and CMP-014 / INT-010.

The local engineering adapter exports a versioned reproduction body from a
caller-authorized, digest-pinned observation record and disclosure policy.
Only explicitly selected bounded integer or Boolean stimuli (or explicitly
invalid null samples) are retained. Relative ticks, clock identity and tick
scale preserve the selected time relationships without copying absolute
observation ticks or unselected payloads. Missing stimulus identities and
redaction counts are explicit; no unselected observation identity is exported.

The authoritative recorder identity and retained record reference are kept
separate from the engineering export and its own digest. The policy supplies
a versioned model identity and limitations. The adapter does not read or
modify an authoritative recorder, authorize disclosure, certify recorder
compliance or claim the export represents physical execution.

A regression disposition links the exact package digest to scenario identity,
version, source commit, scenario and fixture digests and supplied verdict,
or records an unresolved reason and responsible owner. Missing stimuli
prevent a LINKED disposition. A scenario verdict is not a product acceptance
decision, and the adapter does not authenticate execution evidence.

The six regression tests exercise synthetic scope filtering, relative time,
missing observations, invalid samples, duplicate observations, immutable
pins, model/recorder separation, versioned regression linkage and refusal
of fabricated acceptance states. Use the existing host unit verification:

    PYTHONPATH=src:. python -m unittest -v tests.local_exchange.test_incident_reproduction

This is a local callable candidate, not an independently reviewed profile,
complete incident acquisition workflow or approved recipient integration.
Real lawful disclosure decisions, authoritative recorder integration,
trusted provenance, scenario execution/replay, and independent review remain
open. Requirement acceptance remains NOT RUN.
