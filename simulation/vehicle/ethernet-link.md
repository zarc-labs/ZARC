# Add Ethernet PHY observation and explicit recovery admission

Requirements: ZARC-ADOPT-013; ZARC-CON-012.

Candidate scope: Selected full-duplex PHY rate admission and explicit recovery generation from trusted driver observations. No hardware configuration, PHY driver, link measurement or independent peer evidence.

Technical reference: https://docs.kernel.org/6.17/networking/ethtool-netlink.html

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_ethernet_link.py'`. No approved edition, independent hardware or safety claim.
