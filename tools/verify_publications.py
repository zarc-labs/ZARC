"""Check PDF requirement/clauses text against the active controlled register."""
# SPDX-License-Identifier: MIT
import csv
from pathlib import Path
import re
import subprocess
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
REQ = ROOT / "docs/requirements/5.0.0"
REQ_ID = r"ZARC-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-[0-9]+"


def compact(value):
    # PDF layout inserts whitespace at line and page breaks. Retain all other
    # characters (including punctuation, numeric bounds, and hyphens).
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).replace("\u00ad", ""))


def pdf_record_errors(text, requirements, clauses):
    # Strip only repeated document page furniture, never requirement content.
    lines = [line for line in text.splitlines()
             if not re.fullmatch(r"\s*ZARC 5\.0\.0 \| Software Requirements Specification\s*", line)
             and not re.fullmatch(r"\s*(?:Pre-freeze review|Terminology revision[^|]*|Requirements revision[^|]*)\s*\|\s*Page \d+\s*", line, re.I)]
    text = "\n".join(lines)
    headings = list(re.finditer(r"^\s*(" + REQ_ID + r")\s*\nAllocation ", text, re.M))
    errors = []
    actual_ids = [m.group(1) for m in headings]
    expected_ids = [row["ID"] for row in requirements]
    if actual_ids != expected_ids:
        errors.append("PDF requirement heading inventory/order differs from controlled register")
    for pos, heading in enumerate(headings):
        rid = heading.group(1)
        row = next((r for r in requirements if r["ID"] == rid), None)
        if row is None:
            continue
        stop = headings[pos + 1].start() if pos + 1 < len(headings) else len(text)
        record = text[heading.start():stop]
        # Only declared document section boundaries are outside the record.
        if pos + 1 < len(headings):
            record = re.sub(
                r"\n[ \t]*6\.[2-7][ \t]+(?:Independent supplier handoff|Independent supplier exchange|Stable specification|Embedded reference|Selected deployment profiles|Portfolio outcomes|Formal recognition)[ \t]*\s*\Z",
                "", record)
        else:
            boundary = re.search(r"^7\. Definitions and authority[ \t]*$", record, re.M)
            if boundary:
                record = record[:boundary.start()]
        fields = [rid, "Allocation", row["Scope"], "·", row["Gate"], "·", row["Owner"],
                  "·", row["Profile"], "Applicability", row["Applicability"], ". Claim scope: ",
                  row["Claim_scope"], ".", "Requirement", row["Requirement"],
                  "Acceptance", row["Acceptance"]]
        for clause in clauses:
            if clause["Parent_ID"] == rid:
                fields.extend((clause["Clause_ID"], "·", clause["Scope"], clause["Requirement"],
                               "Clause acceptance", clause["Acceptance"]))
        fields.extend(("Verification", row["Verification_method"], "Stakeholder need",
                       row["Stakeholder_needs"].replace(";", " · ")))
        if compact(record) != compact(" ".join(fields)):
            errors.append(f"{rid}: PDF complete requirement record, allocation, acceptance or clause text differs")
    return errors


def read_rows(name):
    with (REQ / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    text = subprocess.check_output(
        ["pdftotext", "-layout", "-enc", "UTF-8", str(REQ / "software-requirements.pdf"), "-"],
        text=True, encoding="utf-8")
    requirements, clauses = read_rows("requirements.csv"), read_rows("clauses.csv")
    errors = pdf_record_errors(text, requirements, clauses)
    for error in errors:
        print(error)
    if errors:
        return 1
    print(f"PASS: PDF normative text and allocation for {len(requirements)} requirements and {len(clauses)} clauses")
    print("Limits: typography, diagrams and other tables require separate inspection.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
