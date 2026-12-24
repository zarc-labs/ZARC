# SPDX-License-Identifier: Apache-2.0
"""Discover and execute the explicitly registered ZARC commands.

Works from a source checkout and from an installed wheel surface; see
``_resolve_root`` for how the two are told apart.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path
import subprocess
import sys

from .tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[2]

# The requirements baseline the checkout markers are named after. Kept literal
# so the dispatcher does not depend on the repository documents it is probing
# for; tests/test_release_version_consistency.py guards the same directory.
CHECKOUT_MARKER_DIRS = ("docs/requirements",)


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
    if _help_requested(args) and not _declares_argument_parser(tool.module):
        _command_help(domain, command, tool.module)
        return 0
    return _execute(["-m", tool.module], args)
