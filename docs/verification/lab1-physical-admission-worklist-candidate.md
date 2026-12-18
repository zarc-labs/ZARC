# Issue #831 — physical verification entry and exit worklist


Commit pin: 912b51a52f15af24af5e540eade91772566d59c6
Basis 04ec85ad769e0db5b091e3397ef7d46f772483c7, controlled requirements.csv blob ca1cb795f040ca570d81c2a241ca0770ec75cb7a, master BOM blob 85fa6c7a1810d376859b1f58b50ef5b18b2b76e3, scenario inventory blob 9d2c107d26c6a4067905898ed09db4c04d71f45e. Reuse existing DD-009, physical-hil-conformance-campaign.md and engineering.platform.physical_campaign.assessment (blob 79841a431707d878a9e5b6ca05f2b86bae702993); no parallel acceptance mechanism. First scope proposal is G1-C-LAB stationary benign indicator/logic fixture, later separately admitted physical EDGE and ZONE. No road vehicle or live safety actuator.

| Gate | Required evidence before execution | Status |
|---|---|---|
| G0 | selected controlled requirement/verification IDs, approved workload/period/deadline, exact configuration and decision authority | OPEN |
| G1 | reviewed schematic/electrical limits, independent protected domains, board/firmware/toolchain digests, lawful equipment, externally covered all-in costs | HOLD |
| G2 | independent instrument identity, calibration, clock uncertainty, full capture capacity, safe stop, independent operator/oracle | HOLD |
| G3 | approved plan digest from external authority; complete raw traces and missing/loss flags, exact revision and placement | NOT RUN |
| G4 | existing assessment, independent review of actual physical origin/calibration, discrepancies and separately signed scoped verdict | NOT RUN |

Controlled anchors (draft, NOT RUN): RT-010 independently timestamp each release/completion for 24h on approved G1 workload, zero misses of approved deadline (initially 10ms), uncertainty, maximum and separate response-time analysis; period must be approved independently, 10ms period implies 8,640,000 pairs. RT-011 classify every offered request from first receiver ingress start bit to declared acknowledgement boundary, including refusal/loss/duplicate/reorder, allocated 100ms companion deadline including uncertainty. RT-012 flash and RAM each >=20% headroom including reserved/stack/pool allocations and full-window high-water evidence. RT-013 every nominal queue strictly <80% usable capacity, separate saturation. VER-009 reproducible conditions/time source/uncertainty/sample scope; no WCET claim.

ADOPT-011 physical CAN/CAN FD admitted independent peer, frame sizes, nominal/peak load, lost-link and approved recovery; ADOPT-012 independent LIN admitted roles/schedule/frame/timeout/sleep/wake; ADOPT-022 autonomous standalone and at least four physical hybrid/zonal controllers with approved failure domains plus distinct placement records. Do not equate any virtual or hosted ARM64 result to these. Existing comparator validates supplied data/plan identity, not actual physical origin or signature. Retain all failed/unavailable tests. All physical execution, instruments, hardware access, funding, independent decisions and acceptance NOT RUN/HOLD. No procurement or target operation.
