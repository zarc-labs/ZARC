# Native OAIF document admission

Provenance: DELEGATED_AGENT_IMPLEMENTATION_2027-01-01

The native document admission command uses the single release identity exported
by the exact-value module and a SHA-256 manifest of the ten schema blobs at that
identity. It accepts a caller-provisioned local frozen OAIF `contract/` directory.
No implicit network resolution or fallback occurs. Document bytes are decoded
before format dispatch; external library and timing inputs are explicit.

This is admission only, not a runtime action or independent engineering approval.
The existing product-specific workflows and their earlier contract surfaces have
not yet been removed or replaced.

From a ZARC checkout with its declared JSON Schema dependency provisioned:

```sh
PYTHONPATH=src python -m engineering oaif native-admit module.json --contract-directory /path/to/oaif/contract
```

For a standalone composition, interaction or representation declaration, supply
`--library path/to/library.json`; interaction may additionally use `--timing`.
The command returns exit 0 for ADMIT, 1 for refusal, and 2 for unavailable input
or schema authority. The report includes the exact source SHA-256.
