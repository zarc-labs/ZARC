# OAIF governance

OAIF governance covers the contract specification, declarative mappings,
portable vectors, documentation, and the reproducible candidate baseline.

The release record is `release-gates.json`. It contains only OAIF-owned checks;
runtime qualification, external interoperability, legal clearance, independent
review, and production authorization belong to the realizing project or owner.

The artifact-status register classifies paths in the edition 5 baseline. Edition 6 classifies its own artifacts in [release.json](../edition6/release.json) and inventories the full tracked tree in the CI candidate report. Each obligation lists applicable test methods or the review route. Regression checks are partial evidence. Manual and external reviews require separate decisions and are never inferred from CI.

## Manual review criteria

| Obligation | Positive evidence | Refusal condition |
| --- | --- | --- |
| OAIF2-024 | A diagnostic session identifies correlated requests and the data redaction policy | Missing correlation or a diagnostic path bypassing trust |
| OAIF2-034 | A provider names its offered subset and operating bounds | An unavailable optional member advertised as available |
| OAIF2-069 | Each external target cites a matching binding or explicitly records an unmapped link | A target count includes an unmapped target as implemented |
| OAIF2-074 | Each undecidable property names the responsible external authority | A declarative field is presented as proof of external behavior |
| OAIF2-088 | The assessment names the ownership chain and connectivity assumption | An external component is required in a disconnected placement |
| OAIF2-090 | Every shared statement is referenced, expands unambiguously and fits the publication bound | Dangling, unused or truncated references |
| OAIF2-100 | Compare the reviewed artifact and generated record byte for byte | Refuse omitted, approximated or mismatched content |

Record the reviewer, exact commit and evidence for each applicable decision separately. A checklist entry is not a completed review.
