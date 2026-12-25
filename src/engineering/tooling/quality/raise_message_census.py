# SPDX-License-Identifier: Apache-2.0
"""Count the raises a caller cannot act on, and refuse any growth of that number [Z2-004].

Measured over `*.py` in `src/engineering` at this revision: 4,193 `raise` statements and 3,238
of them carrying a literal string message. The register row counted 1,522 of those as
non-actionable using a length rule alone (three words or fewer, single argument); the same length
rule re-measured at this base gives 1,511, so the row's premise reproduces. Counting as this
tool does -- a bare string constant of three words or fewer that carries no field path (`:`), no
quoted value and no remediation verb -- gives 1,435 tree-wide over 551 tracked sources, and
333 of those sit in the 224 modules reachable from the command surface. The narrower number is the
one that matters: those 333 are the messages an engineer meets from `python -m engineering` or the
H0 exchange surface.

The acceptance for the register row is zero for that reachable set. Zero is not the measured
state, and this tool does not pretend otherwise: it records the measured baseline in
`raise-message-census.json` and fails when a change makes the reachable count *larger*, so the
debt can only shrink. Re-record with `--record` after a commit that improves it; the recorded
number is the ceiling, never a target to rediscover.

A message counts as unactionable when it is a bare string constant of three words or fewer and
carries no cue: no `:` naming a field, no quote character naming a value, and no remediation
verb. `raise ValueError(f"...")`, `raise SomeError(key, ...)` and any raise with a second
argument are excluded, because those already hand the reader something to act on.
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from pathlib import Path

from engineering.output_policy import Refusal, is_checkout
from engineering.tooling import output_bounded

ROOT = Path(__file__).resolve().parents[4]
BASELINE_REL = "src/engineering/tooling/quality/raise-message-census.json"
SCHEMA = "zarc.raise-message-census/1"
ENTRY_EXTRA = ("engineering.local_exchange.cli", "engineering.local_exchange.__main__")
GIT_TIMEOUT_SECONDS = 30
CUES = ("expected", "use ", "rerun", "re-run", "must ", "instead", "remove", "pass ",
        "install", "set ", "check ", "because")
WORD_LIMIT = 3


def tracked_python(directory: str) -> list[Path]:
    """The tracked sources under ``directory``, refused namingly when there is no repository.

    Outside a checkout ``git ls-files`` answers non-zero, and the raw ``CalledProcessError`` was the
    whole report an installed surface printed for `zarc quality raise-message-census`.
    """
    if not is_checkout(ROOT):
        raise Refusal("engineering.tooling.quality.raise_message_census",
                      "the census walks the Git index of this repository, which the installed wheel "
                      "does not carry",
                      expected="a run from a full source checkout of ZARC, or "
                               "engineering.output_policy.CHECKOUT_ROOT set to one")
    out = output_bounded(["git", "ls-files", directory], cwd=ROOT, timeout=GIT_TIMEOUT_SECONDS)
    return [ROOT / item for item in out.split() if item.endswith(".py")]


def parse(path: Path):
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return None


def _display(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def unactionable(path: Path) -> list[dict]:
    """Every single-argument raise whose literal message names nothing and cues nothing."""
    tree = parse(path)
    if tree is None:
        return []
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
            continue
        args = node.exc.args
        if len(args) != 1 or not isinstance(args[0], ast.Constant):
            continue
        message = args[0].value
        if not isinstance(message, str) or not message.strip():
            continue
        if len(message.split()) > WORD_LIMIT:
            continue
        lowered = message.lower()
        if any(cue in lowered for cue in CUES) or ":" in message or "'" in message:
            continue
        found.append({"file": _display(path), "line": node.lineno,
                      "message": message})
    return found


def command_modules() -> list[str]:
    """Every module the unified dispatcher can execute, plus the exchange entry points."""
    from engineering.tooling.catalog import TOOLS

    modules = [tool.module for tool in TOOLS.values() if tool.executable]
    return sorted(set(modules) | set(ENTRY_EXTRA))


def module_path(dotted: str) -> Path | None:
    """The module file for a dotted or slash-separated `engineering/...` path."""
    path = ROOT / "src" / (dotted.replace(".", "/") + ".py")
    return path if path.is_file() else None


def reachable_modules() -> list[Path]:
    """The transitive `engineering.*` import closure of the command surface.

    Relative imports are resolved from the including file's package, which is how the
    repository's own package-layering census treats them; stdlib and third-party edges are
    ignored because they contribute no message of ours.
    """
    seen: set[Path] = set()
    queue = [module for module in (module_path(name) for name in command_modules()) if module]
    while queue:
        path = queue.pop()
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        tree = parse(path)
        if tree is None:
            continue
        for node in ast.walk(tree):
            for dotted in _engineering_imports(node, path):
                target = module_path(dotted)
                if target:
                    queue.append(target)
                else:
                    package = ROOT / "src" / Path(*dotted.split("/")) / "__init__.py"
                    if package.is_file():
                        queue.append(package)
    return sorted(seen)


def _engineering_imports(node, path: Path):
    if isinstance(node, ast.ImportFrom):
        if node.level:
            base = path.parent
            for _ in range(node.level - 1):
                base = base.parent
            prefix = base.relative_to(ROOT / "src").as_posix()
            if node.module:
                yield f"{prefix}/{node.module.replace('.', '/')}"
            for alias in node.names:
                yield f"{prefix}/{node.module.replace('.', '/')}/{alias.name}" if node.module \
                    else f"{prefix}/{alias.name}"
        elif node.module and node.module.startswith("engineering"):
            yield node.module.replace(".", "/")
    elif isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name.startswith("engineering"):
                yield alias.name.replace(".", "/")


def census() -> dict:
    every = tracked_python("src/engineering")
    reach = {p.relative_to(ROOT).as_posix() for p in reachable_modules()}
    tree = {}
    reachable = {}
    lengths = Counter()
    for path in every:
        found = unactionable(path)
        tree[path] = found
        if path.relative_to(ROOT).as_posix() in reach:
            reachable[path] = found
            lengths[path] = len(found)
    return {
        "schema": SCHEMA,
        "sources_scanned": len(every),
        "reachable_sources": len(reachable),
        "unactionable_tree": sum(len(v) for v in tree.values()),
        "unactionable_reachable": sum(len(v) for v in reachable.values()),
        "top_reachable": [{"file": p.relative_to(ROOT).as_posix(), "count": count}
                          for p, count in lengths.most_common(10)],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Census of non-actionable raise messages")
    parser.add_argument("--json", action="store_true", help="print the census as JSON")
    parser.add_argument("--record", action="store_true",
                        help="write the measured reachable count as the ceiling")
    parser.add_argument("--check", action="store_true",
                        help="fail when the reachable count exceeds the recorded ceiling")
    parser.add_argument("--baseline", default=str(ROOT / BASELINE_REL))
    args = parser.parse_args(argv)
    measured = census()
    if args.json:
        print(json.dumps(measured, sort_keys=True, indent=2))
    else:
        print(f"raise message census: {measured['unactionable_tree']} tree-wide, "
              f"{measured['unactionable_reachable']} reachable from the command surface "
              f"(over {measured['sources_scanned']} sources, "
              f"{measured['reachable_sources']} of them reachable)")
    baseline_path = Path(args.baseline)
    if args.record:
        document = dict(measured, recorded_ceiling=measured["unactionable_reachable"])
        baseline_path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n",
                                 encoding="utf-8", newline="\n")
        print(f"recorded ceiling {document['recorded_ceiling']} in {args.baseline}")
        return 0
    if args.check:
        if not baseline_path.is_file():
            print(f"no recorded ceiling at {args.baseline}; run with --record", file=sys.stderr)
            return 1
        ceiling = json.loads(baseline_path.read_text(encoding="utf-8"))["recorded_ceiling"]
        if measured["unactionable_reachable"] > ceiling:
            print(f"REGRESSION: {measured['unactionable_reachable']} reachable non-actionable "
                  f"messages exceed the recorded ceiling of {ceiling}; name the offending field "
                  "and the expected condition in the new message instead of adding it")
            return 1
        if measured["unactionable_reachable"] < ceiling:
            print(f"IMPROVED: {measured['unactionable_reachable']} is below the recorded ceiling "
                  f"of {ceiling}; re-record it with --record so the new number is the ceiling")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
