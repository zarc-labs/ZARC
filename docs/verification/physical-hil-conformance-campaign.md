# Physical / HIL / conformance acceptance campaign (ZARC 5.0.0)


Commit pin: 6c2d3dd931f6160e37ef81b81891b6733bc3f0a7
Status: **PREPARED — execution NOT RUN.** This is the turnkey instrument that closes the
L6 (physical/HIL) and L7 (profile acceptance / conformance) layers when real hardware,
CI native-build evidence, and an authorized decision exist. Nothing here asserts a physical
result or a conformance level above **C0**. It defines *exactly* what must run and be
retained, and by whom.

Authoritative gate: `simulation/virtual-lab/verification/p01_gate.py`
Owner directives context: [review-record.md](../architecture/5.0.0/review-record.md) §11

## 1. Gated population (from the controlled register)

Counts are a literal re-census of `docs/requirements/5.0.0/requirements.csv`, field-for-field
over all 382 rows, at the revision named below. Census rules: "physically scoped" means the
`Scope` field is exactly `P` or exactly `R` (an exact-token match, *not* a substring match —
`PORT` contains both letters and is counted separately as the L4 portability bucket); "HIL"
means the `Verification_method` field contains the token `HIL`.

| Bucket | Requirements | Owner concentration | Layer |
| --- | --- | --- | --- |
| Physically scoped (Scope = P or R) | 160 (155 `P` + 5 `R`) | Platform (most), Safety, Product | L6 |
| HIL verification method | 18 (17 "Analysis, Test and HIL" + 1 "Test and HIL") | Verification, Safety | L6 |
| Independent review/test method | 18 | Verification, Quality | L5 |
| Independent recipient scope (H1) | 17 | Adoption, Quality | L5 |
| Portability scope (PORT) | 40 | Platform | L4 (multi-host) |

Census basis — recompute before reusing these numbers; they are revision-bound:

- Counted at commit `3892706850379f6778a637a692e417006647ab05` (`pre-main`).
- Counted from `docs/requirements/5.0.0/requirements.csv`, blob
  `34b6193e02ee211625856ba5d3a8b2d5cbd41457`, SHA-256
  `1cfa7a08803f2bdbfa603fa3a533c6c9bc4d91ab8dd07770b9fe2bde2dcf8b88`, last changed by
  commit `17c9dde35ba32e0feba777142bb64b9fdb1f8d7b`.
- The HIL bucket was cross-checked against `docs/requirements/5.0.0/trace.csv` at the same
  revision, which independently yields the same 18 rows (17 + 1) and the same 382 total.
- Earlier revisions of this document stated 158 physically scoped requirements and 17 HIL
  rows; that census is superseded by the register above.

All 382 requirements remain `Evidence = NOT RUN` in `trace.csv` until executed and recorded
through the approved process (verified over all 382 rows at the census revision above). This
campaign does not pre-populate any of them.

## 2. Evidence contract the gate requires (L6)

`p01_gate.py` verifies retained artifacts bound to the exact commit. The gate has **not been
executed in this branch**; the `build/p01*` inputs it consumes are absent from the repository
and from the working tree at the census revision in §1, so on an absence-of-inputs basis its
verdict here is FAIL, not a measured failure of the target software. To reach `PASS_SCOPED`:

| Directory | Required files | Producer |
| --- | --- | --- |
| `build/p01-evidence/` | `source-commit.txt` (=40-hex HEAD), `images.sha256`, `robot_output.xml` | native single-ECU build job |
| `build/p01/` (+ per-role) | `zephyr/zephyr.{elf,bin,hex}` | Zephyr v4.2.0 build (see `verify-vhl-target-boot.yml` native job) |
| `build/p01-network-evidence/` + `build/p01-network/<role>/` | images for front/rear/body/power + front-variant/supply/position | CAN FD multi-node job |
| `build/p01-hpc-evidence/` | `overlay/p01-hpc`, `buildroot/images/Image`, `rootfs.ext4`, `hpc-uart.log`, `plant-hpc-uart.log` | Buildroot HPC job + Renode |
| `build/p01-plant-evidence/hpc/` | `grants.jsonl`, metrics | plant barrier run (`verify_p01_plant.py`) |
| `build/p01-replay-plant/embedded/` | `grants.jsonl` | logical replay (`p01_replay.verify`) |

Robot `robot_output.xml` must contain exactly the `EXPECTED` passing test names (e.g. "Two
Actual Runtime Applications Communicate Over CAN FD", "Four Native ECUs Close Thermal
Feedback Through ADC And PWM", "Four Native ECUs And Linux HPC Exchange Actual Ethernet
Telemetry"). The existing `verify-vhl-target-boot.yml` already builds Zephyr and uploads
equivalent evidence to `$RUNNER_TEMP`; the remaining work is to **export it into this exact
`build/p01*` layout** (a `source-commit.txt` + `images.sha256` + Robot XML emitter step) so
the gate validates against the merged main revision, then run:

```
python simulation/virtual-lab/verification/p01_gate.py \
  --root . --commit "$(git rev-parse HEAD)" \
  --out build/realization/p01-gate.json --require-full
```

## 3. Protocol physical/HIL campaign (L6)

Model-only validation exists (network protocol model tests). Physical/HIL conformance is
NOT RUN. Per protocol: fixture, measurement, acceptance boundary (from SRS), owner, status.

| Protocol | Model validated | Physical/HIL conformance | Owner | Status |
| --- | --- | --- | --- | --- |
| CAN FD | yes | two nodes on real transceivers; bus load, error frames | Platform | NOT RUN |
| CANopen | yes | DS-301 conformance with independent peer | Verification | NOT RUN |
| CAN XL | yes | frame/format + interop peer | Platform | NOT RUN |
| FlexRay | yes (SIL Kit) | cycle/jitter on real controller | Platform | NOT RUN |
| ISOBUS | yes | J1939/ISO-11783 interop | Product | NOT RUN |
| ISO-TP / DoIP | yes | diagnostic sessions, coexistence (CR-005) | Verification | NOT RUN |
| J1939 | yes | PGN conformance, independent peer (CR-012) | Verification | NOT RUN |
| TAPRIO | yes | scheduled traffic timing | Platform | NOT RUN |
| Ethernet/SOME-IP | partial | service-ID authority + peer (CR-004) | Architecture | NOT RUN |

Independence for interop must follow CR-012 levels; a self-produced peer fixture cannot
satisfy independent acceptance.

## 4. Runtime timing / resource (L6)

- Host/sim resource monitor and time-sync have been reported as passing on **virtual clocks
  only** (a 0.000% miss figure and 100 µs jitter). **That result is NOT VERIFIED here:** the
  figures are quoted from earlier host/sim runs, no retained report at the census revision in
  §1 carries them, and they were not re-executed while this document was updated. Treat the
  numbers as unbound historical host/sim output, not as evidence.
- Either way these are virtual-clock figures and **not** physical measurements: no
  deadline-miss detector is fed from real time at this revision (see
  [vhl-physical-replacement-review](vhl-physical-replacement-review.md) §4).
- Required: approved G1 workload, 10 ms/24 h reapproval and 100 ms companion UART
  boundaries per CR-002; full-system footprint on target silicon; heterogeneous
  clock synchronization across real ECUs. RISK-001/002 remain open until measured.

## 5. Profile acceptance & conformance case (L7)

| Item | Declared now | To escalate | Decision body |
| --- | --- | --- | --- |
| Conformance level | **C0** (no claim) | C1+ per profile | accredited body + program |
| Profile acceptance | **NOT RUN** | signed per-profile verdict | requirements/board |
| Safety case (P-SAFETY) | concept (ARC-012..015) | assessment + qualification | Safety board/assessor |
| Security case (P-SECURITY) | concept | assessment (CR-007/016) | Security board |
| Standards | identified/aligned (ARC-029/030) | conformance test report | accredited lab |

Acceptance case template: obligation → applicable criteria → retained evidence reference →
verdict → signer → date. Populate only with executed, revision-bound evidence; a completed
independent verdict (L5) and the physical campaign (L6) are prerequisites.

## 6. Boundaries — explicitly NOT claimed

- No physical measurement is asserted for any requirement; `trace.csv` stays `NOT RUN`.
- No conformance above C0, no certification, no profile acceptance.
- A green host/sim checklist is not `PASS_SCOPED`; only the `p01_gate.py` verdict on retained
  native evidence is.
- Owner acceptance (review-record §11) is a direction to execute, not the execution itself.

## 7. Sequence to reach L6/L7

1. Export CI native evidence into the `build/p01*` layout (§2); run `p01_gate.py --require-full`.
2. Execute the protocol HIL campaign (§3) on hardware with named independent peers.
3. Measure runtime timing/footprint (§4) against CR-002 config identities.
4. Complete L5 independent verdict ([independence-declaration](../architecture/5.0.0/review/independence-declaration.md)).
5. Boards dispose CR-001..017; accredited body issues profile acceptance/conformance (§5).
6. Record executed, revision-bound evidence per requirement through the approved trace process.

Until steps 1–6 produce retained evidence, L6 and L7 remain **NOT RUN** and conformance
remains **C0**.
