# Host dependency qualification

Status: Linux CI feasibility only; Windows and macOS NOT RUN. Applies to candidate host engineering profiles; native Linux-specific network and simulation fixtures are not implied to be portable.

| Host | Candidate scope | Evidence required |
| --- | --- | --- |
| Ubuntu 24.04 | Current reference CI | Exact Python/tool versions, package closure and relevant tests |
| Windows | Engineering core and portal generation | Clean venv, package build, import and unit tests, portal build, explicit unsupported POSIX fixtures |
| macOS | Engineering core and portal generation | Same tests with selected architecture and OS version, explicit unsupported Linux fixtures |

For each host, use a clean workspace and independently approved tools and dependencies. Record OS release/architecture, Python and build-backend identity, resolved wheel hashes, compiler where used, test command, pass/fail/skip counts and generated artifact digest. Review skips against the profile instead of reporting skipped coverage as a pass. No host support declaration until each claimed configuration has an exact-revision evidence record and owner approval.

Scope and acceptance remain separate from the SRS baseline. Do not infer native Renode, SocketCAN or Linux network namespace support from a portable Python test.
