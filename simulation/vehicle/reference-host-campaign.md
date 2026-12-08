# Compiled host-native reference fixture

The fixed C11 program independently implements the 21 logical role functions.
The adapter builds it using the provisioned local C compiler, executes it as a
new host process for each role and logical step, and compares all 24 completed
graph frames against the Python reference. Artifact bytes, compiler identity,
source digest and completed graph are recorded. Missing tools or mismatch fail
rather than silently falling back. State is passed explicitly for motor and BMS.

Run: `PYTHONPATH=src:. python -m engineering.simulation.reference_host_campaign`.
Test: `PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_host_campaign -v`.

This is Linux/host-native fixture execution, not firmware running on Renode,
QEMU or any selected target OS. Processes use argument/stdout scalar exchange;
network routes are declarations, not actual packets or protocol fidelity.
No physical timing, safety, independent acceptance or product claims. C0.
