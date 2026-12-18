#!/usr/bin/env python3
"""Render REQUIREMENTS_GAP_ANALYSIS.md from the controlled registers.

The previous version of that file was produced by a script that was later
retired, so it kept reporting the tree it was generated from and drifted 229
commits behind the register: it still claimed 347 explicit mappings where the
register now carries 426. A status document that outlives its generator is a
false statement about the repository, so this module regenerates the file and
`--check` fails when the committed copy no longer matches the registers.

Nothing here writes to docs/requirements/5.0.0. The controlled verification
state (Status = DRAFT, Evidence = NOT RUN) is reported as found and is never
promoted by this report.

Run:  python -m engineering evidence gap-analysis [--check]
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
import re
from engineering.local_exchange.serialization import sha256_input_set
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REGISTER = Path("docs/requirements/5.0.0")
LINKS = Path("docs/design/engineering-services/candidate-implementation-links.json")
ASSESSMENTS = Path("docs/design/engineering-services/implementation-assessments.json")
REPORT = Path("docs/verification/requirements-gap-analysis.md")

# docs/verification/*.md is also governed by the revision-pin convention
# (engineering.tooling.verification.check_verification_commit_pins), which needs a
# `Commit pin: <40 hex>` marker and exempts generator-owned files only by exact path.
# Rather than take the exemption, this generator carries the marker across: a report
# that loses its pin whenever it is regenerated cannot be read later, and a hand
# written pin that the generator deletes makes `--check` permanently stale.
PIN_MARKER = "Commit pin: "
PIN_PATTERN = re.compile(r"^" + PIN_MARKER + r"([0-9a-f]{40})$", re.MULTILINE)


def read_csv(path):
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest_of(root, paths):
    """Identity of the inputs, so the report only changes when the data does.

    Shared with master_rtm through `sha256_input_set`; the byte stream is unchanged,
    so every digest recorded by a committed gap-analysis artifact still reproduces.
    """
    return sha256_input_set(root, paths)


def pct(part, whole):
    return f"{100.0 * part / whole:.1f}%" if whole else "n/a"


def collect(root):
    requirements = read_csv(root / REGISTER / "requirements.csv")
    clauses = read_csv(root / REGISTER / "clauses.csv")
    trace = read_csv(root / REGISTER / "trace.csv")
    needs = read_csv(root / REGISTER / "needs.csv")
    manifest = read_json(root / REGISTER / "manifest.json")
    links = read_json(root / LINKS)["links"]
    assessments = read_json(root / ASSESSMENTS)["records"]
    digests = digest_of(root, [REGISTER / "requirements.csv", REGISTER / "clauses.csv",
                               REGISTER / "trace.csv", REGISTER / "needs.csv",
                               LINKS, ASSESSMENTS])
    return dict(requirements=requirements, clauses=clauses, trace=trace, needs=needs,
                manifest=manifest, links=links, assessments=assessments, digest=digests)


def keyed_by_obligation(rows, label):
    """Index rows by requirement_id, refusing duplicates instead of silently deduping.

    A dict comprehension over these rows would let the last duplicate win and
    hide a real register inconsistency (MD-D2A-03), so a repeated identity is
    a refusal.
    """
    result = {}
    for row in rows:
        identity = row["requirement_id"]
        if identity in result:
            raise ValueError(f"duplicate {label} identity: {identity}")
        result[identity] = row
    return result


def measure(data):
    requirements, clauses = data["requirements"], data["clauses"]
    requirement_ids = {row["ID"] for row in requirements}
    clause_ids = {row["Clause_ID"] for row in clauses}
    obligations = requirement_ids | clause_ids
    linked = keyed_by_obligation(data["links"], "candidate link")
    assessed = keyed_by_obligation(data["assessments"], "assessment")
    traced = {row["Requirement_ID"] for row in data["trace"]}

    declared_needs = {row["ID"] for row in data["needs"]}
    referenced = set()
    for row in requirements:
        for name in row["Stakeholder_needs"].replace(";", ",").split(","):
            if name.strip():
                referenced.add(name.strip())

    declared = data["manifest"]["counts"]
    integrity = [
        ("requirements allocated in trace", len(requirement_ids & traced), len(requirement_ids)),
        ("trace rows recording a verdict", sum(row["Evidence"] != "NOT RUN" for row in data["trace"]),
         len(data["trace"])),
        ("obligations carrying a candidate link", len(obligations & set(linked)), len(obligations)),
        ("obligations carrying an assessment", len(obligations & set(assessed)), len(obligations)),
        ("clauses whose parent requirement exists",
         sum(row["Parent_ID"] in requirement_ids for row in clauses), len(clauses)),
        ("link rows naming an unknown obligation", len(set(linked) - obligations), 0),
        ("assessments naming an unknown obligation", len(set(assessed) - obligations), 0),
        ("needs referenced but not declared", len(referenced - declared_needs), 0),
        ("needs covered by a requirement", len(referenced & declared_needs), len(declared_needs)),
        ("register counts agreeing with the manifest",
         int(len(requirements) == declared["requirements"]
             and len(clauses) == declared["clauses"]
             and len(data["trace"]) == declared["trace_rows"]
             and len(data["needs"]) == declared["needs"]), 1),
    ]

    layers = Counter()
    for name in sorted(obligations):
        link = linked.get(name, {})
        design = bool(link.get("design"))
        source = bool(link.get("source_paths"))
        test = bool(link.get("test_paths"))
        layers["design"] += design
        layers["source"] += source
        layers["test"] += test
        layers["workflow"] += bool(link.get("workflow"))
        layers["tri_artefact"] += design and source and test
    layers["total"] = len(obligations)

    return dict(
        integrity=integrity,
        requirements=len(requirements),
        clauses=len(clauses),
        obligations=len(obligations),
        needs=len(declared_needs),
        layers=layers,
        dispositions=Counter(record["disposition"] for record in assessed.values()),
        status=Counter(row["Status"] for row in requirements),
        evidence=Counter(row["Evidence"] for row in requirements),
        scope=Counter(row["Scope"] for row in requirements),
        method=Counter(row["Verification_method"] for row in requirements),
        unlinked=sorted(obligations - set(linked)),
    )


def table(counter, label):
    rows = [f"| {label} | Count |", "| --- | --- |"]
    rows += [f"| {name} | {count} |" for name, count in sorted(counter.items())]
    return rows


def render(metrics, digest, pin=None):
    layers, total = metrics["layers"], metrics["layers"]["total"]
    lines = [
        "# ZARC 5.0.0 - Requirements Realization Gap Analysis",
        "",
        *((PIN_MARKER + pin, "") if pin else ()),
        "**Generated file.** `python -m engineering evidence gap-analysis` rewrites it;",
        "`--check` fails when the committed copy no longer matches the registers.",
        "",
        f"- Controlled obligations: **{metrics['requirements']} requirements + "
        f"{metrics['clauses']} clauses = {metrics['obligations']}**",
        f"- Stakeholder needs: **{metrics['needs']}**",
        f"- Input digest: `sha256:{digest}`",
        "- Controlled verification state: reported as found, never promoted here.",
        "",
        "## 1. Cross-reference integrity",
        "",
        "| Check | Observed | Expected |",
        "| --- | --- | --- |",
    ]
    lines += [f"| {name} | {observed} | {expected} |" for name, observed, expected in metrics["integrity"]]

    lines += [
        "",
        "## 2. Controlled verification state",
        "",
        "The register is the authority for verification, and it has not been touched:",
        "",
    ]
    lines += table(metrics["status"], "Status")
    lines += [""]
    lines += table(metrics["evidence"], "Evidence")

    lines += [
        "",
        "## 3. Realization layers (linkage, not evidence)",
        "",
        "A candidate link says a design, a source file or a test *names* the",
        "obligation. It is not execution evidence and it is not acceptance.",
        "",
        "| Layer | Obligations | Share |",
        "| --- | --- | --- |",
    ]
    for layer in ("design", "source", "test", "workflow", "tri_artefact"):
        lines.append(f"| {layer} | {layers[layer]} | {pct(layers[layer], total)} |")

    lines += [
        "",
        "## 4. Assessment dispositions",
        "",
    ]
    lines += table(metrics["dispositions"], "Disposition")

    lines += ["", "## 5. Scope distribution", ""]
    lines += table(metrics["scope"], "Scope")

    lines += ["", "## 6. Verification method distribution", ""]
    lines += table(metrics["method"], "Method")

    unlinked = metrics["unlinked"]
    lines += [
        "",
        "## 7. Obligations with no candidate link",
        "",
        f"**{len(unlinked)}** of {total} obligations carry no link at all."
        if unlinked else f"None: all {total} obligations carry a candidate link.",
        "",
    ]
    if unlinked:
        lines += ["```", ", ".join(unlinked), "```", ""]

    lines += [
        "## 8. What this report does not claim",
        "",
        "- A link is not a test result, and a test reference is not an executed test.",
        "- No obligation here is verified, accepted, or independently reviewed.",
        "- Product acceptance remains `NOT RUN`; physical and independent layers remain",
        "  gated on hardware and a named human signer.",
        "",
    ]
    return "\n".join(lines)


def committed_pin(root):
    """The revision pin already carried by the report, or None.

    Only a well-formed 40-hex marker counts, so a malformed pin is not laundered
    into the regenerated file.
    """
    target = root / REPORT
    if not target.exists():
        return None
    match = PIN_PATTERN.search(target.read_text(encoding="utf-8", errors="replace"))
    return match.group(1) if match else None


def expected_report(root):
    data = collect(root)
    return render(measure(data), data["digest"], committed_pin(root))


def compare(target, text):
    """MISSING, STALE or CURRENT: the committed report against freshly computed text."""
    if not target.exists():
        return "MISSING"
    return "CURRENT" if target.read_text(encoding="utf-8") == text else "STALE"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail when the committed report is stale")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    text = expected_report(args.root)
    target = args.root / REPORT
    if args.check:
        state = compare(target, text)
        if state == "MISSING":
            print(f"MISSING: {REPORT} has not been generated")
            return 1
        if state == "STALE":
            print(f"STALE: {REPORT} does not match the registers; "
                  "run `python -m engineering evidence gap-analysis`")
            return 1
        print(f"CURRENT: {REPORT} matches the registers")
        return 0
    # The explicit newline is load-bearing: .gitattributes normalises checkouts to
    # LF, but a tool-written file bypasses that, and the CRLF Python would use on
    # Windows breaks the `Commit pin: <40 hex>$` marker in the revision-pin check.
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"WROTE: {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
