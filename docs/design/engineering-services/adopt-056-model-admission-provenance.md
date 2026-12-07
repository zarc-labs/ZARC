# ZARC-ADOPT-056: admit immutable model identity and provenance

Selected declarative linear fixture admission, with externally pinned manifest, artifact digest, explicit input/output schemas, preprocessing, precision, runtime and provenance. Independent model supplier authorization, broader executable model formats and deployment approval remain open.

Only identity preprocessing revision `identity-1` is implemented and admitted. Schema comparison preserves JSON numeric types, and evaluation uses a private snapshot with a final artifact-identity check.

Verification: `PYTHONPATH=src:. python -m unittest tests.platform.test_model_admission -v`.

Candidate implementation; requirement acceptance NOT RUN. No independent review or product acceptance is inferred.
