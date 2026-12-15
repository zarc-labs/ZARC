# SPDX-License-Identifier: Apache-2.0
"""Discover and execute the explicitly registered ZARC checkout commands."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

from .tooling.catalog import ALIASES, TOOLS

ROOT = Path(__file__).resolve().parents[2]


def _environment(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
    return env


def _execute(target: list[str], args: list[str]) -> int:
    if not (ROOT / "pyproject.toml").is_file() or not (ROOT / "docs/requirements/5.0.0").is_dir():
        print("ZARC commands require a complete source checkout.", file=sys.stderr)
        return 2
    return subprocess.call([sys.executable, *target, *args], cwd=ROOT, env=_environment(ROOT))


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
        return _execute([str(ROOT / "docs/verify_requirements_5.py")], args)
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
