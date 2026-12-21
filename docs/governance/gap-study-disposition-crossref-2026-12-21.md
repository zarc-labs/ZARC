<!-- SPDX-License-Identifier: Apache-2.0 -->
# Gap-study dispositions #1625 / #1626 — already recorded; this cross-reference adds the vSON finding

- Record type: owner-decision record executed under delegation (`DELEGATED_AGENT` provenance).
- Decision authority: owner directive of 2026-12-21, "Decide everything on behalf of me", anchored by
  `docs/governance/owner-delegation-2026-12-17.md` and
  `docs/governance/delegated-decisions-2026-12-18.md`. Executed under the token
  `DELEGATED_AGENT_DECISIONS_2026-12-21`. **No human identity is asserted for this decision.** No
  reviewer, approver, signer or review date is recorded here; none was supplied.
- Basis commit: ZARC `da179a54d9762988130ab70211b6005f2b565a78` (`origin/pre-main` == `origin/main`).
  Every count in §1 and §2 was re-measured at that revision, inside the worktree that produced this file.
- Source issues: #1625 (decision D-03) and #1626 (decision D-04).

## Why this record is a cross-reference and not a new disposition

Both issues ask for a disposition or candidate record to be filed. **Both already exist**, in
`docs/governance/delegated-decisions-2026-12-21-wave3-queued-dispositions.md`:

- **#1625 / D-03** is §3 of that addendum — "ASAM ODS / MCD / OPC UA: out-of-scope disposition for the
  frozen 5.0.0 baseline", disposition *OUT OF SCOPE with a named future action; the normative addition
  is a hand-back*.
- **#1626 / D-04** is §4 of that addendum — "SOME/IP-SD: a candidate for the next baseline revision, on
  a corrected premise", disposition *CANDIDATE recorded; the normative addition is a hand-back; the
  frozen register is not amended*.

Issue #1625's own Definition of Done requires that "existing recorded gaps … [be] cross-checked, not
duplicated". Filing a second disposition for either capability would violate that instruction and would
put two controlled records in the tree stating the same scope decision, measured at two different
revisions. An earlier draft of this file did exactly that and was removed before any commit; it is
recorded here because the near-miss is the reason this record exists in cross-reference form.

**§3 and §4 of the Wave 3 addendum control.** Nothing below re-dispositions them, narrows them or
rewrites a traceability row.

## 1. #1625 — re-measurement of addendum §3 at `da179a54`

| Addendum §3 claim | Re-measured at `da179a54` | Holds |
| --- | --- | --- |
| 0 mentions of ODS/MCD/OPC UA in `requirements.csv` | `grep -cE "ODS\|MCD\|OPC UA"` → **0**; positive control `grep -c "ZARC-SVC-014"` → **2** | yes |
| `grep -ril opcua src/` → 2 files, carrying the candidate profile token | **3** occurrences in the same 2 files: `binding-catalog.schema.json:100`, `:201`, `native-plan.schema.json:27`, each `opcua_variable_u32` | yes |
| `16-technology-evaluation.md:67` names "ASAM MCD-2 MC / ODX / SOVD", not ODS or OPC UA | line 67 is that interop-target row, verbatim | yes |
| `catalog.json` names "ASAM MCD-2 MC / A2L" and "OPC UA and companion models" | line **668** = `"ASAM MCD-2 MC / A2L"`; line **760** = `"OPC UA and companion models"` | yes |
| ASAM ODS appears in `master-task-register.csv` as two mirrored ZARC-Studio rows, both `NOT_STARTED` | **2** mentions: `MCL-034` "Evaluate ASAM ODS integration." at row 8879 and `STD-025` "ASAM ODS." at row 9266, both `NOT_STARTED`, both `ZARC-Studio`, owner "Studio workstream owner" | yes |

The disposition is unchanged: none of ASAM ODS, ASAM MCD (beyond the MCD-2 MC interop-target row ARC-016
already carries) or OPC UA is a selected capability of the frozen 5.0.0 baseline. **The register is not
amended by this record.**

## 2. #1626 — re-measurement of addendum §4 at `da179a54`

| Addendum §4 claim | Re-measured at `da179a54` | Holds |
| --- | --- | --- |
| Literal `SOME/IP-SD` has 0 mentions in the controlled register | **0** | yes |
| Repo-wide the token appears exactly once, in `catalog.json:185` | **6**: 1 at `docs/upstream/oaif-2.0.0/bindings/catalog.json:185` plus **5 inside the addendum that records this claim** — see §4 below | drifted |
| `ZARC-CON-021` at `requirements.csv:235` specifies discovery in substance | line 235 carries `ZARC-CON-021`, `SELECTED:SOME_IP / CONFIGURATION` | yes |
| The selected binding configuration does not enable SD | `src/runtime/core/bindings/commonapi/vsomeip.json` carries `"service-discovery": {"enable": "false"}` | yes |
| Fixture path is `src/runtime/core/bindings/commonapi/`, not `bindings/commonapi/` | `vsomeip.json`, `Fixture.fdepl`, `Fixture.fidl` all present at that path | yes |
| The B05 native family is untraced | `test_b05` → **0** rows and `b05_native_harness` → **0** rows in `requirements-to-tests.csv`; positive control `test_someip_discovery` → **3** rows | yes |

### One correction to issue #1626's own evidence list

Issue #1626 cites `simulation/virtual-lab/verification/test_protocol_validation.py` among the
implementation and test anchors. **That citation does not hold**, and addendum §4 already says so: the
file's own MODEL_SCOPE paragraph states it is a "behavioural-approximation, not protocol-conformant"
suite kept under a historical name and "NOT a protocol conformance suite". It is not re-adjudicated here;
§4 controls. The anchors that do evidence the capability are `tests/simulation/test_someip_discovery.py`
(traced to `ZARC-CON-021`) and `tests/test_b05_someip_discovery.py` (untraced, per §4 gap 3).

## 3. The one genuinely new finding: vSON has no substantive anchor

Addendum §4 does not mention vSON at all — `grep -ci "vson"` over that file returns **0**. Issue #1626
raises it, and the measurement below is new to the tree.

Measured at `da179a54`:

- `git grep -in "vson"` restricted to text and code files (`*.py *.md *.json *.c *.h *.mjs *.yml *.csv`)
  → **0 hits**.
- Repo-wide case-insensitive `git grep -in "vson" -- .` → **23 hits, every one in a `.svg` file**, and
  every one the literal substring **`vSonD`** inside three architecture view files:
  `docs/architecture/5.0.0/views/VIEW-001-context.svg`, `VIEW-002-stakeholder-concerns.svg`,
  `VIEW-003-capabilities.svg`.
- Positive control: `git grep -il "someip" -- src/runtime/core` returns files, so the probe resolves and
  the zero above is not an unread tree.

**Finding: vSON is a false positive, not an anchor.** The `vSonD` substring is incidental to those SVG
paths and carries no protocol, capability or specification meaning. Any future candidate record must say
so rather than cite a vSON capability. This record does not cite vSON as evidence for anything.

## 4. A drift note on addendum §4, recorded rather than corrected

Addendum §4 states that repo-wide the token `SOME/IP-SD` "appears exactly once, in
`docs/upstream/oaif-2.0.0/bindings/catalog.json:185`". At `da179a54` it appears **six** times: the
catalog line, plus five inside the addendum's own §4 text.

That claim was **true when measured**, at `116b92cd`, before the addendum existed to contain the token.
It is a self-referential drift of the same family as a record that cites its own tokens. Per the
append-only rule it is **left standing** and superseded by this note; §4 is not edited. The substantive
point is unaffected and is the one that matters: the controlled register still carries **0** mentions,
which is what the candidate record turns on.

## 5. What this record does not decide

- It is not a decision to adopt or to exclude ASAM ODS, ASAM MCD, OPC UA, SOME/IP-SD or vSON
  permanently. It preserves the freeze and cross-references the dispositions that already exist.
- It adds no requirement row, no binding, no implementation and no test.
- It re-dispositions nothing in addendum §3 or §4 and rewrites no traceability row.
- It makes no claim that any of these capabilities exists in ZARC beyond the in-tree anchors §2 names.
- It is not a review, an approval, a certification, a conformance statement or a product acceptance.

## 6. Section 30 state — untouched

Formal requirements signing remains **NOT RECORDED**. `docs/requirements/5.0.0/approval.json` remains
unsigned and **PENDING**, `signer` **null**, `selected_scope` **null**. Conformance remains **C0**.
Product acceptance remains **NOT RUN**. An owner directive to decide on the owner's behalf does not
change any of these: a delegation cannot make a signature that was never performed.

## 7. Hand-back

Owner-only acts, **not** performed here:

1. Any addition of a requirement row to the frozen 5.0.0 register, for any of ASAM ODS, ASAM MCD,
   OPC UA or a SOME/IP-SD protocol-level selection.
2. Any baseline revision (5.0.0 → next), which is what a candidate row would eventually require.
3. Clearance of the ASAM and OPC Foundation licence tiers.
4. The addendum §4 gap-3 next action: deciding whether the B05 native track is bound per-obligation or
   recorded as a work-package surface. This record confirms the gap is still open at `da179a54`
   (0 traced rows) but does not close it, and closing it would mean editing
   `docs/traceability/mappings/requirements-to-tests.csv`, which is generated and must not be
   hand-edited.