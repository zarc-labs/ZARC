"""ZARC H0 engineering interoperability prototype.

The package is deliberately dependency-free (Python standard library only) and
never writes to the inspected supplier workspace.
"""
# SPDX-License-Identifier: Apache-2.0
import re
from importlib import metadata
from pathlib import Path

# The single authoritative product-version declaration for ZARC is the
# ``version`` key of the ``[project]`` table in ``pyproject.toml``. Nothing in
# this package restates it; the value below is derived. Consumers may override
# the module attribute (tests do this to prove tamper detection), so it is a
# plain assignment rather than a read-only property.
_AUTHORITY = Path(__file__).resolve().parents[3] / "pyproject.toml"
_PROJECT_VERSION_RE = re.compile(r"\s*version\s*=\s*[\"'](?P<version>[^\"']*)[\"']\s*$")
_PLAIN_VERSION_RE = re.compile(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}")


def _from_installed_metadata() -> str:
    """The installed distribution metadata, which packaging copies from the
    authority at build time."""
    return metadata.version("zarc-engineering")


def _from_authority() -> str:
    """The ``[project]`` version line of ``pyproject.toml`` in this checkout.

    A source checkout is how CI and the documented workflow run this package,
    and it installs nothing, so the authority is read directly instead of
    through distribution metadata. Only the ``[project]`` table is consulted so
    a ``version`` key belonging to another table can never be mistaken for it.
    """
    table = None
    for line in _AUTHORITY.read_text(encoding="utf-8").splitlines():
        header = re.fullmatch(r"\[([^\]]+)\]", line.strip())
        if header:
            table = header.group(1)
            continue
        if table != "project":
            continue
        match = _PROJECT_VERSION_RE.match(line)
        if match:
            return match.group("version")
    raise RuntimeError(f"no [project] version in {_AUTHORITY}")


def _resolve_version() -> str:
    for read in (_from_installed_metadata, _from_authority):
        try:
            value = read()
        except Exception:  # not installed, or no readable authority
            continue
        # ``interfaces/schemas/engineering-exchange/delivery.json`` and the
        # recipient verifier both require a plain three-part version; a
        # suffixed value is refused rather than propagated into a record.
        if _PLAIN_VERSION_RE.fullmatch(value):
            return value
        raise RuntimeError(
            f"zarc-engineering version {value!r} is not a plain X.Y.Z product "
            "version; the authority is pyproject.toml [project] version")
    raise RuntimeError("could not resolve the zarc-engineering product version")


__version__ = _resolve_version()
