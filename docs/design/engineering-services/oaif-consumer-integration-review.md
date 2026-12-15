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

## Consolidated compatibility candidate update

The latest candidate includes the complete #1301 and #1302 ancestry at
92bfdbf66105adb2eb6d5178f23aa47e58d068e9. The combined runner now verifies this source and permits only
the two named runner/documentation modifications beyond it. The OAIF
peer is consolidated PR #95 at aa953038764687409b049ccb39cabbefcc76cfc5;
the older OAIF contract reference embedded in producer output is retained.
The runner checks that the original registry, relevant validators, profile
and numeric fixture Git blobs are unchanged. Studio remains PR #556 at
be6e1f00a1c0d19761aeb99afc45a3c9e3f1611c.

The native compatibility matrix is now part of the combined run (1,728
lifecycle and 11,520 provider cases per selected C compiler). It is a
local synthetic preview, not complete OAIF lifecycle or endpoint negotiation.
The separate GCC/Clang results in the preview review document are not a
pass of this updated combined campaign. The current runner still requires
three clean trusted Git checkouts with history; direct clone access failed
DNS resolution. No production pin or authority changes and no additional
automatic workflow is introduced, in accordance with the existing
aggregate verification policy. Full checkout execution remains NOT RUN.

## Synthetic exact-digest provider mapping increment

The provider mapping candidate extends the #1303 source with a synthetic
one-contract two-endpoint resolver bridge. The combined runner now invokes
the 69-case Node byte/logic campaign, passes its detached native request to
a fixed-profile offline C11 preview, and checks three refusal variants.
The original live binding is not used; the native probe checks its own
local object remains byte-identical. No real provider artifact, dependency
graph mapping, identity authorization or production claim is added.
The combined run remains NOT RUN pending clean trusted checkouts.

The isolated Node and C handoff campaigns passed separately (69 Node
checks, four checks each under GCC C11 and Clang C11); see the exact
blob and synthetic digest evidence in the provider feature mapping review.
The combined runner now pins 0c8dd06e927bfcd01edd5a7c9e8893846acf9a8b and allows only the three
named runner/documentation modifications beyond that exact source.

## Governed lifecycle history consolidation

The candidate now retains the exact-digest provider mapping increment
(#1304) and the governed history replay source at f5de719c22f0740e230a4d2290a48194a3d887f3. The combined
runner permits only the named review documentation and runner changes
beyond that source. It executes the governed history campaign, validates
its three-history/32-request/17-invalid-transcript summary and retains
the independent native-execution NOT RUN, authorization NOT_GRANTED and
acceptance NOT RUN states. Six source/vector blob identities matched
in the isolated run; the full checkout and browser campaigns remain
outstanding. No production pin, native ABI or service mutation.

## Multi-contract dependency review

The candidate extends #1305 with a bounded synthetic dependency graph
at 3a511d5d6038009e364f5e516c0266a53925a876. The combined runner invokes the graph campaign and checks
its 49 logic and seven byte-case counts, exact OAIF checkout reference
and non-authorizing status. Only the named runner/documentation changes
are permitted beyond that source. The 49 logic cases passed twice in
isolation; the full Node graph byte campaign and three-repository
verification remain NOT RUN. The graph emits detached native preview
requests, not actual multi-provider execution or production activation.

## Provider graph exact-byte and native review closure

The updated candidate runs 56 Node checks and the native graph handoff
matrix (42 selected rows across 15 root subsets, four variants and
three original binding states: 504 preview checks per C compiler).
The isolated Node campaign and both GCC and Clang C11 UBSan campaigns
passed. The integrated runner has not yet been executed against three
complete checkouts. Source snapshot a81db7c93f431601d84022d34a6f1864c88468fa includes the
scoped nine-obligation trace review (see oaif-consumer-trace-review.md).
The requirements and trace remain unchanged, DRAFT / NOT RUN, and the
terminology revision is PENDING signature. The native graph checks are
independent per-request previews, never a multi-provider activation.

## Whole-baseline closure worklist consolidation

The candidate now includes the derived 426-row baseline worklist and its
source-pinned companion report. The 380 requirement/trace pairs, 46
clauses, 54 needs, 426 allocations, candidate links and assessment rows
were joined at the exact #1306 head. This was a metadata audit, not a
full semantic review or full checkout execution. The existing
bidirectional trace and assessment tools remain authoritative for their
generated outputs. All controlled records and the committed pin-drift
ledger are unchanged. The updated runner pins 921c0c5aae439487b390ae4aa062faebb87a0eb4, allowing only
the named documentation and runner modifications beyond that source.
No product acceptance or independent qualification is asserted.

## Current pre-main reconciliation — 2026-12-15

The new execution candidate pins ZARC 0dc5e65d312d610f0c7cdf2c91130ec4b9d02c04 and Studio defb13353199b9eacabeb9e0b25e84411ef72b01. Both retain prior review ancestry and their respective current pre-main snapshots. The prior runner and all historical evidence remain in Git history. The two overlapping ZARC C test files retain every line of the pre-main characterization tests in order; the candidate adds the preview tests. The Studio reconciliation had no differing overlapping paths. Full resulting Git tree identity checks passed for 2,451 ZARC and 751 Studio non-tree entries. These are source reconciliation checks only, not test execution. The OAIF review reference and product pins remain unchanged. The exact integrated three-checkout campaign, browser execution and independent acceptance remain NOT RUN. The source guard is unchanged; only the planned candidate identities are updated.

## Integrated review reference and tooling reconciliation — 2026-12-15

Use ZARC source snapshot `b4def253042963a69392ce7fc6810441f5b57d59` (or its clean descendant with only the already allowed runner/documentation modifications), OAIF review candidate `3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01` and Studio integrated revision `0ba84154a73a12118b5331da13543d2ed4c5f824`. The command above is unchanged; the same runner is now also available as `PYTHONPATH=src python -m engineering verification check-oaif-consumer-review --oaif-root ../OAIF --studio-root ../ZARC-Studio` from the repository root. Three review commands are registered as executable, two review helpers as non-executable; direct script invocation remains supported. The combined runner includes the new checkout and peer-pin regression suite.

The previous ZARC source pin rejects the subsequent resource-budget change in #1315. The updated snapshot incorporates it without changing the clean-checkout, ancestry, or permitted-path rules. Studio's old and integrated revisions have identical Git trees. All ten OAIF registry, profile, validator, governed-service, dependency-resolver and fixture blobs used by the consumer review have the same Git identities as the preceding peer. The embedded original contract identity and all product/controlled evidence pins remain unchanged.

Fresh scoped execution: 62 provider-mapping and 49 graph logic checks, plus 21 Studio parsed-record checks, passed in isolated V8 evaluation of the remote source (synthetic digest placeholders, not actual Node byte checks). Seven checkout regression methods passed using the unchanged guard functions in an isolated reconstruction and actual temporary Git histories; the test file's Git blob matches the locally executed version. Whole-tree tooling inventory and peer pin agreement are checked separately by remote source inspection. The complete checkout-based interoperability campaign, independent approval and production admission remain NOT RUN; do not aggregate these scoped results into an end-to-end pass.
