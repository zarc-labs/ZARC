# Declared memory placement and protection admission

Candidate implementation of the configuration-admission portions of
ZARC-PL-013 and ZARC-PL-019. The versioned Python contract
`engineering.platform.memory_placement.check_memory_placement` binds a
caller-selected exact target, profile and image to declared inventory and
linker-map SHA-256 references. It accepts a bounded, non-aliasing bank and
placement inventory, rejecting contradictory ranges, unavailable banks or
protection capabilities, missing declared startup dependencies, incompatible
cacheability and insufficient declared bandwidth or endurance.

Banks declare flash, RAM, TCM or external memory, access properties, optional
MPU/MMU protection and DMA protection. Placements declare the required
properties, privilege separation and limits. External banks require a named
startup dependency. False executable/writable flags on a placement mean no
such capability is requested, not proof of hardware enforcement of NX or
read-only access. Zero bandwidth/endurance requirements mean no minimum
requested. Null bank endurance is unknown, not unlimited.

Run the portable contract tests with
`PYTHONPATH=src:. python -m unittest tests.platform.test_memory_placement -v`.
The admission report retains exact declaration identity and validated
placements. SHA-256 fields are supplied references, not verified evidence
files. The contract does not program protection, configure hardware, parse
linker maps, observe startup, or measure bandwidth/endurance. Actual target
configuration linkage, physical measurements, benign isolation verification
and independent review remain open. No acceptance or physical verification
is inferred from declaration admission.
