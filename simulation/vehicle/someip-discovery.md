# Track SOME/IP offer expiry and withdrawal with versioned availability

Requirements: ZARC-CON-021; ZARC-HOST-006.

Candidate scope: Discovery consumer built on existing selected SD codec, explicit withdrawal/expiry, port and generation invalidation. Local fixture only, no complete SD reboot-flag/session tracking, multicast, independent peer or production stack.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_someip_discovery.py'`.
