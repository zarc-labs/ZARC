# Physical CAN/CAN FD reference bench capability selection

Decision: ZONE-CAN-BENCH-CANDIDATE/1, 2026-12-13. Review basis:
`415ef8f60feef38eecb8beb762256af509bb9036`. This is the acquisition
specification and evidence matrix requested by #833, not a hardware purchase,
electrical sign-off, selected vendor, physical result or approved deployment.
All equipment is NOT ADMITTED and all LAB results remain NOT RUN.

## Scope and baseline configuration

Reuse the [master BOM](master-bom.csv), [configuration matrix](configuration-matrix.csv)
and [verification scenarios](verification-scenarios.csv), respectively Git blobs
`85fa6c7a1810d376859b1f58b50ef5b18b2b76e3`,
`5039ae52278ab563ecdd31ab0b0da6f1923dafb5` and
`9d2c107d26c6a4067905898ed09db4c04d71f45e`. ZONE requires four physical
controllers plus independent peers across admitted configurations. LAB1 is
the DD-009 single-MCU timing/resource bench, not a substitute for ZONE.

Select an isolated, stationary, current-limited low-voltage benign signal
bench, no vehicle, traction system, road use or real safety actuator. Start
with one selected target controller with CAN FD capable transceiver, one
independently implemented active peer and a separate passive observation path.
The BOM's two USB CAN/CAN FD interfaces are reserved for these peer/observer
roles; neither is counted as a target controller. Require distinct device
and source identities, and separate observer clock/calibration evidence.
Two independently addressable channels are necessary for the two observation
roles, not two copies of a host software loopback. A shared multi-channel USB
device has common host, clock and power dependencies and is not by itself
an independent fault or measurement domain.

Two sequential configurations on the same admitted bench are proposed:
classical CAN (nominal 500 kbit/s candidate), and ISO CAN FD (nominal
500 kbit/s, data 2 Mbit/s candidate). These rates are planning allocations
selected for comparability, not approved timing requirements. Before physical
use, verify actual controller/transceiver, clock, sample point, cable and
instrument capabilities and obtain approval of the exact bit timing, load,
period/deadline, frame set and uncertainty budget. Do not mix incompatible
classical-only peers with FD traffic. Select a benign static signal contract
and synthetic values only; independent physical CAN and FD fixtures can run
sequentially. Expand to the four-controller ZONE topology only after the
single-target link fixtures, independent failure-domain and power design
are admitted. LIN is a separate physical controller/responder campaign (#883)
with its own electrical supply and schedule; no CAN adapter implies LIN
support.

## Requirement and equipment trace

Exact acceptance basis: [controlled requirements](../../requirements/5.0.0/requirements.csv),
Git blob `ca1cb795f040ca570d81c2a241ca0770ec75cb7a`. All six rows remain
DRAFT / NOT RUN. The following trace scopes the equipment selection only.

| Obligation | Required selected capability and fixture | Retained evidence / exit condition |
| --- | --- | --- |
| ZARC-ADOPT-011 | One independently implemented physical peer and separate passive observer for each admitted conventional CAN and ISO FD configuration; independent frame oracle, state and loss/recovery reporting, nominal and allocated peak loads | Capture admitted frame sizes and flags, observed load, error/state events, loss and owner-approved recovery; unavailable until recovery; failed/missing evidence remains HOLD |
| ZARC-ADOPT-012 | Independent LIN controller/responder, separate schedule, compatible low-voltage supply and LIN transceiver; optional combined CAN/LIN hardware only after role and Linux-path review | #883 owns schedule, frame, timeout, sleep/wake and unsupported-role refusal. Separate actual capture required; NOT RUN |
| ZARC-ADOPT-022 | Standalone target without host, independent CAN/FD/LIN fixtures and at least four actual controllers for hybrid/zonal configuration; no two-channel adapter substitutes for four controllers | Per-placement identities, typed behavior, wiring, allocation, failure domains and results. Separate distributed/domain/zonal/central/real-time-island dispositions; unclaimed placement OPEN |
| ZARC-ADOPT-045 | Reproducible reference-kit BOM, harnesses, transceivers, protection and instrument access; selected signal catalogue across EDGE/ZONE | Independent reproduction of at least 50 configured representative contracts; distinguish physically exercised from simulated channels and record each claimed interface's fixture, footprint and effort |
| ZARC-CON-030 | Independent observation clock with calibrated uncertainty, agreed nominal and deadline boundaries, complete loss accounting, matched configuration | Observe nominal, boundary and missed-period cases against approved transmit/receive deadlines; stale quality must not become current |
| ZARC-CON-031 | Independent golden oracle for selected packed signal mapping, real CAN/FD peer and captured data; pin frame identity, size and selected encoding | Check declared frame ID/length, layout, signedness, scaling, invalid and boundary encodings, multiplexer only if allocated. Refuse incompatible mappings. CON-030 owns timing. |

## Capability-based acquisition and acceptance matrix

Classification: REQUIRED for the initial CAN/FD bench; OPTIONAL if equivalent
evidence and separate admission are available; FUTURE or separate qualification
for additional allocations. No line represents an order or confirmed offer.

| Capability | Class | Candidate acceptance / hold rule |
| --- | --- | --- |
| Two distinct physical CAN FD capable interface devices | REQUIRED | Verify exact serial/model, firmware, USB identities, Linux driver, independently implemented active peer and separate capture path. Both support selected classical and ISO FD profiles. A common device cannot satisfy independent clock/failure domains alone. |
| Target controller and compatible transceiver | REQUIRED | Exact board/BSP, controller instance, transceiver revision, voltage levels and allowed frame sizes/bit rates reviewed; target performs its own allocated application behavior. |
| Frame and state observation | REQUIRED | Capture conventional and selected FD frame lengths, declared flags and state/error/loss indication; compare every expected event against raw capture and independent oracle. Missing capture or overflow is HOLD, never implied success. |
| Timing and capture integrity | REQUIRED | Independent instrument with traceable calibration and applicable uncertainty; record raw timestamps, source clock, epoch, resolution, drift, USB/host timestamp origin, quantization and acquisition loss. No deadline or timing PASS based only on manufacturer resolution or software reception timestamp. |
| Cable, connectors, end termination, reference/isolated grounds | REQUIRED | Review exact connector and termination design against admitted hardware, harness length and rate. Approve both bus ends, actual measured unpowered termination and ground/isolation arrangement; avoid duplicate internal/external termination and unintended power feeds. Retain wiring revision, electrical review and measured check. No unapproved modifications. |
| Low-voltage current-limited supplies, protection/disconnect and insulated accessible fixtures | REQUIRED | Independent owner approves voltage/current and power-domain plan, safe connection/disconnection and instrument rating before operation; no real vehicle attachment. |
| Linux SocketCAN tooling and retained raw evidence | REQUIRED | Pin supported Linux kernel/driver, userspace tool and version, frame ABI and capture schema; record build/configuration identities and tool license. No mandatory proprietary API. Independently validate driver capabilities and raw-to-normalized conversion. |
| Separate oscilloscope or calibrated external timestamp recorder | REQUIRED where timing is claimed | Same reference event observed by target and independent instrument, pre-agreed uncertainty bound and complete capture. Retain calibration ID/date/method, clock mapping, raw export, loss counters; a missing instrument leaves CON-030 timing OPEN. Reuse #878/#831 method. |
| Extra independent interfaces or multi-channel capture | OPTIONAL | Useful for simultaneous separate buses after approval, only where distinct domains and timestamp comparison are verified. No new required channel merely from a vendor datasheet. |
| Combined CAN/FD and LIN interface | OPTIONAL / separate LIN admission | Linux LIN driver/API and controller/responder capability must be separately reviewed under #883/#882; it cannot replace independent LIN evidence by name. |
| Vendor GUI/SDK, proprietary stimulation features | OPTIONAL | Open baseline first; only exact lawful, no-personal-cost tool and permitted export terms under #882/#812. No vendor application required to demonstrate the selected benign workload. |
| Four-controller ZONE topology, more buses, other protocols | FUTURE expansion of selected portfolio | Preserve the existing four physical controller obligation, approved independent failure domains and complete representative signal scope under #831/#832; no premature topology qualification. |

For a nominal/boundary or allocated peak case, record the approved target,
peer, firmware, exact configuration, expected frame population, actual captured
frames, expected and actual typed observations, duration, clock/uncertainty,
loss and state disposition. Loss/recovery cases require an approved benign
reversible bench procedure, not live vehicle operation or fault injection
against other equipment. Stop on electrical, capture or admission uncertainty.
Actual timing limits and loads are approved before execution and not adjusted
after observing results. Apply a conservative uncertainty decision; ambiguous
overlap is HOLD. The [G1 physical evidence design](../../design/engineering-services/g1-physical-campaign.md)
provides the separate calibrated acquisition principle; no reuse of a virtual
capture as physical proof.

## Candidate equipment comparison (public specifications, not admission)

Public manufacturer pages reviewed 2026-12-13; no supplier contact, availability,
delivery, accessory price or funding is confirmed. These specifications
describe candidate capability only; exact board/firmware and independent
measurements are required before admission.

| Candidate | Published capability | Fit / unresolved decision |
| --- | --- | --- |
| [PEAK PCAN-USB FD](https://www.peak-system.com/products/hardware/external-pc-interfaces/pcan-usb-fd/) IPEH-004022 (USB-A) or IPEH-004023 (USB-C) | One classical/FD CAN interface, ISO FD support; published nominal up to 1 Mbit/s, data up to 12 Mbit/s, 1 microsecond timestamp resolution, isolation and selectable termination. [PEAK Linux mainline information](https://www.peak-system.com/fileadmin/media/linux/can-implementation.php) names peak_usb; some hardware revisions need a newer kernel per [Linux driver information](https://www.peak-system.com/fileadmin/media/linux/index.htm). | Candidate for either role; require two distinct devices or another independent observer. Verify actual ISO-mode and Linux-driver capabilities, calibration, connector and termination. Do not assume the published timestamp resolution is timing accuracy. |
| [Kvaser Leaf v3](https://kvaser.com/product/leaf-v3/) EAN 73-30130-01424-4 | Single CAN/FD channel, D-Sub, published support up to 8 Mbit/s data rate, galvanic isolation, 50 microsecond timestamp resolution; manufacturer [Linux driver information](https://kvaser.com/linux-drivers-and-sdk/) identifies SocketCAN support for Leaf devices. | Candidate for an independent peer or observer; two devices or distinct equivalent capture required. Verify actual exact model/driver, ISO FD capability, timestamp uncertainty versus selected deadline; not sufficient alone for stricter timing. |
| [PEAK PCAN-USB Pro FD](https://www.peak-system.com/products/hardware/external-pc-interfaces/pcan-usb-pro-fd/) IPEH-004061 | Two CAN FD and two LIN channels with appropriate adapters, published 1 microsecond timestamp resolution and separately isolated CAN channels. | Optional simultaneous-bus path, not two independent instruments or four target controllers. LIN needs separate exact Linux interface, supply, schedule and licensing qualification; accessories and clock independence remain open. |

Use [Linux SocketCAN](https://docs.kernel.org/networking/can.html) as the
vendor-neutral host API, with separately pinned [can-utils](https://github.com/linux-can/can-utils)
for approved local observation and optional [cantools](https://github.com/cantools/cantools)
as an independent selected signal oracle. Do not assume any driver exposes
all manufacturer capabilities. Select exact versions and per-file/tool
licensing/redistribution terms under #882/#812 before inclusion; vendor
CANlib, PCAN-Basic or PLIN APIs are not required for the baseline.

## Procurement and execution boundaries

The capability selection retains the two interface devices and the existing
BOM cable/transceiver/measurement groups; it does not change planning
quantities or claim secured supply. Reconcile delivered accessories, loan or
donation conditions, calibration availability, shipping, taxes, rework,
independent access and all-in externally funded or confirmed zero-cost
arrangements under #832/#834/#831. No order, personal expenditure, equipment
modification, account activation, physical work or external correspondence
authorized by this selection. All candidates remain NOT ADMITTED.

Issue #833 is a configuration and equipment-selection work product. The
required physical and independent results remain tracked in #831, #832,
#883, #878 and #849; software licensing in #882/#812. No LAB result, product
acceptance, controlled requirement approval or conformance claim changes.
