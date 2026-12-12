# ARC-014 - Simulation, virtual execution and twin boundary

Status: draft. View: VIEW-015.

## 1. Purpose and naming

The active SRS does not use the term "digital twin". This architecture introduces a twin exchange boundary (INT-017) as an architectural construct to serve named obligations: versioned vehicle signal mapping (ZARC-ADOPT-019), telemetry provenance to vehicle visualization (ZARC-ADOPT-046), fleet telemetry (ZARC-HOST-014) and rollout progress (ZARC-HOST-015). No requirement is claimed to be fulfilled merely because a twin exists. If the term is used in a product, it must map onto these obligations and carry their evidence.

## 2. Virtual execution as a first-class provider

Virtual execution is a provider behind a stable contract, not a parallel product:

- The runtime supports virtual device providers with native application-facing contracts (ZARC-PL-023).
- Simulated data is marked at the boundary; consumers can distinguish simulated from physical origin.
- A selected virtual execution provider can be replaced without rewriting the common logical scenario (ZARC-ENG-011).
- Each provider declares fidelity, timing semantics, device coverage and observable limits (ZARC-ENG-010).

## 3. Determinism and time

Deterministic scenario execution requires controlled time, recorded seed, event replay and explicit model limitations (ZARC-ADOPT-047). Responsibility for advancing logical time and synchronising co-simulation participants is specified independently of participants' internal solvers (ZARC-ENG-013). A run that cannot reproduce its seed and time model does not produce a valid determinism claim.

## 4. Fidelity and correlation

Simulation claims state model limits and required physical correlation (ZARC-VER-005). Virtual-to-physical comparison tolerances and conditions are predefined per claimed correlated behaviour (ZARC-ENG-012). FMI or equivalent co-simulation interfaces expose versioned inputs, outputs, time-step behaviour and model limits (ZARC-VER-014). Fidelity is a declared property with evidence, not an assumption.

## 5. SIL/HIL orchestration

SIL and HIL are orchestrated from versioned logical stimuli with target-specific fixture definitions, calibration and exact target identity (ZARC-ADOPT-052). Fixture control runs through INT-010. The same logical scenario can run on admitted virtual and physical environments while exposing fidelity limits (ZARC-OUT-007). Results carry the environment class so they cannot be silently compared across classes.

## 6. Twin exchange boundary

INT-017 defines what leaves the controller toward a twin or visualization consumer: identified signals with units, quality, provenance, epoch and validity. The boundary enforces:

- Stable identifiers via VSS mapping with declared schema evolution (ZARC-ADOPT-019).
- Provenance attached to telemetry (ZARC-ADOPT-046).
- Approved data only, with freshness and bounded buffering (ZARC-HOST-014).
- No reverse authority: twin inputs do not act on physical resources; any inbound command uses the normal contract, authority and policy gates.
- The AI data loop reuses INT-017 for outbound data and evaluation; an approved model returns through CMP-023 and CMP-022, not through the twin channel (VIEW-024).

## 7. What simulation cannot prove

- Simulation cannot substitute for physical validation of timing on silicon.
- Correlation tolerances do not generalise beyond the conditions they were defined for.
- A simulated pass is labelled simulated; evidence reuse requires an explicit contract and recipient decision (ZARC-EVD-002).

## 8. Open items

- Twin data schema and retention policy: product decision (RISK-005).
- FMI version and tooling qualification for safety-related use: assessment required (ZARC-ADOPT-033).
- Correlation campaign design for each claimed behaviour: product verification plan.

## 9. Candidate freeze-level virtual-first invariants

Renode is the candidate primary native reference simulator; QEMU and SIL Kit are independently selectable providers, not runtime dependencies of portable application logic. Physical target admission is separate. Virtual platform configuration includes board/SoC revision, firmware digest, processor and memory map, peripherals, model versions, logical connections and signal direction, units, initial conditions, fault model and explicit unmodelled behavior. A software-defined connection does not establish electrical equivalence. The native firmware identity must be recorded; a different firmware or target is a separate configuration with declared equivalence limits.

INT-010 owns scenario and fixture control; INT-016 owns provider capabilities and execution; INT-017 owns outbound observation. A candidate provider declares supported operations, model fidelity, time domain, reset/epoch behavior, input/output schemas, capacity, failure behavior and permitted environment. Unsupported or unavailable operations fail explicitly. No simulated test result confers authority over real hardware. A selected co-simulation has exactly one declared logical time authority per run: participants accept bounded grants, complete a declared step before acknowledging, expose clock/reset/epoch and unavailable state, and exchange ordered, timestamped boundary data according to a declared synchronization contract. An ambiguous or failed grant invalidates the run's affected timing evidence. Do not equate time-only grants with synchronized data exchange. Record seed, event order and configuration; distinguish logical replay from timing correlation.

INT-017 is read-only at the visualization boundary. Identity, units, measured versus commanded state, provenance, source clock, epoch, freshness, quality, validity and bounded buffering must remain explicit. A stale or disconnected view must not present a live state. Any inbound authority uses normal typed contracts, policy and ownership. SSE is a candidate laboratory binding, not a mandatory product protocol. VSS mappings are versioned, with private bench signals distinct from standard catalog claims. A physical acceptance criterion stays pending until the specified physical experiment; virtual coverage may advance independently.

## 10. CR-015 owner direction

The [co-simulation direction](../../governance/cr-015-cosimulation-direction.json) records the approved FMI 3.0 preferred candidate and admitted FMI 2.0 compatibility route. The existing analytic FMI and SSP fixtures are bounded candidates. Exact specification editions, provider features, isolation, tolerances and safety-related tool confidence must be allocated and reviewed for each selected configuration. The virtual-first approach does not waive physical evidence. CR-015 remains open.
