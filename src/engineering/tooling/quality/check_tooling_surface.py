# SPDX-License-Identifier: Apache-2.0
"""Fail when the tool catalog and the entry points that really exist diverge.

The catalog in `engineering/tooling/catalog.py` is the only list of supported
ZARC commands. Two ways it can rot silently, both measured here rather than
assumed:

* the ``executable`` flag disagrees with the module's ``if __name__ ==
  "__main__":`` guard, in either direction. A guarded module flagged ``False``
  is unreachable through `zarc` even though CI runs it by raw module path; a
  flag of ``True`` on a module with no guard makes the dispatcher spawn a
  process that prints nothing and exits zero.
* a module under `src/engineering` grows a guard without appearing in the
  catalog or in the reviewed exclusion register, so a script becomes runnable
  with no documented boundary.

The exclusion register is deliberately a checked-in file with one entry per
module and a reason plus the test evidence that justifies it, so the register
is reviewable in a diff instead of being an unexplained count. Stale entries
fail too: an exclusion whose module has been deleted, or has since been
catalogued, is a lie about the tree.

Nothing here executes a catalogued module. The scan is AST-only.
"""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import sys

from engineering.tooling.catalog import TOOLS

SCHEMA = "zarc.uncatalogued-modules/1"

# parents: quality -> tooling -> engineering -> src -> repository root
REPO_ROOT = Path(__file__).resolve().parents[4]
ENGINEERING_SRC = "src/engineering"
TESTS_DIR = "tests"
CI_DIR = ".github"
CI_SUFFIXES = {".yml", ".yaml", ".sh", ".py"}
REGISTER_REL = Path("src/engineering/tooling/quality/uncatalogued-modules.json")

POLICY = (
    "Every module under src/engineering with a top-level `if __name__ == \"__main__\":`"
    " guard is either registered in engineering/tooling/catalog.py or listed here. An"
    " entry states why the module is not a supported developer command and the test files"
    " that reference it, found by scanning tests/ for the module name at the time the"
    " entry was written; [\"NONE\"] means the scan found nothing, which is recorded rather"
    " than guessed. Regenerate with `python -m engineering.tooling.quality"
    ".check_tooling_surface --scaffold` and review the diff; the live census is printed by"
    " running that gate without --scaffold, never copied into this file.")


def has_main_guard(path: Path) -> bool:
    """True when the module carries a real top-level ``if __name__ == "__main__":``."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except (OSError, SyntaxError) as error:  # unreadable is not executable
        print(f"Tooling surface gate: could not parse {path}: {error}", file=sys.stderr)
        return False
    for node in tree.body:
        if isinstance(node, ast.If):
            dumped = ast.dump(node.test)
            if "__name__" in dumped and "__main__" in dumped:
                return True
    return False


def module_dotted(path: Path, root: Path) -> str:
    """The import name of a file under ``src/``, e.g. ``engineering.tooling.catalog``."""
    relative = path.relative_to(root / "src").with_suffix("")
    return ".".join(relative.parts)


def scan_guarded(root: Path) -> list[str]:
    """Every importable module name under ``src/engineering`` with a real guard."""
    guarded = []
    for path in sorted((root / ENGINEERING_SRC).rglob("*.py")):
        if path.name == "__init__.py":
            continue
        if has_main_guard(path):
            guarded.append(module_dotted(path, root))
    return guarded


def _reference_pattern(name: str) -> re.Pattern[str]:
    key = name.rsplit(".", 1)[-1]
    target = name if key == "__main__" else key
    return re.compile(r"\b" + re.escape(target) + r"\b")


def build_reference_index(root: Path, directory: str,
                          suffixes: tuple[str, ...]) -> dict[str, set[str]]:
    """Map every identifier in every file under ``directory`` to the files using it.

    The register has dozens of entries; scanning the test tree once per entry
    made this gate take half a minute. One token pass makes the lookups free and
    is equivalent for identifier-shaped module names. ``__main__`` modules are
    not identifier-shaped once qualified, so they are matched literally by the
    caller instead.
    """
    index: dict[str, set[str]] = {}
    base = root / directory
    if not base.is_dir():
        return index
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix not in suffixes:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        relative = path.relative_to(root).as_posix()
        for token in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)):
            index.setdefault(token, set()).add(relative)
    return index


def referencing_files(root: Path, directory: str, name: str,
                     suffixes: tuple[str, ...],
                     index: dict[str, set[str]] | None = None) -> list[str]:
    """Paths under ``directory`` that plausibly name this module.

    Matching the bare last component would be wrong for short names: every test
    file mentions ``cli``, so the register would claim the whole suite exercises
    ``engineering.local_exchange.cli``. A file therefore has to name both the
    module and its parent package segment. A full dotted reference always
    satisfies both, and a ``__main__`` module is matched by its dotted name since
    the token would match every guarded file in the repository.
    """
    base = root / directory
    if not base.is_dir():
        return []
    parent, _, key = name.rpartition(".")
    if key == "__main__" or index is None:
        pattern = _reference_pattern(name)
        hits = []
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.suffix not in suffixes:
                continue
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            if pattern.search(text):
                hits.append(path.relative_to(root).as_posix())
        return hits
    named = index.get(key, set())
    namespace = parent.rpartition(".")[2] or parent
    if namespace and namespace != "engineering":
        named = named & index.get(namespace, set())
    return sorted(named)


def load_register(path: Path) -> dict[str, dict[str, object]]:
    """Parse the exclusion register into ``{module: entry}``."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema") != SCHEMA:
        raise ValueError(f"exclusion register schema is {document.get('schema')!r}, "
                         f"expected {SCHEMA!r}")
    entries = {}
    for entry in document.get("entries", []):
        module = entry.get("module")
        if not module or module in entries:
            raise ValueError(f"exclusion register entry is absent or duplicated: {module!r}")
        entries[module] = entry
    return entries


def build_findings(root: Path, register_path: Path | None = None,
                   test_index: dict[str, set[str]] | None = None) -> list[dict[str, str]]:
    """Every way the catalog, the guards and the exclusion register disagree."""
    register_path = register_path or root / REGISTER_REL
    if test_index is None:
        test_index = build_reference_index(root, TESTS_DIR, (".py",))
    findings: list[dict[str, str]] = []
    catalogued = {tool.module for tool in TOOLS.values()}

    for name, tool in sorted(TOOLS.items()):
        path = root / "src" / (tool.module.replace(".", "/") + ".py")
        if not path.is_file():
            findings.append({"kind": "catalog-target-missing", "subject": name,
                             "detail": f"{tool.module} has no source file"})
            continue
        guarded = has_main_guard(path)
        if tool.executable and not guarded:
            findings.append({"kind": "flag-without-guard", "subject": name,
                             "detail": f"{tool.module} is executable=True with no "
                                       "__main__ guard; the dispatcher would run a "
                                       "module that does nothing"})
        if guarded and not tool.executable:
            findings.append({"kind": "guard-without-flag", "subject": name,
                             "detail": f"{tool.module} has a __main__ guard but is "
                                       "executable=False, so no zarc command reaches it"})

    try:
        register = load_register(register_path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        return findings + [{"kind": "register-unreadable", "subject": str(register_path),
                            "detail": str(error)}]

    for name in scan_guarded(root):
        if name in catalogued:
            continue
        if name not in register:
            findings.append({"kind": "unregistered-guard", "subject": name,
                             "detail": "module has a __main__ guard, no catalog entry and "
                                       "no exclusion register entry"})
            continue
        entry = register[name]
        reason = str(entry.get("reason") or "").strip()
        if not reason:
            findings.append({"kind": "register-entry-unreasoned", "subject": name,
                             "detail": "exclusion entry carries no reason"})
        claimed = entry.get("exercised_by") or []
        if not isinstance(claimed, list) or not claimed:
            findings.append({"kind": "register-entry-unverified", "subject": name,
                             "detail": "exercised_by must be a non-empty list; use "
                                       '["NONE"] when the scan finds no test'})
            continue
        if claimed != ["NONE"]:
            live = set(referencing_files(root, TESTS_DIR, name, (".py",), test_index))
            for test in claimed:
                if not (root / test).is_file():
                    findings.append({"kind": "register-evidence-missing", "subject": name,
                                     "detail": f"claimed exercising test is gone: {test}"})
                elif test not in live:
                    findings.append({"kind": "register-evidence-stale", "subject": name,
                                     "detail": f"claimed test no longer names the module: {test}"})

    for name, entry in sorted(register.items()):
        if name in catalogued:
            findings.append({"kind": "exclusion-now-catalogued", "subject": name,
                             "detail": "the catalog registers this module, so the exclusion "
                                       "entry is stale and must be removed"})
            continue
        path = root / "src" / (name.replace(".", "/") + ".py")
        if not path.is_file():
            findings.append({"kind": "stale-exclusion", "subject": name,
                             "detail": "excluded module no longer exists in the tree"})
            continue
        if not has_main_guard(path):
            findings.append({"kind": "exclusion-without-guard", "subject": name,
                             "detail": "excluded module has lost its __main__ guard"})
    return findings


def summary(root: Path, register_path: Path | None = None) -> dict[str, object]:
    """The measured census behind any verdict, so counts are never asserted blind."""
    register_path = register_path or root / REGISTER_REL
    register = {}
    try:
        register = load_register(register_path)
    except (OSError, ValueError, json.JSONDecodeError):
        register = {}
    guarded = scan_guarded(root)
    catalogued = {tool.module for tool in TOOLS.values()}
    return {
        "schema": SCHEMA,
        "catalog_entries": len(TOOLS),
        "catalog_executable": sum(1 for tool in TOOLS.values() if tool.executable),
        "guarded_modules": len(guarded),
        "guarded_and_catalogued": len([n for n in guarded if n in catalogued]),
        "exclusion_register_entries": len(register),
        "scan_root": str(root),
    }


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    default_root = root if root is not None else REPO_ROOT
    parser = argparse.ArgumentParser(
        description="Reconcile the tool catalog with the entry points in src/engineering.")
    parser.add_argument("--root", default=str(default_root),
                        help="repository root to measure (default: the checkout)")
    parser.add_argument("--register", default=None,
                        help="exclusion register path (default: the checked-in register)")
    parser.add_argument("--report", default=None,
                        help="also write the machine-readable findings JSON here")
    parser.add_argument("--scaffold", action="store_true",
                        help="print the register entries the current tree would need, then exit")
    args = parser.parse_args(argv)

    root_path = Path(args.root).resolve()
    if not (root_path / ENGINEERING_SRC).is_dir():
        print(f"Tooling surface gate: {root_path} has no {ENGINEERING_SRC}; "
              "run it from a source checkout.", file=sys.stderr)
        return 2
    register_path = Path(args.register).resolve() if args.register else root_path / REGISTER_REL

    if args.scaffold:
        catalogued = {tool.module for tool in TOOLS.values()}
        entries = []
        tests_index = build_reference_index(root_path, TESTS_DIR, (".py",))
        ci_index = build_reference_index(root_path, CI_DIR, tuple(CI_SUFFIXES))
        for name in scan_guarded(root_path):
            if name in catalogued:
                continue
            tests = referencing_files(root_path, TESTS_DIR, name, (".py",), tests_index)
            ci = referencing_files(root_path, CI_DIR, name, tuple(CI_SUFFIXES), ci_index)
            entries.append({"module": name,
                            "reason": scaffold_reason(name, tests, ci),
                            "exercised_by": tests or ["NONE"],
                            "invoked_by": ci})
        document = {"schema": SCHEMA, "policy": POLICY, "entries": entries}
        text = json.dumps(document, indent=2, sort_keys=True) + "\n"
        if args.report:
            Path(args.report).write_text(text, encoding="utf-8", newline="\n")
        print(text)
        return 0

    findings = build_findings(root_path, register_path)
    census = summary(root_path, register_path)
    payload = {"verdict": "FAIL" if findings else "PASS", "census": census,
               "findings": findings}
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.report:
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    if findings:
        print(json.dumps({"verdict": "FAIL", "findings": findings}, indent=2, sort_keys=True))
        print(json.dumps(census, sort_keys=True))
        return 1
    print(json.dumps(census, indent=2, sort_keys=True))
    return 0


def scaffold_reason(name: str, tests: list[str], ci: list[str]) -> str:
    """Deterministic reason text built only from what the scan actually found."""
    package = name.rsplit(".", 1)[0]
    if name.endswith(".__main__"):
        return (f"`python -m {package}` launcher; it delegates to the package's own cli "
                "module, which the unified dispatcher reaches directly, so the guard is an "
                "interpreter entry point rather than a catalogued operation.")
    evidence = []
    if ci:
        evidence.append("invoked by raw module path in " + ", ".join(ci))
    if tests:
        evidence.append("exercised by " + ", ".join(tests))
    if not evidence:
        evidence.append("no catalog entry, no test reference and no .github reference "
                        "found by this gate's scan")
    return (f"Internal {package} script, not a supported developer command: "
            + "; ".join(evidence) + ".")


if __name__ == "__main__":
    raise SystemExit(main())
