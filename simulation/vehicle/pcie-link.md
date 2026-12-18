# Add read-only PCIe link and generation provider

Requirements: ZARC-NET-006; ZARC-NET-003.

Candidate scope: Read-only Linux PCIe link-attribute integration and explicit recovery admission. No BAR access, DMA, PCIe data transport, buffer ownership proof or actual PCIe hardware test.

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_pcie_link.py'`. No approved edition, independent hardware or safety claim.
