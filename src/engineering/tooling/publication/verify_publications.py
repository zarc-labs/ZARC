"""Compare active PDF publication records and labels with controlled source data."""
# SPDX-License-Identifier: Apache-2.0
import csv
import json
from pathlib import Path
import re
import subprocess
import unicodedata

# The front-end comparison below normalises wrapped-cell whitespace precisely because
# `pdftotext` implementations differ, so which one ran belongs to the result rather than
# to an assumption. It is probed through the census's own helper so the two gates cannot
# report different front-ends for the same host.
from engineering.tooling.publication.check_terminology import (frontend_limitations,
                                                               pdftotext_frontend)


def frontend_identity():
    """One-line front-end disclosure for prose output; never raises."""
    record = pdftotext_frontend()
    return (f"{record['front_end']} {record.get('version') or 'version unknown'}, "
            f"validated against Poppler {record.get('validated_version') or 'lock unreadable'}")

ROOT = Path(__file__).resolve().parents[4]
REQ = ROOT / "docs/requirements"
REQ_ID = r"ZARC-[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-[0-9]+"
EXTRACT_TIMEOUT_SECONDS = 120
# The page furniture names the SRS edition the document is filed against, which is
# the native project version, not the `zarc-engineering` product release. The two
# are separate axes and README.md says so; binding this line to the product version
# made a product bump look like a content change in every requirement record.
NATIVE_EDITION_RE = re.compile(r"project\(\s*ZarcNative\s+VERSION\s+(\d+\.\d+\.\d+)")
with (ROOT / "src" / "runtime" / "core" / "CMakeLists.txt").open(
        encoding="utf-8") as _native:
    _edition = NATIVE_EDITION_RE.search(_native.read())
if _edition is None:
    raise RuntimeError("no ZarcNative project version could be read as the SRS edition")
SRS_EDITION = _edition.group(1)
FURNITURE = re.compile(
    rf"ZARC {re.escape(SRS_EDITION)} \| Software Requirements Specification")
# The identity stamped on the committed publications. It names the edition those
# files were rendered against, which is behind the active edition above: the
# .docx is authored outside this repository and no in-repo tool re-renders it, so
# the publications move only under a controlled regeneration, not a version sweep.
# Held here rather than repeated in the tests so the drift is stated once and a
# regeneration updates the check and its negative control together.
PUBLISHED_DOCUMENT_IDENTITY = "ZARC-SRS-5.0.0"
COVER_LIMIT = (
    "the cover check covers the pending terminology revision only; a future "
    "approval or acceptance record requires regenerating the cover and this check"
)


def text_model(value):
    """The text without layout whitespace, and where its words are separated.

    PDF layout inserts whitespace at line and page breaks and can break a word
    at a line end. The solid text carries the content; the boundary sets carry
    word separation. A line break is recorded separately because the extractor,
    not the document, decides where it falls. A hyphen at a line end is a
    broken word, so it is rejoined.
    """
    text = re.sub(r"-[ \t]*\n\s*", "-", unicodedata.normalize("NFKC", value).replace("\u00ad", ""))
    solid = []
    spaces = set()
    breaks = set()
    gap = ""
    for char in text:
        if char.isspace():
            gap += char
            continue
        if gap:
            (breaks if any(mark in gap for mark in "\n\r\f\v") else spaces).add(len(solid))
            gap = ""
        solid.append(char)
    return "".join(solid), spaces, breaks


def same_text(actual, expected):
    """Whether two texts say the same words with the same separations.

    A separation the PDF adds is always a difference: removing all whitespace
    would equate "a b" with "ab". A separation the expected text has and the
    PDF lacks is a difference too, unless the extractor's own line break falls
    there, where a word break and a broken word are indistinguishable.
    """
    actual_solid, actual_spaces, actual_breaks = text_model(actual)
    expected_solid, expected_spaces, _ = text_model(expected)
    return (actual_solid == expected_solid
            and not (actual_spaces - expected_spaces)
            and not ((expected_spaces - actual_spaces) - actual_breaks))


def extract(mode):
    """PDF text from pdftotext; a stalled extractor is an error, not a wait without end."""
    try:
        return subprocess.check_output(
            ["pdftotext", mode, "-enc", "UTF-8", str(REQ / "software-requirements.pdf"), "-"],
            text=True,
            encoding="utf-8",
            timeout=EXTRACT_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"pdftotext {mode} did not finish within {EXTRACT_TIMEOUT_SECONDS} seconds "
            f"(front end on PATH: {frontend_identity()})"
        ) from error


def pdf_record_errors(text, requirements, clauses):
    # Strip only repeated document page furniture, never requirement content.
    lines = [line for line in text.splitlines()
             if not FURNITURE.fullmatch(line.strip())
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
                  "·", row["Profile"], "Applicability",
                  f"{row['Applicability']}. Claim scope: {row['Claim_scope']}.",
                  "Requirement", row["Requirement"],
                  "Acceptance", row["Acceptance"]]
        for clause in clauses:
            if clause["Parent_ID"] == rid:
                fields.extend((clause["Clause_ID"], "·", clause["Scope"], clause["Requirement"],
                               "Clause acceptance", clause["Acceptance"]))
        fields.extend(("Verification", row["Verification_method"], "Stakeholder need",
                       row["Stakeholder_needs"].replace(";", " · ")))
        if not same_text(record, " ".join(fields)):
            errors.append(f"{rid}: PDF complete requirement record, allocation, acceptance or clause text differs")
    return errors


def pdf_authority_errors(text, needs, vocabulary, decision):
    # Raw PDF reading order keeps each cell's wrapped lines together, unlike
    # layout extraction, which can read the start of the next row first.
    furniture = re.compile(
        FURNITURE.pattern + r"|Pre-freeze review \| Page \d+"
    )
    lines = [line for line in text.splitlines() if not furniture.fullmatch(line.strip())]
    section_text = "\n".join(lines)

    def between(start, end):
        match = re.search(
            rf"^{re.escape(start)}\s*$\n(.*?)^{re.escape(end)}\s*$",
            section_text,
            re.M | re.S,
        )
        return match.group(1).strip() if match else ""

    def sequence_equal(actual, expected):
        # pdftotext front-ends disagree at wrapped table cells: xpdf keeps a
        # line break where poppler can glue both fragments onto one line
        # without the separating space. The authority tables therefore bind
        # the exact character sequence and leave separation to the front-end,
        # while normative record text keeps same_text's separation rule.
        return re.sub(r"\s+", "", actual) == re.sub(r"\s+", "", expected)

    def table_records(start, end, header):
        lines = between(start, end).splitlines()
        header_pattern = re.compile(r"\s*".join(map(re.escape, header.split())))
        first = next((index for index, line in enumerate(lines) if header_pattern.fullmatch(line.strip())), None)
        if first is None:
            return ""
        return "\n".join(line for line in lines[first + 1:] if not header_pattern.fullmatch(line.strip()))

    errors = []
    actual_vocabulary = table_records("7.1 Applicability vocabulary", "7.2 Roles and decision authority", "Term Meaning")
    expected_vocabulary = " ".join(
        f"{row['Condition']} {row['Meaning']}" for row in vocabulary
    )
    if not actual_vocabulary or not sequence_equal(actual_vocabulary, expected_vocabulary):
        errors.append("PDF applicability vocabulary differs from the controlled vocabulary")
    actual_needs = table_records("7.3 Stakeholder needs", "7.4 External obligations", "Need Engineering problem to address")
    expected_needs = " ".join(f"{row['ID']} {row['Need']}" for row in needs)
    if not actual_needs or not sequence_equal(actual_needs, expected_needs):
        errors.append("PDF stakeholder needs differ from the controlled needs register")

    cover = text.split("\f", 1)[0]
    review_status = re.search(r"^Review status\s+(.+?)^Purpose\s+", cover, re.M | re.S)
    pending_text = "Terminology revision; requirements approval is pending. Product acceptance is not run."
    # This edition's cover is for the pending terminology revision. A new
    # approval or acceptance record requires regenerating the cover.
    if (decision["status"], decision["acceptance_evidence"]) != ("PENDING", "NOT RUN"):
        errors.append("PDF cover must be updated for the changed approval or acceptance state")
    elif (not re.search(r"^Terminology revision\s*\u00b7\s*pending approval\s*$", cover, re.M)
          or not review_status or not same_text(review_status.group(1), pending_text)):
        errors.append("PDF review status differs from the pending approval record")
    if not re.search(rf"^Document identity\s+{re.escape(PUBLISHED_DOCUMENT_IDENTITY)}\s*$", cover, re.M):
        errors.append("PDF cover has an unexpected document identity")
    return errors


def read_rows(name):
    with (REQ / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    requirements, clauses = read_rows("requirements.csv"), read_rows("clauses.csv")
    needs, vocabulary = read_rows("needs.csv"), read_rows("vocabulary.csv")
    decision = json.loads((REQ / "approval.json").read_text(encoding="utf-8"))["decision"]
    try:
        errors = pdf_record_errors(extract("-layout"), requirements, clauses)
        errors.extend(pdf_authority_errors(extract("-raw"), needs, vocabulary, decision))
    except RuntimeError as error:
        print(error)
        return 1
    for error in errors:
        print(error)
    if errors:
        return 1
    print(
        f"PASS: PDF records for {len(requirements)} requirements, {len(clauses)} clauses, "
        f"{len(needs)} needs, {len(vocabulary)} vocabulary entries and the approval label"
    )
    print(f"Limits: typography, diagrams and other tables require separate inspection; {COVER_LIMIT}.")
    # The verdict is front-end sensitive by construction: the authority tables bind the
    # character sequence and let the front-ends differ on separation. Record which one
    # produced it so a green run is reproducible in the environment that earned it.
    for limitation in frontend_limitations():
        print(f"Front end: {limitation}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
