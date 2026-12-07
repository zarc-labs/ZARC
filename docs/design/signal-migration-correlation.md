# Signal migration and correlation candidates

ZARC-SUP-006: the read-only migration adapter accepts a narrowly declared
little-endian integer DBC record subset, preserves source identity, frame and
signal metadata, exact decimal scaling, direction, unit and separately allocated
initial/invalid values. Unsupported or ambiguous input yields explicit findings
and no candidate configuration. Rights declarations and external pins are
required; the implementation does not authenticate licensing. Full DBC/LDF/
ARXML semantics, native build generation, actual supplier approval and independent
validation remain open. No transmission or control path is provided.

ZARC-VER-005 / ZARC-ENG-011: the observation comparator requires separately
pinned plan and capture records, matched logical scenario/stimulus/oracle,
declared provider identities and calibration references for a physical record.
Every declared sample is compared or reported unavailable. Integer-scaled values
use conservative uncertainty intervals; exact values preserve their type.
Synthetic vectors test the calculator, not a physical bench. Actual instrument
acquisition, physical evidence authenticity, preapproved tolerances, independent
provider execution and review remain open.

Run the two unit modules via the existing Python test discovery. No requirements
or approval records are changed. Product acceptance remains NOT RUN.
