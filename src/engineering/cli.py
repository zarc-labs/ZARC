# SPDX-License-Identifier: Apache-2.0
"""Discover and execute the explicitly registered ZARC commands.

Works from a source checkout and from an installed wheel surface; see
``_resolve_root`` for how the two are told apart.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[2]

# The requirements baseline the checkout markers are named after. Kept literal
# so the dispatcher does not depend on the repository documents it is probing
# for; tests/test_release_version_consistency.py guards the same directory.
CHECKOUT_MARKER_DIRS = ("docs/requirements",)

# The record that names the requirements revision on its own axis, separate from
# the product version (README.md, docs/architecture/baseline.json).
BASELINE_RECORD = "docs/architecture/baseline.json"
COMMIT = re.compile(r"[0-9a-f]{40}")
NOT_RECORDED = "NOT RECORDED"


def _is_checkout(root: Path) -> bool:
    """True when ``root`` holds the repository documents the commands read."""
    return (root / "pyproject.toml").is_file() and all(
        (root / marker).is_dir() for marker in CHECKOUT_MARKER_DIRS)


def _resolve_root() -> tuple[str, Path]:
    """Classify the surface this dispatcher is running from.

    Returns ``("checkout", root)`` when a source checkout backs the commands,
    otherwise ``("installed", Path.cwd())``. An installed wheel puts
    ``engineering/cli.py`` under ``site-packages``, so the layout-derived parent
    is never a checkout; the package is importable there and module targets must
    still dispatch. Refusing every command on that path was the defect.
    """
    if _is_checkout(ROOT):
        return "checkout", ROOT
    here = Path.cwd()
    if _is_checkout(here):
        return "checkout", here
    return "installed", here


def _execute(target: list[str], args: list[str]) -> int:
    """Run a registered target on whichever surface this dispatcher is on.

    A module target (``-m <module>``) resolves from a checkout or from an
    installed wheel. A file target is a repository script that no wheel ships,
    so outside a checkout it is refused with the caller's next action instead of
    a bare 'complete source checkout' that nothing installed can satisfy.
    """
    mode, root = _resolve_root()
    if mode == "installed" and target and not target[0].startswith("-"):
        print(f"This ZARC command needs a source checkout: {target[0]} is a repository "
              "file, which the installed wheel does not ship. Run it from a checkout "
              "with `python -m engineering`, or use a module-backed command.",
              file=sys.stderr)
        return 2
    env = _environment(root) if mode == "checkout" else dict(os.environ)
    return subprocess.call([sys.executable, *target, *args], cwd=root, env=env)


def _requirements_verifier(root: Path) -> str:
    """The repository script behind `requirements verify`, resolved per surface."""
    return str(root / "docs/verify_requirements.py")


def _environment(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
    return env


def _product_version() -> str:
    """The declared product version, through the package's own single derivation.

    ``engineering.local_exchange.__version__`` reads ``pyproject.toml`` first and
    falls back to installed metadata only when no checkout authority is readable,
    so the console script cannot report a number the release-consistency gate does
    not already check.
    """
    from .local_exchange import __version__
    return __version__


def _source_commit(root: Path) -> str:
    """The commit this surface is running at, or ``NOT RECORDED``.

    An installed wheel carries no repository, and a runner may have no git, so the
    answer is reported as unknown rather than guessed from a build-time constant.
    """
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root,
                                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return NOT_RECORDED
    commit = result.stdout.strip()
    if result.returncode != 0 or not COMMIT.fullmatch(commit):
        return NOT_RECORDED
    return commit


def _requirements_revision(root: Path) -> str:
    """The requirements revision the baseline record names, or ``NOT RECORDED``.

    Read from ``docs/architecture/baseline.json``, which is the file
    ``engineering.tooling.architecture.verify_architecture`` checks, so the CLI does
    not invent a second authority for the number.
    """
    path = root / BASELINE_RECORD
    if not path.is_file():
        return NOT_RECORDED
    try:
        value = json.loads(path.read_text(encoding="utf-8"))["requirements_baseline"]["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return NOT_RECORDED
    return value if isinstance(value, str) and value else NOT_RECORDED


def version_report() -> dict:
    """The three numbers in play, measured from whichever surface is running."""
    mode, root = _resolve_root()
    return {
        "product": _product_version(),
        "requirements_revision": _requirements_revision(root),
        "source_commit": _source_commit(root),
        "surface": mode,
    }


def _version(args: list[str]) -> int:
    report = version_report()
    if args == ["--json"]:
        print(json.dumps(report, sort_keys=True))
        return 0
    if args:
        print(f"Unknown ZARC version option: {args[0]}", file=sys.stderr)
        return 2
    print(f"zarc-engineering {report['product']}")
    print(f"source commit: {report['source_commit']}")
    print(f"requirements revision: {report['requirements_revision']}")
    return 0


def _commands(domain: str) -> list[str]:
    result = {name.replace("_", "-") for name, tool in TOOLS.items()
              if tool.domain == domain and tool.executable}
    result.update(command for group, command in ALIASES if group == domain)
    if domain == "requirements":
        result.add("verify")
    return sorted(result)


def _help(domain: str | None = None) -> None:
    if domain:
        print(f"Usage: python -m engineering {domain} COMMAND [ARGS]")
        for name in _commands(domain):
            print(f"  {name}")
        return
    print("Usage: python -m engineering DOMAIN COMMAND [ARGS]")
    print("       python -m engineering exchange [ARGS]")
    print("       python -m engineering list")
    print("       python -m engineering --version [--json]")
    print("An installed distribution exposes this same dispatcher as the `zarc` command;")
    print("the commands still read repository documents, so run them from a checkout.")
    print("Domains:")
    for name in sorted({tool.domain for tool in TOOLS.values()}):
        print(f"  {name}")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        _help()
        return 0
    domain = args.pop(0)
    if domain in ("--version", "-V", "version"):
        return _version(args)
    if domain == "list" and not args:
        for group in sorted({tool.domain for tool in TOOLS.values()}):
            _help(group)
        return 0
    if domain == "exchange":
        return _execute(["-m", "engineering.local_exchange"], args)
    if domain not in {tool.domain for tool in TOOLS.values()}:
        print(f"Unknown ZARC domain: {domain}", file=sys.stderr)
        return 2
    if not args or args[0] in ("-h", "--help"):
        _help(domain)
        return 0
    command = args.pop(0)
    if domain == "requirements" and command == "verify":
        return _execute([_requirements_verifier(_resolve_root()[1])], args)
    name = ALIASES.get((domain, command), command.replace("-", "_"))
    tool = TOOLS.get(name)
    if tool is None or tool.domain != domain or not tool.executable:
        print(f"Unknown ZARC command: {domain} {command}", file=sys.stderr)
        return 2
    if name in {"verify_architecture", "verify_clause_review",
                "verify_component_delegation"} and args == ["--help"]:
        print(f"Usage: python -m engineering {domain} {command} (no arguments)")
        return 0
    return _execute(["-m", tool.module], args)
