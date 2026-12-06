# Local Engineering Studio preview

This is a candidate unified local service and offline HTML report, not a
production desktop application or independent recipient service. It invokes
the existing H0 change-impact, one-to-many full and selected reference
computations and local source-backed recipient review. It does not duplicate
the native execution provider, connect physical hardware or change the SRS.

From a full checkout, use the existing PYTHONPATH setup:

```sh
python -m engineering.local_exchange.engineering_studio --repeats 3 --out build/studio-preview
python -m unittest tests.local_exchange.test_engineering_studio -v
```

Open build/studio-preview/index.html locally. No network request or server is
required by the HTML. The service API build_preview returns the digest-bound
overview, recipient-scoped deliveries and synthetic benchmark. The CLI admits
the existing synthetic fixture only; arbitrary supplier data is not authorized.
The output directory must be new and under build. Separate recipient folders
contain delivery.json, profile.json and local-pins.json. The latter is not an
independent trust channel. Do not publish the whole internal multi-recipient
directory or any real supplier workspace.

The executable [candidate exchange contract](candidate-exchange-contract.md)
supports a standalone recipient-side reader outside the producer checkout.
The displayed report is generated from actual campaign records, not fixed
example results. A failed declared-value check does not mean the verification
engine failed. No source authenticity, product acceptance, actual commercial
benefit, or cross-configuration reuse is asserted. Product acceptance NOT RUN,
C0. Native vehicle records have a separate existing verifier; combining these
two domains into one UI must preserve their distinct evidence identities.

Next: desktop packaging or local UI, independently approved input admission,
generalized change/reference sets, native run orchestration and a public
evidence-only projection with exact-main workflow provenance.
