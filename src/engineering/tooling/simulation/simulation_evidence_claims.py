# SPDX-License-Identifier: MIT
"""Gate every simulation completion claim onto a revision-bound retained artifact.

Audit finding ZARC-REV-000003 (P2): documentation cited emulator campaigns
(`verify-renode` run 48257431978 at `94e0b3ff`) whose artifacts are not retained
in-tree, so no reader could resolve the claim to an archived digest.

This gate makes that gap unrepeatable. It reads a controlled register
(`simulation/evidence-claims.json`) and the scoped documentation, then enforces:

1. Coverage  - every lexed completion claim or numeric CI/job/artifact reference
   in a scoped document must have exactly one register entry.
2. Derivation - the register entry's classification must equal the classification
   the gate derives from the current document text, so removing a qualifier or a
   binding from prose fails the gate instead of silently re-asserting completion.
3. Resolution - a `completion_claim` resolves only through
   `retained_in_tree` (an in-tree artifact file whose SHA-256 the register records
   and which git tracks at the pinned revision) or `external_ci_run` (an explicit
   machine-readable run id + revision binding, marked not reproducible in-tree).
   A `completion_claim` with neither resolution fails. Vague is never accepted.
4. Bindings - run ids are digit-only, revisions resolve as commits in this
   repository, the named workflow file exists, in-tree artifact digests match the
   file bytes, and the bound document carries the binding marker plus the binding
   status token.

The gate cannot contact GitHub. It validates the *form* of a run reference and the
*existence* of the bound revision in git; it never confirms that a CI run happened,
that it succeeded, or that an externally retained artifact matches the claim. That
limit is part of the report, not an omission from it.

An entry is identified by the exact text of its anchor, so a prose edit above a
claim relocates that claim without changing its meaning. The `line` field is derived
bookkeeping and the gate still refuses a stale value; `--refresh-lines` recomputes
every line from its anchor so a documentation change can be reconciled without
hand-counting. The refresh only moves lines that still match exactly one detected
claim - it can never register, reword, or reclassify a claim.
"""
import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REGISTER = "simulation/evidence-claims.json"
SCHEMA = "zarc.simulation-evidence-claims/1"
MARKER = "<!-- zarc-evidence-binding: {binding_id} -->"
QUALIFIER = "no retained artifact"

RUN_REF = re.compile(r"\b(?:run|CI)\s+#?\d{6,}\b|\bjob/\d{6,}\b|\bartifact IDs?\b[^.]{0,40}\d{6,}", re.I)
PASS_VERB = re.compile(
    r"\b(?:tests?|jobs?|checks?|units?|suites?|verification|campaign|regression|exchange|run|journey|steps?)\b"
    r"[^.!|]{0,35}\b(?:PASS|PASSED|passed|passes)\b"
    r"|\b\d+\b[^.!|]{0,40}\b(?:PASS|PASSED|passed)\b"
    r"|\b(?:is|are|was|were|been)\s+(?:[\w-]+[-\s])?verified\b|\bverified against\b"
    r"|\bgreen run\b|\bpassed locally\b|\breplayed successfully\b"
    r"|\b100%\s*(?:traceability|pass|complete)", re.I)
PRESCRIBING = re.compile(
    r"\bmust\b|\bshall\b|\bshould\b|\bwill\b|\buntil\b|\bbefore\b|\bonly if\b|\brequire[sd]?\b"
    r"|\ballow[s]?\b|\bcannot\b|\bneed[s]? to\b|^\s*- \[ \]", re.I)
NEGATING = re.compile(
    r"\bnot\b|\bno \b|\bnever\b|\bNOT RUN\b|\bfail\w*\b|\brefus\w*\b|\bblock\w*\b|\bunverified\b"
    r"|\bpending\b|\bremain\w*\b|\bopen\b|\bwithout\b|\bexcluded\b|\bskip\w*\b|\bunless\b"
    r"|\brather than\b|\bwithdrawn\b|\bquash\b|\bretract\w*\b|\bfabricat\w*\b|\bsupersed\w*\b", re.I)
EMULATOR_SCOPE = re.compile(
    r"renode|qemu|sil\s*kit|silkit|buildroot|zephyr|twister|robot|\bSIL\b|emulat|virtual[- ]lab"
    r"|native capture|native execution|firmware|\bECU\b|campaign", re.I)
# A heading like "Completion checklist" or "Acceptance criteria" states what must hold,
# not what happened, so a verdict word inside such a section is prescriptive.
CHECKLIST_HEADING = re.compile(r"checklist|criteria|acceptance|target|goal", re.I)
HEX_REVISION = re.compile(r"^[0-9a-f]{7,40}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")
RUN_ID = re.compile(r"^[0-9]{6,20}$")
REFRESH_COMMAND = "python -m engineering.tooling.simulation.simulation_evidence_claims --refresh-lines"
DRIFT_TOKEN = "drifted from"


def _text(path):
    # pathlib only accepts newline on read_text from 3.13; the verified CI floor is lower,
    # so the newline is requested through open() to keep CRLF verbatim on every host.
    with open(path, encoding="utf-8", newline="") as stream:
        return stream.read()


def derive_classification(line, prescriptive_context=False):
    """Classify a detected claim line from its current wording."""
    if QUALIFIER in line.lower():
        return "qualified_assertion"
    if prescriptive_context and not RUN_REF.search(line):
        return "not_a_completion_claim"
    if PASS_VERB.search(line) and not (PRESCRIBING.search(line) or NEGATING.search(line)):
        return "completion_claim"
    if RUN_REF.search(line) and PASS_VERB.search(line) and EMULATOR_SCOPE.search(line):
        return "completion_claim"
    return "not_a_completion_claim"


def prescriptive_spans(text):
    """Line ranges under a checklist/criteria heading, where a verdict states intent."""
    spans = []
    start = None
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("#"):
            if start is not None:
                spans.append((start, number - 1))
            start = number + 1 if CHECKLIST_HEADING.search(line) else None
    if start is not None:
        spans.append((start, len(text.splitlines())))
    return spans


def scoped_documents(register, root):
    root = Path(root)
    patterns = register.get("scope") or []
    found = set()
    for pattern in patterns:
        if any(ch in pattern for ch in "*?["):
            candidates = root.glob(pattern)
        else:
            candidates = [root / pattern]
        for path in candidates:
            if path.is_file() and path.suffix.lower() == ".md":
                found.add(path.relative_to(root).as_posix())
    return sorted(found)


def detected_claims(root, documents):
    """Every claim line the gate considers in scope, keyed by document."""
    root = Path(root)
    claims = []
    for document in documents:
        text = _text(root / document)
        spans = prescriptive_spans(text)
        inside_simulation = document.startswith("simulation/")
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped:
                continue
            # Within the simulation tree the path alone establishes emulator scope;
            # elsewhere a line must name an emulator or campaign subject.
            topical = inside_simulation or EMULATOR_SCOPE.search(stripped)
            if not (RUN_REF.search(stripped) or (topical and PASS_VERB.search(stripped))):
                continue
            context = any(start <= number <= stop for start, stop in spans)
            claims.append({"document": document, "line": number, "text": stripped,
                           "classification": derive_classification(stripped, context),
                           "run_refs": [m.group(0) for m in RUN_REF.finditer(stripped)]})
    return claims


def _git(root, *args):
    try:
        return subprocess.run(("git", *args), cwd=str(root), capture_output=True, text=True,
                              encoding="utf-8").returncode == 0
    except OSError:
        return False


def revision_resolves(root, revision, seen):
    if revision in seen:
        return seen[revision]
    ok = bool(HEX_REVISION.match(revision or "")) and _git(root, "cat-file", "-e", f"{revision}^{{commit}}")
    seen[revision] = ok
    return ok


def shallow_checkout(root):
    """Whether history is truncated, which makes an unresolved revision inconclusive."""
    try:
        completed = subprocess.run(("git", "rev-parse", "--is-shallow-repository"),
                                   cwd=str(root), capture_output=True, text=True, encoding="utf-8")
    except OSError:
        return False
    return completed.stdout.strip() == "true"


def validate_binding(binding, root, register, seen):
    """Check one binding record; return a list of errors."""
    errors = []
    binding_id = binding.get("id") or "<missing>"
    retention = binding.get("retention")
    if retention not in {"in_tree", "external"}:
        errors.append(f"{binding_id}: retention must be 'in_tree' or 'external'")
    run_id = binding.get("run_id", "")
    if not RUN_ID.match(str(run_id)):
        errors.append(f"{binding_id}: malformed run reference {run_id!r} (expected 6-20 digits)")
    revision = binding.get("revision", "")
    if not HEX_REVISION.match(str(revision)):
        errors.append(f"{binding_id}: malformed revision {revision!r} (expected 7-40 hex)")
    elif not revision_resolves(root, revision, seen):
        # A truncated checkout cannot answer this question. Naming the cause keeps a gate
        # misconfiguration from being recorded as a claim about a missing commit.
        caveat = ("; this checkout is shallow, so recorded revisions may be unfetched rather "
                  "than absent" if shallow_checkout(root) else "")
        errors.append(f"{binding_id}: revision {revision} does not resolve to a commit in this "
                      f"repository{caveat}")
    elif not _git(root, "merge-base", "--is-ancestor", revision, "HEAD"):
        errors.append(f"{binding_id}: revision {revision} is outside the lineage of this checkout")
    if RUN_ID.match(str(run_id)):
        url = str(binding.get("url", ""))
        if not url:
            errors.append(f"{binding_id}: binding records no url for run {run_id}")
        elif not url.rstrip("/").endswith("/actions/runs/" + str(run_id)):
            errors.append(f"{binding_id}: url does not name run {run_id}: {url!r}")
    workflow = binding.get("workflow", "")
    if not workflow or not (root / workflow).is_file():
        errors.append(f"{binding_id}: workflow {workflow!r} is not a file in the tree")
    if retention == "external":
        if binding.get("reproducible_in_tree") is not False:
            errors.append(f"{binding_id}: external binding must state reproducible_in_tree false")
        status = binding.get("status", "")
        if "NOT REPRODUCIBLE IN-TREE" not in status:
            errors.append(f"{binding_id}: external binding status must state NOT REPRODUCIBLE IN-TREE")
        if binding.get("artifact_digests"):
            errors.append(f"{binding_id}: external binding must not list in-tree artifact digests")
    else:
        digests = binding.get("artifact_digests") or []
        if not digests:
            errors.append(f"{binding_id}: in_tree binding records no artifact digests")
        for entry in digests:
            path, digest = entry.get("path", ""), entry.get("sha256", "")
            target = root / path
            if not DIGEST.match(str(digest)):
                errors.append(f"{binding_id}: {path} has a malformed SHA-256")
            if not target.is_file():
                errors.append(f"{binding_id}: retained artifact {path} is not present in the tree")
                continue
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            if actual != digest:
                errors.append(f"{binding_id}: {path} digest mismatch (register {digest}, actual {actual})")
            if not _git(root, "ls-files", "--error-unmatch", path):
                errors.append(f"{binding_id}: retained artifact {path} is not tracked by git")
    return errors


def _documents_claiming_binding(bindings, documents, root):
    """Map binding id -> documents that carry its marker, from the prose itself."""
    stated = {}
    for binding in bindings:
        marker = MARKER.format(binding_id=binding["id"])
        carriers = [d for d in documents if marker in _text(root / d)]
        stated[binding["id"]] = carriers
    return stated


def check(root=ROOT, register_path=None):
    root = Path(root).resolve()
    register_file = Path(register_path) if register_path else root / REGISTER
    if not register_file.is_file():
        return {"schema": SCHEMA, "valid": False,
                "errors": [f"missing evidence register: {register_file.relative_to(root) if register_file.is_relative_to(root) else register_file}"],
                "summary": {}}
    register = json.loads(_text(register_file))
    errors = []
    if register.get("schema") != SCHEMA:
        errors.append(f"register schema must be {SCHEMA}")
    documents = scoped_documents(register, root)
    if not documents:
        errors.append("register scope matched no documentation")
    bindings = {b.get("id"): b for b in register.get("bindings", []) if b.get("id")}
    for binding in register.get("bindings", []):
        errors.extend(validate_binding(binding, root, register, {}))
    carriers = _documents_claiming_binding(list(bindings.values()), documents, root)

    claims = detected_claims(root, documents)
    entries = register.get("claims", [])
    by_anchor = {}
    for entry in entries:
        anchor = (entry.get("anchor") or "").strip()
        by_anchor.setdefault((entry.get("document"), anchor), []).append(entry)

    for document in documents:
        text = _text(root / document)
        for claim in (c for c in claims if c["document"] == document):
            matches = by_anchor.get((document, claim["text"]), [])
            if not matches:
                errors.append(f"{document}:{claim['line']}: unregistered claim "
                              f"[{claim['classification']}] needs a register entry: {claim['text'][:120]}")
                continue
            if len(matches) > 1:
                errors.append(f"{document}: duplicate register entries anchor {claim['text'][:80]!r}")
                continue
            entry = matches[0]
            recorded = claim["line"]
            if entry.get("line") != recorded:
                errors.append(f"{document}: register line {entry.get('line')} {DRIFT_TOKEN} {recorded} "
                              f"for anchor {entry.get('anchor', '')[:60]!r}")
            derived = claim["classification"]
            if entry.get("classification") != derived:
                errors.append(f"{document}:{recorded}: register says {entry.get('classification')!r} "
                              f"but the current wording is {derived!r}")
            errors.extend(validate_claim_entry(entry, derived, document, bindings, carriers, root))

    for entry in entries:
        key = (entry.get("document"), (entry.get("anchor") or "").strip())
        if not any(c["document"] == key[0] and c["text"] == key[1] for c in claims):
            errors.append(f"stale register entry {entry.get('id')}: anchor no longer matches a "
                          f"detected claim in {entry.get('document')}")

    counts = {}
    for entry in entries:
        counts[entry.get("classification", "?")] = counts.get(entry.get("classification", "?"), 0) + 1
    drift = sum(1 for e in errors if DRIFT_TOKEN in e)
    report = {
        "schema": SCHEMA,
        "valid": not errors,
        "errors": errors,
        "line_drifts": drift,
        "summary": {
            "documents_scanned": len(documents),
            "claims_detected": len(claims),
            "register_entries": len(entries),
            "by_classification": counts,
            "bindings": len(bindings),
            "external_bindings": sum(1 for b in bindings.values() if b.get("retention") == "external"),
            "in_tree_bindings": sum(1 for b in bindings.values() if b.get("retention") == "in_tree"),
        },
        "limits": [
            "Offline gate: it does not query GitHub, so a bound run id is never confirmed as a real run.",
            "An external_ci_run binding states where evidence lives, not that the claim it supports is true.",
            "No simulation artifact is retained in-tree at this revision; in_tree bindings are unused.",
        ],
    }
    return report


def validate_claim_entry(entry, derived, document, bindings, carriers, root):
    errors = []
    claim_id = entry.get("id", "<missing>")
    resolution = entry.get("resolution")
    if derived == "not_a_completion_claim":
        if resolution != "none":
            errors.append(f"{claim_id}: {derived} must use resolution 'none'")
        reason = entry.get("reason") or ""
        if len(reason) < 25:
            errors.append(f"{claim_id}: not_a_completion_claim needs a reason of at least 25 characters")
        return errors
    if derived == "qualified_assertion":
        if resolution != "unretained_narration":
            errors.append(f"{claim_id}: qualified_assertion must use resolution 'unretained_narration'")
        if QUALIFIER not in entry.get("anchor", "").lower():
            errors.append(f"{claim_id}: qualified_assertion anchor must carry the {QUALIFIER!r} qualifier")
        return errors
    # completion_claim: the only accepted resolutions are a real artifact or a real run binding.
    binding = bindings.get(entry.get("binding"))
    if resolution not in {"retained_in_tree", "external_ci_run"}:
        errors.append(f"{claim_id}: completion claim has resolution {resolution!r}; "
                      "a claim must bind an in-tree artifact digest or an explicit CI run + revision")
        return errors
    if binding is None:
        errors.append(f"{claim_id}: resolution {resolution} names no binding in the register")
        return errors
    expected = {"retained_in_tree": "in_tree", "external_ci_run": "external"}[resolution]
    if binding.get("retention") != expected:
        errors.append(f"{claim_id}: resolution {resolution} contradicts binding retention "
                      f"{binding.get('retention')!r}")
    if document not in carriers.get(binding["id"], []):
        errors.append(f"{document}: claim {claim_id} is not marked with binding id {binding['id']} "
                      f"so the prose carries no machine-readable run + revision")
    elif binding.get("retention") == "external" and binding.get("status", "") not in _text(root / document):
        errors.append(f"{document}: binding {binding['id']} status token is absent from the document")
    return errors


def refresh_lines(root=ROOT, register_path=None):
    """Relocate every register entry's ``line`` from its anchor; change nothing else.

    Returns the relocated ids, the ids it refused to touch, and whether the file bytes
    changed. An anchor that matches zero or more than one detected claim keeps its old
    line, so a refresh can reconcile a moved claim but can never register a claim,
    resolve an ambiguous anchor, or hide a deleted assertion; the gate still reports all
    three.
    """
    root = Path(root).resolve()
    register_file = Path(register_path) if register_path else root / REGISTER
    original = register_file.read_bytes()
    register = json.loads(original.decode("utf-8"))
    index = {}
    for claim in detected_claims(root, scoped_documents(register, root)):
        index.setdefault((claim["document"], claim["text"]), []).append(claim)
    relocated, unmatched = [], []
    for entry in register.get("claims", []):
        matches = index.get((entry.get("document"), (entry.get("anchor") or "").strip()), [])
        if len(matches) != 1:
            unmatched.append(entry.get("id", "<missing>"))
            continue
        if entry.get("line") != matches[0]["line"]:
            relocated.append(f'{entry.get("id", "<missing>")}: '
                             f'{entry.get("line")} -> {matches[0]["line"]}')
            entry["line"] = matches[0]["line"]
    payload = (json.dumps(register, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    changed = payload != original
    if changed:
        register_file.write_bytes(payload)
    return {"relocated": relocated, "unmatched": unmatched, "changed": changed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--register", type=Path, default=None, help="override register path (fixtures)")
    parser.add_argument("--out", type=Path, default=None, help="write the JSON report here")
    parser.add_argument("--list", action="store_true", help="print every detected claim and its disposition")
    parser.add_argument("--refresh-lines", action="store_true",
                        help="relocate each register entry's line from its anchor, then run the gate")
    args = parser.parse_args(argv)
    if args.refresh_lines:
        refresh = refresh_lines(args.root, args.register)
        print(f"Register line refresh: {len(refresh['relocated'])} relocated, "
              f"file {'rewritten' if refresh['changed'] else 'unchanged'}")
        for entry in refresh["relocated"]:
            print("  relocated " + entry)
        for claim_id in refresh["unmatched"]:
            print(f"  refused {claim_id}: anchor matches no single detected claim", file=sys.stderr)
    report = check(args.root, args.register)
    if args.list:
        for document in scoped_documents(json.loads(_text(args.register or args.root / REGISTER)), args.root):
            for claim in detected_claims(args.root, [document]):
                print(f"{claim['document']}:{claim['line']} [{claim['classification']}] {claim['text'][:110]}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    summary = report["summary"]
    print(f"Simulation evidence claim gate: {'PASS' if report['valid'] else 'FAIL'}, "
          f"{len(report['errors'])} errors, {summary.get('claims_detected', 0)} claims detected "
          f"in {summary.get('documents_scanned', 0)} documents")
    for error in report["errors"]:
        print("  - " + error, file=sys.stderr)
    if report.get("line_drifts"):
        print(f"  repair ({report['line_drifts']} anchor(s) moved): {REFRESH_COMMAND} "
              "and commit the relocated register", file=sys.stderr)
    for limit in report.get("limits", []):
        print("  note: " + limit)
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
