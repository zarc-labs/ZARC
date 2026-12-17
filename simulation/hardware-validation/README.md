# Selected hardware validation gate

Run on a clean integrated checkout containing all six candidate paths, in
a trusted Linux environment with a provisioned West workspace, Zephyr 4.2.0
(commit 413b789deb391d3a37d06b463288a5fe765ee57e), SDK and each QEMU executable, plus native_sim host compiler and 32-bit dependencies. Export ZEPHYR_BASE to the pinned workspace's zephyr directory.
Cortex-R5 requires the upstream Xilinx QEMU variant. No dependency provision
or shared CI edits are performed here.

    python simulation/hardware-validation/run.py "$ZARC_ROOT" "$WEST_WORKSPACE" /tmp/zarc-hardware-validation

Each selected fixture and board runs separately, retaining the actual
Twister report, firmware ELF or native_sim executable, configuration, handler and invocation logs.
A missing, duplicate, skipped, filtered, failed, non-runnable or build-only
result cannot pass. All selected runs must pass; any missing candidate
path is a failure, not a skip. The report always explicitly retains open
full-scope gaps: exit 1 denotes failed or missing selected execution, exit
2 denotes all selected tests passed but full virtual completion remains open.
The separate Renode matrix, OS profiles and other specialist results must
be executed and reconciled by the coordinator. This is not the final
portfolio gate or a production ECU inventory.

Host parser tests: cd simulation/hardware-validation && python -m unittest -v test_hardware_validation_run
Native execution NOT RUN at authoring. No electrical/physical acceptance.
