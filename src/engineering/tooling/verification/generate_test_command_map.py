# SPDX-License-Identifier: Apache-2.0
"""Publish the map from every test suite in the tree to the CI command that runs it.

Issue #1214 asks for an inventory of test entry points, discovery patterns and
workflow callers that stays true as the tree moves. A hand-kept table rots, so
this tool derives the whole map from the repository itself: it walks every
``test_*.py`` and reads the commands that GitHub Actions actually executes
(``.github/workflows``, ``.github/scripts``, ``docker``, CTest registration),
then reports which command reaches which suite.

The output is deterministic and carries no timestamp, so ``--check`` fails the
moment a workflow gains, loses or re-points a suite without the published map
being regenerated.

Usage:
    python3 -m engineering.tooling.verification.generate_test_command_map --write
    python3 -m engineering.tooling.verification.generate_test_command_map --check
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]

# Sources that hold commands CI really runs. Documentation command samples are
# deliberately excluded: a snippet in a design note executes nothing.
CI_SOURCE_DIRS = (".github/workflows", ".github/scripts", "docker")
CMAKE_GLOBS = ("CMakeLists.txt", "src/**/CMakeLists.txt", "simulation/**/CMakeLists.txt")

# Directories that never hold suites, whatever they are named.
SKIP_PARTS = {"__pycache__", "build", "node_modules", ".git", "dist"}

# A ``test_`` name that is not a suite. Every entry must state why it is exempt;
# tests/test_test_command_map.py requires this set to equal the measured set of
# unmapped files, so a genuinely new suite cannot be added here as a shortcut.
NAMED_NOT_SUITE = {
    "src/engineering/tooling/verification/test_category_gate.py":
        "a verification CLI whose subject is the positive/negative/boundary test-category "
        "plan, not a suite; its own behaviour is exercised by "
        "tests/test_test_category_gate.py",
}

SCHEMA = "zarc.test-command-map/1"
MARKDOWN_OUT = "docs/verification/test-command-map.md"
JSON_OUT = "docs/verification/test-command-map.json"

# The campaign's marker for a suite whose wait is bounded by a wall clock rather than an event
# [Z4::Z4-024]. tests/test_timing_dependency.py is the authority: it requires the marker on a
# comment line of every registered suite and holds the registration as an exact set. The map used
# to be unable to say which suites were timing-dependent - a reader had to open each one - because
# nothing here derived the label. Deriving it from the marker keeps the published statement a
# measurement: the map cannot name a suite the gate does not hold, and a suite cannot keep a
# marker the gate has dropped without this section changing.
TIMING_MARKER = "TIMING-DEPENDENT:"

DISCOVER_RE = re.compile(r"unittest\s+discover(?P<rest>[^\n]*)")
MODULE_RE = re.compile(r"-m\s+unittest\s+(?P<mods>[^\n|;&]+)")
PATH_RE = re.compile(r"(?P<path>(?:tests|simulation|src|examples)/[\w/.\-]+\.py)")
GLOB_RE = re.compile(r"(?P<dir>[\w/.\-]*(?:tests|simulation|src)[\w/.\-]*/)test_\*\.py")
CTEST_RE = re.compile(r"add_test\s*\(\s*NAME\s+(\S+)[^)]*?(?P<path>[\w/${}.\-]*test_[\w.\-]+\.py)")


def repo_root() -> Path:
    root = REPO_ROOT
    if not (root / "pyproject.toml").is_file():
        raise SystemExit(f"generate_test_command_map needs a repository root containing pyproject.toml; {root} is not one")
    return root


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def suites(root: Path) -> list[str]:
    out = []
    for path in root.rglob("test_*.py"):
        if SKIP_PARTS.intersection(path.parts):
            continue
        out.append(rel(root, path))
    return sorted(out)


def ci_sources(root: Path) -> dict[str, str]:
    files: list[Path] = []
    for sub in CI_SOURCE_DIRS:
        base = root / sub
        if base.is_dir():
            files.extend(p for p in sorted(base.iterdir())
                         if p.is_file() and p.suffix in {".yml", ".yaml", ".sh", ".ps1", ".py"})
    for pattern in CMAKE_GLOBS:
        files.extend(sorted(root.glob(pattern)))
    sources = {}
    for path in files:
        name = rel(root, path)
        if SKIP_PARTS.intersection(path.parts):
            continue
        sources[name] = path.read_text(encoding="utf-8", errors="replace")
    return sources


def package_chain_ok(root: Path, top_parts: list[str], parts: list[str]) -> bool:
    """unittest imports what it discovers, so every directory between the top dir and
    the suite's own directory must be a package."""
    for depth in range(len(top_parts), len(parts) - 1):
        if not (root / "/".join(parts[: depth + 1]) / "__init__.py").is_file():
            return False
    return True


def discover_option(rest: str, flag: str, default=None):
    hit = re.search(rf"^-{flag}\s+(\S+)", rest) or re.search(rf"\s-{flag}\s+(\S+)", " " + rest)
    return hit.group(1).strip("'\"") if hit else default


def collect_rules(root: Path, sources: dict[str, str]) -> tuple[list[dict], dict[str, list[str]]]:
    discoveries: list[dict] = []
    named: dict[str, list[str]] = {}
    for src, text in sources.items():
        cmake_base = src.rsplit("/", 1)[0] if src.endswith("CMakeLists.txt") else ""
        for line in text.splitlines():
            stripped = line.strip()
            # A comment is not a command. Every scanned source language here - YAML workflow files,
            # shell, CMake - spells comments with a leading `#`, and prose inside a step's comment
            # block used to be parsed as an invocation: measured 2026-12-19, an explanatory comment in
            # `verify-architecture.yml` quoting the campaign's discovery line registered a real
            # discovery rule for that workflow and moved 218 suites out of `aggregate_only` in one
            # generated artifact, i.e. the map claimed a gate executes suites it never runs.
            if stripped.startswith("#"):
                continue
            if "unittest" in stripped and "discover" in stripped:
                found = DISCOVER_RE.search(stripped)
                if found is None:
                    continue
                rest = found.group("rest")
                start = discover_option(rest, "s")
                if start is None:
                    continue
                discoveries.append({
                    "kind": "unittest-discover",
                    "start": start.strip("./"),
                    "top": (discover_option(rest, "t") or start).strip("./"),
                    "pattern": (discover_option(rest, "p") or "test_*.py").strip("./"),
                    "source": src,
                    "command": stripped,
                })
            mods = MODULE_RE.search(stripped)
            if mods and "discover" not in stripped:
                for token in mods.group("mods").split():
                    if token.startswith("-"):
                        continue
                    if re.fullmatch(r"(?:tests|simulation|src)(?:\.[\w]+)+", token):
                        path = token.replace(".", "/") + ".py"
                        named.setdefault(path, []).append(f"{src} (module)")
            if "pytest" in stripped:
                for hit in PATH_RE.finditer(stripped):
                    path = hit.group("path")
                    if path.endswith(".py"):
                        named.setdefault(path, []).append(f"{src} (pytest)")
                    else:
                        discoveries.append({"kind": "pytest-dir", "start": path.strip("./"),
                                            "top": path.strip("./"), "pattern": "test_*.py",
                                            "source": f"{src} (pytest)", "command": stripped})
            for hit in GLOB_RE.finditer(stripped):
                d = hit.group("dir").strip("./").rstrip("/")
                discoveries.append({"kind": "shell-glob", "start": d, "top": d,
                                    "pattern": "test_*.py", "source": f"{src} (glob)", "command": stripped})
            if "python" in stripped and "add_test" not in stripped and "pytest" not in stripped:
                for hit in PATH_RE.finditer(stripped):
                    named.setdefault(hit.group("path"), []).append(src)
            ctest = CTEST_RE.search(stripped)
            if ctest:
                leaf = ctest.group("path").replace("${CMAKE_CURRENT_SOURCE_DIR}/", "")
                named.setdefault((Path(cmake_base) / leaf).as_posix(), []).append(f"{src} (ctest)")
    return discoveries, named


def timing_dependency_notes(path: Path) -> list[str]:
    """The `TIMING-DEPENDENT:` reasons a file carries, in order, comment lines only.

    A marker inside a docstring or a string literal is not a label at a use site, which is the
    rule `tests/test_timing_dependency.py` enforces in the other direction; the same filter here
    stops that gate's own file - which quotes the marker to explain it - from being published as
    a timing-dependent suite.
    """
    notes = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if stripped.startswith("#") and TIMING_MARKER in stripped:
            reason = stripped.split(TIMING_MARKER, 1)[1].strip()
            if reason:
                notes.append(reason)
    return notes


def timing_dependencies(root: Path) -> list[dict]:
    """Every file under `tests/` that bounds a wait on the real clock, with its own explanation."""
    out = []
    base = root / "tests"
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*.py")):
        if SKIP_PARTS.intersection(path.parts):
            continue
        notes = timing_dependency_notes(path)
        if notes:
            out.append({"path": rel(root, path), "markers": len(notes), "note": notes[0],
                        "suite": path.name.startswith("test_")})
    return out


def build_map(root: Path) -> dict:
    discoveries, named = collect_rules(root, ci_sources(root))
    timing = timing_dependencies(root)
    mapping: dict[str, list[str]] = {}
    for suite in suites(root):
        executors = sorted(set(named.get(suite, [])))
        parts = suite.split("/")
        for rule in discoveries:
            start = rule["start"]
            if not start:
                continue
            prefix = start.split("/")
            if parts[: len(prefix)] != prefix:
                continue
            if not fnmatch.fnmatch(parts[-1], rule["pattern"]):
                continue
            if rule["kind"] == "unittest-discover":
                top = [] if rule["top"] in (".", "") else rule["top"].split("/")
                if not package_chain_ok(root, top, parts):
                    continue
            executors.append(f"{rule['source']} ({rule['kind']})")
        mapping[suite] = sorted(set(executors))
    uncovered = sorted(s for s, e in mapping.items() if not e)
    counts: dict[str, dict[str, int]] = {}
    for suite, executors in mapping.items():
        group = "/".join(suite.split("/")[:2]) if "/" in suite else suite
        bucket = counts.setdefault(group, {"suites": 0, "specialized": 0, "aggregate_only": 0})
        bucket["suites"] += 1
        if len(executors) > 1:
            bucket["specialized"] += 1
        if len(executors) == 1 and "full-python-campaign.sh" in executors[0]:
            bucket["aggregate_only"] += 1
    return {
        "schema": SCHEMA,
        "totals": {
            "suites": len(mapping),
            "suites_under_tests": sum(1 for s in mapping if s.startswith("tests/")),
            "discovery_rules": len(discoveries),
            "suites_with_no_executor": len(uncovered),
            "suites_marked_timing_dependent": sum(1 for t in timing if t["suite"]),
            "files_marked_timing_dependent": len(timing),
            "suites_with_one_executor": sum(1 for e in mapping.values() if len(e) == 1),
            "suites_only_in_aggregate_campaign": sum(
                1 for e in mapping.values() if len(e) == 1 and "full-python-campaign.sh" in e[0]),
            "ci_source_files": len(ci_sources(root)),
        },
        "exemptions": {s: NAMED_NOT_SUITE[s] for s in uncovered if s in NAMED_NOT_SUITE},
        "uncovered_unexempt": [s for s in uncovered if s not in NAMED_NOT_SUITE],
        "discovery_rules": discoveries,
        # Measured from the suite sources, so a stale label is impossible: the map is published
        # from the same bytes the timing gate reads.
        "timing_dependent": timing,
        "by_directory": {k: counts[k] for k in sorted(counts)},
        "suites": mapping,
    }


def declared_coverage_pin() -> str:
    """The version the verification lock actually pins, read at render time. The map states it,
    so a hard-coded literal would turn every coverage bump into a false claim in a generated
    artifact; tests/test_dependency_campaign_pins.py compares the two."""
    lock = REPO_ROOT / ".github" / "dependencies" / "verification-requirements.txt"
    if not lock.is_file():
        return "unpinned"
    for line in lock.read_text(encoding="utf-8").splitlines():
        if line.startswith("coverage=="):
            return line.split()[0].partition("==")[2]
    return "unpinned"


COVERAGE_FLOOR_REL = "src/engineering/tooling/quality/coverage-floor.json"


def declared_coverage_floor() -> dict:
    """The floor record as it actually stands, read at render time.

    The map's coverage paragraph states whether a floor is committed, so the prose
    used to be three hard-coded literals: "still has no floor", "No floor is
    committed yet" and "records `NOT MEASURED`". None of them is derived, so all
    three kept asserting an unmeasured state after `cd2619e3b` adopted a measured
    floor of 2.6 percent - a false statement in a published artifact that
    `test_published_map_equals_a_fresh_derivation` cannot catch, because it
    compares the file against the same literal template (PRD-215). Only the floor
    record can say which state holds, so the paragraph now asks it. A missing or
    malformed record degrades to an unknown status rather than a claim.
    """
    unknown = {"status": "UNAVAILABLE", "line_floor": None, "measured_percent": None}
    try:
        document = json.loads((REPO_ROOT / COVERAGE_FLOOR_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return unknown
    if not isinstance(document, dict):
        return unknown
    measured = None
    history = document.get("history")
    if isinstance(history, list) and history and isinstance(history[-1], dict):
        measured = history[-1].get("measured_percent")
    if measured is None and isinstance(document.get("measurement"), dict):
        measured = document["measurement"].get("python_line_percent")
    return {"status": document.get("status"), "line_floor": document.get("line_floor"),
            "measured_percent": measured}


def coverage_floor_prose() -> list:
    """The 'Limits of this map' coverage bullet, worded from the floor record."""
    floor = declared_coverage_floor()
    status = floor["status"]
    line_floor = floor["line_floor"]
    measured = floor["measured_percent"]
    if status == "MEASURED" and isinstance(line_floor, (int, float)):
        opening = f"- Coverage is measured and carries a committed floor of {line_floor} percent."
        figure = f"a floor of `{line_floor}` percent"
        if measured is not None:
            figure += f" adopted from a measured `{measured}` percent"
        state = [
            f"  `src/engineering/tooling/quality/coverage-floor.json` records status `MEASURED` with",
            f"  {figure}; the gate refuses rather than inventing a number, so the published",
            "  figure moves only when an admitted run ratchets the floor upward.",
        ]
    else:
        opening = f"- Coverage is measured, and still has no floor (record status `{status}`)."
        state = [
            "  `src/engineering/tooling/quality/coverage-floor.json` does not hold a committed",
            "  `line_floor`, so the gate refuses rather than inventing a number, and no Python",
            "  statement or branch coverage figure exists to publish until an admitted run",
            "  bootstraps one.",
        ]
    return [
        opening,
        "  `pyproject.toml` declares `[tool.coverage.run]` and",
        "  `.github/dependencies/verification-requirements.txt` pins `coverage=="
        + declared_coverage_pin()
        + "`.",
        "  The `verify-coverage-ratchet` job of `verify-offline-review-gates.yml` installs",
        "  that lock and runs `engineering.tooling.quality.measure_coverage --check`, so a",
        "  committed floor that drops is a red consolidated run.",
        *state,
        "Nothing in `.github/` runs the `coverage` CLI directly (`-m coverage`, `pytest-cov`,",
        "`--cov`) because the measurement is driven through that module, and the one",
        "`--coverage` occurrence in `verify-native-core.yml` is the C `gcov` compiler flag",
        "over a single translation unit — a separate scope with no threshold asserted.",
    ]


def render_markdown(data: dict) -> str:
    totals = data["totals"]
    lines = [
        "# Test and command map",
        "",
        "Derived by `python3 -m engineering.tooling.verification.generate_test_command_map --write` from the",
        "commands the repository's own CI definitions execute, not from prose. `--check` regenerates",
        "and compares, so the map cannot drift away from the workflows. Issue #1214 exit evidence.",
        "",
        "## Measured totals",
        "",
        "| fact | value |",
        "|---|---|",
    ]
    for key, label in (
        ("suites", "`test_*.py` files in the tree"),
        ("suites_under_tests", "of those, under `tests/`"),
        ("discovery_rules", "discovery rules declared in CI sources"),
        ("suites_with_one_executor", "suites reached by exactly one command"),
        ("suites_only_in_aggregate_campaign", "suites whose only command is the aggregate Python campaign"),
        ("suites_with_no_executor", "suites with no CI command"),
        ("suites_marked_timing_dependent", "suites whose wait is bounded by a real clock"),
        ("files_marked_timing_dependent", "files under `tests/` carrying that label"),
        ("ci_source_files", "CI source files parsed"),
    ):
        lines.append(f"| {label} | {totals[key]} |")
    lines += [
        "",
        "## How discovery is rooted",
        "",
        "Every `unittest discover` invocation that starts inside `tests/` passes `-t .`, which keeps",
        "`tests/platform` from shadowing the standard-library `platform` module. That rule is enforced",
        "by `tests/test_workflow_discovery_root.py`, which also scans the shell entry points where the",
        "commands are executed. This map re-states the measured counts; it does not replace that gate.",
        "",
        "## Suites per directory",
        "",
        "| directory | suites | reached by more than one command | only through the aggregate campaign |",
        "|---|---|---|---|",
    ]
    for directory, bucket in data["by_directory"].items():
        lines.append(f"| `{directory}` | {bucket['suites']} | {bucket['specialized']} | {bucket['aggregate_only']} |")
    lines += [
        "",
        "## Discovery rules in CI",
        "",
        "| start | top | pattern | declared in |",
        "|---|---|---|---|",
    ]
    for rule in sorted(data["discovery_rules"], key=lambda r: (r["source"], r["start"], r["pattern"])):
        lines.append(f"| `{rule['start']}` | `{rule['top']}` | `{rule['pattern']}` | `{rule['source']}` |")
    lines += [
        "",
        "## Suites with no CI command",
        "",
    ]
    if data["exemptions"]:
        for path, reason in sorted(data["exemptions"].items()):
            lines.append(f"- `{path}` - exempt, not a suite: {reason}.")
    if data["uncovered_unexempt"]:
        lines.append("")
        lines.append("Unmapped suites present (this is a failure condition):")
        for path in data["uncovered_unexempt"]:
            lines.append(f"- `{path}`")
    else:
        lines.append("Every other `test_*.py` in the tree is reached by at least one command above; the full")
        lines.append("per-suite executor list is in `test-command-map.json`.")
    lines += [
        "",
        "## Files labelled timing-dependent",
        "",
        "A suite is timing-dependent when a wait in it is bounded by a real clock rather than by an",
        "event or a fake clock. The label is read from the `TIMING-DEPENDENT:` comment each such file",
        "carries at its use site, so this table cannot name a suite the gate does not hold: the exact",
        "population and the registered reasons live in `tests/test_timing_dependency.py`, which fails",
        "when a wait is added, converted or removed without both records moving. Waits that can be",
        "made deterministic are converted instead, so what is listed here is the residual.",
        "",
        "| file | labels | discovered suite | what the real clock is the subject of |",
        "|---|---|---|---|",
    ]
    for entry in data["timing_dependent"]:
        lines.append(f"| `{entry['path']}` | {entry['markers']} | "
                     f"{'yes' if entry['suite'] else 'no - instrument script'} | {entry['note']} |")
    lines += [
        "",
        "## Limits of this map",
        "",
        "- It is static. Specifiers assembled at runtime, `--test-name-pattern` style subsetting and",
        "  job-level `if:` conditions are not modelled, so a listed command can still be skipped by a",
        "  workflow guard.",
        "- Reaching a suite is not the same as executing it: the heavyweight aggregate campaign job is",
        "  the only executor for the count shown above, so its prerequisites bound how much of the",
        "  inventory produces evidence in a given run.",
        *coverage_floor_prose(),
    ]
    return "\n".join(lines) + "\n"


def render_json(data: dict) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="publish the map into docs/verification")
    mode.add_argument("--check", action="store_true", help="fail if the published map is not current")
    parser.add_argument("--repo-root", default=None)
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve() if args.repo_root else repo_root()
    data = build_map(root)
    markdown = render_markdown(data)
    payload = render_json(data)
    md_path, json_path = root / MARKDOWN_OUT, root / JSON_OUT

    if args.check:
        stale = []
        for path, text in ((md_path, markdown), (json_path, payload)):
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(rel(root, path))
        if stale:
            print(f"test-command-map is stale: {', '.join(stale)} (run --write)")
            return 1
        if data["uncovered_unexempt"]:
            print("test-command-map has unmapped suites: " + ", ".join(data["uncovered_unexempt"]))
            return 1
        print(f"test-command-map current: {data['totals']['suites']} suites, "
              f"{data['totals']['discovery_rules']} discovery rules")
        return 0

    for path, text in ((md_path, markdown), (json_path, payload)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"test-command-map wrote {rel(root, md_path)} and {rel(root, json_path)}: "
          f"{data['totals']['suites']} suites, {data['totals']['suites_with_no_executor']} unmapped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
