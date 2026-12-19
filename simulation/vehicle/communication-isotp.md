# Add Linux ISO-TP isolated virtual transport candidate

Requirement: ZARC-CON-019.

Candidate scope: Uses Linux CAN_ISOTP datagram sockets on the pre-provisioned vcan-zarc only. Exercises fixed short/segmented payloads, bounded application payload and socket timeout. The bound the in-repo `zarc_isotp` candidate enforces is `ZARC_ISOTP_PAYLOAD_MAX` (4095 bytes, the ISO 15765-2 12-bit `FF_DL` length form): `zarc_isotp_send_begin` refuses a larger transfer, `zarc_isotp_receiver_open` refuses a buffer whose declared capacity exceeds it, and first-frame acceptance refuses a larger total even when the peer used the 32-bit length form, which the receiver parses only on wider-than-classic frames. An over-limit payload is rejected, never truncated. No physical bus, independent implementation, edition closure. Native test verifies read-back of selected flow-control options, idle receive deadline and recovery. With ZARC_REQUIRE_ISOTP=1, missing prerequisites fail rather than skip.

Public technical reference: https://docs.kernel.org/networking/iso15765-2.html

Evidence classification: software candidate; acceptance NOT RUN. No independent peer, physical conformance, approved standard edition or safety claim. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_communication_isotp.py'`.

Dedicated virtual-kernel CI provisions only a fresh vcan-zarc interface; absent kernel modules fail that check rather than produce a false pass.
