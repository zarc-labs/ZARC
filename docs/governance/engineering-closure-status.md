# Paired engineering closure status — 2026-12-12

This is a revision-bound integration review snapshot, not an approval or a live CI dashboard. The approved scope is [WP-01 through WP-10](engineering-work-packages.md); requirement verdicts, authority records and published tags are not modified by this review.

## Inspected revisions

- ZARC: `a32ae0ae05bcf1dbd3b3d58e1235a46733c8c790`
- ZARC-Studio: `311b88c7d185a08149c16b27228223212a243306`

The paired scope JSON was checked byte-for-byte; both tracked blobs were `1e085b091ee6695ba9a28fc7fee5d142d191e8df` (Git object identity, not a signature). All ten packages are present.

## Integration dispositions

- ZARC [#1086](https://github.com/zarc-labs/ZARC/pull/1086): merged test-only resource-budget startup diagnostics. [#911](https://github.com/zarc-labs/ZARC/issues/911) remains a root-cause and regression-execution issue; diagnostics do not establish the fix.
- Studio [#278](https://github.com/zarc-labs/ZARC-Studio/pull/278): merged opt-in criterion and evidence provenance validation. Existing controlled evidence still requires actual criterion review; no automatic migration or acceptance.
- Studio [#285](https://github.com/zarc-labs/ZARC-Studio/pull/285): merged reconciliation of overlapping build-progress implementations, preserving the shared contract and newer source pin. Added terminal checkpoint assertions and retained checkpoint digest/outcome recovery checks. New fixture cases require review on missing or altered checkpoints. No automatic execution resumption.

At the inspected revisions, both repositories reported zero open pull requests. ZARC reported 33 queued and 2 pending push workflows; Studio reported 7 queued. No successful exact-main release gate was established by this observation. Git clone in the editing environment failed DNS resolution; scoped JavaScript syntax inspection is not full integrated testing.

## Remaining closure checks

| WP | Outstanding evidence or implementation |
| --- | --- |
| WP-01 | Actual synchronized five-architecture native execution and live viewport evidence |
| WP-02 | Successful continuous one-hour wall-clock qualification, recording, replay and resource evidence |
| WP-03 | Exact shared identity across every executing perspective, stale-result refusal |
| WP-04 | General Zephyr/Linux per-ECU virtual deployment and synchronized communication |
| WP-05 | Persistent actual C/C++, Rust and Python language-server coverage and semantic refactoring |
| WP-06 | Synchronized multi-ECU GDB/LLDB/Python debugger qualification |
| WP-07 | Verified one-click complete workflow and independent stage execution |
| WP-08 | Adaptive resource allocation and representative hardware benchmarks |
| WP-09 | Validated automatic checkpoint recovery and controlled execution resumption |
| WP-10 | Successful exact-revision CI, complete trace/evidence review, dependency/license review, defect closure and published documentation verification |

See ZARC [#824](https://github.com/zarc-labs/ZARC/issues/824), [#826](https://github.com/zarc-labs/ZARC/issues/826), [#802](https://github.com/zarc-labs/ZARC/issues/802) and Studio [#72](https://github.com/zarc-labs/ZARC-Studio/issues/72) for tracked verification/review gaps. External physical, funding, legal and independent approval issues must not be closed merely because a PR has merged. Check the live issue and Actions records for later changes. Product acceptance remains NOT RUN.

## Subsequent scoped reconciliation — 2026-12-12

This increment does not replace the historical snapshot above. Source basis: ZARC `550d461dcca88b7684e33b79c7e2cf0a5306921a`; Studio offline-install implementation merged at `f2b17734567c4809b4ef572d471d836e859b112a`.

- ZARC [#1100](https://github.com/zarc-labs/ZARC/pull/1100) adds bounded normalized profiling capture verification. The two candidate-link records for RT-033 and ADOPT-048 now reference its actual source, test file and four exact test selectors; the existing native selectors and other 424 records are unchanged. Nine scoped profiling/comparison unittest methods were rerun successfully in an isolated reconstruction of the relevant sources. Native provider execution, physical calibration, independent review and acceptance remain open.
- An exact remote tree/path inventory for the candidate links found 426 unique records and no absent declared current source, test, design or workflow paths. 53 records have no test paths; 55 have no current primary workflow; 55 have neither a unit selector nor a native workflow selector. These are structural findings, not a complete semantic audit, and the historical assessment pins are retained rather than refreshed without review.
- Studio [#294](https://github.com/zarc-labs/ZARC-Studio/pull/294) implements a fresh npm cache restoration exercise and retains installation evidence in the existing Foundation gate. Three actual local synthetic package tests passed with Node 22.16.0 and npm 10.9.2; the real locked dependency installation, browser/native/OS installation qualification, independent reproduction and performance campaign remain outstanding. See the [Studio verification guide at the merged revision](https://github.com/zarc-labs/ZARC-Studio/blob/f2b17734567c4809b4ef572d471d836e859b112a/docs/verification.md).

Local full checkout remains blocked by DNS. Do not equate these scoped tests or a merged PR with an exact-main integrated pass. No controlled verdicts or formal approval records were changed.

## Scoped WP-05 implementation increment — 2026-12-13

- Studio [#301](https://github.com/zarc-labs/ZARC-Studio/pull/301), merged at `dc3a98a700c9c7b50c58d9bd26d7d16d41239cfc`, connects the existing pinned C clangd rename preview to explicit atomic edits of imported copies. All affected source digests, range boundaries, edit completeness and nonoverlap must agree; changed workspace or preview inputs refuse publication. Original host files and the pinned checkout remain untouched. Four focused Node unit tests passed locally in an isolated reconstruction; the implementation and test blob IDs matched the remote branch. The modified UI JavaScript body parsed and its literal control IDs matched the HTML. These are scoped tests, not browser/native integration qualification.
- WP-05 remains open for persistent C/C++/Rust/Python indexing, broader semantic operations and integrated verification. No other work package is closed by this increment. Full checkout is still blocked by DNS, and product acceptance remains NOT RUN.

## Scoped WP-09 implementation increment — 2026-12-13

- Studio [#304](https://github.com/zarc-labs/ZARC-Studio/pull/304), merged at `023c4d25de9af4aafb8aba07d87baa5a618131ac`, extends the existing saved-project build-history inspection. It reconciles observed per-ECU outcomes, target mode and summary counters and rechecks every declared retained ECU artifact against its SHA-256 using fixed producer paths and bounded regular-file reads. Changed, missing, oversized or inconsistent artifacts require review. Older report-only manifests are explicitly identified; a full artifact match is not execution or cleanup evidence. Five focused Node tests passed in an isolated reconstruction; the module and test blob IDs matched the branch exactly. The affected UI and recovery module bodies parsed. The additional filesystem recovery integration cases and native Renode campaign remain NOT RUN here.
- WP-09 remains open for compatible automatic recovery and controlled execution resumption. Full local checkout remains DNS-blocked; no controlled verdicts or formal approval records changed. Product acceptance remains NOT RUN.

## Scoped WP-08 implementation increment — 2026-12-13

- Studio [#307](https://github.com/zarc-labs/ZARC-Studio/pull/307), merged at `5b973c94ca2e044ff49601a2ec46750127c79d52`, introduces a reproducible reference-host performance campaign through the existing synthetic simulation provider for all five vehicle architecture templates. Each measured run records raw step intervals and nearest-rank percentiles, initialization and total elapsed time, throughput, process CPU, sampled RSS/heap and lifetime maximum RSS, and frame/final output digests. Foundation retains exact-revision measurements; optional caller-selected p95 limits do not alter any approved requirement. Five focused Node v22.16.0 tests passed locally, with matching Git blob identities for the tested harness and test file. Separately, actual provider source was evaluated in a JavaScript isolate with structuredClone/UTF-8 shims: two 128-step runs for each architecture had identical outputs. This is not a full Node campaign result or native performance qualification; integrated Node/Foundation execution remains NOT RUN here.
- WP-08 remains open for representative host benchmarking, native adaptive resource allocation, approved limits, UI/GPU and storage/network measurements. No other package is closed by this increment. Full checkout remains blocked by DNS. Product acceptance remains NOT RUN; controlled verdicts and formal approvals are unchanged.

## Scoped WP-03/WP-10 implementation increment — 2026-12-13

- Studio [#314](https://github.com/zarc-labs/ZARC-Studio/pull/314), merged at `4c3d2827fe866ceef8cd9aec2b8a5397d1df89f8`, centralizes the seven saved-project identity fields, classifies native build status against the current saved revision at observation time and separates historical or unconfirmed build results from current-project evidence. The existing loopback resource inventory now includes the semantic-rename and shared identity modules. The architecture manifest classifies the existing retained artifact verifier and the publication accounts for 143 source and test modules. Three focused Node 22.16.0 identity tests passed in an isolated reconstruction with exact Git blob IDs `e8c2b3c2d2da379a97d7035687a00a44c311cec4` and `dac31345b777217913d558ac7015e9e1094357ce`. The new HTTP save/restore test, browser/native suite and complete Python architecture validation remain NOT RUN here. Publication was reconciled from the earlier graph and changed sources; it is not an executed full-checkout gate.
- WP-03 remains open for all-perspective native session identity and automatic source/configuration binding; WP-10 remains open for full exact-revision execution and defect closure. Full checkout is still blocked by DNS. No controlled verdicts or formal approvals changed. Product acceptance remains NOT RUN.
