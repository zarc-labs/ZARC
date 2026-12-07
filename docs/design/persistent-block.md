# Persistent block host storage

ZARC-SVC-010 candidate: one caller-owned block, bounded version-specific
payload, explicit default bytes, two alternating integrity-checked copies,
logical write budget, expected generation, and selected schema transitions.
Writes sync a temporary file before atomic replacement, sync the directory
and verify the recorded value. An I/O error can leave completion unknown;
read again rather than automatically retry. The newest consistent copy
wins; degraded recovery is explicit, an external generation floor may
refuse older copies, and two corrupt copies never silently become defaults.
An authorized migration uses a trusted caller-supplied transformation;
the destination size and version are checked before changing storage.

This uses a private POSIX directory and serialized owner. Checksums are
not authentication. The logical write budget is not measured medium
endurance and can regress if both copies are lost; a trusted external
generation floor is needed where rollback matters. Two files do not
establish independent physical redundancy. Physical interruption, selected
target driver, retention and endurance evidence remain outstanding.
Acceptance remains NOT RUN.
