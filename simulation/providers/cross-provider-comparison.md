# Cross-provider logical comparison

This increment compares the two captured Renode runs for each fixture variant with the actual QEMU logical UART record. The QEMU target is a different Cortex-M model. It is not a full device-equivalence or synchronized message-exchange test. It is not a new acceptance gate.

Run the existing native campaigns at the same source commit. Preserve the verified Renode envelope and the QEMU UART, ELF and source identity. The QEMU provenance JSON uses schema zarc.qemu-logical-capture/1 with source_commit, uart_sha256 and elf_sha256. Obtain the expected SHA-256 of both manifests through an appropriate trusted channel; a CI-generated digest is not independent approval.

Run the comparison locally using PYTHONPATH=src:. and:

    python -m engineering.simulation.cross_provider --bundle build/vehicle-exchange --expected-digest "$RENODE_DIGEST" --qemu-uart build/qemu-evidence/uart.txt --qemu-record build/qemu-evidence/provenance.json --expected-record-digest "$QEMU_DIGEST" --output build/cross-provider.json

Both variants and both Renode runs must agree with the recorded QEMU sequence. Missing markers, duplicate completion, malformed observations, mismatched source revisions, mismatched digests and logical differences fail. Device-local uptime is deliberately excluded. Product acceptance remains NOT RUN.

The provenance declaration does not authenticate a producer or establish ELF byte identity in this comparison. The original ELF and native test evidence must be retained for review. A true synchronized data exchange between simulator participants remains a separate work package.

The consolidated pre-integration CI campaign must exercise the final integrated revision once after implementation, with the existing required protection and checks intact. Intermediate changes remain off branch refs until ready.
