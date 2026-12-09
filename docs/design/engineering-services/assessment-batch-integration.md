# Technical assessment batch reconciliation

Use this reusable tool only when independently staged technical review records need reconciliation into the controlled assessment register. The authoritative register is [implementation-assessments.json](implementation-assessments.json); completed staging batches do not belong in the active source tree.

The tool admits incoming records valid for the exact checkout through the canonical schema-v2 validator. Identical records may be repeated; conflicting records for the same stable ID require an accountable disposition. Stale prior records are retained and listed, not silently renewed. Duplicate JSON keys and IDs are rejected. Output is a new draft directory under `build/` with input SHA-256 identities, source revision, added and preserved IDs and stale prior IDs. No source registry is overwritten.

From a clean checkout, place a reviewed incoming batch under the ignored `build/` directory, then run:

```sh
python -m unittest tests.test_merge_assessment_batches
python -m engineering.tooling.pipeline.merge_assessment_batches --batch build/incoming-assessments.json --out build/assessment-merge
```

Add further batches with another `--batch` argument. Inspect the draft and reconcile genuine conflicts before copying a reviewed result into the canonical register. Rerun the assessment workflow on the committed integrated candidate. Technical review is not independent acceptance.
