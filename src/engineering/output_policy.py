"""One output-destination policy for catalogued commands that write a report.

Before this module existed, sixteen catalogued commands each carried their own copy of
"the report must live under ``build/``", and they disagreed on what ``build/`` meant:
some resolved the request against ``Path.cwd()`` (so the answer depended on the step's
working directory), others against the repository root derived from ``__file__``. The
consequence measured in audit row PRD-202 (Z3-017) is that a gate could not write its
report anywhere else: an audit checkout, a read-only worktree, or a run collecting
artefacts for two revisions in parallel all failed with a usage error, while two other
catalogued commands (``build_requirements_site``, ``check_terminology``) accepted any
path at all.

The policy this module implements, and which every converted command now calls instead
of restating, is:

* an explicit destination option (``--out``/``--output``/``--report``) with no
  working-directory-relative default;
* a relative destination is anchored at the repository root the module belongs to, never
  at ``Path.cwd()``, so the same command run from any directory means the same thing;
* an absolute destination outside the working tree is accepted -- that is the capability
  this row asked for;
* the only refusal is for a destination the repository controls: a tracked file, or a new
  file inside a directory that the repository tracks. ``build/`` stays open because it is
  the untracked output area. This keeps the protection the scattered rule was really
  providing -- a gate cannot overwrite a controlled document -- without confining output
  to the tree;
* a read-only route that writes nothing, either ``--dry-run``/``--check`` on the command
  itself or the absence of an optional destination.

Nothing here grants permission to write inside the controlled tree: when the destination
cannot be classified because the checkout exposes no file list, every in-tree destination
outside ``build/`` is refused.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import subprocess

BUILD_DIRNAME = "build"

# `git ls-files` over a 37 MB history is the only external process this module starts. The bound
# matches engineering.tooling.DEFAULT_PROCESS_TIMEOUT_SECONDS. The wrapper is not imported here because
# tooling/verification/source_quality.py imports THIS module, so reaching back would pair the two.
GIT_TIMEOUT_SECONDS = 120

# Every converted command's refusal keeps this substring; the tests written against the
# scattered rule asserted it, and the relaxed policy still states it.
REFUSAL_PHRASE = "must be under build/"
DEFAULT_PHRASE = "output " + REFUSAL_PHRASE
DRY_RUN_NOTICE = "DRY-RUN: nothing written; would write "


class OutputPolicyError(ValueError):
    """The requested destination is one the repository controls."""


def _relative_posix(candidate: Path, root: Path) -> str | None:
    """Return candidate's path relative to root as posix text, or None if unrelated."""
    try:
        return candidate.relative_to(root).as_posix()
    except ValueError:
        return None


@lru_cache(maxsize=16)
def _controlled_dirs(root_str: str) -> tuple[frozenset[str], frozenset[str], bool] | None:
    """Tracked files and their ancestor directories for one repository root.

    Returns None when the checkout cannot be listed, which the caller treats as
    "classify nothing as writable" rather than as "nothing is tracked".
    """
    try:
        proc = subprocess.run(["git", "-C", root_str, "ls-files", "-z"],
                              capture_output=True, check=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    files = {row for row in proc.stdout.decode("utf-8", "surrogateescape").split("\0") if row}
    dirs: set[str] = set()
    for name in files:
        parts = name.split("/")
        for stop in range(1, len(parts)):
            dirs.add("/".join(parts[:stop]))
    return frozenset(files), frozenset(dirs), True


def controlled_paths(root: Path | str) -> tuple[frozenset[str], frozenset[str], bool]:
    """Public view of the tracked-file/tracked-directory census for ``root``."""
    listing = _controlled_dirs(str(Path(root).resolve()))
    if listing is None:
        return frozenset(), frozenset(), False
    return listing


def is_controlled_destination(candidate: Path, root: Path) -> str | None:
    """Name why ``candidate`` may not be written, or None when it may be.

    ``build/`` is the untracked output area and is always open. Anything outside the
    working tree is open. Inside the tree, a tracked file or a new file in a tracked
    directory is controlled output and is refused.
    """
    root = Path(root).resolve()
    candidate = Path(candidate).resolve()
    relative = _relative_posix(candidate, root)
    if relative is None:
        return None
    parts = relative.split("/")
    if parts and parts[0] == BUILD_DIRNAME:
        return None
    files, dirs, census_available = controlled_paths(root)
    if not census_available:
        return ("the tracked-file census is unavailable, so nothing inside the working "
                f"tree outside {BUILD_DIRNAME}/ can be classified as free output")
    if relative in files:
        return f"{relative} is a tracked file"
    parent = "/".join(parts[:-1])
    if parent and parent in dirs:
        return f"{parent}/ is a tracked directory; a new file there joins the controlled tree"
    return None


def resolve_report_path(raw: Path | str, root: Path | str, *,
                        phrase: str = DEFAULT_PHRASE,
                        usage: "callable | None" = None) -> Path:
    """Resolve a report destination under the shared policy.

    Relative requests anchor at ``root``; absolute requests are taken as given. A
    destination the repository controls raises :class:`OutputPolicyError`, or is handed to
    ``usage`` when supplied -- commands pass ``parser.error`` so the refusal exits with
    argparse's usage status instead of a traceback.
    """
    root_path = Path(root).resolve()
    request = Path(raw)
    candidate = (request if request.is_absolute() else root_path / request).resolve()
    reason = is_controlled_destination(candidate, root_path)
    if reason is not None:
        message = (f"{phrase} or outside the controlled tree: {candidate} is refused "
                   f"because {reason}")
        if usage is not None:
            usage(message)  # parser.error never returns
        raise OutputPolicyError(message)
    return candidate


def add_read_only_option(parser: argparse.ArgumentParser) -> None:
    """Register the standard ``--dry-run`` flag on a catalogued command."""
    parser.add_argument("--dry-run", action="store_true",
                        help="run the checks and print the resolved report destination; "
                             "write nothing")


def dry_run_notice(destination: Path, *, dry_run: bool) -> bool:
    """Print the read-only notice and report whether the caller must skip its writes."""
    if dry_run:
        print(DRY_RUN_NOTICE + str(destination))
        return True
    return False


def policy_text() -> str:
    """The policy in the words the guide and the tests assert, as one block."""
    return (
        "Catalogued commands that write a report take an explicit destination, resolve a "
        "relative destination against the repository root rather than the working directory, "
        "accept a destination outside the working tree, and refuse a destination only when it "
        f"is a tracked file or a new file inside a tracked directory; {BUILD_DIRNAME}/ stays "
        "open, and every command that writes a single report file has a route that writes "
        "nothing."
    )
