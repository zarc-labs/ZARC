"""Revision-bound review inventory, coding checks and static-analysis evidence.

Two distinct claims are kept apart. The coding result is a hygiene result: encoding,
newline, whitespace and indentation. Language-specific coding-standard compliance is
not established by it, and the report says so where the result is reported. Formats
this tool does not examine are counted in the coverage section instead of disappearing
from the inventory.
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys

# Formats with an automated hygiene check, and the analyzer that covers them.
AUTOMATED = {".py": "python", ".c": "native_c", ".cpp": "native_cpp", ".h": "native_h",
             ".hpp": "native_cpp", ".js": "javascript", ".mjs": "javascript",
             ".cjs": "javascript", ".sh": "shell", ".css": "stylesheet",
             ".S": "assembly", ".ld": "linker script"}
# Tracked formats this tool does not examine. They stay in the inventory with the
# check that would be required, so an unmeasured format is visible rather than absent.
FORMAT_FAMILY = {".md": "documentation", ".json": "structured data", ".txt": "plain text",
                 ".conf": "configuration", ".csv": "tabular data", ".robot": "test specification",
                 ".mmd": "diagram source", ".svg": "vector artwork", ".yml": "workflow",
                 ".yaml": "workflow", ".toml": "build configuration", ".xml": "package manifest",
                 ".ini": "configuration", ".cfg": "configuration", ".pdf": "binary document",
                 ".glb": "binary model", ".webp": "binary image", ".png": "binary image"}
CODE = set(AUTOMATED)
NATIVE = {".c", ".cpp", ".h", ".hpp"}
VENDOR = {"website/vendor/gltf-loader.min.js", "website/vendor/three.min.js"}
MISRA = {"MISRA C:2025", "MISRA C++:2023 TC1:2026"}
DEFAULT_INCLUDES = ("src/runtime/core/include",)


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
        actual = hashlib.sha1(f"blob {len(raw)}\0".encode("ascii") + raw,
                              usedforsecurity=False).hexdigest()
        if actual != blob:
            raise ValueError(f"Git object mismatch: {name}")
        try:
            text = raw.decode("utf-8")
            lines = None if "\x00" in text else len(text.splitlines())
        except UnicodeDecodeError:
            lines = None
        suffix = path.suffix
        findings = coding_findings(raw, suffix) if suffix in CODE and name not in VENDOR else []
        files.append({"path": name, "blob": blob, "lines": lines, "native": suffix in NATIVE,
                      "format_check": AUTOMATED.get(suffix),
                      "format_family": FORMAT_FAMILY.get(suffix),
                      "coding": "EXTERNAL" if name in VENDOR else
                      ("FAIL" if findings else "PASS") if suffix in CODE else "NOT APPLICABLE",
                      "coding_findings": findings, "cleanup_findings": cleanup_findings(name)})
    if not files or identity(root) != revision:
        raise ValueError("empty or changed inventory")
    return revision, files


def coverage(files):
    """Count what was and was not examined, so no tracked format is silently out of scope."""
    formats = Counter(Path(row["path"]).suffix.lower() or "(none)" for row in files)
    unmeasured = {fmt: count for fmt, count in sorted(formats.items()) if fmt not in AUTOMATED}
    return {"tracked_files": len(files),
            "by_format": dict(sorted(formats.items())),
            "automated_formats": sorted(AUTOMATED),
            "unmeasured_formats": unmeasured,
            "unmeasured_files": sum(unmeasured.values()),
            "coding_scope": ("Coding PASS establishes encoding, newline, whitespace and indentation "
                             "hygiene only; language-specific coding-standard compliance is a separate "
                             "activity that this tool does not establish."),
            "unmeasured_scope": ("Formats listed in unmeasured_formats are inside the repository "
                                 "inventory but outside every automated check in this tool.")}


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def attestations(revision, files, supplied):
    """Validate declared attestations, not reviewer identity or underlying evidence."""
    if supplied.get("source_commit") != revision:
        raise ValueError("attestation revision mismatch")
    result = {}
    for category in ("manual", "misra"):
        expected = {row["path"]: row for row in files if category == "manual" or row["native"]}
        accepted = set()
        seen = set()
        for row in supplied.get(category, []):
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


def analysis_commands(files, include_dirs=DEFAULT_INCLUDES):
    def paths(*suffixes):
        return ["./" + row["path"] for row in files if Path(row["path"]).suffix in suffixes
                and row["path"] not in VENDOR]

    common = ["cppcheck", "--error-exitcode=2", "--enable=warning,style,performance,portability",
              "--inconclusive"]
    for directory in include_dirs:
        common += ["-I", directory]
    return {
        # The selected project interpreter, never a fixed absolute path.
        "python": ([sys.executable, "-m", "pyflakes"], paths(".py")),
        "javascript": (["eslint", "--no-config-lookup", "--no-inline-config", "--rule",
                        "{\"no-unreachable\":\"error\",\"no-dupe-keys\":\"error\",\"no-dupe-args\":\"error\",\"no-unsafe-finally\":\"error\"}"], paths(".js", ".mjs", ".cjs")),
        "shell": (["shellcheck", "--severity=warning"], paths(".sh")),
        "native_c": (common + ["--std=c11"], paths(".c")),
        "native_cpp": (common + ["--std=c++17"], paths(".cpp")),
        "native_h": (common + ["--std=c11"], paths(".h")),
        "misra_c_screening": (common + ["--std=c11", "--addon=misra"], paths(".c")),
    }


def analyzer_identity(command):
    """Identify the analyzer that actually ran, without invoking it a second time.

    The executable is resolved through the same PATH lookup the run uses and hashed,
    so two records with the same command list can still be told apart by tool version.
    """
    executable = shutil.which(command[0])
    digest = None
    if executable and Path(executable).is_file():
        try:
            size = Path(executable).stat().st_size
            if size <= 32 * 1024 * 1024:
                digest = hashlib.sha256(Path(executable).read_bytes()).hexdigest()
        except OSError:
            digest = None
    identity = {"executable": executable, "executable_sha256": digest}
    if command[0] == sys.executable or Path(command[0]).name.startswith("python"):
        identity["reported_version"] = platform.python_version()
    else:
        identity["reported_version"] = None
    return identity


def analyze(root, out, files, jobs=3, include_dirs=DEFAULT_INCLUDES):
    """Run independent analyzers concurrently with isolated evidence logs."""
    if type(jobs) is not int or not 1 <= jobs <= 6:
        raise ValueError("analysis jobs must be between 1 and 6")
    commands = analysis_commands(files, include_dirs=include_dirs)

    def run_one(entry):
        name, (command, paths) = entry
        identity = analyzer_identity(command)
        resolved = [identity["executable"] or command[0], *command[1:]]
        log = out / (name + ".log")
        status = "NOT APPLICABLE"
        code = None
        with log.open("xb") as handle:
            if paths:
                try:
                    code = subprocess.run(resolved + paths, cwd=root, stdout=handle,
                                          stderr=subprocess.STDOUT, timeout=600, check=False).returncode
                    status = "PASS" if code == 0 else "FINDINGS OR ERROR"
                except (OSError, subprocess.TimeoutExpired) as exc:
                    handle.write(str(exc).encode("utf-8"))
                    status = "ERROR"
        return name, {"status": status, "exit_code": code, "command": resolved,
                      "declared_command": command, "analyzer": identity,
                      "paths": paths, "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest()}

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(pool.map(run_one, commands.items()))


def strict_object(pairs):
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError("duplicate JSON field: " + key)
        seen[key] = value
    return seen


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=strict_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--attestations", type=Path)
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--jobs", type=int, choices=range(1, 7), default=3,
                        help="maximum concurrent analyzers (default: 3)")
    parser.add_argument("--include", action="append", dest="includes",
                        help="include directory for native analysis (repeatable; default: "
                             + ", ".join(DEFAULT_INCLUDES) + ")")
    parser.add_argument("--require-attestations", action="store_true")
    args = parser.parse_args()
    if args.require_attestations and not args.analyze:
        parser.error("completion gate requires --analyze")
    root = Path(__file__).resolve().parents[4]
    out = args.out.resolve()
    if not out.is_relative_to(root / "build"):
        parser.error("output must be under build/")
    includes = tuple(args.includes or DEFAULT_INCLUDES)
    revision, files = inventory(root)
    supplied = load_json(args.attestations) if args.attestations else {"source_commit": revision}
    review = attestations(revision, files, supplied)
    out.mkdir(parents=True, exist_ok=False)
    static = analyze(root, out, files, jobs=args.jobs, include_dirs=includes) if args.analyze else {}
    if identity(root) != revision:
        raise ValueError("checkout changed during analysis")
    coding_pass = all(row["coding"] != "FAIL" for row in files)
    cleanup_pass = all(not row["cleanup_findings"] for row in files)
    static_pass = (any(row["status"] == "PASS" for row in static.values())
                   and all(row["status"] in ("PASS", "NOT APPLICABLE") for row in static.values()))
    report = {"schema": "zarc.source-quality/2", "source_commit": revision, "files": files,
              "review": review, "coding_pass": coding_pass, "cleanup_pass": cleanup_pass,
              "coverage": coverage(files),
              "analysis_configuration": {"include_dirs": list(includes), "jobs": args.jobs,
                                         "scope": ("Cppcheck runs with the declared include directories and a "
                                                   "single language standard per target; it is not the exact "
                                                   "per-target compilation configuration.")},
              "identical_blob_groups": identical_blob_groups(files), "static_analysis": static,
              "screening_pass": static_pass, "acceptance": "NOT RUN",
              "limitations": ["Attestations are not authenticated or independently approved.",
                              "Native headers need build-context analysis; Cppcheck uses a declared but generic configuration.",
                              "MISRA C addon is partial screening, not MISRA C:2025 or C++ compliance.",
                              "Formats listed under coverage.unmeasured_formats have no automated check here."]}
    with (out / "report.json").open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    complete = all(row["attestations_complete"] for row in review.values())
    print(f"Coding hygiene: {coding_pass}; cleanup checks: {cleanup_pass}; "
          f"static screening: {static_pass}; attestations: {complete}; "
          f"unmeasured files: {report['coverage']['unmeasured_files']}")
    return int(not coding_pass or not cleanup_pass or (args.analyze and not static_pass)
               or (args.require_attestations and not complete))


if __name__ == "__main__":
    raise SystemExit(main())
