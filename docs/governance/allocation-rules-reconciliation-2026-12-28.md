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
