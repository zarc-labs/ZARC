# Add PTP/gPTP clock quality and expiry adapter

Requirements: ZARC-ADOPT-014; ZARC-CON-014.

Candidate scope: Trusted provider status quality adapter; monotonic local age, grandmaster identity, conservative offset plus supplied uncertainty, loss and reacquisition epochs. No clock synchronization engine or physical measurement.

Technical reference: https://www.linuxptp.org/documentation/pmc/

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_gptp_quality.py'`. No approved edition, independent hardware or safety claim.
