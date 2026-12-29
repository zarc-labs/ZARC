# SPDX-License-Identifier: Apache-2.0
"""Fail-closed structural binder for the Z-WP14 performance and numerical registers.

`docs/governance/oaif6-performance-budget-register-2026-12-28.json` and
`docs/governance/oaif6-numerical-quality-ledger-2026-12-28.json` claim, per row, that a harness
exists at a given path and line, that a hosted command at a given workflow line runs it, and that
no budget instance and no measurement backs the obligation. A register of that shape is only worth
committing if it can be *proved* to still describe the checkout, because the failure mode it exists
to prevent is a ledger that quietly keeps asserting a moved function, a renumbered workflow step or
— worse — an obligation whose tier was quietly raised after somebody ran a benchmark on a laptop.

This module reads nothing but source text. It does not compile, import a subject, build, run or
measure anything, and it cannot raise a tier. It answers exactly three questions:

1. Does every path and ``path:line`` anchor cited by a register still resolve to real content?
2. Does every summary number still reproduce from the rows it summarizes?
3. Has any row crossed the ceiling law — a tier this wave may not hold, a budget instance that
   does not exist, or an execution/approval token that stopped being a fail-closed token?

Every finding is returned as a string; an empty list means "the register still describes this
checkout", never "the obligation is met". ``verify`` returns a report whose own terminal fields are
fail-closed and whose ``acceptance`` is ``NOT RUN``.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import sys

from engineering.local_exchange.serialization import duplicate_key_rejector, is_digest

ROOT = Path(__file__).resolve().parents[4]
PERFORMANCE_REL = "docs/governance/oaif6-performance-budget-register-2026-12-28.json"
NUMERICAL_REL = "docs/governance/oaif6-numerical-quality-ledger-2026-12-28.json"

PERFORMANCE_SCHEMA = "zarc.oaif6-performance-budget-register/1"
NUMERICAL_SCHEMA = "zarc.oaif6-numerical-quality-ledger/1"
MAX_DOCUMENT_BYTES = 512 * 1024

PERFORMANCE_TOP_FIELDS = {
    "schema", "recorded", "provenance", "review_status", "mandate_ref", "lane", "basis_revision",
    "purpose", "read_by", "enforced_in", "companion_record", "supersedes_nothing", "columns",
    "tier_vocabulary", "tier_ceiling_law", "oracle_class_definitions", "budget_instance_probe",
    "measured_hosted_wiring", "rows", "hosted_evidence_slots", "what_this_register_does_not_claim",
    "summary",
}
PERFORMANCE_ROW_FIELDS = {
    "id", "subject", "source", "limit_class", "limit", "harness", "harness_basis", "oracle_class",
    "budget_schema", "budget_instance", "hosted_command", "evidence_tier", "execution", "approval",
}
OPTIONAL_ROW_FIELDS = {"gap_note"}
HARNESS_ENTRY_FIELDS = {"path", "anchor", "note"}

NUMERICAL_TOP_FIELDS = {
    "schema", "recorded", "provenance", "review_status", "mandate_ref", "lane", "basis_revision",
    "purpose", "read_by", "enforced_in", "companion_record", "the_law", "installed_vs_checkout_split",
    "grade_vocabulary", "rows", "coverage_check", "positive_controls", "what_a_pass_does_not_claim",
}
NUMERICAL_ROW_FIELDS = {
    "id", "surface", "subject", "harness", "harness_anchor", "how_the_expected_value_is_obtained",
    "grade", "hosted_command", "execution", "acceptance",
}
NUMERICAL_OPTIONAL_ROW_FIELDS = {"population", "weakness", "defect", "notable", "best_existing_row",
                                 "forbidden_path"}
NUMERICAL_COVERAGE_FIELDS = {"graded_rows", "by_grade", "rows_that_could_justify_a_gate_today",
                             "rows_that_may_not_back_a_gate_without_repair", "probe_note"}

# The ceiling law in executable form. QUALIFIED additionally needs human review, LIMIT_BOUND a
# reviewed budget document and MEASURED a hosted run identity; none is obtainable by a lane, so a
# row naming any of them is reported rather than trusted.
TIER_CEILING = ("ABSENT", "HARNESS_BUILT", "HARNESS_HOSTED")
TIER_FORBIDDEN_THIS_WAVE = ("LIMIT_BOUND", "MEASURED", "QUALIFIED")
GATE_CAPABLE_GRADES = ("A_INDEPENDENT", "B_DUAL_IMPLEMENTATION")

FAIL_CLOSED_EXECUTION = "NOT RUN"
FAIL_CLOSED_APPROVAL = "NOT RECORDED"
FAIL_CLOSED_BUDGET = "ABSENT"

_ANCHOR = re.compile(r"^(?P<path>[^\s(]+):(?P<line>[0-9]+)")


def _reject_constant(_value: str) -> None:
    raise ValueError("nonfinite number in register")


_unique_pairs = duplicate_key_rejector("duplicate register key")


def load_document(path: Path, *, expected_sha256: str | None = None) -> dict[str, object]:
    """Read a register from bytes, with an optional caller-held digest pin.

    The pin is independent of the document: a caller that holds the expected digest elsewhere can
    prove the bytes it bound have not been edited. Without a pin this is still a total parse —
    duplicate keys and nonfinite constants are refused, because a register that can shadow one claim
    behind another or carry an Infinity limit is not evidence of anything.
    """
    raw = Path(path).read_bytes()
    if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise ValueError("register document missing, empty or oversized")
    if expected_sha256 is not None:
        if not is_digest(expected_sha256):
            raise ValueError("expected register digest malformed")
        actual = hashlib.sha256(raw).hexdigest()
        if actual != expected_sha256:
            # The three-word refusal this replaces named neither the document nor the two digests
            # that disagreed, which is the shape [Z2-004] retires: an engineer meeting it had to open
            # the source to learn what to re-pin. The words are kept, and the location, both values
            # and the condition that was expected are added, so the message is actionable and no
            # caller's substring match is lost.
            raise ValueError(f"register digest mismatch at {path}: the caller pins {expected_sha256} "
                             f"and the bytes hash to {actual}; expected the register bytes the pin "
                             "was taken from, so re-read or re-pin that file")
    document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                          parse_constant=_reject_constant)
    if not isinstance(document, dict):
        raise ValueError("register must be a JSON object")
    return document


def _lines(root: Path, rel: str) -> list[str] | None:
    path = root / rel
    if not path.is_file() or path.is_symlink():
        return None
    try:
        with open(path, encoding="utf-8", newline="") as stream:
            return stream.read().splitlines()
    except (OSError, UnicodeError):
        return None


def _covered_python_lines(text: str) -> set[int]:
    """Every 1-based line that is either inside a parsed construct or a whole-line comment.

    Used instead of a string match so that a mention of a name inside a docstring, a comment or a
    log literal cannot satisfy an anchor. A module whose syntax is unparseable yields an empty set,
    which makes every anchor in it a finding rather than a pass.
    """
    covered: set[int] = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return covered
    for node in ast.walk(tree):
        first = getattr(node, "lineno", None)
        if not isinstance(first, int):
            continue
        last = getattr(node, "end_lineno", first)
        covered.update(range(first, (last or first) + 1))
    for index, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("#"):
            covered.add(index)
    return covered


def check_anchor(root: Path, rel: str, anchor: object) -> str | None:
    """Return a finding when a register anchor no longer resolves, else None."""
    if not isinstance(anchor, str) or not anchor.isdigit() or int(anchor) < 1:
        return f"{rel}: anchor {anchor!r} is not a positive 1-based line number"
    number = int(anchor)
    lines = _lines(root, rel)
    if lines is None:
        return f"{rel}: cited path is absent, unreadable or a symlink"
    if number > len(lines):
        return f"{rel}: anchor {number} exceeds the file's {len(lines)} lines"
    body = lines[number - 1].strip()
    if not body:
        return f"{rel}:{number} is blank, so the anchor no longer points at content"
    if rel.endswith(".py"):
        covered = _covered_python_lines("\n".join(lines))
        if number not in covered:
            return (f"{rel}:{number} is not inside any parsed construct or comment of the module; "
                    "the recorded code moved")
    return None


def _resolve_citation(citation: object) -> tuple[str, int] | None:
    if not isinstance(citation, str):
        return None
    match = _ANCHOR.match(citation.strip())
    if match is None:
        return None
    return match.group("path"), int(match.group("line"))


def check_citation(root: Path, citation: object) -> str | None:
    """Check that a ``path:line`` citation recorded in a register still resolves.

    Only the file and the line are required to exist and carry content. The prose a row hangs off a
    citation is deliberately not matched: a row explains why a step does not satisfy an obligation,
    and that explanation is not a string in the workflow. The exact-command assertions live in
    ``check_step``, where the register quotes the command in its own field.
    """
    resolved = _resolve_citation(citation)
    if resolved is None:
        return f"{citation!r} is not a path:line citation"
    rel, number = resolved
    return check_anchor(root, rel, str(number))


def check_step(root: Path, step: dict[str, object], label: str) -> list[str]:
    """Check a recorded hosted step: the citation resolves and the quoted command is on that line.

    This is the anti-rot limb. A workflow step that was deleted or renumbered leaves the line number
    pointing at unrelated YAML, so the line must literally contain the recorded command text. A
    one-line insertion above the step is not rot and is not reported.
    """
    findings: list[str] = []
    citation, text = step.get("citation"), step.get("text")
    resolved = _resolve_citation(citation)
    if resolved is None:
        return [f"{label}: citation {citation!r} is not path:line"]
    rel, number = resolved
    finding = check_anchor(root, rel, str(number))
    if finding is not None:
        return [f"{label}: {finding}"]
    lines = _lines(root, rel)
    if lines is None or not isinstance(text, str) or text not in lines[number - 1]:
        findings.append(f"{label}: recorded text {text!r} is not on line {number} of {rel}; the "
                        "step moved, changed or was removed")
    return findings


def bind_performance(document: object, root: Path = ROOT) -> list[str]:
    """Every way the performance register can have stopped being true, as a list of findings."""
    findings: list[str] = []
    if not isinstance(document, dict):
        return ["performance register is not an object"]
    if document.get("schema") != PERFORMANCE_SCHEMA:
        findings.append(f"performance register schema is {document.get('schema')!r}")
    missing = PERFORMANCE_TOP_FIELDS - set(document)
    extra = set(document) - PERFORMANCE_TOP_FIELDS
    if missing:
        findings.append(f"performance register missing top-level fields {sorted(missing)}")
    if extra:
        findings.append(f"performance register carries undeclared top-level fields {sorted(extra)}")
    if findings:
        return findings

    vocabulary = document["tier_vocabulary"]
    if not isinstance(vocabulary, dict) or not vocabulary:
        findings.append("tier_vocabulary must be a non-empty object")
        return findings
    if set(TIER_CEILING + TIER_FORBIDDEN_THIS_WAVE) - set(vocabulary):
        findings.append("tier_vocabulary does not spell every tier the ceiling law names")
    oracle_classes = set(document["oracle_class_definitions"])
    rows = document["rows"]
    if not isinstance(rows, list) or not rows:
        return findings + ["performance register carries no rows"]

    seen: set[str] = set()
    tier_counts: dict[str, int] = {}
    hosted_count = 0
    budget_instances = 0
    for index, row in enumerate(rows):
        label = row.get("id", f"row {index}") if isinstance(row, dict) else f"row {index}"
        if not isinstance(row, dict):
            findings.append(f"{label}: row is not an object")
            continue
        unknown = set(row) - PERFORMANCE_ROW_FIELDS - OPTIONAL_ROW_FIELDS
        absent = PERFORMANCE_ROW_FIELDS - set(row)
        if unknown:
            findings.append(f"{label}: undeclared row fields {sorted(unknown)}")
        if absent:
            findings.append(f"{label}: missing row fields {sorted(absent)}")
        if unknown or absent:
            continue
        if row["id"] in seen:
            findings.append(f"{label}: duplicate obligation id")
        seen.add(row["id"])
        if row["limit_class"] not in ("FIXED_REFERENCE", "PRODUCT_PARAMETER", "SCOPE"):
            findings.append(f"{label}: limit_class {row['limit_class']!r} outside the vocabulary")
        if row["oracle_class"] not in oracle_classes:
            findings.append(f"{label}: oracle_class {row['oracle_class']!r} undefined")
        if row["harness_basis"] not in ("READ_AT_25f245e4", "PATH_VERIFIED_NOT_READ", "NONE"):
            findings.append(f"{label}: harness_basis {row['harness_basis']!r} undefined")
        if row["evidence_tier"] in TIER_FORBIDDEN_THIS_WAVE:
            findings.append(f"{label}: tier {row['evidence_tier']} may not be asserted by a lane; "
                            "it needs a budget instance, a hosted run identity or a human review")
        if row["evidence_tier"] not in vocabulary:
            findings.append(f"{label}: tier {row['evidence_tier']!r} undefined")
        if row["execution"] != FAIL_CLOSED_EXECUTION:
            findings.append(f"{label}: execution field reads {row['execution']!r}, not the "
                            "fail-closed token; nothing in this wave measured it")
        if row["approval"] != FAIL_CLOSED_APPROVAL:
            findings.append(f"{label}: approval field reads {row['approval']!r}; an agent cannot "
                            "record an owner approval")
        if row["budget_instance"] != FAIL_CLOSED_BUDGET:
            if row["evidence_tier"] not in TIER_FORBIDDEN_THIS_WAVE:
                findings.append(f"{label}: budget_instance {row['budget_instance']!r} claims a bound "
                                "budget, so the tier must not sit below LIMIT_BOUND")
            budget_instances += 1
        harness = row["harness"]
        if not isinstance(harness, list):
            findings.append(f"{label}: harness must be a list")
            harness = []
        for entry in harness:
            if not isinstance(entry, dict) or set(entry) != HARNESS_ENTRY_FIELDS:
                findings.append(f"{label}: harness entry must carry exactly {sorted(HARNESS_ENTRY_FIELDS)}")
                continue
            finding = check_anchor(root, entry["path"], entry["anchor"])
            if finding:
                findings.append(f"{label}: {finding}")
        if harness and row["harness_basis"] == "NONE":
            findings.append(f"{label}: cites harnesses but declares harness_basis NONE")
        if not harness:
            if row["harness_basis"] != "NONE":
                findings.append(f"{label}: empty harness list with basis {row['harness_basis']!r}")
            if row["evidence_tier"] != "ABSENT":
                findings.append(f"{label}: no harness cited, so the tier must be ABSENT, not "
                                f"{row['evidence_tier']}")
        citation = row["hosted_command"]
        if citation is not None:
            finding = check_citation(root, citation)
            if finding:
                findings.append(f"{label}: {finding}")
            hosted_count += 1
        tier_counts[row["evidence_tier"]] = tier_counts.get(row["evidence_tier"], 0) + 1

    wiring = document["measured_hosted_wiring"]
    expected_wiring = {"method", "discovery_root", "named_in_workflows", "not_named_anywhere",
                       "correction_record"}
    if not isinstance(wiring, dict) or set(wiring) != expected_wiring:
        findings.append(f"measured_hosted_wiring fields unexpected: {sorted(set(wiring) ^ expected_wiring)}")
    else:
        root_step = wiring["discovery_root"]
        if not isinstance(root_step, dict) or set(root_step) != {"citation", "text"}:
            findings.append("discovery_root must carry citation and text")
        else:
            findings += [f"discovery_root: {f}"
                         for f in check_step(root, root_step, "discovery_root")]
        for step in wiring["named_in_workflows"]:
            if not isinstance(step, dict) or set(step) != {"citation", "text", "note"}:
                findings.append("every named_in_workflows entry must carry citation, text and note")
                continue
            findings += [f"named_in_workflows: {f}" for f in check_step(root, step, step["citation"])]
        for name in wiring["not_named_anywhere"]:
            needle = str(name)
            hits = sorted(str(path.relative_to(root).as_posix())
                          for directory in (root / ".github/workflows", root / ".github/scripts")
                          for path in directory.glob("*")
                          if path.is_file() and not path.is_symlink() and needle in _lines_safe(path))
            if hits:
                findings.append(f"not_named_anywhere: {needle} IS referenced by {hits}")
            if "/" not in needle and "." not in needle:
                findings.append(f"not_named_anywhere: {needle} is not a dotted module or a path")

    probe = document["budget_instance_probe"]
    if not isinstance(probe, dict) or "positive_control" not in probe:
        findings.append("budget_instance_probe must carry a positive control")
    elif probe.get("claim", "").lower().startswith("no committed"):
        if budget_instances:
            findings.append(f"budget_instance_probe claims no committed instance but "
                            f"{budget_instances} rows carry one; the probe is stale")

    summary = document["summary"]
    if not isinstance(summary, dict):
        findings.append("summary must be an object")
    else:
        if summary.get("rows") != len(rows):
            findings.append(f"summary.rows is {summary.get('rows')!r} but the register has "
                            f"{len(rows)} rows")
        declared = {tier: summary.get("by_tier", {}).get(tier, 0) for tier in vocabulary}
        actual = {tier: tier_counts.get(tier, 0) for tier in vocabulary}
        if declared != actual:
            findings.append(f"summary.by_tier {declared} does not reproduce from the rows {actual}")
        stray = set(summary.get("by_tier", {})) - set(vocabulary)
        if stray:
            findings.append(f"summary.by_tier names tiers outside the vocabulary {sorted(stray)}")
        if summary.get("rows_with_a_budget_instance") != budget_instances:
            findings.append(f"summary.rows_with_a_budget_instance is "
                            f"{summary.get('rows_with_a_budget_instance')!r}, rows give "
                            f"{budget_instances}")
        if summary.get("rows_with_any_hosted_command") != hosted_count:
            findings.append(f"summary.rows_with_any_hosted_command is "
                            f"{summary.get('rows_with_any_hosted_command')!r}, rows give "
                            f"{hosted_count}")

    slots = document["hosted_evidence_slots"]
    if not isinstance(slots, dict) or not str(slots.get("state", "")).startswith("UNAPPLIED"):
        findings.append("hosted_evidence_slots must read UNAPPLIED while .github is untouched")
    else:
        for step in slots.get("proposed_steps", []):
            if step.get("applied") is not False:
                findings.append(f"proposed step for {step.get('target_file')} marked applied; the "
                                "workflow surface is orchestrator-owned")
            target = root / str(step.get("target_file"))
            if not target.is_file():
                findings.append(f"proposed step targets absent file {step.get('target_file')}")
    return findings


def _lines_safe(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""
    except OSError:
        return ""


def bind_numerical(document: object, root: Path = ROOT) -> list[str]:
    """Every way the numerical-quality ledger can have stopped being true, as findings."""
    findings: list[str] = []
    if not isinstance(document, dict):
        return ["numerical ledger is not an object"]
    if document.get("schema") != NUMERICAL_SCHEMA:
        findings.append(f"numerical ledger schema is {document.get('schema')!r}")
    missing = NUMERICAL_TOP_FIELDS - set(document)
    extra = set(document) - NUMERICAL_TOP_FIELDS
    if missing:
        findings.append(f"numerical ledger missing top-level fields {sorted(missing)}")
    if extra:
        findings.append(f"numerical ledger carries undeclared top-level fields {sorted(extra)}")
    if findings:
        return findings

    grades = document["grade_vocabulary"]
    if not isinstance(grades, dict) or not grades:
        return findings + ["grade_vocabulary must be a non-empty object"]
    if not set(GATE_CAPABLE_GRADES) <= set(grades):
        findings.append("grade_vocabulary omits a gate-capable grade the binder recognises")
    rows = document["rows"]
    if not isinstance(rows, list) or not rows:
        return findings + ["numerical ledger carries no rows"]

    seen: set[str] = set()
    counts: dict[str, int] = {}
    by_grade: dict[str, list[str]] = {}
    for index, row in enumerate(rows):
        label = row.get("id", f"row {index}") if isinstance(row, dict) else f"row {index}"
        if not isinstance(row, dict):
            findings.append(f"{label}: row is not an object")
            continue
        unknown = set(row) - NUMERICAL_ROW_FIELDS - NUMERICAL_OPTIONAL_ROW_FIELDS
        absent = NUMERICAL_ROW_FIELDS - set(row)
        if unknown:
            findings.append(f"{label}: undeclared row fields {sorted(unknown)}")
        if absent:
            findings.append(f"{label}: missing row fields {sorted(absent)}")
        if unknown or absent:
            continue
        if row["id"] in seen:
            findings.append(f"{label}: duplicate ledger id")
        seen.add(row["id"])
        if row["grade"] not in grades:
            findings.append(f"{label}: grade {row['grade']!r} undefined")
        for token_field in ("execution", "acceptance"):
            if row[token_field] != FAIL_CLOSED_EXECUTION:
                findings.append(f"{label}: {token_field} reads {row[token_field]!r}, not NOT RUN")
        if row.get("harness") != "NOT_REDERIVED" and not isinstance(row.get("harness"), str):
            findings.append(f"{label}: harness must be a path string")
        anchor = row["harness_anchor"]
        subject = row.get("harness")
        if not isinstance(subject, str):
            findings.append(f"{label}: harness must be a path string")
        elif "/" in subject:
            if anchor == "PATH_ONLY":
                # An explicit state, not an escape hatch: the lane confirmed the file exists and
                # declined to read it, so it must not also assert a line it never looked at.
                if row["grade"] != "UNKNOWN_NOT_PROBED":
                    findings.append(f"{label}: PATH_ONLY anchors are reserved for "
                                    "UNKNOWN_NOT_PROBED rows")
                if not (root / subject).is_file():
                    findings.append(f"{label}: cited path {subject} is absent")
            else:
                finding = check_anchor(root, subject, anchor)
                if finding:
                    findings.append(f"{label}: {finding}")
        if row["grade"] == "D_SELF_CONSISTENCY":
            defect = row.get("defect")
            if not isinstance(defect, dict) or "path" not in defect or "id" not in defect:
                findings.append(f"{label}: a self-consistency oracle may not be published without a "
                                "named defect carrying a path:line")
            else:
                citation = defect["path"]
                finding = check_citation(root, citation)
                if finding:
                    findings.append(f"{label}: defect {finding}")
        counts[row["grade"]] = counts.get(row["grade"], 0) + 1
        by_grade.setdefault(row["grade"], []).append(row["id"])

    coverage = document["coverage_check"]
    if not isinstance(coverage, dict) or set(coverage) != NUMERICAL_COVERAGE_FIELDS:
        findings.append("coverage_check fields unexpected")
    else:
        if coverage["graded_rows"] != len(rows):
            findings.append(f"coverage_check.graded_rows is {coverage['graded_rows']} but the ledger "
                            f"has {len(rows)} rows")
        declared = {grade: coverage["by_grade"].get(grade, 0) for grade in grades}
        actual = {grade: counts.get(grade, 0) for grade in grades}
        if declared != actual:
            findings.append(f"coverage_check.by_grade {declared} does not reproduce {actual}")
        gate_rows = coverage["rows_that_could_justify_a_gate_today"]
        for row_id in gate_rows:
            row = next((r for r in rows if isinstance(r, dict) and r.get("id") == row_id), None)
            if row is None:
                findings.append(f"gate-capable list names unknown row {row_id}")
            elif row.get("grade") not in GATE_CAPABLE_GRADES:
                findings.append(f"{row_id}: grade {row.get('grade')} may not back a gate, so it must "
                                "not appear in rows_that_could_justify_a_gate_today")
        for row in rows:
            if isinstance(row, dict) and row.get("grade") == "D_SELF_CONSISTENCY":
                if row["id"] not in coverage["rows_that_may_not_back_a_gate_without_repair"]:
                    findings.append(f"{row['id']}: a self-consistency oracle must be listed as "
                                    "unable to back a gate until repaired")
                if row["id"] in gate_rows:
                    findings.append(f"{row['id']}: listed both as gate-capable and as self-consistent")

    split = document["installed_vs_checkout_split"]
    if not isinstance(split, dict) or set(split) != {"fact", "consequence_for_numerical_claims",
                                                     "verified"}:
        findings.append("installed_vs_checkout_split fields unexpected")
    else:
        pyproject = _lines_safe(root / "pyproject.toml")
        if 'include = ["engineering*", "website*"]' not in pyproject:
            findings.append("the packaging premise no longer reproduces from pyproject.toml; the "
                            "installed-vs-checkout split must be re-measured before it is asserted")
        placement = root / "docs/verification/native-harness-placement.md"
        if not placement.is_file():
            findings.append("the placement record that states the native-harness posture is absent")
    if not document["positive_controls"]:
        findings.append("a numerical census must carry at least one positive control")
    return findings


def verify(root: Path = ROOT, *, performance_sha256: str | None = None,
           numerical_sha256: str | None = None) -> dict[str, object]:
    """Bind both registers to the checkout and report, without judging any obligation."""
    performance = load_document(root / PERFORMANCE_REL, expected_sha256=performance_sha256)
    numerical = load_document(root / NUMERICAL_REL, expected_sha256=numerical_sha256)
    performance_findings = bind_performance(performance, root)
    numerical_findings = bind_numerical(numerical, root)
    report: dict[str, object] = {
        "schema": "zarc.oaif6-wp14-register-binding/1",
        "registers": {
            "performance": {"path": PERFORMANCE_REL, "rows": len(performance["rows"]),
                            "findings": performance_findings},
            "numerical": {"path": NUMERICAL_REL, "rows": len(numerical["rows"]),
                          "findings": numerical_findings},
        },
        "binding_verdict": ("CONSISTENT_WITH_CHECKOUT"
                            if not performance_findings and not numerical_findings
                            else "REGISTER_DIVERGED_FROM_CHECKOUT"),
        "basis_revision_asserted": {"performance": performance.get("basis_revision"),
                                    "numerical": numerical.get("basis_revision")},
        "scope": "Structural binding of two governance records to tracked source text only.",
        "performed": {"registers_read": 2, "anchors_resolved": True, "sources_executed": 0,
                      "benchmarks_run": 0, "figures_produced": 0},
        "budget_verdict": "NOT ASSESSED",
        "measurement": "NOT RUN",
        "independent_review": "NOT RUN",
        "provenance": "DELEGATED_AGENT_GENESIS_2026-12-28",
        "review_status": "NOT_RECORDED",
        "acceptance": "NOT RUN",
    }
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--performance-sha256", help="Independently held digest of the register bytes")
    parser.add_argument("--numerical-sha256", help="Independently held digest of the ledger bytes")
    parser.add_argument("--quiet", action="store_true", help="Emit only the verdict line")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = verify(args.root, performance_sha256=args.performance_sha256,
                        numerical_sha256=args.numerical_sha256)
    except (OSError, ValueError, UnicodeError) as error:
        print(f"binding refused: {error}", file=sys.stderr)
        return 2
    if args.quiet:
        print(report["binding_verdict"])
    else:
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    for name in ("performance", "numerical"):
        for finding in report["registers"][name]["findings"]:  # type: ignore[index]
            print(f"{name}: {finding}", file=sys.stderr)
    return int(report["binding_verdict"] != "CONSISTENT_WITH_CHECKOUT")


if __name__ == "__main__":
    raise SystemExit(main())
