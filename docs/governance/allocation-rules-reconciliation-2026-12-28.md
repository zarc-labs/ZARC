# Allocation-rules reconciliation proposal - 2026-12-28

Schema: `zarc.governance-dated-record/1`. Scope: `NON_NORMATIVE_PROPOSAL_NOT_AN_APPROVAL`. Author: delegated agent lane `e6c-gov` (`Provenance: DELEGATED_AGENT_GENESIS_2026-12-28`). Review status: `NOT_RECORDED` - an agent review cannot satisfy a human review requirement. No release, tag, approval, sign-off or qualification is created or implied by this record, and no gate, pin, ceiling, threshold, allowlist or ratchet is widened, raised or relaxed by it.

## 0. What this record is, and what it is not

- It is the deliverable the ZARC OAIF-6 campaign asked for in place of a repair: **a rule-by-rule disposition proposal for the 67 controlled-only allocation rules, the 2 generator-only rules, and the 43 field-level differences on the 35 shared rules.**
- It is **not** an overwrite. `docs/architecture/traceability/allocation-rules.csv` and `src/engineering/tooling/requirements/gen_allocation_rules.py` are byte-identical to the candidate tip in this change except for one refusal-message fix named in section 6. The gate `engineering requirements gen_allocation_rules --check` remains red at this tip and is expected to stay red until its owner decides which surface is authoritative (LEAD-039).

### Measurement identity

| Item | Value |
| --- | --- |
| Candidate tip measured | `a4e693ab` (branch `feat/oaif6-realization-2026-12-28`), register blob read from the working tree at that tip |
| Controlled register | `docs/architecture/traceability/allocation-rules.csv` - 273 rows + header, 11 columns |
| Candidate generator | `src/engineering/tooling/requirements/gen_allocation_rules.py` - 208 `rule()` calls, `H` at :7, `R` at :8, `rule()` at :10-11 |
| Method | Static only: `ast.parse` of the generator, `csv.reader` of the register, string coercion mirroring the tool's own `expected = [H] + [[str(value) for value in row] for row in R]` at :270. No `--check` run, no `unittest`, no build, no import of the package. |
| Prior record reproduced | `docs/verification/allocation-rules-check-disposition.json`, stated at `13d08877362038751c19d36312524d0fb9ac77a5`, finding LEAD-039 |
| Agreement with the prior record | Identical on every figure it carries: 273/208 rows; 67 controlled-only; 2 candidate-only (`R-138`, `R-139`); 35 shared rows differing over 43 cells with the column census Priority 19, Subsystem 9, Any_Keyword 8, Family 6, Note 1. That reproduction is the positive control for everything below. |

## 1. Three structural findings the prior record did not have

1. **`Rule_ID` is positional, not an identity.** `rule()` builds every id as `f"R-{len(R)+1:03d}"` (:11), so the generator can only ever emit a contiguous `R-001..R-208` and cannot address any id outside the range its call list happens to produce. Inserting or removing one call renumbers every later row in the candidate while leaving the register untouched. A comparison keyed on that id is therefore comparing *line positions that happen to agree*, and the 67-row and 2-row id sets are the direct arithmetic consequence (273 - (208 - 2) = 67), not evidence of 67 lost rules. Any durable reconciliation must key on the tuple (`Family`, `Any_Keyword`, `Capability_ID`, `Component_ID`) or carry an explicit id column, and `--check` must report per-id rather than one boolean.

2. **The controlled register contains a second allocation band the generator has no input for.** The register's ids are `R-001..R-137`, `R-140..R-208`, then a gap at `R-209..R-300`, then `R-301..R-368` with `R-359` absent - 95 unassigned ids in `R-001..R-368` in total, of which 67 are the controlled-only rows and 28 are absent from both surfaces. Inside that band, **43 of the 67 rows carry a suffixed `Family` that is a requirement identifier present in `docs/requirements/requirements.csv` (43 of 43 matched)** - `ZARC-ENG-004`, `ZARC-ASR-019`, `ZARC-PL-011` and so on - while the generator emits capability-level rules only. The remaining 24 rows carry the bare `ZARC-ADOPT` family with a `profile:<P>` keyword (`profile:P-AI`, `profile:P-VIRTUAL`, `profile:P-SAFETY`, `profile:P-SECURITY`, ...). Those 24 are the **profile-applicability allocations**: they are the register's own record of which rules bind to which optional profile, and no generator input reproduces them. Measured overlap between the band and the candidate: 0 of 67 rows share a (`Capability_ID`, `Subsystem`, `Component_ID`) triple, and 0 of 67 share a (`Capability_ID`, `Subsystem`) pair, even though all 67 sit on capabilities the candidate also uses (20 distinct capabilities). The band is therefore *additional allocation targets on known capabilities*, not restatements.

3. **The history available here cannot show how the gaps arose.** In this branch the register path has a single touching commit, `167d1a43` (2026-12-22, "Unify the version identity on a single source and de-version controlled paths"), and the pickaxe finds no revision containing `R-138,`, `R-359,` or any of `R-209..R-300`. That is a limit of the squashed history of the consolidated branch, not proof the ids were retired. This record therefore treats every gap as *unexplained pending the owner's allocation change-control*, never as a deletion to be undone.


## 2. Disposition classes

| Class | Meaning | Who decides | Proof obligation before it may be called resolved |
| --- | --- | --- | --- |
| C-1 | Retain the controlled row; extend the generator to *produce* it from a durable input (requirement ids, profile matrix) rather than by hand | Requirements/architecture allocation owner | `--check` exits 0 from the same change that adds the input; no register row edited to match output |
| C-2 | Resolve a duplicate allocation the candidate asserts twice against a target the register already carries | Allocation owner | Either the fold or the two added register rows, plus a re-derivation of the positional ids |
| C-3 | Re-pin a priority the register raised above the generator constant | Priority owner (single decision per band, not per row) | The direction is measured one-way (19 of 19 rows the register is higher), so the generator constant is the side that moves |
| C-4 | Align the subsystem token vocabulary | Architecture subsystem owner | One namespace decision covering `SYS-ENG`/`SYS-SPEC`, `SYS-GOV`/`PROGRAMME`, `SYS-EVD`/`SYS-VER`; the non-`SYS-*` token must be declared or renamed, not left as a one-off |
| C-5 | Choose one family/keyword encoding | Family-taxonomy owner | Either the register folds the keyword into the family suffix everywhere, or the generator stops emitting the parent family; both surfaces in one change |
| C-6 | Preserve a substantive qualifier that exists only in the register | Evidence owner; no discretion to drop | The sentence survives any generator conversion; a regression test pins it |
| C-7 | Message/behaviour defect inside the tool (not a register divergence) | Fixed in this lane | See section 6 |

## 3. Rule-by-rule disposition - the 67 controlled-only rows (class C-1)

Every row below exists in `docs/architecture/traceability/allocation-rules.csv` and has no counterpart id in the generator's 208 `rule()` calls. `Family kind` is `requirement-id` when the `Family` value is a tracked requirement identifier in `docs/requirements/requirements.csv` and `profile-keyword` when the row carries the bare `ZARC-ADOPT` family with a `profile:<P>` keyword. Disposition `RETAIN` means the register row is proposed to stand and the generator is proposed to grow an input that emits it; no row below is proposed for deletion.

| Rule | Pri | Family | Any_Keyword | Cap | Subsystem | Component | Interface | ADR | Cell disposition | Family kind |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-301 | 99 | ZARC-ADOPT | profile:P-AI | CAP-16 | SYS-AI | CMP-022 | INT-018 | ADR-0014 | RETAIN (generator must produce) | profile-keyword |
| R-302 | 99 | ZARC-ADOPT | profile:P-VIRTUAL | CAP-15 | SYS-SIM | CMP-020 | INT-010;INT-016 | ADR-0009 | RETAIN (generator must produce) | profile-keyword |
| R-303 | 98 | ZARC-ADOPT | profile:P-SAFETY | CAP-11 | SYS-SAF | CMP-015 | INT-011 | ADR-0010 | RETAIN (generator must produce) | profile-keyword |
| R-304 | 98 | ZARC-ADOPT | profile:P-SECURITY | CAP-12 | SYS-SEC | CMP-016 | INT-012 | ADR-0011 | RETAIN (generator must produce) | profile-keyword |
| R-305 | 98 | ZARC-ADOPT | profile:P-UPDATE | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | profile-keyword |
| R-306 | 98 | ZARC-ADOPT | profile:P-HPC | CAP-14 | SYS-HOST | CMP-019 | INT-015 | ADR-0013 | RETAIN (generator must produce) | profile-keyword |
| R-307 | 98 | ZARC-ADOPT | profile:P-TOOLING | CAP-20 | SYS-ENG | CMP-024 | INT-020 | ADR-0015 | RETAIN (generator must produce) | profile-keyword |
| R-308 | 97 | ZARC-ADOPT | profile:P-INTEROP / P-DIAG | CAP-13 | SYS-UPD | CMP-018 | INT-014 | ADR-0012 | RETAIN (generator must produce) | profile-keyword |
| R-309 | 97 | ZARC-ADOPT | profile:Programme/Governance | CAP-01 | SYS-GOV | CMP-028 | - | ADR-0016 | RETAIN (generator must produce) | profile-keyword |
| R-310 | 97 | ZARC-ADOPT | profile:Programme/Adoption | CAP-17 | PROGRAMME | - | - | ADR-0001 | RETAIN (generator must produce) | profile-keyword |
| R-311 | 97 | ZARC-ADOPT | profile:Programme/Economics | CAP-17 | PROGRAMME | - | - | ADR-0001 | RETAIN (generator must produce) | profile-keyword |
| R-312 | 96 | ZARC-ADOPT | profile:Programme/Supplier | CAP-18 | SYS-GOV | CMP-029 | INT-024 | ADR-0017 | RETAIN (generator must produce) | profile-keyword |
| R-313 | 86 | ZARC-ADOPT | profile:Programme/Manufacturing | CAP-13 | SYS-UPD | CMP-018 | INT-014 | ADR-0012 | RETAIN (generator must produce) | profile-keyword |
| R-314 | 95 | ZARC-ADOPT | profile:P-INTEROP | CAP-09 | SYS-NET | CMP-009 | INT-003 | ADR-0007 | RETAIN (generator must produce) | profile-keyword |
| R-315 | 95 | ZARC-ADOPT | profile:P-PLATFORM | CAP-23 | SYS-PLATFORM | CMP-030 | INT-028 | ADR-0020 | RETAIN (generator must produce) | profile-keyword |
| R-316 | 95 | ZARC-ADOPT | profile:P-ZONAL | CAP-23 | SYS-PLATFORM | CMP-030 | INT-026;INT-028 | ADR-0020 | RETAIN (generator must produce) | profile-keyword |
| R-317 | 95 | ZARC-ADOPT | profile:P-INDUSTRIAL | CAP-23 | SYS-PLATFORM | CMP-030 | INT-028 | ADR-0020 | RETAIN (generator must produce) | profile-keyword |
| R-318 | 96 | ZARC-ADOPT | time-sensitive | CAP-09 | SYS-NET | CMP-011 | INT-026 | ADR-0007 | RETAIN (generator must produce) | bare-family |
| R-319 | 96 | ZARC-ADOPT | CAN/CAN FD | CAP-09 | SYS-NET | CMP-010 | INT-025 | ADR-0007 | RETAIN (generator must produce) | bare-family |
| R-320 | 96 | ZARC-ADOPT | LIN | CAP-09 | SYS-NET | CMP-010 | INT-025 | ADR-0007 | RETAIN (generator must produce) | bare-family |
| R-321 | 96 | ZARC-ADOPT | Ethernet | CAP-09 | SYS-NET | CMP-011 | INT-026 | ADR-0007 | RETAIN (generator must produce) | bare-family |
| R-322 | 96 | ZARC-ADOPT | 10BASE-T1S | CAP-09 | SYS-NET | CMP-011 | INT-026 | ADR-0007 | RETAIN (generator must produce) | bare-family |
| R-323 | 96 | ZARC-ADOPT | camera | CAP-14 | SYS-HOST | CMP-019 | INT-015 | ADR-0013 | RETAIN (generator must produce) | bare-family |
| R-324 | 96 | ZARC-ADOPT | time together with uncertainty | CAP-06 | SYS-RT | CMP-004 | INT-028 | ADR-0002 | RETAIN (generator must produce) | bare-family |
| R-325 | 99 | ZARC-ASR-004 |  | CAP-12 | SYS-SEC | CMP-016 | INT-012 | ADR-0011 | RETAIN (generator must produce) | requirement-id |
| R-326 | 99 | ZARC-ASR-006 |  | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | requirement-id |
| R-327 | 99 | ZARC-ASR-007 |  | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | requirement-id |
| R-328 | 99 | ZARC-ASR-008 |  | CAP-10 | SYS-EVD | CMP-012 | INT-008 | ADR-0008 | RETAIN (generator must produce) | requirement-id |
| R-329 | 99 | ZARC-ASR-009 |  | CAP-11 | SYS-SAF | CMP-015 | INT-011 | ADR-0010 | RETAIN (generator must produce) | requirement-id |
| R-330 | 99 | ZARC-ASR-019 |  | CAP-18 | SYS-GOV | CMP-029 | INT-024 | ADR-0017 | RETAIN (generator must produce) | requirement-id |
| R-331 | 99 | ZARC-ASR-030 |  | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | requirement-id |
| R-332 | 99 | ZARC-ENG-004 |  | CAP-08 | SYS-PL | CMP-007 | INT-005 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-333 | 99 | ZARC-ENG-005 |  | CAP-10 | SYS-EVD | CMP-012 | INT-008 | ADR-0008 | RETAIN (generator must produce) | requirement-id |
| R-334 | 99 | ZARC-ENG-007 |  | CAP-10 | SYS-EVD | CMP-012 | INT-008 | ADR-0008 | RETAIN (generator must produce) | requirement-id |
| R-335 | 99 | ZARC-ENG-009 |  | CAP-10 | SYS-EVD | CMP-012 | INT-008 | ADR-0008 | RETAIN (generator must produce) | requirement-id |
| R-336 | 99 | ZARC-ENG-022 |  | CAP-18 | SYS-GOV | CMP-029 | INT-024 | ADR-0017 | RETAIN (generator must produce) | requirement-id |
| R-337 | 99 | ZARC-ENG-025 |  | CAP-08 | SYS-PL | CMP-007 | INT-005 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-338 | 99 | ZARC-ENG-033 |  | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | requirement-id |
| R-339 | 99 | ZARC-ENG-034 |  | CAP-09 | SYS-NET | CMP-011 | INT-026 | ADR-0007 | RETAIN (generator must produce) | requirement-id |
| R-340 | 99 | ZARC-SYS-001 |  | CAP-06 | SYS-RT | CMP-004 | INT-028 | ADR-0002 | RETAIN (generator must produce) | requirement-id |
| R-341 | 99 | ZARC-SYS-003 |  | CAP-04 | SYS-CON | CMP-002 | INT-003 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-342 | 99 | ZARC-SYS-006 |  | CAP-08 | SYS-PL | CMP-008 | INT-006 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-343 | 99 | ZARC-SYS-010 |  | CAP-08 | SYS-PL | CMP-007 | INT-005 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-344 | 99 | ZARC-SYS-012 |  | CAP-08 | SYS-PL | CMP-007 | INT-005 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-345 | 99 | ZARC-SYS-017 |  | CAP-04 | SYS-CON | CMP-002 | INT-003 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-346 | 99 | ZARC-PL-002 |  | CAP-04 | SYS-CON | CMP-002 | INT-003 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-347 | 99 | ZARC-PL-006 |  | CAP-23 | SYS-PLATFORM | CMP-030 | INT-025;INT-026 | ADR-0020 | RETAIN (generator must produce) | requirement-id |
| R-348 | 99 | ZARC-PL-011 |  | CAP-04 | SYS-CON | CMP-001 | INT-001 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-349 | 99 | ZARC-PL-014 |  | CAP-23 | SYS-PLATFORM | CMP-030 | INT-028 | ADR-0020 | RETAIN (generator must produce) | requirement-id |
| R-350 | 99 | ZARC-PL-018 |  | CAP-04 | SYS-CON | CMP-001 | INT-001 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-351 | 99 | ZARC-PL-023 |  | CAP-15 | SYS-SIM | CMP-020 | INT-016 | ADR-0009 | RETAIN (generator must produce) | requirement-id |
| R-352 | 99 | ZARC-VER-024 |  | CAP-03 | SYS-SPEC | CMP-026 | INT-023 | ADR-0018 | RETAIN (generator must produce) | requirement-id |
| R-353 | 99 | ZARC-STD-008 |  | CAP-19 | SYS-GOV | CMP-028 | - | ADR-0016 | RETAIN (generator must produce) | requirement-id |
| R-354 | 99 | ZARC-STD-012 |  | CAP-03 | SYS-SPEC | CMP-026 | INT-023 | ADR-0018 | RETAIN (generator must produce) | requirement-id |
| R-355 | 99 | ZARC-STD-064 |  | CAP-19 | SYS-GOV | CMP-028 | - | ADR-0016 | RETAIN (generator must produce) | requirement-id |
| R-356 | 99 | ZARC-SUP-014 |  | CAP-02 | SYS-ENG | CMP-025 | INT-021 | ADR-0015 | RETAIN (generator must produce) | requirement-id |
| R-357 | 99 | ZARC-ADOPT-014 |  | CAP-06 | SYS-RT | CMP-004 | INT-028 | ADR-0002 | RETAIN (generator must produce) | requirement-id |
| R-358 | 99 | ZARC-ADOPT-015 |  | CAP-09 | SYS-NET | CMP-011 | INT-026 | ADR-0007 | RETAIN (generator must produce) | requirement-id |
| R-360 | 99 | ZARC-ASR-017 |  | CAP-13 | SYS-UPD | CMP-017 | INT-013 | ADR-0012 | RETAIN (generator must produce) | requirement-id |
| R-361 | 99 | ZARC-STD-005 |  | CAP-19 | SYS-GOV | CMP-028 | - | ADR-0016 | RETAIN (generator must produce) | requirement-id |
| R-362 | 99 | ZARC-ADOPT-002 |  | CAP-04 | SYS-CON | CMP-002 | INT-003 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-363 | 99 | ZARC-ADOPT-003 |  | CAP-04 | SYS-CON | CMP-002 | INT-003 | ADR-0003 | RETAIN (generator must produce) | requirement-id |
| R-364 | 99 | ZARC-ADOPT-074 |  | CAP-23 | SYS-PLATFORM | CMP-030 | INT-028 | ADR-0020 | RETAIN (generator must produce) | requirement-id |
| R-365 | 99 | ZARC-ENG-016 |  | CAP-22 | SYS-EVD | CMP-014 | INT-010 | ADR-0009 | RETAIN (generator must produce) | requirement-id |
| R-366 | 99 | ZARC-ENG-021 |  | CAP-18 | SYS-GOV | CMP-029 | INT-024 | ADR-0017 | RETAIN (generator must produce) | requirement-id |
| R-367 | 99 | ZARC-ENG-002 |  | CAP-08 | SYS-PL | CMP-008 | INT-006 | ADR-0006 | RETAIN (generator must produce) | requirement-id |
| R-368 | 99 | ZARC-ADOPT-009 |  | CAP-13 | SYS-UPD | CMP-018 | INT-014 | ADR-0012 | RETAIN (generator must produce) | requirement-id |

Measured class census for the band: `bare-family` 7, `profile-keyword` 17, `requirement-id` 43. Distinct capabilities touched: 20; distinct components: 24; distinct interfaces: 24; cell `Disposition` values: COMPONENT 58, PROCESS 5, OUTCOME 2, DOCUMENT 2; priorities: 99 45, 96 8, 98 5, 97 4, 95 4, 86 1.

**Profile-applicability reading required by the campaign (WP12 item 3).** The 24 `profile-keyword` rows are the register's declared applicability of rules to optional profiles. They are *declared*, nothing more: this record measures no execution against any profile, and the profile rows carry no executed, passed or accepted state anywhere in the traceability registers (see the count ledger in the lane report, where executed and passed are 0 and every RTM evidence state is `MISSING`).

## 4. The 2 generator-only rows (`R-138`, `R-139`) - class C-2

| Rule | Pri | Family | Any_Keyword | Cap | Subsystem | Component | Interface | ADR | Cell disposition | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-138 | 92 | ZARC-ADOPT | AI | CAP-16 | SYS-AI | CMP-022 | INT-018 | ADR-0014 | COMPONENT | AI model and boundary requirements. |
| R-139 | 92 | ZARC-ADOPT | model | CAP-16 | SYS-AI | CMP-022 | INT-018 | ADR-0014 | COMPONENT | Model identity and evaluation. |

Both rows allocate the *same* target the register already carries six times over: `CAP-16` / `SYS-AI` / `CMP-022` / `INT-018` / `ADR-0014` at register ids `R-028` (outcome), `R-033` and `R-034` (engineering boundary: "AI tool data/authority boundary", "AI cannot grant acceptance"), `R-057` (verification evidence controls), `R-206` (adaptation advisory boundary) and `R-301` (profile `P-AI` model boundary). The generator's two extra rows differ from each other only in keyword (`AI`, `model`) and note. Proposed disposition, in preference order, for the owner to choose:

1. **Fold** the two generator rows into the register's existing `R-033`/`R-034` keyword set (the register already separates the tool-authority rule from the cannot-accept rule, which is the same distinction the two candidate rows make), and let the generator stop emitting standalone ids at that position; or
2. **Add** two register rows keyed to the AI model boundary and evaluation, accepting that inserting at `R-138`/`R-139` renumbers nothing in the register (ids are hand-authored there) but *does* keep the generator's positional numbering aligned; or
3. **Retire** the candidate rows as duplicates of `R-301`'s profile allocation.

Option 1 is proposed because it is the only one that reduces the register and the generator to the same set without inventing a new id policy; it also keeps the register's `R-206`/`R-301` split (adaptation boundary vs profile applicability) intact. No option is exercised here.

## 5. Rule-by-rule disposition - the 35 shared rows and their 43 differing cells

Measured on the same static basis as section 0 (206 ids shared between the two surfaces; 35 of them differ, in 43 cells; column census Priority 19, Subsystem 9, Any_Keyword 8, Family 6, Note 1). `R` = the controlled register value, `G` = what the generator derives.

### 5.1 The family/keyword pair (R-005..R-010, 12 cells) - class C-5, and it is a semantic difference

| Rule | Family R / G | Any_Keyword R / G |
| --- | --- | --- |
| R-005 | `ZARC-R3-GV` / `ZARC-R3` | *(empty)* / `GV` |
| R-006 | `ZARC-R3-CO` / `ZARC-R3` | *(empty)* / `CO` |
| R-007 | `ZARC-R3-CH` / `ZARC-R3` | *(empty)* / `CH` |
| R-008 | `ZARC-R3-SU` / `ZARC-R3` | *(empty)* / `SU` |
| R-009 | `ZARC-R3-EC` / `ZARC-R3` | *(empty)* / `EC` |
| R-010 | `ZARC-R3-VE` / `ZARC-R3` | *(empty)* / `VE` |

This is not a spelling difference. The consumer reads `Any_Keyword` as the literal match terms and treats an empty cell as an unconditional allocation: `gen_architecture_traceability.py:128-135` (`keywords()` then `is_blanket()` - "True when the rule carries no keyword, so it allocates every family member"), and `keyword_matches()` at :138-150 only ever tests tokens that exist. So each register row here is a *family catch-all* and each generator row is a *term-conditioned* rule; they allocate different requirement sets. `verify_allocation_review.py:232-247` then pins the review record against that choice, refusing a record whose `Allocation_Basis` is not `BLANKET_DEFAULT` or whose `Blanket_Kind` does not match the rule's family. Adopting either encoding without the other - in either direction - re-allocates those six families and invalidates the review rows that name them. The decision is therefore a single taxonomy act (C-5), not six row edits.

### 5.2 Keyword-set width (R-031, R-074, 2 cells) - class C-1

| Rule | Any_Keyword R | Any_Keyword G | Reading |
| --- | --- | --- | --- |
| R-031 | `simulat;virtual` | `simulat` | register carries two match terms, generator one |
| R-074 | `transport;link;line capacity` | `transport` | register carries three, generator one |

The generator's single token is a strict subset, so generator output under-matches: a requirement saying only "virtual" or "line capacity" is allocated by the register's rule and by no generator rule. Retain the register's wider set; the generator needs a multi-token input, not a narrower one.

### 5.3 Subsystem token vocabulary (9 cells) - class C-4

| Rule | Subsystem R | Subsystem G | Group |
| --- | --- | --- | --- |
| R-013, R-191, R-198 | `SYS-GOV` | `PROGRAMME` | non-`SYS-*` token vs governance namespace |
| R-019, R-066, R-163, R-164, R-181 | `SYS-ENG` | `SYS-SPEC` | engineering vs specification subsystem |
| R-065 | `SYS-EVD` | `SYS-VER` | evidence vs verification subsystem |

Three namespace decisions, each of which moves several rows at once. Because the register's `R-310`/`R-311` rows (section 3) use `PROGRAMME` deliberately as a subsystem, the `PROGRAMME` question cannot be answered by renaming it to a `SYS-*` value; either `PROGRAMME` is a declared subsystem or those two band rows change too. One decision per group, applied to both surfaces in the same change.

### 5.4 Priority (19 cells) - class C-3, direction is one-way

| Rule | Pri R | Pri G | Delta |
| --- | --- | --- | --- |
| R-057, R-073, R-093, R-094 | 86 | 85 | +1 |
| R-192 | 91 | 90 | +1 |
| R-140, R-141, R-142, R-143, R-144 | 96 | 90 | +6 |
| R-153, R-154 | 97 | 88 | +9 |
| R-163, R-164, R-165, R-166, R-167, R-169 | 96 | 85 | +11 |
| R-162 | 96 | 80 | +16 |

Measured direction: the register is higher on **19 of 19** priority cells (no cell where the generator is higher), with five distinct deltas. Priority decides which rule wins a contested allocation, so this is not a formatting axis; the register's raised values are the governed record and the generator constants are the side that moves. One decision per band, not nineteen.

### 5.5 Substantive qualifier (R-092, 1 cell) - class C-6, not droppable

`Note` R = `Scheduler, contexts and budgets. DELEGATED TO ZEPHYR for run-time enforcement; ZARC native code provides response-time analysis and scheduling observation only.`; G = `Scheduler, contexts and budgets.`. The generator's call has no equivalent text. This sentence is the register's record that run-time scheduler enforcement is *not* ZARC's claim, which is exactly the kind of scope statement that must survive any generator conversion; the same suffix appears on three band rows (`R-324`, `R-340`, `R-357`). Proposed obligation: the sentence is carried into the generator's input and pinned by a regression case, so a future rewrite of the tool cannot silently re-assert native scheduler enforcement.

## 6. Class C-7 - defects inside the tool itself (not register divergences)

1. **Escaped-newline refusal message** (`gen_allocation_rules.py:272`, fixed at commit `5882d343`). The source string carried `register.\\n`, so a red run printed a literal backslash-n instead of terminating its line. `docs/verification/allocation-rules-check-disposition.json:56` records this as "incidental_defect_measured_not_fixed" - that status is now stale; see the dated addendum in section 8. Message text only: exit code, comparison and register untouched.
2. **"Couldn't measure" collapsed into "finding"** (same `main()`). `--check` opened the controlled register unguarded, so a missing or unreadable register raised `FileNotFoundError` and the process died with Python's default exit status 1 - the *same* code the tool uses for "the rows differ". A reader (or a wrapper that only branches on 0 vs non-zero) cannot tell a red reconciliation from an absent register. Fixed at the successor commit: an unreadable/absent register now exits **2** with a `Cannot measure:` line, `--output` onto an existing path exits **2** with `Cannot write:` instead of an uncaught `FileExistsError`, and the documented three-code convention stays `0` agreement / `1` divergence found / `2` measurement or operator failure - the convention `.github/scripts/verify-studio-edition6-parity.py` implements and `tests/test_allocation_candidate_generator.py` now pins for these three routes. The divergence branch is byte-for-byte the same decision it was, so the gate remains red for the same reason and cannot be satisfied by the new codes.
3. **Single-boolean reporting.** `--check` answers one yes/no for 273 rows. Section 1.1 explains why the id key makes that number untrustworthy; until `--check` can name *which* ids diverge, a red result cannot be triaged without reimplementing the comparison by hand, which is what this record had to do. Recorded as an owner-facing requirement on the tool, deliberately not exercised here: changing the reporting shape in the same act as an unresolved authority question would pre-empt LEAD-039.

## 7. What this record does not do

- It does not change `docs/architecture/traceability/allocation-rules.csv` (273 rows, unchanged bytes) and it does not change the generator's row list (208 calls, unchanged). The only code movement is in section 6 items 1-2, which touch message and exit-status handling, never the compared data.
- It does not make `gen_allocation_rules --check` green, and it must not be cited as if it did. The check is red at this tip and identically red at `origin/main` (pre-existing; see `docs/verification/allocation-rules-check-disposition.json`, finding LEAD-039).
- It does not decide authority between the two surfaces. Sections 3-5 propose dispositions for 67 + 2 + 35 rows; the owner's allocation change-control decides.
- It adds no approval, review, sign-off or qualification, and records no executed result: every count in it is a static read of committed bytes.

## 8. Successor pass - dated addendum (2026-12-28)

Written by the successor lane on the same branch; sections 0-7 above are left exactly as their author committed them. What changed since, and what was verified:

- Sections 5, 6.2 and 6.3 did not exist when this record was committed at `bd19f6e3`; the file ended at section 4 while section 0 and section 2 already pointed at "section 6". The record was therefore self-inconsistent on arrival (its class table names C-5, C-6 and C-7, and its section 2 says class C-7's proof obligation is "See section 6"). Those classes are now covered.
- Section 0's claim that the generator is "byte-identical to the candidate tip in this change except for one refusal-message fix" is superseded by section 6.2, which adds a second, still-data-neutral change (exit statuses). Read the two sentences together: the register and the generator's *row list* remain untouched.
- Every figure in sections 1-6 was re-derived independently on the successor's instrument (same method: `ast.parse` of the module body's `rule()` calls, replicating the parameter binding and the positional `prio` case, against `csv.reader` of the register). Reproduced identically: 208 generator rows, 206 shared ids, 67 controlled-only, generator-only `R-138`/`R-139`, 35 divergent shared rows, 43 divergent cells, column census 19/9/8/6/1, priority direction 19/19 register-higher.
- New measurement, not present in the original: **43 of the 67 controlled-only ids are cited as `Winning_Rule_ID` by `docs/architecture/review/allocation-review.csv`**, and that set is exactly the 43 empty-`Any_Keyword` requirement-family rows of section 3. All 43 carry `Allocation_Basis: BLANKET_DEFAULT`, `Blanket_Kind: IDENTITY_DEFAULT`, `Review_Disposition: CONFIRMED_BY_SEMANTIC_REVIEW` (of 172 review rows overall: 161 confirmed, 11 deferred). Consequence for the owner's decision: overwriting the register from the generator does not turn the tree green, it moves the redness. `verify_allocation_review.py:239-241` refuses a review record whose named rule is no longer the current winner, so deleting those 43 rows breaks 43 confirmed review records and re-allocates the 43 requirements they cover. That is measured from the gate's source, not from a run - the gate was not executed, per campaign constraints.
- `docs/oaif-consumption.md:76`'s claim that `oaif contract`/`oaif authority` "exit non-zero unless their report says PASS" was checked against both CLIs while this section was being written and holds (`check_oaif_contract.py:36`, `check_oaif_authority.py:43`: `return 0 if report["status"] == PASS else 1`). Neither tool carries the exit-2 measurement-failure axis; recorded as a WP13 finding against the authority lane's files, not edited here.
