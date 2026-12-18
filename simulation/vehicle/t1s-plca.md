# Add 10BASE-T1S PLCA segment admission and loss reporting

Requirements: ZARC-ADOPT-016.

Candidate scope: Selected contiguous 2–8 node PLCA segment policy using read-only provider observations; no electrical driver, register access, coexistence validation or physical link proof.

Technical reference: https://docs.kernel.org/6.17/networking/ethtool-netlink.html

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_t1s_plca.py'`. No approved edition, independent hardware or safety claim.
