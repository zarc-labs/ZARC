# Delegated owner-decision addendum — 2026-12-21, Wave 3 queued dispositions

Provenance: `DELEGATED_AGENT_DECISIONS_2026-12-21`

Status: controlled governance record. This is a **dated addendum**. It does not
edit, narrow or reverse any conclusion in
`docs/governance/delegated-decisions-2026-12-17.md`,
`docs/governance/delegated-decisions-2026-12-18.md`,
`docs/governance/delegated-decisions-2026-12-19.md` or
`docs/governance/delegated-decisions-2026-12-21-wave2-traceability.md`; it
records the decisions taken in Wave 3 from the queued-decisions register
(D-01 ZARC limb, D-02, D-03, D-04, D-16) and cross-references those records
where a premise was corrected.

Measured base: `pre-main` at
`116b92cd7019691abf112a496a03a67c2269c885`, re-measured with
`git rev-parse origin/pre-main` before any edit. Every claim below was
re-measured inside this worktree at that revision; the command is named per
section. Other sessions commit concurrently to this estate, so each decision
block was re-measured inside the block, not inherited from the brief.

No human identity is asserted anywhere in this record. There is no `reviewer`,
`review_date`, `approver` or `signer` field, and none was written. An
agent-authored record is not an independent human review. The §30 baseline
state is untouched: `docs/requirements/5.0.0/approval.json` remains
`status: PENDING`, `signer: null`, `selected_scope: null`;
`product_acceptance` remains `NOT RUN`; conformance remains `C0`; formal
requirements signing remains `NOT RECORDED`. No input was fabricated: no
decision below needed `selected_scope`, and none was invented.

---

## 1. D-01 (ZARC limb) — DLT is a deliberate exclusion from the 5.0.0 baseline

**Disposition: DELIBERATE EXCLUSION — an admitted gap with a named next
action. DLT was NOT enabled.**

Measurement at `116b92cd`:

- `src/runtime/core/bindings/commonapi/commonapi.ini:6` reads `dlt=false`,
  under `[logging]` (`sed -n '6p'`).
- `src/runtime/core/bindings/commonapi/vsomeip.json:9` reads `"dlt": "false"`.
  The wave brief cited this file as `bindings/commonapi/vsomeip.json:9`; the
  only tracked copy in the tree is under `src/runtime/core/bindings/commonapi/`
  (`find . -name vsomeip.json -not -path './.git/*'` returns exactly one
  path). The same file carries `"service-discovery": {"enable": "false"}` at
  lines 29-31, which §4 of this record relies on.
- `grep -icw dlt docs/requirements/5.0.0/requirements.csv` returns `0`. No
  requirement names DLT, and a broadened search of the register for a logging
  obligation returns none.
- The only files under `src/` naming `dlt`/`DLT` are the two configuration
  sites above (`grep -rln "dlt\|DLT" src/`).

An explicit negative reads as a disposition, not an omission: the tree states
that DLT is off. Enabling a logging transport across three repositories where
no requirement names DLT would be an unspecified normative change made
silently, so this record does not make it. The exclusion is recorded in ZARC's
own disposition vocabulary — the same ADMITTED GAP / NEXT ACTION form the Wave
2 addendum uses for obligations with no defensible realizer — applied here to
a capability rather than an obligation: the 5.0.0 baseline admits no DLT
logging transport, the configuration says so explicitly, and the gap is
owned rather than silent.

NEXT ACTION: if a future baseline revision admits a DLT logging profile, it
arrives as a requirement-derived selection — a new requirement naming DLT with
acceptance criteria and a verification method, dispositioned through the
change-request route and the requirements-freeze lifecycle — before any
configuration site is flipped. Until then `dlt=false` stands in both files.

Cross-references: OAIF's limb of this decision is in flight as PR #342 and is
not restated here; ZARC-Studio's limb is outside this wave. Nothing in this
section is an admission, qualification, enablement or support claim for DLT.