# Add verified TLS 1.3 context and authenticated stream admission

Requirements: ZARC-NET-011.

Candidate scope: TLS 1.3 provider context for selected host transport, certificate verification and hostname checks, mutual-authentication server policy. No embedded key material, connection scanning, MACsec/SecOC, approved key lifecycle, handshake interoperability or measured latency.

Technical reference: https://docs.python.org/3/library/ssl.html

Evidence: candidate software only; acceptance NOT RUN. Run `PYTHONPATH=src python -m unittest discover -s tests/simulation -t . -p 'test_tls_protection.py'`. No approved edition, independent hardware or safety claim.

Native test additionally generates temporary fixture-only CA and distinct leaf certificates, exercises mutual TLS on private socket pairs, and rejects hostname mismatch and absent client certificate. No keys are committed; the test does not constitute independent-peer or production certificate lifecycle evidence.
