# Combined OAIF consumer integration review

This candidate consolidates ZARC PRs #1295–1300 at integration commit
a1ed090e09d91a74e3f21c2b0172aee47cc33021, based on pre-main
3cad0ff986021a4b5589db3f9db37ba283847c04. All 16 changed source paths
are selected from the original branches, with the six branch tips kept
as parents; the shared observation files were byte-identical across the
stacked branches. No existing product review pin, baseline, native public
API, or release authority changes.

Review peers:
- OAIF PR #92, exact source 0741c52b534628dc2db5bd291031c0db177e5a1f.
- Studio consolidated PR #556, exact source be6e1f00a1c0d19761aeb99afc45a3c9e3f1611c.

## Combined offline verification

Use clean, trusted local Git checkouts of the above revisions (ZARC at
this combined review candidate). Python, Node.js 22+, and GCC or Clang
with undefined-behavior sanitizer support are required.

    python src/engineering/tooling/verification/check_oaif_consumer_review.py --oaif-root ../OAIF --studio-root ../ZARC-Studio

The runner verifies checkout identities, executes the three ZARC Python
review suites (23 test methods), the existing native numeric test header
in C11 and C++17, service and provider C11 test suites, the existing
45-golden-vector plus deterministic numeric review campaign and Studio's
inspection suite. It then generates seven local producer reports from
the committed fixture helpers and a host workload. It verifies exact
producer bytes against the producer SHA-256, calls the pinned OAIF
measurement and diagnostic admission/correlation/delta code in a separate
interpreter, and passes the same bytes and pin to the Studio CLI.
It compares projected rows and source correlation/delta outcomes. Local
temporary reports are removed. A passing run emits revision-tagged summary
evidence; it never changes acceptance or production admission.

## Evidence at preparation

The integration source selection and parent histories were reconciled using
GitHub. The Studio validator and test module were separately reconstructed
from the exact Git blobs and both Node test suites passed, including the
21 shape cases and byte digest/UTF-8/size refusal checks. This is not a
complete Studio checkout. The combined runner has not yet been executed
against the three full checkouts. Direct Git access from the preparation
environment failed DNS resolution. The ZARC consolidated workflow is
main-push/manual-dispatch only; no new automatic review CI trigger is
introduced. Existing PRs are retained pending combined review.

The known semantic gaps are deliberately unresolved: native service expiry
may change state, native role and direction checks are not OAIF endpoint
negotiation, and physical calibration, reset absence, independent
qualification, rights and release admission require separate evidence.
Studio remains an offline inspection tool, not a browser workspace feature.
No requirement acceptance, production cutover or normative admission is
claimed.

## Visual candidate peer update — 2026-12-15

The Studio peer now pins the consolidated #556 candidate, which retains
#554 and #555 and adds trusted-host static routes and browser-smoke
checks. The combined runner invokes both Studio review Node suites.
Seven methods passed separately against the four exact Studio module/test
blobs retained in #556. Actual browser execution was blocked at local
navigation by the preparation environment. The full three-checkout run
remains NOT RUN. The changed peer is a review reference, not a change
to the product candidate pin or normative authority.
