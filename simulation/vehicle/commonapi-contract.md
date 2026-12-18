# Add CommonAPI to SOME/IP deployment mapping validation

Requirements: ZARC-HOST-006.

Candidate scope: Explicit CommonAPI/SOME-IP host deployment contract, ID partitions, unique mapping and version mismatch rejection. No Franca generator, generated proxy/stub, CommonAPI runtime or independent peer; not a completed binding.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_commonapi_contract.py'`. No approved edition, independent hardware or safety claim.

The selected deployment proxy now resolves the echo method using the validated mapping and executes an actual UDP exchange with the existing isolated SOME/IP service process. It validates response service, method, client/session, interface major, return code and payload size. This is a ZARC fixture adapter, not generated CommonAPI middleware or a claim that the actual CommonAPI SDK is integrated.
