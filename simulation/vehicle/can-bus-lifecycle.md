# Add CAN and CAN FD bus state and approved recovery contract

Requirements: ZARC-ADOPT-011; ZARC-CON-012.

Candidate scope: CAN/CAN FD controller health and conservative explicit recovery policy from trusted state reports; does not change existing SocketCAN ABI fixture or physical controller settings. No driver measurement or bus load evidence.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_can_bus_lifecycle.py'`.
