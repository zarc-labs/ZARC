# Detailed design trace validation handoff — IDC-05 / IDC-02 / IDC-03

Exact main inspected: 0e81364e073b069c1a4cc4fb777577a4754efc95. Existing candidate design source: detached 111656c (already in C's 9e5c42229128f5bdbd82da04a577ff9c8e88f669 assembly). Do not create competing component/ICD designs.

## Observed structural findings

Remote source inspection verified 380 requirement and 46 clause allocation rows, all 30 component sections and all 28 ICD sections, with exact forward/reverse allocated ID sets. The component documents reference 102 distinct tracked paths and the ICDs 43; all existed in the inspected main tree. Named catalog endpoints and component interface memberships agree in both directions. All 30 design subsystem, ADR, profile, responsibility and interface declarations and all 28 ICD provider/consumer, purpose, data fields, protocol/pattern and anchor declarations match the catalog text. The 102 combined distinct design path references are tracked. All 74 additional candidate links have source/test/design/workflow paths present and a declared unit or workflow selector; all 15 prior review file pins match main. Selector correctness and acceptance are not inferred. These are structural checks only; path presence is not code behavior or executable evidence. Existing controlled review registry has 15 records, all scoped partial reviews; 74 candidate implementation link entries are not 74 proven requirements. No new individual semantic implementation dispositions are asserted.

## Corrective engineering gate

After C incorporates the existing two candidate design documents, run from a clean checkout:
```sh
python -m unittest tests.test_detailed_design_trace
python -m engineering.tooling.architecture.check_detailed_design_trace
```
The checker refuses missing/duplicate IDs, changed primary allocations, invalid clause parent, ICD/endpoint mismatch, catalog-to-design field drift and untracked design references. It emits exact revision and structural-only verdict. Actual local Python 3.13.5 regression: 5/5 PASS, including a synthetic full-size 380+46 allocation fixture and negative metadata, missing-path, allocation and parent tests. Remote code and test blob SHA identities match the tested local bytes. The exact remote inventory cross-check was performed independently via GitHub connector. GitHub DNS prevented a complete local checkout, so the exact integrated command and CI were NOT RUN. The checker does not replace assess_implementation, individual review, execution reconciliation, secondary anchor review, or independent approval. No workflow edits; C to decide when to add the command to the single campaign.

## Workstream handoff

- IDC-05 / #359/#360: retain existing 30+28 drafts, use checker, then reconcile actual source contracts with A/B and proposed schema/time/resource decisions. Do not equate complete headings with approved behavior.
- IDC-02/03 / #378: C to review individual remaining requirement and clause acceptance criteria against exact code/test selectors, integrate A/B evidence only with its original scope. No inferred clause acceptance.
- A / IDC-06/07/10/11/12/14/15/17: provide selected native provider capability, time, admission, reset and error contracts with actual native test results; align INT-002/003/004/007/010/016/025/026/027/028.
- B / IDC-08/13/16/19: reconcile orchestration and observation consumers, validity/epoch/gap/authority semantics and independent peer coverage for INT-016/017/020/021/023.
- C / Agent 5 integration: preserve detached source parents; consume this additive validation candidate once; run exact integrated checkout and report failed, skipped and not-run cases explicitly.

Human/external holds: formal SRS signing (approval PENDING; the terminology change request #345 is CLOSED since 2026-12-08 and retained only as the historical citation), architecture approval #318, independent H1 #319, physical correlation, safety/security qualification and owner/licence decisions. CR-001..CR-017 received owner dispositions on 2026-12-17 (docs/governance/delegated-decisions-2026-12-17.md §3). Do not close from structural PASS. Product acceptance NOT RUN.
