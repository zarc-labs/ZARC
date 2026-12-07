# Add CommonAPI to SOME/IP deployment mapping validation

Requirements: ZARC-HOST-006.

Candidate scope: Explicit CommonAPI/SOME-IP host deployment contract, ID partitions, unique mapping and version mismatch rejection. No Franca generator, generated proxy/stub, CommonAPI runtime or independent peer; not a completed binding.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -p 'test_commonapi_contract.py'`. No approved edition, independent hardware or safety claim.
