# Optional native E2E reference profile

Trace: ZARC-CON-029.

Provides a fixed-memory C11 implementation of the existing synthetic Python reference profile: 32-bit data identity, epoch, strict sequence, bounded payload and CRC32. Cross-language tests compile a shared C library, compare native bytes to the existing Python encoder and exercise insufficient output capacity, corruption, duplicate/gap, wrong identity, old epoch and counter exhaustion. Failed receives do not modify receiver sequence or caller output.

This is optional code, not a mandatory core dependency. No AUTOSAR E2E profile, approved safety provider, cryptographic authenticity, residual-error calculation or hardware timing claim. Acceptance NOT RUN.
