# SPDX-License-Identifier: Apache-2.0
"""Measure `#include` direction inside `src/runtime/` against the declared layer model.

ARC-006 (docs/architecture/06-software-design.md section 1) states a layer table whose
"Must not depend on" column is a hard rule, and the sentence under it says the rule is
testable: "a header include from a portable module to Zephyr or a vendor SDK is a defect
(ZARC-TEC-001, ZARC-PL-002)". Until this module the repository asserted the rule and gated
nothing: docs/architecture/package-layering.md section 3.1 recorded that no gate parsed
`#include` directives in `src/runtime/` at all.

The census is exhaustive in the same shape as the Python package census. The model in
`docs/architecture/runtime-include-layers.json` declares, per layer, which include classes are
forbidden and which individual reach edges are permitted as reviewed exceptions carrying a
measured count. The gate fails when

* a file carries a forbidden include class no exception declares (a new violation),
* a declared exception matches no include any more (a stale exception),
* a declared exception's count drifts from the measured count (silent growth),
* a model layer matches no file, or a file under `src/runtime/` belongs to no model layer.

Nothing here compiles, configures or runs CMake: the scan is text-only over the C/C++ sources
in the tree, so it runs on any host.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MODEL_REL = "docs/architecture/runtime-include-layers.json"
SRC_REL = "src/runtime"
SCHEMA = "zarc.runtime-include-layers/1.0.0"
SOURCE_SUFFIXES = (".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh")

INCLUDE = re.compile(r'^\s*#\s*include\s*[<"](?P<target>[^">]+)[">]', re.MULTILINE)

# Classes come from the spelling of the directive, not from a guess about intent. The names
# line up with the "Depends on"/"Must not depend on" columns of ARC-006 section 1.
ZEPHYR_PREFIXES = ("zephyr/", "drivers/", "linker/", "devicetree")
VENDOR_PREFIXES = ("commonapi/", "silkit/", "google/", "absl/", "canopen/", "someip/",
                   "vsomeip", "eprosima", "rmw/", "rcl/", "openssl/")
POSIX_PREFIXES = ("sys/", "net/", "arpa/")
POSIX_NAMES = ("unistd.h", "fcntl.h", "errno.h", "poll.h", "pthread.h", "mman.h", "signal.h",
               "termios.h", "dirent.h", "select.h")
C_STANDARD = ("stdio.h", "stdlib.h", "string.h", "stdbool.h", "stddef.h", "stdint.h",
              "stdatomic.h", "limits.h", "float.h", "math.h", "inttypes.h", "time.h", "assert.h",
              "stdarg.h", "setjmp.h", "ctype.h", "uchar.h", "fenv.h")
CPP_STANDARD = ("array", "atomic", "chrono", "cstddef", "cstdint", "cstdio", "cstdlib",
                "cstring", "ctime", "cerrno", "charconv", "climits", "fstream", "iostream",
                "memory", "mutex", "optional", "stdexcept", "string", "thread", "tuple",
                "type_traits", "limits", "new", "algorithm", "functional", "vector", "map",
                "unordered_map", "utility", "sstream", "iomanip")


def classify(target: str) -> str:
    """The include class of one directive, from its spelling alone."""
    lowered = target.lower()
    if lowered.startswith("../") or "/../" in lowered or lowered.startswith("..\\"):
        return "parent_escape"
    if lowered.startswith(ZEPHYR_PREFIXES):
        return "zephyr"
    if lowered.startswith(VENDOR_PREFIXES):
        return "vendor_sdk"
    if lowered.startswith(POSIX_PREFIXES) or lowered in POSIX_NAMES:
        return "posix_host"
    if lowered in C_STANDARD:
        return "c_standard"
    if lowered in CPP_STANDARD:
        return "cpp_standard"
    if lowered.startswith("zarc/"):
        return "contract_api"
    return "tree_local"


def source_files(src: Path) -> list[Path]:
    return sorted(p for p in src.rglob("*") if p.is_file() and p.suffix in SOURCE_SUFFIXES)


def layer_for(rel: str, model: dict) -> str | None:
    """The declared layer a file belongs to: a name override, else the longest root match."""
    for override in model.get("name_overrides", ()):
        if _override_matches(rel, override):
            return override["layer"]
    best = None
    for layer in model["layers"]:
        for prefix in layer["roots"]:
            root = prefix.rstrip("/")
            if rel == root or rel.startswith(root + "/"):
                if best is None or len(root) > len(best[0]):
                    best = (root, layer["name"])
    return best[1] if best else None


def _override_matches(rel: str, override: dict) -> bool:
    under = override.get("under")
    if under and not rel.startswith(under.rstrip("/") + "/"):
        return False
    name = Path(rel).name
    return any(re.fullmatch(pattern, name) for pattern in override["patterns"])


def scan(model: dict, src: Path, base: Path | None = None) -> dict:
    """Every non-standard-library include in the tree, bucketed by layer and class.

    Paths are recorded relative to ``base`` (the repository root by default) because the
    model's layer roots and exception files are written in repository-relative form.
    """
    records = []
    unmodelled = []
    for path in source_files(src):
        if base is not None:
            rel = path.relative_to(base).as_posix()
        else:
            try:
                rel = path.relative_to(ROOT).as_posix()
            except ValueError:
                rel = path.relative_to(src.parent.parent).as_posix()
        layer = layer_for(rel, model)
        if layer is None:
            unmodelled.append(rel)
            continue
        for match in INCLUDE.finditer(path.read_text(encoding="utf-8", errors="replace")):
            target = match.group("target")
            kind = classify(target)
            if kind in ("c_standard", "cpp_standard"):
                continue
            records.append({"layer": layer, "file": rel, "include": target, "class": kind})
    counts: dict[str, Counter] = {}
    for record in records:
        counts.setdefault(record["layer"], Counter())[record["class"]] += 1
    return {"records": records, "layers": counts, "unmodelled": unmodelled}


def evaluate(model: dict, src: Path, base: Path | None = None) -> dict:
    """Compare the measured tree with the declared model and list every divergence."""
    measured = scan(model, src, base)
    layers = {layer["name"]: layer for layer in model["layers"]}
    violations = []
    for index, record in enumerate(measured["records"]):
        layer = layers[record["layer"]]
        if record["class"] in layer["forbidden"]:
            entry = dict(record)
            entry["index"] = index
            entry["reason"] = layer["forbidden_reason"][record["class"]]
            violations.append(entry)
    drift = []
    covered = set()
    for declared in model.get("exceptions", ()):
        matches = [v for v in violations if _covers(declared, v) and v["index"] not in covered]
        if not matches:
            drift.append({"state": "stale exception", "declared": declared})
            continue
        if len(matches) != declared["count"]:
            drift.append({"state": "exception count drift", "declared": declared,
                          "measured": len(matches)})
            continue
        covered.update(v["index"] for v in matches)
    violations = [v for v in violations if v["index"] not in covered]
    for layer in model["layers"]:
        counts = measured["layers"].get(layer["name"])
        if counts is None:
            if not layer.get("optional"):
                drift.append({"state": "layer matches no file", "layer": layer["name"]})
            continue
        for kind, expected in layer.get("expect_classes", {}).items():
            if counts.get(kind, 0) != expected:
                drift.append({"state": "class count drift", "layer": layer["name"],
                              "class": kind, "declared": expected, "measured": counts.get(kind, 0)})
    return {"measured": measured, "violations": violations, "divergences": drift,
            "unmodelled": measured["unmodelled"]}


def _covers(declared: dict, violation: dict) -> bool:
    return (declared["file"] == violation["file"]
            and declared["class"] == violation["class"]
            and declared.get("include") in (None, violation["include"]))


def payload(model: dict, result: dict, file_count: int) -> dict:
    return {
        "schema": SCHEMA,
        "runtime_root": model["runtime_root"],
        "sources_scanned": file_count,
        "includes_scanned": len(result["measured"]["records"]),
        "layers": {name: dict(counts) for name, counts in result["measured"]["layers"].items()},
        "violations": result["violations"],
        "model_divergences": result["divergences"],
        "unmodelled_files": result["unmodelled"],
        "verdict": "PASS" if _clean(result) else "FAIL",
    }


def _clean(result: dict) -> bool:
    return not (result["violations"] or result["divergences"] or result["unmodelled"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Census of #include direction in src/runtime/")
    parser.add_argument("--check", action="store_true", help="CI form: non-zero on divergence")
    parser.add_argument("--json", action="store_true", help="print the census as JSON")
    parser.add_argument("--src", default=str(ROOT / SRC_REL), help="runtime tree to scan")
    parser.add_argument("--model", default=str(ROOT / MODEL_REL), help="layer model to load")
    args = parser.parse_args(argv)
    model = json.loads(Path(args.model).read_text(encoding="utf-8"))
    if model.get("schema") != SCHEMA:
        print(f"Unsupported runtime include model schema: {model.get('schema')}", file=sys.stderr)
        return 2
    src = Path(args.src)
    result = evaluate(model, src)
    document = payload(model, result, len(source_files(src)))
    if args.json:
        print(json.dumps(document, sort_keys=True, indent=2))
    else:
        print(f"runtime include direction: {document['verdict']}"
              f" ({document['sources_scanned']} sources, {document['includes_scanned']} includes)")
        for layer in sorted(document["layers"]):
            body = ", ".join(f"{k}={v}" for k, v in sorted(document["layers"][layer].items()))
            print(f"  {layer}: {body}")
        for violation in document["violations"]:
            print(f"  VIOLATION {violation['file']}: includes <{violation['include']}> which is "
                  f"{violation['class']} for layer {violation['layer']}: {violation['reason']}")
        for finding in document["model_divergences"]:
            print(f"  MODEL {json.dumps(finding, sort_keys=True)}")
        for rel in document["unmodelled_files"]:
            print(f"  UNMODELLED {rel} belongs to no declared layer")
    return 1 if args.check and document["verdict"] != "PASS" else 0


if __name__ == "__main__":
    sys.exit(main())
