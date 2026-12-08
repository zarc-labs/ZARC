# Heterogeneous reference topology admission candidate

WP04 / WP05 / WP49. This additive contract is separate from the existing
four-node Renode demonstrator and does not change that fixture. It validates
an explicitly selected, digest-pinned profile catalog and topology. The
catalog names the provider, processor, OS, target, firmware identity,
capabilities, protocols and directed protocol pairs. A topology allocates ECU
instances, network membership and explicit end-to-end route chains.

The validator rejects duplicate or unknown identities, unsupported capability
or protocol assignments, unattached nodes, invalid gateway membership,
unallocated directed protocol routes and digest mismatch. A successful result
means configuration consistency only. The caller must independently provision
and authenticate the expected digests and approve actual profiles; the digest
of a supplied catalog does not establish model fidelity, actual artifact bytes,
provider execution or permission to operate hardware.

The test uses a three-node synthetic configuration with Renode and QEMU
labels and two networks. Those names are illustrative fixture allocations,
not execution evidence or an approved product topology. No transport,
firmware, route translation, simulator invocation or synchronization is
implemented by this validator. Physical and product acceptance remain NOT RUN;
conformance C0.

Run from the root of a full checkout:

```sh
PYTHONPATH=src:. python -m unittest tests.simulation.test_reference_topology -v
```

Next integration: select the reference vehicle profiles, verify actual
firmware artifacts and model admission, bind the configuration applicability
manifest to the same topology, then consume the admitted allocations in
native provider orchestration and retain per-route execution evidence.
