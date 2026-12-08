import csv, pathlib
p=pathlib.Path("ZARC_Alibaba_Sourcing_BOM.csv")
with p.open(encoding="utf-8-sig", newline="") as f:
    rows=list(csv.DictReader(f))
fixes={
"Second-vendor automotive MCU board MR-CANHUBK3 family":("P2 - four-node cross-vendor expansion","1","Exact NXP MR-CANHUBK3 SKU and board revision; original evaluation board; MCU identity, schematic, debugger, CAN/CAN-FD interface count, transceiver population, power domains, pinout, exact Zephyr support release and errata. Quote separately from all alternatives."),
"Resource-constrained MCU Pico family":("P2 - constrained-node comparison","1","Exact Raspberry Pi Pico-family board and MCU SKU/revision, onboard debug/USB details, GPIO voltage, memory, supported Zephyr board target and release, pinout and official datasheet. No clone or substitute without separate line."),
"Heterogeneous SoC i.MX8MP EVK candidate":("P3 - optional host/heterogeneous compute","1","Exact NXP i.MX8M Plus EVK model/revision; CPU and memory configuration, boot media, Linux BSP identity, debug access, schematics, errata and Zephyr/native-core support status. Quote as optional; no accelerator/isolation claim."),
"Automotive gateway/zone reference hardware":("P3 - later vendor reference scope","1 evaluation set","Named manufacturer and exact reference platform/SKU/revision; supported CAN/CAN-FD/LIN/Ethernet channels, power and wake domains, schematic, BSP, lifecycle and legal evaluation access. No generic automotive-use claim."),
"Independent benign legacy network peer":("P2 - independent network peer","1","Separate implementation from the ZARC DUT; exact development board and interface, CAN/CAN-FD or LIN capability to be quoted separately, documented driver/API and independent clock. Benign lab peer only."),
"USB CAN/CAN FD analyser/interface":("P2 - CAN-FD lab interface","1","USB CAN/CAN-FD interface for Linux with exact supported data/arbitration bitrates, channel count, galvanic isolation status, termination control, timestamp resolution/uncertainty, SocketCAN/API and tested driver. No vehicle connection."),
"CAN FD transceiver modules":("P2 - CAN-FD lab interface","4","Exact CAN-FD transceiver IC and module revision, logic-side voltage/VIO, supported data rate, standby/wake behavior, protection limits, pinout and datasheet. Quote each module separately; no network voltage assumption."),
"CAN harness/termination kit":("P2 - CAN-FD lab interface","1 set","Bench CAN harness set with cable type/length, connector pinout and removable/configurable termination components. Provide drawing and materials; no fixed bus topology or vehicle harness."),
"LIN controller/responder interface":("P3 - LIN lab expansion","1 master + 1 responder","Separate LIN master and responder interfaces; exact controller/PHY, supported protocol revision and baud rates, Linux tool/API, pinout, protection and required cables. Quote master and responder separately."),
"LIN transceivers":("P3 - LIN lab expansion","2","Exact LIN transceiver IC/module, supply range, logic levels, protocol compatibility, sleep/wake and protection details; datasheet and pinout. Use only after electrical review."),
"Managed standard Ethernet switch":("P2 - host lab network","1","Managed L2 Ethernet switch, 5-8 copper ports, 10/100/1000BASE-T, VLAN and port-mirroring support, management interface, power adapter and EU conformity documents. Standard Ethernet only; not automotive single-pair evidence."),
"Automotive Ethernet switch evaluation kit":("P3 - automotive Ethernet evaluation","1","Exact switch/PHY evaluation kit and supported port types, link speeds, PHY revision, software, compatible link partners, cables, datasheets and test-access method. Quote separately by profile; not a qualified vehicle network."),
"100BASE-T1 media conversion kit":("P3 - automotive Ethernet evaluation","2 adapters / 1 link","Two compatible 100BASE-T1-to-standard-Ethernet media converters or a documented evaluation pair; exact PHY, master/slave configuration, cable, link partner, management/diagnostic access and compliance claims."),
"1000BASE-T1 interface kit":("P3 - automotive Ethernet evaluation","1 pair","Exact 1000BASE-T1 PHY/interface and compatible link partner, cable, master/slave setup, diagnostic access, supported host drivers and datasheets. Optional scope; quote separately."),
"10BASE-T1S evaluation set":("P3 - automotive Ethernet evaluation","1 set","10BASE-T1S evaluation pair/set with exact PHY, multidrop/PLCA support, node count, cable, configuration software, link partner and datasheets. Optional; no automotive qualification claim."),
"SENT/PSI5 evaluation fixtures":("P3 - optional sensor protocol fixtures","1 SENT + 1 PSI5","Quote SENT and PSI5 fixtures separately; exact protocol revision, signal/electrical levels, simulator or receiver role, test software and capture/export capability. No vehicle sensor connection."),
}
for row in rows:
    item=row["item"]
    if item in fixes:
        stage,qty,spec=fixes[item]
        row["stage"]=stage
        row["initial_pilot_quote_qty"]=qty
        row["minimum_quote_specification"]=spec
with p.open("w",encoding="utf-8-sig",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
print("enriched",len(fixes),"component specifications")

