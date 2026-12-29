"""Revision-bound review inventory, coding checks and static-analysis evidence."""
# SPDX-License-Identifier: Apache-2.0
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
from engineering.output_policy import resolve_report_path
from engineering.local_exchange.serialization import (duplicate_key_rejector, git_blob_sha1,
                                                      sha256_bytes)
import sys

CODE = {".py", ".c", ".cpp", ".h", ".hpp", ".js", ".mjs", ".cjs", ".sh", ".S", ".ld", ".css"}
NATIVE = {".c", ".cpp", ".h", ".hpp"}
VENDOR = {"website/vendor/gltf-loader.min.js", "website/vendor/three.min.js"}
MISRA = {"MISRA C:2025", "MISRA C++:2023 TC1:2026"}


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def identity(root):
    if git(root, "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none"):
        raise ValueError("tracked checkout is not clean")
    return git(root, "rev-parse", "HEAD").decode("ascii").strip()


def coding_findings(raw, suffix):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["source must be UTF-8"]
    findings = []
    if "\x00" in text or text.startswith("\ufeff"):
        findings.append("NUL or UTF-8 BOM")
    if "\r" in text or (text and not text.endswith("\n")):
        findings.append("use LF and a final newline")
    for number, line in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), 1):
        if line.endswith((" ", "\t")):
            findings.append(f"{number}: trailing whitespace")
        if suffix == ".py" and "\t" in line[:len(line) - len(line.lstrip(" \t"))]:
            findings.append(f"{number}: tab indentation")
    return findings


def cleanup_findings(name):
    """Report unambiguously local or generated files in the tracked tree."""
    parts = name.split("/")
    filename = parts[-1]
    findings = []
    if parts[0] == "build" or name.startswith("website/local-assets/"):
        findings.append("generated or local output")
    if any(part in {"__pycache__", ".venv", ".pytest_cache", "htmlcov"}
           or part.endswith(".egg-info") for part in parts[:-1]):
        findings.append("local Python or coverage output")
    if (filename.endswith((".pyc", ".pyo", ".swp", ".swo", "~"))
            or filename in {".DS_Store", "Thumbs.db", ".coverage"}
            or filename.startswith(".coverage.")):
        findings.append("local temporary or cache file")
    return findings


def identical_blob_groups(files):
    """Identical bytes warrant review, not automatic deletion."""
    groups = {}
    for row in files:
        groups.setdefault(row["blob"], []).append(row["path"])
    return [sorted(paths) for _, paths in sorted(groups.items()) if len(paths) > 1]


def inventory(root):
    revision = identity(root)
    files = []
    for entry in git(root, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        name = raw_path.decode("utf-8")
        path = root / name
        if mode not in ("100644", "100755") or kind != "blob" or path.is_symlink():
            raise ValueError(f"unsupported tracked object: {name}")
        raw = path.read_bytes()
        actual = git_blob_sha1(raw)
        if actual != blob:
            raise ValueError(f"Git object mismatch: {name}")
        try:
            text = raw.decode("utf-8")
            lines = None if "\x00" in text else len(text.splitlines())
        except UnicodeDecodeError:
            lines = None
        suffix = path.suffix
        findings = coding_findings(raw, suffix) if suffix in CODE and name not in VENDOR else []
        files.append({"path": name, "blob": blob, "git_mode": mode, "bytes": len(raw),
                      "lines": lines, "native": suffix in NATIVE,
                      "coding": "EXTERNAL" if name in VENDOR else
                      ("FAIL" if findings else "PASS") if suffix in CODE else "NOT APPLICABLE",
                      "coding_findings": findings, "cleanup_findings": cleanup_findings(name)})
    if not files or identity(root) != revision:
        raise ValueError("empty or changed inventory")
    return revision, files


def coverage(files):
    """Distinguish hygiene-checked, external and unmeasured tracked files."""
    def suffix(row):
        return Path(row["path"]).suffix or "(none)"
    formats = Counter(suffix(row) for row in files)
    unmeasured = Counter(suffix(row) for row in files if row["coding"] == "NOT APPLICABLE")
    external = Counter(suffix(row) for row in files if row["coding"] == "EXTERNAL")
    return {"tracked_files": len(files), "by_format": dict(sorted(formats.items())),
            "hygiene_checked": sum(row["coding"] in ("PASS", "FAIL") for row in files),
            "unmeasured_formats": dict(sorted(unmeasured.items())),
            "unmeasured_files": sum(unmeasured.values()),
            "external_formats": dict(sorted(external.items())),
            "external_files": sum(external.values()),
            "coding_scope": "Encoding, newline, whitespace and indentation hygiene only; "
                            "language-specific coding standards require separate evidence."}


strict_object = duplicate_key_rejector(lambda key: "duplicate JSON field: " + key)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=strict_object)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def attestations(revision, files, supplied):
    """Validate declared attestations, not reviewer identity or underlying evidence."""
    if not isinstance(supplied, dict) or supplied.get("source_commit") != revision:
        raise ValueError("attestation revision mismatch")
    if set(supplied) - {"source_commit", "manual", "misra"}:
        raise ValueError("unknown attestation category")
    result = {}
    for category in ("manual", "misra"):
        expected = {row["path"]: row for row in files if category == "manual" or row["native"]}
        accepted = set()
        seen = set()
        records = supplied.get(category, [])
        if not isinstance(records, list):
            raise ValueError(f"{category}: attestation list required")
        for row in records:
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                raise ValueError(f"{category}: invalid attestation record")
            path = row["path"]
            if path not in expected or path in seen or row.get("blob") != expected[path]["blob"]:
                raise ValueError(f"{category}: invalid or stale record: {path}")
            seen.add(path)
            if not all(nonempty(row.get(key)) for key in ("reviewer", "evidence")):
                raise ValueError(f"{category}: missing attestation details: {path}")
            if category == "manual":
                lines = expected[path]["lines"]
                if ("lines" not in row or type(row["lines"]) is not type(lines)
                        or row["lines"] != lines):
                    raise ValueError(f"manual: incomplete line or artifact scope: {path}")
            else:
                standards = row.get("standards", [])
                if (not isinstance(standards, list) or not standards
                        or not all(isinstance(item, str) and item in MISRA for item in standards)
                        or len(set(standards)) != len(standards)):
                    raise ValueError(f"misra: invalid standards: {path}")
                suffix = Path(path).suffix
                required = {".c": "MISRA C:2025", ".cpp": "MISRA C++:2023 TC1:2026",
                            ".hpp": "MISRA C++:2023 TC1:2026"}.get(suffix)
                if required and required not in standards:
                    raise ValueError(f"misra: wrong language standard: {path}")
                if not all(nonempty(row.get(key)) for key in
                           ("configuration", "guideline_plan", "deviation_register", "scope_rationale")):
                    raise ValueError(f"misra: incomplete assessment evidence: {path}")
            decision = row.get("decision")
            if decision not in ("CLOSED", "OPEN"):
                raise ValueError(f"{category}: invalid decision: {path}")
            if decision == "CLOSED":
                accepted.add(path)
        pending = sorted(set(expected) - accepted)
        result[category] = {"expected": len(expected), "closed_attestations": len(accepted),
                            "pending": pending, "attestations_complete": not pending}
    return result



DISPOSITIONS = {"RETAIN", "REFACTOR", "RENAME", "RELOCATE", "CONSOLIDATE",
                "REPLACE", "COMPLETE", "REMOVE", "GENERATED", "CONTROLLED EVIDENCE"}


def review_dispositions(revision, files, supplied):
    """Account for exact tracked objects, not the truth of a reviewer's claims."""
    if (type(supplied) is not dict or set(supplied) != {"source_commit", "dispositions"}
            or supplied["source_commit"] != revision or type(supplied["dispositions"]) is not list):
        raise ValueError("invalid or stale disposition inventory")
    expected = {row["path"]: row for row in files}
    records = {}
    for row in supplied["dispositions"]:
        if (type(row) is not dict or set(row) != {"path", "blob", "git_mode", "bytes",
                                               "disposition", "owner", "evidence", "reason",
                                               "decision"}
                or type(row["path"]) is not str):
            raise ValueError("invalid disposition record")
        path = row["path"]
        if path not in expected or path in records:
            raise ValueError("unexpected or repeated disposition path: " + path)
        source = expected[path]
        if (any(row[key] != source[key] for key in ("blob", "git_mode", "bytes"))
                or type(row["bytes"]) is not int):
            raise ValueError("stale disposition identity: " + path)
        if (type(row["disposition"]) is not str or row["disposition"] not in DISPOSITIONS
                or row["decision"] not in ("OPEN", "CLOSED")
                or not all(nonempty(row[key]) for key in ("owner", "evidence", "reason"))):
            raise ValueError("invalid disposition or evidence: " + path)
        records[path] = row
    missing = sorted(set(expected) - records.keys())
    unresolved = sorted(path for path, row in records.items() if row["decision"] != "CLOSED")
    return {"expected": len(expected), "classified": len(records), "missing": missing,
            "unresolved": unresolved, "dispositions_complete": not missing and not unresolved,
            "records": [records[path] for path in sorted(records)],
            "scope": "DECLARED REVIEW RECORDS; AUTHENTICATION NOT VERIFIED"}



def analysis_commands(files, python_executable=None):
    def paths(*suffixes):
        return ["./" + row["path"] for row in files if Path(row["path"]).suffix in suffixes
                and row["path"] not in VENDOR]

    common = ["cppcheck", "--error-exitcode=2", "--enable=warning,style,performance,portability",
              "--inconclusive", "-I", "src/runtime/core/include"]
    python = python_executable or ("/usr/bin/python3" if Path("/usr/bin/python3").is_file() else sys.executable)
    return {
        "python": ([python, "-m", "pyflakes"], paths(".py")),
        "javascript": (["eslint", "--no-config-lookup", "--no-inline-config", "--rule",
                        "{\"no-unreachable\":\"error\",\"no-dupe-keys\":\"error\",\"no-dupe-args\":\"error\",\"no-unsafe-finally\":\"error\"}"], paths(".js", ".mjs", ".cjs")),
        "shell": (["shellcheck", "--severity=warning"], paths(".sh")),
        "native_c": (common + ["--std=c11"], paths(".c")),
        "native_cpp": (common + ["--std=c++17"], paths(".cpp")),
        "misra_c_screening": (common + ["--std=c11", "--addon=misra"], paths(".c")),
    }


def analyze(root, out, files, jobs=3, python_executable=None):
    """Run independent analyzers concurrently with isolated evidence logs."""
    if type(jobs) is not int or not 1 <= jobs <= 6:
        raise ValueError("analysis jobs must be between 1 and 6")
    commands = analysis_commands(files, python_executable=python_executable)

    def run_one(entry):
        name, (command, paths) = entry
        log = out / (name + ".log")
        status = "NOT APPLICABLE"
        code = None
        with log.open("xb") as handle:
            if paths:
                try:
                    code = subprocess.run(command + paths, cwd=root, stdout=handle,
                                          stderr=subprocess.STDOUT, timeout=600, check=False).returncode
                    status = "PASS" if code == 0 else "FINDINGS OR ERROR"
                except (OSError, subprocess.TimeoutExpired) as exc:
                    handle.write(str(exc).encode("utf-8"))
                    status = "ERROR"
        return name, {"status": status, "exit_code": code, "command": command,
                      "paths": paths, "log_sha256": sha256_bytes(log.read_bytes())}

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(pool.map(run_one, commands.items()))


# The analyzer categories that `analysis_commands` declares, restated here as a suffix
# reading of the same inventory. Two independent readings on purpose: `analyze` records
# NOT APPLICABLE when its own path list is empty, and this says whether the inventory
# actually had files of that category for it to skip.
CATEGORY_SUFFIXES = {
    "python": {".py"},
    "javascript": {".js", ".mjs", ".cjs"},
    "shell": {".sh"},
    "native_c": {".c"},
    "native_cpp": {".cpp"},
    "misra_c_screening": {".c"},
}

# At least one analyzer must have opened a real file before the report may claim that
# static screening passed. An inventory that yields no analyzer scope at all is a
# measurement gap, not a clean screen.
MIN_EXECUTED_CATEGORIES = 1


def screening_verdict(static, files):
    """Decide `screening_pass` from analyzer evidence cross-checked against the inventory.

    A category counts only when it ran and was clean, or when it skipped and the
    inventory independently confirms that the tree holds no file of that category.
    """
    problems = []
    executed = 0
    for name, suffixes in sorted(CATEGORY_SUFFIXES.items()):
        row = static.get(name)
        if row is None:
            problems.append(name + ": no analyzer evidence recorded")
            continue
        expected = [entry["path"] for entry in files
                    if Path(entry["path"]).suffix in suffixes and entry["path"] not in VENDOR]
        status = row.get("status")
        if status == "PASS":
            if not row.get("paths"):
                problems.append(name + ": PASS recorded with an empty file list")
            else:
                executed += 1
        elif status == "NOT APPLICABLE":
            if expected:
                problems.append(name + f": skipped although the inventory carries "
                                       f"{len(expected)} file(s) of {sorted(suffixes)}")
        else:
            problems.append(f"{name}: status {status!r} is not a clean screen")
    unexpected = sorted(set(static) - set(CATEGORY_SUFFIXES))
    if unexpected:
        problems.append("analyzer categories not declared by this module: " + ", ".join(unexpected))
    if executed < MIN_EXECUTED_CATEGORIES:
        problems.append(f"only {executed} analyzer category(ies) actually ran; "
                        "no independent screen was performed on this tree")
    return {"screening_pass": not problems, "problems": problems, "categories_executed": executed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--attestations", type=Path)
    parser.add_argument("--dispositions", type=Path, help="Exact-revision per-file migration review records")
    parser.add_argument("--require-dispositions", action="store_true")
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--python-executable", help="explicit interpreter for pyflakes")
    parser.add_argument("--jobs", type=int, choices=range(1, 7), default=3,
                        help="maximum concurrent analyzers (default: 3)")
    parser.add_argument("--require-attestations", action="store_true")
    args = parser.parse_args()
    if args.require_attestations and not args.analyze:
        parser.error("completion gate requires --analyze")
    root = Path(__file__).resolve().parents[4]
    out = resolve_report_path(args.out, root, usage=parser.error)
    revision, files = inventory(root)
    supplied = load_json(args.attestations) if args.attestations else {"source_commit": revision}
    review = attestations(revision, files, supplied)
    disposition = review_dispositions(revision, files, load_json(args.dispositions) if args.dispositions
                                      else {"source_commit": revision, "dispositions": []})
    out.mkdir(parents=True, exist_ok=False)
    static = analyze(root, out, files, jobs=args.jobs, python_executable=args.python_executable) if args.analyze else {}
    if identity(root) != revision:
        raise ValueError("checkout changed during analysis")
    coding_pass = all(row["coding"] != "FAIL" for row in files)
    cleanup_pass = all(not row["cleanup_findings"] for row in files)
    screening = screening_verdict(static, files)
    static_pass = screening["screening_pass"]
    report = {"schema": "zarc.source-quality/2", "source_commit": revision, "files": files,
              "coverage": coverage(files),
              "review": review, "disposition_review": disposition,
              "coding_pass": coding_pass, "cleanup_pass": cleanup_pass,
              "identical_blob_groups": identical_blob_groups(files), "static_analysis": static,
              "screening_pass": static_pass, "screening": screening, "acceptance": "NOT RUN",
              "limitations": ["Attestations are not authenticated or independently approved.",
                              "Native headers need build-context analysis; Cppcheck uses a generic configuration.",
                              "MISRA C addon is partial screening, not MISRA C:2025 or C++ compliance.",
                              "Other languages and full rule coverage require separate evidence."]}
    with (out / "report.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    complete = all(row["attestations_complete"] for row in review.values())
    print(f"Coding hygiene: {coding_pass}; cleanup checks: {cleanup_pass}; "
          f"static screening: {static_pass} "
          f"({screening['categories_executed']} analyzer categories executed, "
          f"{len(screening['problems'])} problem(s) recorded); attestations: {complete}")
    return int(not coding_pass or not cleanup_pass or (args.analyze and not static_pass)
               or (args.require_attestations and not complete)
               or (args.require_dispositions and not disposition["dispositions_complete"]))


if __name__ == "__main__":
    raise SystemExit(main())
