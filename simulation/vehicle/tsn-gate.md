# Add TSN time-aware gate and transmission budget model

Requirements: ZARC-ADOPT-015; ZARC-NET-007.

Candidate scope: Logical gate schedule, traffic class and serialization budget, conservative refusal at slot boundary and loss of synchronization. Caller provides total wire bytes; queue contention, offload, switch and physical timing remain open.

Technical reference: https://man7.org/linux/man-pages/man8/tc-taprio.8.html

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_tsn_gate.py'`. No approved edition, independent hardware or safety claim.
