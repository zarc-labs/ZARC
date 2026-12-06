# Signed virtual update campaign

WP42 / IDC19 partial candidate. The host API
engineering.platform.signed_campaign.run_campaign composes the existing
coordinated_update and signed_update_review modules, with no device I/O.
Caller supplies the planned nodes, compatible revision pairs, ordered
activation list, exact signed image declarations and trusted keys by
node. All payloads and signatures pass preflight before simulated
activation; the signed revision must match the planned revision.
Synthetic outcomes exercise a failed health check, interruption,
offline hold, explicit resume and successful activation. Each event
checks the entire virtual revision map, not only the active node.
Report includes scoped evidence, event history and a deterministic digest.

Run: PYTHONPATH=src python -m unittest discover -s tests/platform -p test_signed_campaign.py

Local Python 3.13.5, cryptography 46.0.4: five tests passed in isolation
using byte-identical baseline imports (coordinated_update, signed_update_review,
update_review and oci_layout). This is not TUF/Uptane/MCUboot conformance;
trust provisioning, persistent journal and power-loss recovery, actual
boot/rollback, cross-controller rollback, native interoperability and
independent acceptance are not verified. Compatibility inputs and
synthetic outcomes are caller declarations, not authenticated observations.
No production deployment authority. Agent 5 retains integrated CI.
