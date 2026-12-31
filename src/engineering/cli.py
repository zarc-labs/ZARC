# SPDX-License-Identifier: Apache-2.0
"""Discover and execute the explicitly registered ZARC commands.

Works from a source checkout and from an installed wheel surface; see
``_resolve_root`` for how the two are told apart.
"""
from __future__ import annotations

import ast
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
        "requirements_revision": _requirements_revision(root) if mode == "checkout" else NOT_RECORDED,
        "source_commit": _source_commit(root) if mode == "checkout" else NOT_RECORDED,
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


# Positive installed-surface measurements in docs/verification/clean-install-2026-12-31.json.
# Unknown module applicability is not a statement of support, nor a reason to block a
# potentially useful caller-supplied-input command. Known checkout-only modules fail closed.
INSTALLED_VERIFIED = frozenset({"authority", "contract"})
CHECKOUT_ONLY = frozenset({
    "verify_architecture", "gen_architecture_traceability", "verify_deployed_site",
})


def _installed_status(domain: str, command: str) -> str:
    name = ALIASES.get((domain, command), command.replace("-", "_"))
    if (domain, command) == ("requirements", "verify") or name in CHECKOUT_ONLY:
        return "source checkout required"
    if name in INSTALLED_VERIFIED:
        return "installed surface measured"
    if name == "prerequisite_doctor":
        return "diagnostic only"
    return "installed surface not verified"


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
            suffix = f" [{_installed_status(domain, name)}]" if _resolve_root()[0] == "installed" else ""
            print(f"  {name}{suffix}")
        return
    print("Usage: python -m engineering DOMAIN COMMAND [ARGS]")
    print("       python -m engineering doctor [--json] [--check]")
    print("       python -m engineering exchange [ARGS]")
    print("       python -m engineering list")
    print("       python -m engineering --version [--json]")
    print("An installed distribution exposes this same dispatcher as the `zarc` command;")
    print("the commands still read repository documents, so run them from a checkout.")
    print("Domains:")
    for name in sorted({tool.domain for tool in TOOLS.values()}):
        print(f"  {name}")


def _help_requested(args: list[str]) -> bool:
    """True when the caller asked for usage instead of passing a value that looks like a flag.

    Tokens after a ``--`` separator are data for the command, never help requests.
    """
    for index, token in enumerate(args):
        if token == "--":
            return False
        if token in ("-h", "--help"):
            return True
    return False


def _module_source(module: str) -> Path | None:
    """Locate a catalogued module's file without importing it.

    Importing here would execute the gate's module body during a help request, which is
    the behaviour this route exists to avoid.
    """
    relative = Path(*module.split("."))
    for base in dict.fromkeys((ROOT / "src", Path(__file__).resolve().parent.parent)):
        candidate = base / (str(relative) + ".py")
        if candidate.is_file():
            return candidate
    return None


def _declares_argument_parser(module: str) -> bool:
    """True when the target module builds its own ``argparse`` parser.

    A module with a parser answers ``--help`` itself and its real option list is better
    than anything the dispatcher could print. A module without one consumes ``--help`` as
    an ordinary argument and runs the gate, so the dispatcher must answer instead.
    """
    source = _module_source(module)
    if source is None:
        return False
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "ArgumentParser"):
            return True
    return False


def _command_help(domain: str, command: str, module: str) -> None:
    """Print usage for a command whose module parses no arguments."""
    print(f"Usage: python -m engineering {domain} {command} [ARGS]")
    print(f"  {module} declares no option parser, so the dispatcher answers the help "
          "request without running the gate. Read the module source for its arguments.")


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
    if domain == "doctor":
        # The prerequisite self-check named in the README quickstart. It is a top-level verb
        # rather than a domain command because the person who needs it has not yet worked out
        # which domain failed them.
        return _execute(["-m", "engineering.tooling.quality.prerequisite_doctor"], args)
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
    if _help_requested(args) and not _declares_argument_parser(tool.module):
        _command_help(domain, command, tool.module)
        return 0
    if _resolve_root()[0] == "installed" and name in CHECKOUT_ONLY and not _help_requested(args):
        print(f"This ZARC command needs a source checkout: {domain} {command} reads "
              "repository records that the installed wheel does not ship. Run it from "
              "a full checkout with `python -m engineering`.", file=sys.stderr)
        return 2
    return _execute(["-m", tool.module], args)
