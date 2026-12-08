# Calibration record activation

Candidate ZARC-ADOPT-005 for an explicitly selected host persistent block.
The caller pins the typed field allocation and record fingerprint. Integer
and boolean fields retain their unit and range in the allocation; the whole
versioned record carries a provenance reference and monotonically increasing
revision. Only explicitly allocated, trusted initialization or stopped
maintenance boundaries admit an authorized full-record replacement. Unknown
completion requires reopening and reconciliation; degraded storage recovery
is reported for review rather than silently activating a replacement.

This is logical host record activation, not physical parameter application.
The integration owns authorization, provenance authentication, lifecycle
observations and external revision/fingerprint retention. No XCP/A2L
protocol provider, live measurement, cross-schema conversion, physical
interruption or independent qualification is established. Acceptance NOT RUN.
