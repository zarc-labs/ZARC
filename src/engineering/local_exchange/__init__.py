"""ZARC H0 engineering interoperability prototype.

The package is deliberately dependency-free (Python standard library only) and
never writes to the inspected supplier workspace.
"""
# SPDX-License-Identifier: Apache-2.0
import re
from importlib import metadata
from pathlib import Path

from engineering.output_policy import checkout_root

# The single authoritative product-version declaration for ZARC is the
# ``version`` key of the ``[project]`` table in ``pyproject.toml``. Nothing in
# this package restates it; the value below is derived. Consumers may override
# the module attribute (tests do this to prove tamper detection), so it is a
# plain assignment rather than a read-only property.
_AUTHORITY = checkout_root(__file__) / "pyproject.toml"
_PROJECT_VERSION_RE = re.compile(r"\s*version\s*=\s*[\"'](?P<version>[^\"']*)[\"']\s*$")
_PROJECT_NAME_RE = re.compile(r"\s*name\s*=\s*[\"'](?P<name>[^\"']*)[\"']\s*$")
_DISTRIBUTION = "zarc-engineering"
_PLAIN_VERSION_RE = re.compile(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}")


def _from_authority() -> str:
    """The ``[project]`` version line of `pyproject.toml` in this checkout.

    A source checkout is how CI and the documented workflow run this package, and it
    installs nothing, so the authority is read directly. It is consulted *before*
    installed metadata: a distribution built from an earlier revision must not shadow
    the version the checkout declares, which is the whole point of having one
    authority. Only the ``[project]`` table is consulted, and its ``name`` must match
    this distribution, so a ``version`` key in another table or in an unrelated
    ``pyproject.toml`` can never be mistaken for the authority.
    """
    table = None
    name = version = None
    for line in _AUTHORITY.read_text(encoding="utf-8").splitlines():
        header = re.fullmatch(r"\[([^\]]+)\]", line.strip())
        if header:
            if table == "project" and version is not None:
                break
            table = header.group(1)
            continue
        if table != "project":
            continue
        match = _PROJECT_VERSION_RE.match(line)
        if match:
            version = match.group("version")
            continue
        match = _PROJECT_NAME_RE.match(line)
        if match:
            name = match.group("name")
    if version is None:
        raise RuntimeError(f"no [project] version in {_AUTHORITY}")
    if name != _DISTRIBUTION:
        raise RuntimeError(f"{_AUTHORITY} does not declare the {_DISTRIBUTION} project")
    return version


def _from_installed_metadata() -> str:
    """The installed distribution metadata, which packaging copies from the
    authority at build time. Used only when no authority checkout is readable,
    i.e. when running from an installed wheel rather than a source tree."""
    return metadata.version(_DISTRIBUTION)


# Readers in precedence order: the checkout authority first, then the metadata
# copy that a wheel build inherits from it.
_AUTHORITY_SOURCE = "pyproject-authority"
_INSTALLED_SOURCE = "installed-metadata"
_VERSION_READERS = ((_AUTHORITY_SOURCE, "_from_authority"),
                    (_INSTALLED_SOURCE, "_from_installed_metadata"))


def _readers():
    """Yield (source, callable) in precedence order, resolving names at call time.

    The names are looked up when a resolution runs so a reader replaced on this
    module — as the version-consistency gate does to simulate an installed wheel —
    is the one actually consulted.
    """
    for source, reader_name in _VERSION_READERS:
        yield source, globals()[reader_name]


# Only these exceptions mean "this source is not present here". Everything else
# means the source is present and could not be read or trusted, which is a
# different fact and must not collapse into the same silent path.
_ABSENT_SOURCE_ERRORS = (FileNotFoundError, NotADirectoryError, IsADirectoryError,
                         PermissionError, metadata.PackageNotFoundError)
_DETAIL_LIMIT = 200

# Provenance of the most recent resolution, read through version_provenance().
VERSION_PROVENANCE = {"version": None, "source": None, "attempts": []}


def _reader_attempt(source, outcome, error=None, detail=None):
    """One machine-readable classification of what a version reader returned."""
    attempt = {"source": source, "outcome": outcome}
    if error is not None:
        attempt["reason"] = type(error).__name__
        detail = " ".join(str(error).split())
    if detail is not None:
        attempt["detail"] = detail[:_DETAIL_LIMIT]
    return attempt


def version_provenance():
    """Copy of the last resolution: chosen version, chosen source, per-reader attempts."""
    return {"version": VERSION_PROVENANCE["version"],
            "source": VERSION_PROVENANCE["source"],
            "attempts": [dict(attempt) for attempt in VERSION_PROVENANCE["attempts"]]}


def _record_resolution(version, source, attempts):
    VERSION_PROVENANCE["version"] = version
    VERSION_PROVENANCE["source"] = source
    VERSION_PROVENANCE["attempts"] = attempts


def _resolve_version() -> str:
    """Resolve the product version, recording why each reader did or did not supply it.

    An absent source is a legitimate miss and the loop moves on. A source that is
    present but unreadable is recorded as a failed read instead of being dropped:
    the authority is the source of truth, so a corrupt or tampered
    ``pyproject.toml`` has to stay distinguishable from "this is an installed
    wheel with no checkout", in the provenance record and in the refusal text.
    """
    attempts = []
    for source, read in _readers():
        try:
            value = read()
        except _ABSENT_SOURCE_ERRORS as error:
            attempts.append(_reader_attempt(source, "absent", error))
            continue
        except Exception as error:  # present but unreadable or untrusted
            attempts.append(_reader_attempt(source, "unreadable", error))
            continue
        # ``interfaces/schemas/engineering-exchange/delivery.json`` and the
        # recipient verifier both require a plain three-part version; a
        # suffixed value is refused rather than propagated into a record.
        if _PLAIN_VERSION_RE.fullmatch(value):
            attempts.append(_reader_attempt(source, "accepted"))
            _record_resolution(value, source, attempts)
            return value
        attempts.append(_reader_attempt(
            source, "rejected", detail=f"value {value!r} is not a plain X.Y.Z version"))
        _record_resolution(None, None, attempts)
        raise RuntimeError(
            f"zarc-engineering version {value!r} is not a plain X.Y.Z product "
            "version; the authority is pyproject.toml [project] version")
    _record_resolution(None, None, attempts)
    refused = ", ".join(
        f"{attempt['source']}={attempt['outcome']}"
        + (f"({attempt['reason']})" if "reason" in attempt else "")
        for attempt in attempts)
    raise RuntimeError(
        "could not resolve the zarc-engineering product version; sources tried: "
        + (refused or "none configured"))


__version__ = _resolve_version()
