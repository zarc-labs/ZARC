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


# --------------------------------------------------------------------------- #
# The checkout anchor: the one place that answers "which repository root is this?"
# --------------------------------------------------------------------------- #
#
# A sibling of the destination rule above, and the same defect class. Modules that needed a
# repository file wrote ``Path(__file__).resolve().parents[3]`` -- an assertion about where *that
# file* sits, not about where the repository is. README.md advertises the installed path, and a wheel
# puts ``engineering`` under ``site-packages``, where that expression names a directory that exists
# and holds nothing the command reads: the run reports a wrong path instead of an honest refusal.
# ``engineering.cli`` already classifies its own surface and refuses file-backed commands outside a
# checkout; the module-level anchors never asked the question at all. Every one of them now calls
# :func:`checkout_root` / :func:`require_checkout` here.
#
# Markers are deliberately the dispatcher's shape -- ``pyproject.toml`` plus a named repository tree
# -- so the two surfaces cannot disagree about what "a checkout" means.
CHECKOUT_MARKERS = ("pyproject.toml", "src/engineering")

# The ancestor depth a module at ``src/engineering/<package>/<module>.py`` used before this helper
# existed. It stays the last-resort answer so a converted site behaves exactly as it did inside a
# checkout instead of acquiring a new failure mode.
CHECKOUT_LAYOUT_DEPTH = 3

# The declared override. Set it once, from a runner or a test, to name the repository an installed
# surface should read: ``engineering.output_policy.CHECKOUT_ROOT = Path("/src/ZARC")``. An
# environment variable would be the friendlier knob, and is not available here: this module's import
# inventory is pinned by docs/architecture/package-layering.md section 1.2 and by
# tests/test_package_layering.py, and reading one would add an import to a root module.
CHECKOUT_ROOT = None

CHECKOUT_DIAGNOSTIC = (
    "zarc checkout required: {origin} needs repository files and no source checkout was found above "
    "it. These commands read the checkout that README.md names as the source of truth; the installed "
    "wheel ships only the modules under src/. Run from a source checkout, or set "
    "engineering.output_policy.CHECKOUT_ROOT to one.")


class CheckoutRequiredError(FileNotFoundError):
    """Raised when a checkout-bound read is asked for outside a source checkout.

    ``FileNotFoundError`` rather than ``ValueError``: callers already treat a missing repository file
    as an I/O refusal, and an installed surface should not be told it passed bad arguments.
    """


def is_checkout(root) -> bool:
    """True when ``root`` holds the repository files a checkout-bound command reads."""
    path = Path(root)
    return all((path / marker).exists() for marker in CHECKOUT_MARKERS)


def _declared_root():
    return None if CHECKOUT_ROOT is None else Path(CHECKOUT_ROOT).expanduser()


def _resolved_checkout(start, use_cwd: bool):
    """The checkout a caller belongs to, as ``declared -> module tree -> working directory``.

    A declared root is a claim about the layout, so an unverified one is reported rather than traded
    for a different answer. The working directory is consulted only by :func:`require_checkout`: it
    answers "which checkout is this command running for", not "which repository owns this module",
    and an import-time anchor must never borrow the documents of whatever directory the process
    happened to start in.
    """
    declared = _declared_root()
    if declared is not None:
        return declared if is_checkout(declared) else None
    if start is not None:
        for candidate in (lambda base: (base, *base.parents))(Path(start).resolve()):
            if is_checkout(candidate):
                return candidate
    if use_cwd:
        here = Path.cwd().resolve()
        for candidate in (here, *here.parents):
            if is_checkout(candidate):
                return candidate
    return None


def checkout_root(start=None, *, layout_depth=CHECKOUT_LAYOUT_DEPTH, use_cwd=False) -> Path:
    """The repository root that owns ``start`` (the caller's ``__file__``).

    Never raises and never looks at the working directory by default: a module constant is evaluated
    at import, and several packages here are documented as importable from an installed distribution.
    When nothing verifies, the layout-derived ancestor is returned, which is the answer the literal
    gave, so routing a site here cannot change what a checkout does. Code about to read repository
    content calls :func:`require_checkout` instead.
    """
    found = _resolved_checkout(start, use_cwd)
    if found is not None:
        return found
    if start is None:
        return Path.cwd().resolve()
    try:
        return Path(start).resolve().parents[layout_depth]
    except IndexError:  # a shallower tree than the layout assumes; the cwd answer beats a crash
        return Path.cwd().resolve()


def require_checkout(start=None) -> Path:
    """The fail-fast form: the checkout a command is running for, or a named refusal."""
    origin = Path(start).name if start is not None else "engineering.output_policy"
    declared = _declared_root()
    if declared is not None and not is_checkout(declared):
        raise CheckoutRequiredError(
            f"engineering.output_policy.CHECKOUT_ROOT={declared} is set but is not a source "
            f"checkout (it needs {' and '.join(CHECKOUT_MARKERS)}); not guessing a different root. "
            + CHECKOUT_DIAGNOSTIC.format(origin=origin))
    found = _resolved_checkout(start, True)
    if found is not None:
        return found
    raise CheckoutRequiredError(CHECKOUT_DIAGNOSTIC.format(origin=origin))


# ---------------------------------------------------------------------------------------------
# The actionable-refusal pattern [Z2-004].
#
# The register row measured 1,522 raises in `src/engineering` whose whole message is a short noun
# phrase -- `ValueError('frame size')`, `ValueError('missing system')` -- so the engineer running a
# refused campaign or an interchange import has to open the source to learn which field was bad and
# what would have been accepted. `integration/oaif_candidate/contract.py` already had the answer as
# `ContractRefusal(where, message, rule)`, which renders `facets.trust: unknown facet(s) [...]
# [OAIF2-004]`; it was written once and used in that one module. This is that pattern lifted to a
# place every package may adopt.
#
# Why it lives in a root module and not in a package: `tests/test_package_layering.py` compares the
# tree's cross-package import-statement counts against `docs/architecture/package-layering.json`,
# and a root-level file is outside that census -- `CensusTests.test_files_outside_packages_own_no_edges`
# fixes the rule and `tests/test_checkout_anchor_ledger.py` relies on the same property for the
# checkout helper. So importing this from `simulation`, `platform` or `tooling` moves no pinned edge
# count, which is what makes a wide adoption possible without a census re-publication. (Adding an
# *import* here would not be free: `RootModuleEdgeTests` pins this file's own import inventory line
# by line, so the pattern below is built from builtins alone.)
# ---------------------------------------------------------------------------------------------


class Refusal(ValueError):
    """A refusal that names the location, the reason, the expectation and the rule.

    ``where`` is the field path or document location that was refused (``"SystemStructure.ssd:
    /System"``, ``"buffers[0].byteLength"``), never the caller's prose. ``reason`` says what was
    wrong. ``expected`` states the condition that would have been accepted, quoting the offending
    value where it is bounded and non-secret -- that is the half that makes a message actionable
    rather than merely locatable. ``rule`` carries a document or schema id when one exists, so the
    reader can look the constraint up instead of reading this source.

    Subclasses :class:`ValueError` because every short message this replaces was a ``ValueError``,
    and callers that already handle a bad argument must keep handling it.
    """

    def __init__(self, where, reason, *, expected="", rule=""):
        location = str(where or "$")
        text = f"{location}: {reason}"
        if expected:
            text += f"; expected {expected}"
        if rule:
            text += f" [{rule}]"
        super().__init__(text)
        self.where = location
        self.reason = str(reason)
        self.expected = str(expected)
        self.rule = str(rule)


def require(condition, where, reason, *, expected="", rule="") -> None:
    """Guard form of :class:`Refusal`: pass when ``condition`` holds, refuse namingly when not.

    Matches the repository-wide ``require(condition, detail)`` convention, with the location and the
    expectation as separate arguments so the rendered text cannot lose either of them. Note that the
    arguments are evaluated before the call, like every other Python function: a site on an unbounded
    loop that builds a long ``expected`` should test the condition itself and raise lazily.
    """
    if not condition:
        raise Refusal(where, reason, expected=expected, rule=rule)
