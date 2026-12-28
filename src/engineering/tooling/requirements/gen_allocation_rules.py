# SPDX-License-Identifier: Apache-2.0
"""Candidate allocation rule generator; controlled records are read-only."""
import argparse
import csv
from pathlib import Path

H = ["Rule_ID","Priority","Family","Any_Keyword","Capability_ID","Subsystem","Component_ID","Interfaces","ADRs","Disposition","Note"]
R = []

def rule(family, keywords, cap, sub, comp, ints, adr, disp, note, prio=50):
    R.append([f"R-{len(R)+1:03d}", prio, family, keywords, cap, sub, comp, ints, adr, disp, note])

# --- H0/H1/R3/D governance and exchange ---
rule("ZARC-R3", "read-only workspace", "CAP-02","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Local read-only adapter path (H0).",90)
rule("ZARC-R3", "manifest of independently selectable profiles", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Profile manifest publication.",90)
rule("ZARC-R3", "removal and exit path", "CAP-02","SYS-ENG","CMP-025","INT-021","ADR-0015","COMPONENT","Exit path preserved through exchange package.",90)
rule("ZARC-R3", "first-use path", "CAP-02","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Independent first-use path.",90)
rule("ZARC-R3", "GV", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Baseline and change control process.",80)
rule("ZARC-R3", "CO", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Contract/specification publication.",80)
rule("ZARC-R3", "CH", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Change history and migration.",80)
rule("ZARC-R3", "SU", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","PROCESS","Supplier substitution evidence.",80)
rule("ZARC-R3", "EC", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Cost/benefit outcome measured by programme.",80)
rule("ZARC-R3", "VE", "CAP-10","SYS-EVD","CMP-013","INT-009","ADR-0008","COMPONENT","Execution states preserved in evidence.",80)
rule("ZARC-R3", "", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Default R3 governance allocation.",10)

rule("ZARC-GOV", "long-term-support", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Release and support policy publication.",80)
rule("ZARC-GOV", "", "CAP-19","PROGRAMME","CMP-028","-","ADR-0016","PROCESS","Neutral governance process.",10)

rule("ZARC-PRF", "", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Profile catalog publication.",10)

rule("ZARC-EVD", "conformance kit", "CAP-22","SYS-VER","CMP-027","INT-022","ADR-0019","COMPONENT","Executable conformance kit.",80)
rule("ZARC-EVD", "evidence pack", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Profile evidence pack.",80)
rule("ZARC-EVD", "", "CAP-10","SYS-EVD","CMP-013","INT-008;INT-009","ADR-0008","COMPONENT","Evidence reuse contract.",10)

rule("ZARC-DX", "reference ports", "CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Reference ports per silicon family.",80)
rule("ZARC-DX", "", "CAP-20","SYS-SPEC","CMP-024","INT-020","ADR-0015","COMPONENT","SDK and developer experience.",10)

# --- Portfolio outcomes ---
rule("ZARC-OUT", "move between admitted execution targets", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Placement-independent application via manifest.",85)
rule("ZARC-OUT", "communication and service peers", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Semantic preservation across peers.",85)
rule("ZARC-OUT", "engineering record", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Exchangeable engineering record.",85)
rule("ZARC-OUT", "virtual and physical environments", "CAP-15","SYS-SIM","CMP-020","INT-010;INT-016","ADR-0009","COMPONENT","Scenario equivalence with exposed model limits.",85)
rule("ZARC-OUT", "reuse of engineering evidence", "CAP-10","SYS-EVD","CMP-013","INT-009","ADR-0008","COMPONENT","Evidence reuse without weakening validity.",85)
rule("ZARC-OUT", "reconstruct the relevant history", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Reproduction from authorized observations.",85)
rule("ZARC-OUT", "safety, security, privacy and assurance", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Allocated assurance boundaries.",85)
rule("ZARC-OUT", "integrate and replace admitted components", "CAP-04","SYS-CON","CMP-001","INT-001","ADR-0003","COMPONENT","Component replacement behind contracts.",85)
rule("ZARC-OUT", "AI capabilities", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","Bounded AI outcome.",85)
rule("ZARC-OUT", "admission, evolution and stakeholder coverage", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Transparent admission and coverage.",85)
rule("ZARC-OUT", "", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Portfolio outcome owned by programme.",10)

# --- Engineering exchange ---
rule("ZARC-ENG", "simulat", "CAP-15","SYS-SIM","CMP-020","INT-010;INT-016","ADR-0009","COMPONENT","Virtual provider, co-simulation and fidelity.",90)
rule("ZARC-ENG", "test-bench", "CAP-15","SYS-SIM","CMP-020","INT-010;INT-016","ADR-0009","COMPONENT","Standard test-bench interface.",90)
rule("ZARC-ENG", "AI-assisted", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI tool data/authority boundary.",90)
rule("ZARC-ENG", "AI-generated", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI cannot grant acceptance.",90)
rule("ZARC-ENG", "relocation", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","Runtime relocation admission.",90)
rule("ZARC-ENG", "zonal", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Distributed function-chain budgets.",90)
rule("ZARC-ENG", "distributed function chain", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","End-to-end response/freshness budget.",90)
rule("ZARC-ENG", "safety analysis", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety analysis contribution.",90)
rule("ZARC-ENG", "stakeholder evidence register", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Evidence register and technology watch.",85)
rule("ZARC-ENG", "applicable technology, standards", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Change assessment before baseline change.",85)
rule("ZARC-ENG", "diagnostic and maintenance", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Service workflow measurement.",85)
rule("ZARC-ENG", "attribut", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Economics attribution outcome.",85)
rule("ZARC-ENG", "resource and energy costs", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Incremental cost disclosure.",85)
rule("ZARC-ENG", "component placement", "CAP-08","SYS-PL","CMP-008","INT-006","ADR-0006","COMPONENT","Rejection reasons in resolved configuration.",85)
rule("ZARC-ENG", "conformance fixtures", "CAP-22","SYS-VER","CMP-027","INT-022","ADR-0019","COMPONENT","Positive/negative fixtures and verdict rules.",85)
rule("ZARC-ENG", "endorsement and product qualification", "CAP-22","SYS-VER","CMP-027","INT-022","ADR-0019","COMPONENT","Separate conformance from endorsement.",85)
rule("ZARC-ENG", "access boundaries", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Organisation-level access control.",85)
rule("ZARC-ENG", "package", "CAP-02","SYS-ENG","CMP-025","INT-021","ADR-0015","COMPONENT","Exchange/reproduction package.",70)
rule("ZARC-ENG", "", "CAP-02","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Engineering adapter and fact import.",10)

# --- Verification and evidence ---
rule("ZARC-VER", "bidirectional", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Trace and design linkage.",90)
rule("ZARC-VER", "impact assessment", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Change-triggered impact assessment.",90)
rule("ZARC-VER", "accountable reviewer", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Review independence record.",90)
rule("ZARC-VER", "applicability from approved", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Manifest-derived applicability.",90)
rule("ZARC-VER", "simulation", "CAP-15","SYS-SIM","CMP-020","INT-016","ADR-0009","COMPONENT","Simulation limits and correlation.",90)
rule("ZARC-VER", "FMI", "CAP-15","SYS-SIM","CMP-020","INT-016","ADR-0009","COMPONENT","Co-simulation interface.",90)
rule("ZARC-VER", "competitive benchmarks", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Comparable benchmark claims.",90)
rule("ZARC-VER", "AI-generated", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI/human evidence controls.",85)
rule("ZARC-VER", "evidence package", "CAP-10","SYS-EVD","CMP-013","INT-008;INT-009","ADR-0008","COMPONENT","Verifiable release evidence package.",85)
rule("ZARC-VER", "provenance", "CAP-10","SYS-EVD","CMP-013","INT-008;INT-009","ADR-0008","COMPONENT","Provenance verification.",85)
rule("ZARC-VER", "test report", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Raw observation capture.",85)
rule("ZARC-VER", "coverage", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Coverage review at allocated level.",85)
rule("ZARC-VER", "static analysis", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Coding standard and diagnostics review.",85)
rule("ZARC-VER", "CI", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","CI configuration verification.",85)
rule("ZARC-VER", "reject acceptance", "CAP-10","SYS-EVD","CMP-013","INT-009","ADR-0008","COMPONENT","Missing evidence blocks acceptance.",85)
rule("ZARC-VER", "positive, negative and boundary", "CAP-22","SYS-VER","CMP-014","INT-010","ADR-0009","COMPONENT","Case coverage per requirement.",85)
rule("ZARC-VER", "toolchain", "CAP-20","SYS-SPEC","CMP-024","INT-020","ADR-0015","COMPONENT","Pinned toolchain and inputs.",80)
rule("ZARC-VER", "", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Evidence capture default.",10)

# --- Contracts ---
rule("ZARC-CON", "ISO-TP", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","ISO-TP diagnostic profile.",90)
rule("ZARC-CON", "DoIP", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","DoIP diagnostic binding.",90)
rule("ZARC-CON", "SOVD", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","SOVD engineering records.",90)
rule("ZARC-CON", "diagnostic", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Diagnostic exchange.",90)
rule("ZARC-CON", "SOME/IP", "CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","SOME/IP binding.",90)
rule("ZARC-CON", "UART", "CAP-04","SYS-CON","CMP-002","INT-003","ADR-0003","COMPONENT","UART companion link semantics.",85)
rule("ZARC-CON", "transport", "CAP-09","SYS-NET","CMP-009","INT-003;INT-004","ADR-0007","COMPONENT","Transport provider behaviour.",85)
rule("ZARC-CON", "signal", "CAP-09","SYS-NET","CMP-009","INT-003;INT-004","ADR-0007","COMPONENT","Signal mapping and polling.",85)
rule("ZARC-CON", "frame", "CAP-09","SYS-NET","CMP-009","INT-003;INT-004","ADR-0007","COMPONENT","Frame/signal codec.",85)
rule("ZARC-CON", "", "CAP-04","SYS-CON","CMP-002","INT-003;INT-004","ADR-0003","COMPONENT","Typed contract runtime.",10)

# --- Services ---
rule("ZARC-SVC", "diagnostic", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Diagnostic event and session services.",90)
rule("ZARC-SVC", "network-management", "CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Network management provider.",90)
rule("ZARC-SVC", "power-domain", "CAP-07","SYS-SYS","CMP-006","INT-027","ADR-0005","COMPONENT","Power-domain sequencing ownership.",90)
rule("ZARC-SVC", "power-loss", "CAP-07","SYS-SYS","CMP-006","INT-027","ADR-0005","COMPONENT","Power-loss bounded shutdown authority.",90)
rule("ZARC-SVC", "calibration", "CAP-08","SYS-PL","CMP-008","INT-006","ADR-0006","COMPONENT","Calibration record admission.",85)
rule("ZARC-SVC", "", "CAP-05","SYS-SVC","CMP-003","INT-002","ADR-0004","COMPONENT","Lifecycle management.",10)

# --- Real-time ---
rule("ZARC-RT", "headroom", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Resource headroom measurement.",85)
rule("ZARC-RT", "queue occupancy", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Queue occupancy measurement.",85)
rule("ZARC-RT", "profiling", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Optional profiling with measured overhead.",85)
rule("ZARC-RT", "measure", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Timing measurement.",85)
rule("ZARC-RT", "budget", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Resource budget enforcement.",85)
rule("ZARC-RT", "interference", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Interference analysis.",85)
rule("ZARC-RT", "supervision", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Deadline and liveness supervision.",85)
rule("ZARC-RT", "watchdog", "CAP-06","SYS-RT","CMP-005","INT-007","ADR-0002","COMPONENT","Watchdog service policy.",85)
rule("ZARC-RT", "", "CAP-06","SYS-RT","CMP-004","INT-028","ADR-0002","COMPONENT","Scheduler, contexts and budgets.",10)

# --- System ownership ---
rule("ZARC-SYS", "descriptor", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Placement-independent descriptor.",85)
rule("ZARC-SYS", "engineering graph", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Machine-readable engineering graph.",85)
rule("ZARC-SYS", "zonal deployment", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Machine-readable zonal deployment.",85)
rule("ZARC-SYS", "capability maturity", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Capability and dependency catalog.",85)
rule("ZARC-SYS", "arbitration", "CAP-07","SYS-SYS","CMP-006","INT-027","ADR-0005","COMPONENT","Arbitration and precedence.",85)
rule("ZARC-SYS", "owner", "CAP-07","SYS-SYS","CMP-006","INT-027","ADR-0005","COMPONENT","Single resource ownership.",85)
rule("ZARC-SYS", "", "CAP-07","SYS-SYS","CMP-006","INT-027","ADR-0005","COMPONENT","Resource authority default.",10)

# --- Platform manifest ---
rule("ZARC-PL", "maturity", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Capability maturity records.",85)
rule("ZARC-PL", "manifest", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Composition manifest.",85)
rule("ZARC-PL", "identity", "CAP-08","SYS-PL","CMP-007","INT-005","ADR-0006","COMPONENT","Artifact identity binding.",85)
rule("ZARC-PL", "", "CAP-08","SYS-PL","CMP-008","INT-006","ADR-0006","COMPONENT","Admission and conflict validation.",10)

# --- Network ---
rule("ZARC-NET", "protection", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Network protection and key lifecycle.",90)
rule("ZARC-NET", "CAN", "CAP-09","SYS-NET","CMP-010","INT-025","ADR-0007","COMPONENT","CAN/CAN FD/FlexRay binding.",85)
rule("ZARC-NET", "FlexRay", "CAP-09","SYS-NET","CMP-010","INT-025","ADR-0007","COMPONENT","FlexRay binding.",85)
rule("ZARC-NET", "Ethernet", "CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Ethernet binding.",85)
rule("ZARC-NET", "zonal", "CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Zonal traffic classes.",85)
rule("ZARC-NET", "", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","IPC/link transport default.",10)

# --- Host ---
rule("ZARC-HOST", "VHAL", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","VHAL mapping.",90)
rule("ZARC-HOST", "AOSP", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","AOSP branch compatibility.",90)
rule("ZARC-HOST", "", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","Host broker/guest integration.",10)

# --- Assurance ---
rule("ZARC-ASR", "cyber", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Cybersecurity allocation.",90)
rule("ZARC-ASR", "security", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Security lifecycle.",90)
rule("ZARC-ASR", "credential", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Identity and credentials.",90)
rule("ZARC-ASR", "crypto", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Crypto provider migration.",90)
rule("ZARC-ASR", "access", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Access classification.",90)
rule("ZARC-ASR", "vulnerability", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Vulnerability handling.",90)
rule("ZARC-ASR", "debug", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Debug lifecycle resolution.",90)
rule("ZARC-ASR", "privacy", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Data disposition.",90)
rule("ZARC-ASR", "verified-boot", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Verified boot trust chain.",90)
rule("ZARC-ASR", "update", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Update admission and recovery.",90)
rule("ZARC-ASR", "activation", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Activation compatibility.",90)
rule("ZARC-ASR", "rollback", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Anti-rollback policy.",90)
rule("ZARC-ASR", "state-schema", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","State-schema compatibility.",90)
rule("ZARC-ASR", "deployment-unit", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Deployment-unit identity.",90)
rule("ZARC-ASR", "silicon diagnostic", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Silicon diagnostics.",90)
rule("ZARC-ASR", "PMIC", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","External monitor status.",90)
rule("ZARC-ASR", "freedom from interference", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Freedom from interference.",90)
rule("ZARC-ASR", "reset, startup", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Lifecycle safety analysis.",90)
rule("ZARC-ASR", "software inventory", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Software inventory binding.",85)
rule("ZARC-ASR", "supported configurations", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Release scope statement.",85)
rule("ZARC-ASR", "safety", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety allocation.",80)
rule("ZARC-ASR", "", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Assurance default.",10)

# --- Adoption profiles ---
rule("ZARC-ADOPT", "virtual ECU", "CAP-15","SYS-SIM","CMP-020","INT-016","ADR-0009","COMPONENT","Deterministic vECU execution.",95)
rule("ZARC-ADOPT", "SIL/HIL", "CAP-15","SYS-SIM","CMP-020","INT-010;INT-016","ADR-0009","COMPONENT","SIL/HIL orchestration.",95)
rule("ZARC-ADOPT", "simulation", "CAP-15","SYS-SIM","CMP-020","INT-016","ADR-0009","COMPONENT","Simulation provider.",95)
rule("ZARC-ADOPT", "AI", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI model and boundary requirements.",92)
rule("ZARC-ADOPT", "model", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","Model identity and evaluation.",92)
rule("ZARC-ADOPT", "SOVD", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","SOVD mapping.",90)
rule("ZARC-ADOPT", "diagnostic", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Diagnostic service catalog.",90)
rule("ZARC-ADOPT", "VSS", "CAP-15","SYS-SIM","CMP-021","INT-017","ADR-0009","COMPONENT","VSS mapping.",90)
rule("ZARC-ADOPT", "visualization", "CAP-15","SYS-SIM","CMP-021","INT-017","ADR-0009","COMPONENT","Visualization telemetry.",90)
rule("ZARC-ADOPT", "telemetry", "CAP-15","SYS-SIM","CMP-021","INT-017","ADR-0009","COMPONENT","Telemetry provenance.",90)
rule("ZARC-ADOPT", "ISO/SAE 21434", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Cybersecurity lifecycle.",90)
rule("ZARC-ADOPT", "R155", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Regulated security evidence.",90)
rule("ZARC-ADOPT", "vulnerability", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Incident response.",90)
rule("ZARC-ADOPT", "privacy", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Data protection policy.",90)
rule("ZARC-ADOPT", "ISO 26262", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety work products.",90)
rule("ZARC-ADOPT", "safety", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety package.",90)
rule("ZARC-ADOPT", "update", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Update coordination.",90)
rule("ZARC-ADOPT", "upgrade", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","API compatibility and upgrade.",90)
rule("ZARC-ADOPT", "calibration", "CAP-08","SYS-PL","CMP-008","INT-006","ADR-0006","COMPONENT","Calibration admission.",88)
rule("ZARC-ADOPT", "errata", "CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Silicon/board lifecycle tracking.",88)
rule("ZARC-ADOPT", "factory", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Factory and service records.",87)
rule("ZARC-ADOPT", "end-of-line", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","End-of-line verification.",87)
rule("ZARC-ADOPT", "maintenance", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Maintenance transitions.",87)
rule("ZARC-ADOPT", "repair", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Repair access boundaries.",87)
rule("ZARC-ADOPT", "AUTOSAR", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Interop with AUTOSAR/OEM gateways.",80)
rule("ZARC-ADOPT", "J1939", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","J1939/ISOBUS gateway.",80)
rule("ZARC-ADOPT", "S-CORE", "CAP-09","SYS-NET","CMP-011","INT-026","ADR-0007","COMPONENT","Eclipse S-CORE boundary.",80)
rule("ZARC-ADOPT", "camera", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","Perception data placement.",80)
rule("ZARC-ADOPT", "SDK", "CAP-20","SYS-SPEC","CMP-024","INT-020","ADR-0015","COMPONENT","Pinned SDK.",85)
rule("ZARC-ADOPT", "checklist", "CAP-20","SYS-SPEC","CMP-024","INT-020","ADR-0015","COMPONENT","Supplier integration templates.",85)
rule("ZARC-ADOPT", "documentation", "CAP-20","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Glossary and documentation.",85)
rule("ZARC-ADOPT", "translation", "CAP-20","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Terminology translation.",85)
rule("ZARC-ADOPT", "trace", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Trace and evidence gap publication.",85)
rule("ZARC-ADOPT", "SPICE", "CAP-21","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Automotive SPICE work products.",85)
rule("ZARC-ADOPT", "dependency changes", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Dependency review.",85)
rule("ZARC-ADOPT", "governance", "CAP-01","SYS-GOV","CMP-028","-","ADR-0016","PROCESS","Governance and support matrix.",85)
rule("ZARC-ADOPT", "support matrix", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Generated support matrix.",85)
rule("ZARC-ADOPT", "pilot", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Pilot measurement outcome.",85)
rule("ZARC-ADOPT", "adoption", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Adoption outcome.",85)
rule("ZARC-ADOPT", "cost", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Cost evidence outcome.",85)
rule("ZARC-ADOPT", "effort", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Effort evidence outcome.",85)
rule("ZARC-ADOPT", "market", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Market claim outcome.",85)
rule("ZARC-ADOPT", "readiness", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Readiness review outcome.",85)
rule("ZARC-ADOPT", "", "CAP-23","SYS-PLATFORM","CMP-030","INT-028","ADR-0020","COMPONENT","Reference platform portfolio.",10)

# --- Technology ---
rule("ZARC-TEC", "alternatives", "CAP-19","PROGRAMME","-","-","ADR-0001","PROCESS","Alternatives-before-ownership.",90)
rule("ZARC-TEC", "portable domain logic", "CAP-04","SYS-CON","CMP-002","INT-003","ADR-0003","COMPONENT","RTOS/vendor independence.",90)
rule("ZARC-TEC", "west", "CAP-20","SYS-SPEC","CMP-024","INT-020","ADR-0015","COMPONENT","Pinned SDK workflow.",90)
rule("ZARC-TEC", "execution provider", "CAP-14","SYS-HOST","CMP-019","INT-015","ADR-0013","COMPONENT","External provider admission.",90)
rule("ZARC-TEC", "sample consumer", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Data quality and age admission.",90)
rule("ZARC-TEC", "sample stream", "CAP-10","SYS-EVD","CMP-012","INT-008","ADR-0008","COMPONENT","Ordering and epochs.",90)
rule("ZARC-TEC", "update recovery", "CAP-13","SYS-UPD","CMP-017","INT-013","ADR-0012","COMPONENT","Approved recovery paths.",90)
rule("ZARC-TEC", "online learning", "CAP-16","SYS-AI","CMP-023","INT-019","ADR-0014","COMPONENT","Disable unapproved learning.",90)
rule("ZARC-TEC", "repair", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Repair/data-access allocation.",90)
rule("ZARC-TEC", "cost", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Economics measurement.",85)
rule("ZARC-TEC", "effort", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Porting/economics measurement.",85)
rule("ZARC-TEC", "pilot", "CAP-17","PROGRAMME","-","-","ADR-0001","OUTCOME","Pilot measurement.",85)
rule("ZARC-TEC", "", "CAP-19","PROGRAMME","CMP-028","-","ADR-0016","PROCESS","Technology assessment default.",10)

# --- Standards ---
rule("ZARC-STD", "exchange envelope", "CAP-10","SYS-EVD","CMP-013","INT-008;INT-009","ADR-0008","COMPONENT","Portable evidence envelope.",90)
rule("ZARC-STD", "evidence", "CAP-10","SYS-EVD","CMP-013","INT-008","ADR-0008","COMPONENT","Evidence package rules.",90)
rule("ZARC-STD", "conformance", "CAP-22","SYS-VER","CMP-027","INT-022","ADR-0019","COMPONENT","Conformance scheme.",90)
rule("ZARC-STD", "diagnostic or vehicle-data", "CAP-13","SYS-UPD","CMP-018","INT-014","ADR-0012","COMPONENT","Diagnostic/data binding.",90)
rule("ZARC-STD", "network or host binding", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Binding scope declaration.",90)
rule("ZARC-STD", "safety or AI", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Assessment boundaries.",90)
rule("ZARC-STD", "", "CAP-19","PROGRAMME","CMP-028","-","ADR-0016","PROCESS","Standards and recognition process.",10)

# --- Supply chain ---
rule("ZARC-SUP", "licensing", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Licence boundaries.",90)
rule("ZARC-SUP", "open-source license", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","COMPONENT","Open-source core availability.",90)
rule("ZARC-SUP", "migration tooling", "CAP-02","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Migration tooling.",90)
rule("ZARC-SUP", "", "CAP-18","SYS-GOV","CMP-029","INT-024","ADR-0017","PROCESS","Supplier obligations default.",10)

# --- Single-family defaults ---
rule("ZARC-PRF", "", "CAP-03","SYS-SPEC","CMP-026","INT-023","ADR-0018","DOCUMENT","Profile catalog.",10)
rule("ZARC-SAF", "", "CAP-11","SYS-SAF","CMP-015","INT-011","ADR-0010","COMPONENT","Safety obligations.",10)
rule("ZARC-SEC", "", "CAP-12","SYS-SEC","CMP-016","INT-012","ADR-0011","COMPONENT","Security obligations.",10)
rule("ZARC-ADP", "", "CAP-16","SYS-AI","CMP-022","INT-018","ADR-0014","COMPONENT","AI advisory boundary.",10)
rule("ZARC-INT", "import and export", "CAP-02","SYS-ENG","CMP-024","INT-020","ADR-0015","COMPONENT","Interoperability import/export.",85)
rule("ZARC-INT", "", "CAP-09","SYS-NET","CMP-009","INT-003","ADR-0007","COMPONENT","Interoperability bindings.",10)

def main():
    parser = argparse.ArgumentParser(description="Generate candidate allocation rules without modifying controlled records.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="new candidate CSV path")
    mode.add_argument("--check", action="store_true", help="compare generated rows with current controlled CSV")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    controlled = root / "docs/architecture/traceability/allocation-rules.csv"
    if args.check:
        # Three exit statuses, not two: 1 answers "the register diverges, go read it row by
        # row", 2 answers "nothing was compared". An unguarded open() let a missing register
        # raise FileNotFoundError and die with Python's default 1 -- the same status a real
        # divergence returns -- so a reader could not tell an absent record from a red
        # reconciliation, and a wrapper branching on 0-vs-non-zero never could at all.
        if not controlled.is_file():
            parser.exit(2, f"Cannot measure: the controlled allocation register is absent at "
                           f"{controlled.as_posix()}; no comparison was made.\n")
        try:
            with controlled.open(encoding="utf-8", newline="") as stream:
                actual = list(csv.reader(stream))
        except (OSError, UnicodeError, csv.Error) as error:
            parser.exit(2, f"Cannot measure: the controlled allocation register at "
                           f"{controlled.as_posix()} could not be read: {error}\n")
        expected = [H] + [[str(value) for value in row] for row in R]
        if actual != expected:
            parser.exit(1, "Candidate rules differ from the controlled allocation register: "
                           "review the register row by row, never rewrite it from here.\n")
    else:
        output = args.output.resolve()
        if output.is_relative_to(root / "docs"):
            parser.error("candidate output must not be under controlled documentation")
        try:
            with output.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(H)
                writer.writerows(R)
        except FileExistsError:
            # Operator error, not a finding: the refusal mode is "x" precisely so no existing
            # file can be overwritten, and a traceback here reported status 1 beside a real one.
            parser.exit(2, f"Cannot write: the candidate output already exists at "
                           f"{output.as_posix()}; nothing was overwritten.\n")
        except OSError as error:
            parser.exit(2, f"Cannot write: {output.as_posix()} is not writable: {error}\n")
    print("Candidate allocation rules:", len(R))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
