# Assessment batch integration — IDC-02/03

Candidate, not acceptance. Agent 5/C is the integration authority. The tool reuses the canonical schema-v2 reviewed_rows validator rather than inventing a second review semantics. It admits only incoming records valid for the exact checkout; byte-identical JSON values may be repeated, different records for the same stable ID require an accountable disposition. Prior stale records are preserved and listed, not silently renewed. Duplicate JSON keys and duplicate IDs within a batch are rejected. The output is a new draft directory under build with input SHA-256 identities, source revision, preserved/added IDs and stale prior IDs. No source registry is overwritten.

From the clean integrated checkout:
```sh
python -m unittest tests.test_merge_assessment_batches
python -m tools.merge_assessment_batches --batch docs/design/engineering-services/native-composition-assessment-candidate.json --out build/assessment-merge
```

Add each further batch with another --batch argument. Inspect the draft and reconcile genuine conflicts before copying a reviewed result into the canonical register. Rerun the existing assess_implementation workflow on the committed integrated candidate. Do not equate any PARTIAL or IMPLEMENTED technical review with acceptance.

Actual isolated Python 3.13.5 five unit tests PASS using a deterministic validator double: idempotence, conflict, stale handling, duplicate keys and schema/identity refusal. Exact source and test blob hashes verified against remote. Full canonical validator/CLI integration is NOT RUN because a full checkout is unavailable (GitHub DNS failure). No frozen requirements or CI modification.
