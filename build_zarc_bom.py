import csv, urllib.parse, pathlib, textwrap
src = pathlib.Path("zarc_master_bom.csv")
with src.open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
out = pathlib.Path("ZARC_Alibaba_Sourcing_BOM.csv")
brief = pathlib.Path("ZARC_Alibaba_RFQ_Brief.md")
rules = [
("STM32H743 Nucleo-144", "P0 - initial bench", "1", "NUCLEO-H743ZI / NUCLEO-H743ZI2 development board; genuine ST board; exact model/revision, MCU marking, ST-LINK/debug, pinout, Zephyr board-support identity, package photos and datasheet required. Quote original board only; list alternatives separately."),
("Linux workstation or SBC", "P0 - existing host preferred", "0 (use existing PC)", "No purchase requested for the existing workstation. Optional quote only for an SBC after OS, RAM, storage, ports and sustained build needs are confirmed; state exact model and Linux image."),
("UART companion/test controller", "P0 - initial bench", "1", "Independent low-voltage test controller with documented 3.3 V UART logic, separate clock, firmware upload method and pinout. Include cable and datasheet; no 5 V logic unless level shifting is documented."),
("Debug probes/programmers", "P0 - initial bench", "1", "Supported SWD/JTAG debugger for the exact target board, correct target voltage, cable/pinout and software support. Do not duplicate an included onboard debugger unless needed."),
("UART adapters", "P0 - initial bench", "1", "USB-to-UART adapter with selectable/known 3.3 V logic, TX/RX/GND pinout, driver support for Linux and ESD protection; isolate only if specified by electrical review."),
("Temperature, light, humidity and proximity sensors", "P1 - benign I/O expansion", "4 total (one per type)", "Low-voltage sensor modules with documented supply/input range, 3.3 V compatible interface, exact sensor IC, datasheet, accuracy/range and calibration status. Quote each type separately."),
("Rotary encoders, potentiometers and Hall sensors", "P1 - benign I/O expansion", "3 total (one per type)", "Low-voltage inputs with exact device, range, output type, pinout and 3.3 V compatibility. Quote encoder, potentiometer and Hall sensor separately."),
("Buttons and switches", "P1 - benign I/O expansion", "4", "Momentary low-voltage switches/buttons with documented contact rating, connector/pinout and debounce suitability; no mains-rated assembly."),
("IMU modules", "P1 - benign I/O expansion", "1", "Documented 3-axis or 6-axis IMU module, exact sensor IC, I2C/SPI interface, voltage levels, range, accuracy and calibration data."),
("Voltage and current sensing modules", "P1 - measurement fixture", "1", "Low-voltage sensing module only; exact measurement range, isolation, accuracy, bandwidth, shunt value and calibration evidence must be stated. No vehicle or high-voltage connection."),
("Low-voltage LEDs and indicator modules", "P0 - initial bench", "4", "Current-limited LED/indicator modules suitable for 3.3 V logic or documented interface; include current and pinout. No unprotected loads."),
("Low-voltage fans", "P1 - guarded benign output", "1", "Small low-voltage fan with exact voltage/current, guarded blades, connector and tach/feedback output if available; quote driver separately."),
("Small servo / guarded motor fixtures", "P3 - later reviewed scope", "1", "Quote only for evaluation: low-voltage guarded fixture, exact supply/current/stall limits, travel/force limits and emergency stop compatibility. No automotive actuator or unguarded high-energy motor."),
("Protected low-power driver boards", "P1 - guarded benign output", "1", "Low-voltage driver board for small benign indicator/fan loads; specify protections, current/voltage limits, thermal limits, control input and feedback. Do not include an actuator."),
("Smart high-side switch boards", "P3 - later electrical review", "1", "Quote only with exact IC, operating range, current/thermal limits, protection behavior, isolation and datasheet. No connection to a vehicle or safety actuator; electrical designer approval required."),
("Local display/central screen", "P1 - HMI demonstration", "1", "Low-voltage display with documented interface, resolution, brightness, Linux/driver support and exact model. Display is advisory only; no control authority."),
("Current-limited lab supplies", "P0 - initial bench", "1", "Bench supply with adjustable current limit, over-current/over-voltage protections, low-voltage output appropriate to target after design review, output readback, safety documentation and calibration status. Supplier must state ranges; no 48 V/traction-battery scope."),
("Certified low-voltage supplies and converters", "P1 - reviewed expansion", "1", "Low-voltage isolated supply/converter; exact input/output, rated current, ripple, isolation, protection, efficiency and EU conformity documents. Ratings must match an approved load analysis."),
("Branch protection/disconnect hardware", "P1 - reviewed expansion", "1 set", "Quote modular disconnect and branch-protection components only; provide ratings, curves, coordination data and mounting dimensions. Do not select fuse ratings; electrical review required."),
("Enclosed protected distribution panel", "P3 - later electrical review", "1", "Quote enclosure/panel fabrication only after electrical drawings and loads are approved. Provide material, dimensions, ingress rating and safety documentation; no assembled live wiring without approved design."),
("Logic analyser at least 8 channels / 24 MHz", "P0 - initial measurement", "1", "At least 8 digital channels and 24 MHz sampling; state sustained capture duration, memory/streaming limit, software, file format, timestamp source/uncertainty and calibration status. Cheap headline rate alone is not acceptance."),
("Long-duration independent timestamp recorder", "P1 - timing evidence", "1", "Independent recorder for continuous 24-hour capture, externally timestamped edges, declared clock source/uncertainty, loss detection, buffer capacity, export format and calibration. Quote evidence of sustained operation."),
("Oscilloscope and compatible probes", "P2 - expanded measurement", "1", "Scope with exact analog bandwidth/sample rate/memory depth and probe specifications; provide calibration certificate and software. Final bandwidth depends on approved signal plan."),
("Calibrated multimeters", "P0 - initial measurement", "1", "Digital multimeter with exact accuracy/ranges and current calibration certificate/traceability; include leads and safety category appropriate to low-voltage bench."),
("Power analyser / electronic load", "P2 - expanded measurement", "1 each", "Quote analyser and programmable load separately; give measurement ranges, accuracy, bandwidth, protections, software/API and current calibration. Ranges remain subject to load analysis."),
("Signal generator", "P0 - initial measurement", "1", "Low-voltage signal generator with documented waveform, amplitude/offset limits, frequency, output impedance and calibration status; no power-stage output."),
("Programmable HIL fixture and lab access", "P3 - service quote only", "1 set", "Not a commodity purchase. Quote service capability, fixture calibration, available channels, test environment, hourly/day rate and independent measurement scope separately."),
("Network timestamp / compliance lab access", "P3 - service quote only", "1 set", "Not a commodity purchase. State lab accreditation/scope, supported selected Ethernet PHY/profile, calibrated test equipment, deliverables and cost basis."),
("Mounting frame, enclosure, standoffs, strain relief", "P1 - reviewed mechanical fixture", "1 set", "Quote modular low-voltage bench frame and enclosure with dimensions/material, mounting pattern, ventilation, guarding and strain relief. Final layout follows approved wiring/electrical design."),
("Labelled harnesses, connectors, ESD supplies, transport case", "P1 - reviewed mechanical fixture", "1 set", "Quote labelled low-voltage harnesses/connectors, ESD mat/wrist strap and transport case separately. Need drawings, connector part numbers, wire gauge/material and revision before fabrication."),
("BSPs/SDKs, schematic, errata, lifecycle and tool access", "P0 - documentation request", "1 per selected board", "Request official board revision, schematics, pinout, BSP/SDK versions, errata, licence/redistribution terms, lifecycle/EOL notice and support route. These are not interchangeable with board hardware."),
("Independent AUTOSAR Classic benchmark access", "P3 - partner/service request", "1 access arrangement", "Not an Alibaba hardware item. Request lawful access and licence terms only; no redistribution or implementation claim."),
("Independent supplier, recipient, reviewer and lab support", "P3 - partner/service request", "per agreed scope", "Not an Alibaba hardware item. Request capabilities, independence, scope, deliverables, conflicts, availability and rate separately.")
]
rule_by_name={r[0]:r[1:] for r in rules}
fields=["bom_id","stage","group","item","repository_planning_qty","initial_pilot_quote_qty","candidate_configurations","minimum_quote_specification","Alibaba_search_terms","Alibaba_search_url","supplier_exact_manufacturer_sku_revision","unit_price_USD","MOQ","lead_time_days","shipping_cost_to_Ulm_EUR","VAT_import_terms","EU_conformity_evidence","datasheet_url","actual_stock_photos","warranty_return_terms","supplier_listing_url","status","sourcing_notes"]
def query_for(item):
    q=item
    low=item.lower()
    if "board" in low or "controller" in low or "mcu" in low: q += " development board"
    if "can" in low: q += " CAN FD development interface"
    if "lin" in low: q += " LIN development interface"
    if "ethernet" in low: q += " Ethernet development kit"
    if "sensor" in low or "imu" in low: q += " 3.3V development module"
    if "logic analyser" in low: q = "8 channel 24 MHz logic analyzer sustained capture"
    if "multimeter" in low: q = "calibrated digital multimeter certificate"
    return q
enriched=[]
for i,row in enumerate(rows,1):
    item=row["item"]
    match=rule_by_name.get(item)
    if match:
        stage,pilot_qty,spec=match
    else:
        stage="P2/P3 - scope confirmation required"
        pilot_qty="quote only; no order"
        spec=("Provide exact manufacturer, full SKU and revision, datasheet, interface/pinout, supply and signal limits, "
              "supported OS/driver, lifecycle/EOL status, licence terms, EU conformity evidence where applicable, MOQ, "
              "lead time, warranty and actual-stock photos. Alternatives must be separately itemized; no silent substitutions.")
    terms=query_for(item)
    url="https://www.alibaba.com/trade/search?SearchText="+urllib.parse.quote(terms,safe="")
    notes=("Quote gathering only. Repository marks candidate NOT ADMITTED; no purchase, hardware admission or vehicle use is approved. "
           "Keep any unverified rating or compatibility explicitly flagged.")
    if "service quote" in stage or "partner/service" in stage or "documentation request" in stage:
        url=""
        notes="Non-commodity: request documentation/service information, not a hardware order."
    enriched.append({"bom_id":f"ZB-{i:03d}","stage":stage,"group":row["group"],"item":item,
      "repository_planning_qty":row["planning_qty"],"initial_pilot_quote_qty":pilot_qty,
      "candidate_configurations":row["candidate_configurations"],"minimum_quote_specification":spec,
      "Alibaba_search_terms":terms,"Alibaba_search_url":url,"supplier_exact_manufacturer_sku_revision":"",
      "unit_price_USD":"","MOQ":"","lead_time_days":"","shipping_cost_to_Ulm_EUR":"","VAT_import_terms":"",
      "EU_conformity_evidence":"","datasheet_url":"","actual_stock_photos":"","warranty_return_terms":"",
      "supplier_listing_url":"","status":"NOT ADMITTED - quote only","sourcing_notes":notes})
with out.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields,quoting=csv.QUOTE_MINIMAL); w.writeheader(); w.writerows(enriched)
brief.write_text(textwrap.dedent("""\
# ZARC prototype - Alibaba sourcing / RFQ brief

**Purpose:** request comparable supplier quotations and candidate datasheets for a low-voltage engineering demonstrator. This is a sourcing inquiry only. It is not a purchase order, approved design, safety qualification, or permission to build or connect hardware.

## Prototype scope

The repository's planning baseline defines a staged portfolio: an initial single-MCU LAB1 bench; benign sensor/output expansion; a four-controller CAN/CAN-FD/LIN reference; then separately reviewed host, automotive Ethernet and HIL options. Its 49 BOM rows are capability-level planning groups, and all are marked **NOT ADMITTED**. Quantities are quote-planning values, not released purchasing quantities.

- **P0:** low-voltage single-MCU bench and evidence tools.
- **P1:** benign sensors, indicators, enclosure and sustained measurement.
- **P2:** four-node communications and general bench instrumentation.
- **P3:** advanced network/power/HIL and service options; quote separately, subject to engineering review.

Use the attached CSV to quote every line that you can supply. Keep P0/P1 separate from P2/P3. Where exact specs are open, identify the gap and propose a candidate with its datasheet; do not silently substitute.

## Message to supplier

Hello,

We are evaluating components for a small embedded software development and demonstration laboratory in Ulm, Germany. Please provide a **quotation only** for the attached BOM.

For each line, please return:
1. Exact manufacturer, full SKU/part number, board revision and country of origin.
2. Datasheet, schematic/pinout, driver/OS support and actual-stock photos showing labels/markings.
3. Unit price and extended price at the listed pilot quantity, plus MOQ and price breaks for 1, 4 and 10 units where possible.
4. Lead time, shipping cost to Ulm, Germany, quote currency, Incoterms, and a separate statement of VAT/import charges.
5. EU conformity documentation where applicable, warranty, return terms, lifecycle/EOL information, and whether you are an authorized distributor or can document product provenance.
6. Any substitutions, exclusions, or assumptions as a separate list.

Please do not ship samples or create an order. We are collecting comparable quotes and technical documents only. No unapproved substitutions or additional charges are authorized.

Thank you.

## Safety and scope limits

- No road vehicle, vehicle harness, traction battery, 48 V system, mains load, live safety actuator, or production ECU is in this prototype scope.
- For early work use benign low-voltage inputs and current-limited indicator outputs. Motor/servo and high-side-switch rows are later-stage quote-only candidates requiring approved electrical design, guarding and independent review.
- Do not select fuse, wire, power-supply or current ratings without an approved load analysis and electrical design.
- Cheap logic-analyser headline rates are not enough: suppliers must state sustained capture capacity, clock/timestamp uncertainty, data-loss detection, calibration and export format. A 24-hour timing result requires independent capture and is not inferred from a product listing.
- Development boards must be checked against exact Zephyr board support, board revision, pinout, errata and licence before selection. Listings that use unrealistically low or ambiguous pricing require SKU/provenance confirmation.

## Quote comparison

Compare exact SKU and revision, verified interface/electrical limits, documentation, provenance, MOQ, unit price, shipping, taxes, warranty, lead time and lifecycle. Treat alternatives as separate lines. Do not calculate a final project budget until the exact configuration, quantities, import costs and support/licensing scope are resolved.

## Source and limitations

Planning source: ZARC docs/research/physical-reference-portfolio/master-bom.csv, README.md, and docs/design/local-engineering/DD-009-embedded-prototype.md on main as of 2026-12-08. The repository explicitly states that no board, instrument, electrical design, experiment or procurement is approved. This RFQ brief does not change those decisions.
"""),encoding="utf-8")
print(f"created {out} rows={len(enriched)}; {brief}")

