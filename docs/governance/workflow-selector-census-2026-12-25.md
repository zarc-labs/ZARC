<!-- SPDX-License-Identifier: Apache-2.0 -->
# Workflow test-selector census at 13d088773: the "63 of 64" figure does not reproduce, and the wave-6 census has itself drifted

Provenance: `DELEGATED_AGENT_ZARC_W8_ZARC_GOVREC_2026-12-25` (wave 8, lane `zarc.govrec`).

Date: 2026-12-25. Revision measured: `13d08877362038751c19d36312524d0fb9ac77a5`
(`git rev-parse HEAD` in the lane worktree; branch `fixw8/zarc.govrec`).
Recorded by: `DELEGATED_AGENT <delegated-agent@localhost>`.
Status: **non-normative dated observation**. It records no approval, review, sign-off or certification.

## 1. Two published figures, both re-measured

The lead's automation-surface material states that "**63 of 64** explicit module references resolve,
the 64th is `tests.local_exchange.test_studio_native_recording.PeerTests`" (register row: LEAD-055).
The wave-6 claim-honesty record `docs/governance/wave6-claim-honesty-negative-results-2026-12-25.md`
§N-2 already carried a correction of that sentence, measured at `5bb8aab0c`, giving **109** distinct
`tests.*` tokens, **45** `unittest discover` invocations and **0** unresolvable. Both figures are
tested here at the current tip; neither survives as a current reading.

## 2. Census at this revision

Extraction rule (stated so the population is reproducible): read every file in `.github/workflows`
(`*.yml`, `*.yaml`), take each line containing `-m unittest`, and collect every token matching
`\btests\.[A-Za-z0-9_.]+` from that line. Dotted-token rule, not `-p`-glob rule.

| quantity | measured | command |
| --- | --- | --- |
| workflow files scanned | 59 | count of `.github/workflows/*.yml` + `*.yaml` |
| `-m unittest` invocation lines | 110 | same script |
| `unittest discover` invocations | 45 | `git grep -n "unittest discover" -- .github/workflows \| wc -l` |
| distinct `tests.*` tokens | **138** | same script |
| module-shaped tokens (lower-case tail) | 137 | same script, split on last component's case |
| class-shaped tokens (upper-case tail) | **1** | same script |
| tokens with no backing test file | 2 | the two are `tests.log` and `tests.txt` |
| `tests.log` / `tests.txt` identity | tee output paths, not test references | `grep -rn 'tests\.txt' .github/workflows` → `verify-arm64-installed-candidate.yml:21,33` (`ctest ... \| tee build/arm64-evidence/core-tests.txt`), and `verify-distribution-packaging.yml:820` (`... \| Tee-Object -FilePath build/release-sdk-evidence/comparison-tests.txt`) |

So **136 of 138** tokens name a tracked test module, and the 2 that do not are artifacts of the
extraction rule hitting `| tee .../tests.log`, i.e. the same shape the wave-6 record already
identified for `tests.log` (it counted 1, this tip has 2 because `tests.txt` appeared in the corpus).

## 3. The named "64th" selector resolves

`tests.local_exchange.test_studio_native_recording.PeerTests` is the corpus's only class-shaped token:

- `grep -n 'PeerTests' .github/workflows/verify-mdf-source-boundary.yml` → line 25:
  `python -B -m unittest -v tests.local_exchange.test_studio_native_recording.PeerTests 2>&1 | tee build/mdf-source-boundary/tests.log`
- `grep -n '^class' tests/local_exchange/test_studio_native_recording.py` → `32 class NativeRecordingTests`,
  `148 class PeerTests`.

The premise that one selector is unresolvable is therefore **false at this tip**, as it was at
`5bb8aab0c`. No extraction rule I ran reproduces 64 either: the rules I tried give 138 (all tokens),
137 (module-shaped only), 110 (`-m unittest` lines) and 45 (`discover` lines). The 64 figure is a
different population from anything measurable in this corpus and should not be republished without
its extraction rule.

## 4. What this record does **not** claim

- It does not assert that a resolved selector *passes*. The probe checks that a token maps to a
  tracked test file (and, for the one class-shaped token, to a declared class); it runs no test and
  collects no suite. Whether `PeerTests` is green in CI is the workflow's own result.
- It does not renumber, edit or regenerate any governed artifact. `.github/workflows/**` and
  `docs/verification/test-command-map.{json,md}` were read, not written.
- It records no approval, reviewer, sign-off, run id or publication.
- The counts are host-local readings of file text at this tip; they are not CI figures and no
  interpreter-dependent number is claimed.

## 5. Consequence for the lead

Any register sentence quoting "63 of 64", or the wave-6 record's "109 distinct tokens / 0
unresolvable", is stale from this revision forward and must be re-derived with the rule in §2, or
replaced by the numbers in the table above.
