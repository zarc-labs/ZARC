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

Run: PYTHONPATH=src python -m unittest discover -s tests/platform -t . -p test_signed_campaign.py

Local Python 3.13.5, cryptography 46.0.4: five tests passed in isolation
using byte-identical baseline imports (coordinated_update, signed_update_review,
update_review and oci_layout). This is not TUF/Uptane/MCUboot conformance;
trust provisioning, persistent journal and power-loss recovery, actual
boot/rollback, cross-controller rollback, native interoperability and
independent acceptance are not verified. Compatibility inputs and
synthetic outcomes are caller declarations, not authenticated observations.
No production deployment authority. Agent 5 retains integrated CI.

## VHAL snapshot candidate

WP31/40 partial. inspect_stream extends the existing Android 14 r11 two-property
projection with declared epoch, per-property monotonic timestamps, caller
freshness limits, invalidation of unavailable/stale values and deterministic
input fingerprints. No native Binder transport, additional property mapping,
clock authentication, actual VHAL peer or control authority. Four isolated
tests passed. The input epoch is caller-declared and is not authenticated.

## Repeatable inference evaluation

WP47 partial. evaluate_repeated uses the existing PyTorch CPU linear fixture
and reference evaluator for 2–16 executions, records runtime/Python/machine
identity, input and prediction hashes, reference comparison and a caller
quality threshold. A failed quality or repeatability check holds the fixture.
Three isolated tests passed using actual PyTorch 2.10.0+cpu; no arbitrary model
loading, other runtimes, target deployment, cross-platform repeatability,
safety performance or independent review are established.

Combined 12/12 isolated tests passed, zero skips or failures, Python 3.13.5;
log SHA256 0e7c9e8baa9ba5d6efe9e5aada94d8dae744db25e1e16a9656d492b4a2411ab3.
Baseline dependencies also include exact vhal_observation.py,
inference_runtime.py and virtual_mobility.py blobs from main 0e81364e.
Full checkout/CI not run.


## Explicit virtual recovery and diagnostic file history

ZARC-ADOPT-028 / ZARC-ASR-007: the coordinated update model permits explicit
reverse-order recovery of an already accepted virtual node only during a held
or completed campaign. A caller must explicitly declare recovery authorization;
all intermediate compatibility constraints remain enforced. The signed
campaign and its checkpoint replay accept this operation only with that
declaration. No real artifact downgrade, security-epoch override, flash, boot
or physical power-loss behavior is implemented or authorized. Tests cover
refusal, reverse recovery, resume and exact checkpoint replay.

ZARC-SVC-015: the synthetic event manager can save its explicit historical
snapshot to a trusted local directory with bounded bytes, atomic replacement and
filesystem synchronization. Restore requires a separately retained exact digest,
matching policy and reset state. Health remains unknown after restore. Tests
cover restart retention, altered/truncated/oversized file refusal, failed
replacement preserving old history and occurrence counter saturation. This is
host filesystem evidence, not target storage qualification. Product acceptance
remains NOT RUN.
