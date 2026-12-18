# Host dependency qualification


Commit pin: 4901739122056f927c277952557492c076785df6
Status: Linux CI feasibility only; Windows and macOS NOT RUN. Applies to candidate host engineering profiles; native Linux-specific network and simulation fixtures are not implied to be portable.

| Host | Candidate scope | Evidence required |
| --- | --- | --- |
| Ubuntu 24.04 | Current reference CI | Exact Python/tool versions, package closure and relevant tests |
| Windows | Engineering core and portal generation | Clean venv, package build, import and unit tests, portal build, explicit unsupported POSIX fixtures |
| macOS | Engineering core and portal generation | Same tests with selected architecture and OS version, explicit unsupported Linux fixtures |

For each host, use a clean workspace and independently approved tools and dependencies. Record OS release/architecture, Python and build-backend identity, resolved wheel hashes, compiler where used, test command, pass/fail/skip counts and generated artifact digest. Review skips against the profile instead of reporting skipped coverage as a pass. No host support declaration until each claimed configuration has an exact-revision evidence record and owner approval.

Scope and acceptance remain separate from the SRS baseline. Do not infer native Renode, SocketCAN or Linux network namespace support from a portable Python test.

## CR-011 owner direction

The [candidate host matrix](../governance/cr-011-host-support-direction.json) records the approved cross-platform, offline-first strategy and six OS/architecture target combinations. Unknown minimum hardware, exact versions and cache assumptions remain unallocated, not defaults. The 30-minute verified-build target requires a timed clean-machine run with pinned environment and explicit initial conditions; a prepared-environment measurement is separate. Publish supported scope only after actual qualification. CR-011 remains open.
