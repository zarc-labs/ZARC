import csv

P = "docs/architecture/5.0.0/traceability/allocation-rules.csv"
with open(P, encoding="utf-8") as _f:
    rows = list(csv.DictReader(_f))

def find(pred):
    return [r for r in rows if pred(r)]

# 1. Split R3 generic keyword rows into exact sub-family rows.
for kw, fam in [("GV","ZARC-R3-GV"),("CO","ZARC-R3-CO"),("CH","ZARC-R3-CH"),
                ("SU","ZARC-R3-SU"),("EC","ZARC-R3-EC"),("VE","ZARC-R3-VE")]:
    for r in find(lambda r: r["Family"]=="ZARC-R3" and r["Any_Keyword"]==kw):
        r["Family"]=fam

# 2. Remove over-broad ADOPT AI keyword rows (profile rules replace them).
rows = [r for r in rows if not (r["Family"]=="ZARC-ADOPT" and r["Any_Keyword"] in {"AI","model"})]

# 3. Raise specificity of selected ADOPT keyword rules.
raise_to_96 = {"VSS","visualization","telemetry","SOVD","diagnostic","calibration","errata",
               "camera","SDK","checklist","documentation","translation"}
for r in rows:
    if r["Family"]=="ZARC-ADOPT" and r["Any_Keyword"] in raise_to_96:
        r["Priority"]="96"

# 4. Add "link" to the CON transport rule.
for r in rows:
    if r["Family"]=="ZARC-CON" and r["Any_Keyword"]=="transport":
        r["Any_Keyword"]="transport;link;line capacity"

next_id = 301
def add(family, kw, cap, sub, comp, ints, adr, disp, note, prio):
    global next_id
    rows.append({"Rule_ID":f"R-{next_id:03d}","Priority":str(prio),"Family":family,
                 "Any_Keyword":kw,"Capability_ID":cap,"Subsystem":sub,"Component_ID":comp,
                 "Interfaces":ints,"ADRs":adr,"Disposition":disp,"Note":note})
    next_id += 1

# 5. Profile-based ADOPT allocation.
add("ZARC-ADOPT","profile:P-AI","CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI profile model boundary.",99)
add("ZARC-ADOPT","profile:P-VIRTUAL","CAP-15","SYS-SIM","CMP-020","INT-010;INT-016","ADR-0009","COMPONENT","Virtual profile execution.",99)
add("ZARC-ADOPT","profile:P-SAFETY","CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety profile obligations.",98)
add("ZARC-ADOPT","profile:P-SECURITY","CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Security profile obligations.",98)
add("ZARC-ADOPT","profile:P-UPDATE","CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Update profile obligations.",98)
add("ZARC-ADOPT","profile:P-HPC","CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","HPC profile obligations.",98)
add("ZARC-ADOPT","profile:P-TOOLING","CAP-20","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Tooling profile obligations.",98)
add("ZARC-ADOPT","profile:P-INTEROP / P-DIAG","CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Diagnostic interoperability profile.",97)
add("ZARC-ADOPT","profile:Programme/Governance","CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Governance programme obligation.",97)
add("ZARC-ADOPT","profile:Programme/Adoption","CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Adoption outcome.",97)
add("ZARC-ADOPT","profile:Programme/Economics","CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Economics outcome.",97)
add("ZARC-ADOPT","profile:Programme/Supplier","CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","PROCESS","Supplier obligation.",96)
add("ZARC-ADOPT","profile:Programme/Manufacturing","CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Manufacturing/service lifecycle default.",86)
add("ZARC-ADOPT","profile:P-INTEROP","CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Interoperability profile default.",95)
add("ZARC-ADOPT","profile:P-PLATFORM","CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Platform profile default.",95)
add("ZARC-ADOPT","profile:P-ZONAL","CAP-23","SYS-PLATFORM","CMP-030","INT-026;INT-028","ADR-0020","COMPONENT","Zonal profile default.",95)
add("ZARC-ADOPT","profile:P-INDUSTRIAL","CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Industrial profile default.",95)

# 6. Additional ADOPT binding keywords.
add("ZARC-ADOPT","time-sensitive","CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","TSN traffic rules.",96)
add("ZARC-ADOPT","CAN/CAN FD","CAP-09","SYS-NET","CMP-010","INT-025","ADR-0007","COMPONENT","CAN physical profile.",96)
add("ZARC-ADOPT","LIN ","CAP-09","SYS-NET","CMP-010","INT-025","ADR-0007","COMPONENT","LIN binding profile.",96)
add("ZARC-ADOPT","Ethernet","CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Ethernet PHY profile.",96)
add("ZARC-ADOPT","10BASE-T1S","CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","10BASE-T1S profile.",96)
add("ZARC-ADOPT","camera","CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","Perception data placement.",96)
add("ZARC-ADOPT","time together with uncertainty","CAP-06","SYS-RT","CMP-004","INT-028","ADR-0002","COMPONENT","Time quality and sync loss.",96)

# 7. Explicit requirement overrides.
add("ZARC-ASR-004","","CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Approved intents only.",99)
add("ZARC-ASR-006","","CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Update admission.",99)
add("ZARC-ASR-007","","CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Update recovery validation.",99)
add("ZARC-ASR-008","","CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Release scope and limitation statement.",99)
add("ZARC-ASR-009","","CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Lifecycle safety analysis.",99)
add("ZARC-ASR-019","","CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Software inventory association.",99)
add("ZARC-ASR-030","","CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","State-schema compatibility.",99)
add("ZARC-ENG-004","","CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Before/after configuration identity.",99)
add("ZARC-ENG-005","","CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Evidence validity boundaries.",99)
add("ZARC-ENG-007","","CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Unknown applicability unresolved.",99)
add("ZARC-ENG-009","","CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Source evidence vs acceptance.",99)
add("ZARC-ENG-022","","CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Dependency end-of-support disposition.",99)
add("ZARC-ENG-025","","CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Multistage component identity.",99)
add("ZARC-ENG-033","","CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Activation acceptance distinct from install.",99)
add("ZARC-ENG-034","","CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Capability disclosure by protocol profile.",99)
add("ZARC-SYS-001","","CAP-07","SYS-SYS","CMP-004","INT-028","ADR-0002","COMPONENT","Autonomous behavior without host.",99)
add("ZARC-SYS-003","","CAP-04","SYS-CON","CMP-002","INT-003","ADR-0003","COMPONENT","Typed intent instead of hardware access.",99)
add("ZARC-SYS-006","","CAP-08","SYS-PL","CMP-008","INT-006","ADR-0006","COMPONENT","Readiness blocked by failed admission.",99)
add("ZARC-SYS-010","","CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Core/profile dependency catalog.",99)
add("ZARC-SYS-012","","CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Relocatable component placement.",99)
add("ZARC-SYS-017","","CAP-04","SYS-CON","CMP-002","INT-003","ADR-0003","COMPONENT","Typed application ports.",99)
add("ZARC-PL-002","","CAP-04","SYS-CON","CMP-002","INT-003","ADR-0003","COMPONENT","Vendor-header independence.",99)
add("ZARC-PL-006","","CAP-23","SYS-PLATFORM","CMP-030","INT-025;INT-026","ADR-0020","COMPONENT","Common application on MCU targets.",99)
add("ZARC-PL-011","","CAP-04","SYS-CON","CMP-001","INT-001","ADR-0003","COMPONENT","API/ABI compatibility rules.",99)
add("ZARC-PL-014","","CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Lockstep/split-lock configuration.",99)
add("ZARC-PL-018","","CAP-04","SYS-CON","CMP-001","INT-001","ADR-0003","COMPONENT","Accelerator provider contracts.",99)
add("ZARC-PL-023","","CAP-15","SYS-SIM","CMP-020","INT-016","ADR-0009","COMPONENT","Virtual device contracts.",99)
add("ZARC-VER-024","","CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Documentation/visualization from graph.",99)
add("ZARC-STD-008","","CAP-19","PROGRAMME","CMP-028","-","ADR-0016","PROCESS","Recognition submission package.",99)
add("ZARC-STD-012","","CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Normative/non-normative separation.",99)
add("ZARC-STD-064","","CAP-19","PROGRAMME","CMP-028","-","ADR-0016","PROCESS","Sourced recognition claims.",99)
add("ZARC-SUP-014","","CAP-02","SYS-ENG","CMP-025","INT-021","ADR-0015","COMPONENT","Stable identifiers across exchange versions.",99)
add("ZARC-ADOPT-014","","CAP-06","SYS-RT","CMP-004","INT-028","ADR-0002","COMPONENT","Synchronized time with uncertainty.",99)
add("ZARC-ADOPT-015","","CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","TSN bandwidth and scheduling.",99)

with open(P, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["Rule_ID","Priority","Family","Any_Keyword","Capability_ID",
        "Subsystem","Component_ID","Interfaces","ADRs","Disposition","Note"], lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print("rules", len(rows))
