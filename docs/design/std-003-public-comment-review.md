# ZARC-STD-003 — public review disposition register

Candidate software implementation of the controlled public comment requirement. The Program Owner remains responsible for the actual public review, publication, policy approval and independent review under ADR-0016.

`src/engineering/tooling/governance/public_comment_review.py` accepts a draft digest, review window, ballot date, comment inventory, dispositions and appeal records. Every supplied substantive comment requires a dated disposition, rationale, reviewer and evidence digest. Explicitly classified non-substantive comments retain their classification rationale. Missing dispositions, unresolved escalations, open appeals, remands and decisions after the ballot date hold readiness. Unknown or duplicate IDs, wrong draft digests, invalid dates and identity conflicts are rejected. The result retains original comments and dispositions alongside appeal outcomes; a deterministic digest binds the register.

The fixture policy prohibits self-disposition and requires a distinct appeal reviewer; these are proposed process rules, not an approved charter. One appeal per comment is supported. A remand requires a successor review cycle or separately governed re-disposition; this tool does not overwrite prior decisions. Review records must contain only material authorized for public release. The tool does not independently establish completeness of submitted comments, identities, evidence authenticity, publication or ballot authorization. Real review operation and public release remain outstanding; acceptance NOT RUN.

Run from the root: `python -m unittest discover -s tests -t . -p test_public_comment_review.py -v`. Seven scoped local tests passed before publication. No device needed.
