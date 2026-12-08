# Selected P01 extension

The retained earlier five-node campaign executed both native guest tests;
the aggregate Robot result was missing from the gate's expected directory.
The current runner preserves each aggregate before subsequent execution.
The gate additionally compares file-backed ELF load sections with Intel HEX
and the exact BIN image, including erased-byte padding. This checks retained
file identity, not simulated memory or physical readback.

The optional native persistent diagnostic profile selects persistent.conf
along with the role configuration. It uses the board's dedicated storage
partition, appends up to 64 checksummed records, verifies each write, scans
records on boot and refuses torn or exhausted storage. It never erases flash
automatically. Native execution and admitted physical storage remain open.

The auxiliary load model adds switches, windows, fans, lamps, position, current
and voltage observations alongside the separately implemented longitudinal
vehicle model. The signal allocation register distinguishes already connected
native signals from model-only signals. The auxiliary and longitudinal models
are not yet one electrically coupled native campaign. No additional physical
model admission, safety qualification or acceptance is established.

New code remains unverified at authoring. No SRS changes.
