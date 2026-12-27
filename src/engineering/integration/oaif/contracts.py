# SPDX-License-Identifier: Apache-2.0
"""Read-only resolution of the sibling OAIF DRAFT contract surface.

The consumer locates the OAIF checkout through the ``OAIF_ROOT`` environment
variable, defaulting to the first existing candidate among ``../OAIF`` and
``../../OAIF`` relative to the ZARC repository root: ``../OAIF`` is the
standard sibling checkout layout (repo at C:/workspace/ZARC next to
C:/workspace/OAIF); ``../../OAIF`` covers nested worktree layouts such as
C:/workspace/<group>/<worktree>. The checkout is treated as strictly
read-only: files are hashed and parsed, never written, branched or committed.
When no candidate checkout is found the surface resolves to an explicit SKIP
with a reason rather than raising. That SKIP is a refusal, not a degraded
answer: it never stands in for verified content. Authority resolution is
separate and pin-verified -- see ``resolve_pin_verified_root`` below and
``pin_resolution``, which implements migration decision D3 (a sibling checkout
is a cache that must pass digest verification against the candidate pin, and
absent or mismatched content is an explicit unresolved failure).

No network access occurs here. Every digest is computed locally from bytes on
disk. The OAIF HEAD commit is resolved from the local ``.git`` metadata on a
best-effort basis; failure yields ``UNAVAILABLE`` rather than an error.

Scope of the JSON parsing here, stated because it is easy to mistake for the read
dialect: this module reads OAIF *cataloguing* records - ``registry.json``, the
experimental candidate's ``manifest.json`` and ``delivery.json``, and ZARC-authored
review-vector files. It does not read a contract source, so it does not enforce
``specification/core.md:24`` and its plain ``json.loads`` is not a second dialect
reader. The single implementation of that clause is
``engineering.integration.oaif_candidate.source``; a consumer that needs to read a
2.0.0 contract source reads it through there, and
``tests/test_oaif200_read_dialect_differential.py`` keeps that true.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from engineering.local_exchange.serialization import sha256_file, sha256_object

import engineering.integration.oaif_consumer.pin_resolution as pin_resolution

OAIF_ROOT_ENVIRONMENT = "OAIF_ROOT"
# Legacy single-candidate default, kept for API compatibility.
DEFAULT_OAIF_ROOT = "../../OAIF"
# Candidate default locations relative to the repository root, tried in order
# when neither an explicit root nor OAIF_ROOT is given.
DEFAULT_OAIF_ROOT_CANDIDATES = ("../OAIF", "../../OAIF")

OBSERVATION_CONTRACT = "draft.oaif.observation/1"
ENVELOPE_CONTRACT = "draft.oaif.observation-envelope/1"
NEGOTIATED_ADMISSION_CONTRACT = "draft.oaif.negotiated-admission/1"

# The stateful review profile bundles four contracts under one specification,
# schema-free vector file and one specification document.
STATEFUL_CONTRACTS = {
    "draft.oaif.clock-quality/1": "1.0.0",
    "draft.oaif.record-sequence/1": "1.0.0",
    "draft.oaif.service-lifecycle/1": "1.0.0",
    "draft.oaif.compatibility/1": "1.0.0",
}

# Per-contract file references resolved relative to the OAIF checkout root.
# These paths belong to the 0.1.0-candidate.1 DRAFT layout. None of them exists at the
# OAIF 2.0.0 candidate revision, which replaced specifications/ with specification/,
# dropped test-vectors/, registry/, conformance/ and candidates/0.1.0-candidate.1, and
# moved the contract examples into examples/. The map is retained because the DRAFT
# surface is still this module's authority; the 2.0.0 path is the separate quarantined
# candidate package and is not a replacement for it.
SURFACE_FILES = {
    OBSERVATION_CONTRACT: {
        "specification": "specifications/draft-observation-profile.md",
        "schema": "schemas/draft-observation-v1.json",
        "vectors": "test-vectors/draft-observation-v1.json",
    },
    ENVELOPE_CONTRACT: {
        "specification": "specifications/draft-observation-envelope-profile.md",
        "schema": "schemas/draft-observation-envelope-v1.json",
        "vectors": "test-vectors/draft-observation-envelope-v1.json",
    },
    NEGOTIATED_ADMISSION_CONTRACT: {
        "specification": "specifications/draft-negotiated-admission-profile.md",
        "vectors": "test-vectors/draft-negotiated-admission-v1.json",
    },
}
STATEFUL_SPECIFICATION = "specifications/draft-stateful-profile.md"
STATEFUL_VECTORS = "test-vectors/draft-stateful-v1.json"
REGISTRY = "registry/draft-interfaces.json"
CANDIDATE_DIRECTORY = "candidates/0.1.0-candidate.1"

# Surfaces this DRAFT consumer reads that the OAIF 2.0.0 candidate no longer ships.
# Recorded rather than assumed: a checkout can be present and correct and still carry
# none of these paths, and reporting that as "absent" hid the real distinction.
RETIRED_LEGACY_SURFACE = (
    CANDIDATE_DIRECTORY, "specifications", "conformance", "test-vectors", "registry")
# OAIF 2.0.0 ships specification/ (singular) and retired specifications/. The predicate
# below used to demand the plural form, so a correct 2.0.0 checkout classified as
# incomplete and the distinction between "different release" and "broken checkout" was
# lost.
CANDIDATE_SPECIFICATION_DIRECTORY = "specification"
LEGACY_SPECIFICATION_DIRECTORY = "specifications"
#: Where an OAIF checkout attests its own generation. ``governance/release-gates.json`` carries
#: ``candidate_version`` at both live layouts; root ``VERSION`` exists from 3.0.0 onward and is the
#: fallback for a tree whose gate record is absent or unparseable.
CANDIDATE_VERSION_FILE = "governance/release-gates.json"
VERSION_MARKER_FILE = "VERSION"
#: Fallback only. The authoritative value is ``candidate_version`` in the pin record, read by
#: :func:`pinned_candidate_version`; this literal is what a tree is compared against when that
#: record cannot be loaded, so a broken pin cannot silently re-label a foreign generation.
PINNED_CANDIDATE_VERSION = "2.0.0"
#: The five layout verdicts ``_oaif_checkout_status`` can return. ``unpinned_generation`` is the
#: state ZARC defect #1662 lacked: a checkout that carries the candidate *layout* but attests to a
#: generation this repository has no authority to read was previously answered ``oaif200``, because
#: the classifier tested directory presence only. It is then either refused downstream or, worse,
#: consumed as 2.0.0 content.
STATUS_ABSENT = "absent"
STATUS_LEGACY = "legacy"
STATUS_PINNED = "oaif200"
STATUS_UNPINNED = "unpinned_generation"
STATUS_INCOMPLETE = "incomplete"
LAYOUT_STATUSES = (STATUS_ABSENT, STATUS_LEGACY, STATUS_PINNED, STATUS_UNPINNED, STATUS_INCOMPLETE)
# Cutover of this module onto the 2.0.0 surface is an open, unauthorized work item; the
# reason strings name it so a refusal reads as a tracked gap and not as an accident.
CONSUMER_CUTOVER_ISSUE = (
    "OAIF issue #60 (prepare consumer adapters and immutable digest pins without changing "
    "current authority)")
CANDIDATE_CONSUMER_PACKAGE = "engineering.integration.oaif_candidate"

# The 2.0.0 authority record and the pin-verified resolver (migration decision
# D3). Kept here as a named re-export so callers have one place to look, while
# the resolver itself lives in pin_resolution.py and this module's sibling-root
# behaviour below is untouched. A sibling checkout is a cache that must pass
# digest verification against that record; it is never an authority in itself.
CANDIDATE_PIN_PATH = pin_resolution.CANDIDATE_PIN_PATH
CANDIDATE_PIN_ENVIRONMENT = pin_resolution.CANDIDATE_PIN_ENVIRONMENT


def repository_root() -> Path:
    """Return the ZARC repository root (this file lives at src/.../contracts.py)."""
    return Path(__file__).resolve().parents[4]


# `sha256_file` and `sha256_object` are re-exported from the module that owns
# canonical serialization rather than mirrored here. The previous copies were
# byte-identical reimplementations justified by a claim that the committed 3.0.0
# package-layering model forbids an ``integration`` -> ``local_exchange`` import
# edge. It does not: that edge is declared ``downward`` in
# ``docs/architecture/package-layering.json``, and the sibling
# ``oaif_candidate/representation.py`` already imports from the same module. The
# duplicates also carried a real divergence risk -- ``serialization`` raises
# ``CanonicalError`` (a ``ValueError`` subclass, same message) where this module
# raised a bare ``ValueError``, so a caller narrowing on the exception type would
# have seen two different behaviours from one documented digest.
# ``sha256_object`` stays in ``__all__`` so ``report.py`` and any external caller
# keeps resolving the same name.


def pinned_candidate_version() -> str:
    """The OAIF generation this repository is authorised to read.

    Read from the authority record rather than restated here, so the classifier and the pin cannot
    drift apart. An absent or malformed record is not treated as "no expectation": the literal
    fallback keeps a broken pin from accepting an arbitrary generation.
    """
    pin, state, _reason, _path = pin_resolution.load_candidate_pin()
    if state == pin_resolution.RESOLVED and isinstance(pin, dict):
        value = pin.get("candidate_version")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return PINNED_CANDIDATE_VERSION


def observed_candidate_version(candidate) -> dict:
    """What generation a checkout attests to in its own bytes, and where that came from.

    Byte evidence, never a directory name: ``schemas/`` plus singular ``specification/`` are present
    at 2.0.0 *and* at the current upstream main, so a layout probe reports two different releases as
    one thing. Returns ``{"version": None, "source": ...}`` when the tree says nothing.
    """
    candidate = Path(candidate)
    gates = candidate / CANDIDATE_VERSION_FILE
    if gates.is_file():
        try:
            payload = json.loads(gates.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"version": None, "source": f"{CANDIDATE_VERSION_FILE} (unreadable)"}
        value = payload.get("candidate_version") if isinstance(payload, dict) else None
        if isinstance(value, str) and value.strip():
            return {"version": value.strip(), "source": CANDIDATE_VERSION_FILE}
    marker = candidate / VERSION_MARKER_FILE
    if marker.is_file():
        try:
            value = marker.read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if value:
            return {"version": value, "source": VERSION_MARKER_FILE}
    return {"version": None, "source": "no candidate_version and no VERSION"}


def _oaif_checkout_status(candidate: Path) -> str:
    """Classify a candidate path by the layout *and generation* it actually carries.

    ``legacy`` is the 0.1.0-candidate.1 DRAFT layout this module reads, ``oaif200`` is the pinned
    candidate generation whose specification directory is singular, ``unpinned_generation`` is a
    candidate-layout checkout whose own bytes attest to a different release, ``incomplete`` is an
    existing directory in neither layout (including one whose generation cannot be read) and
    ``absent`` is no directory at all.

    The two live layouts were previously collapsed into a single ``incomplete`` verdict
    behind a ``valid``/``incomplete`` binary, which made a correct 2.0.0 checkout
    indistinguishable from a broken one and hid the retirement of the DRAFT surface
    behind a generic "checkout unavailable" reason. That repair went only as far as the
    2.0.0/3.x boundary: because the predicate stopped at directory presence, the current
    upstream main classified as ``oaif200`` too, which is what made
    ``tests/test_e02_oaif_contract_surface.py`` raise at import time (defect #1662) once a
    ``conformance/`` directory reappeared upstream. Naming a generation is observation; it does not
    authorise reading it -- ``resolve_oaif_root`` refuses both candidate-layout states.
    """
    if not candidate.is_dir():
        return STATUS_ABSENT
    # schemas/ is required by both live layouts; without it the directory matches neither.
    if not (candidate / "schemas").is_dir():
        return STATUS_INCOMPLETE
    if (candidate / LEGACY_SPECIFICATION_DIRECTORY).is_dir():
        return STATUS_LEGACY
    if not (candidate / CANDIDATE_SPECIFICATION_DIRECTORY).is_dir():
        return STATUS_INCOMPLETE
    observed = observed_candidate_version(candidate)
    if observed["version"] is None:
        # A tree in the candidate layout that will not say which release it is stays "incomplete":
        # answering either generation here would be an assertion the bytes do not support.
        return STATUS_INCOMPLETE
    return STATUS_PINNED if observed["version"] == pinned_candidate_version() else STATUS_UNPINNED


def describe_checkout(candidate) -> dict:
    """Report a checkout's layout and how much of the legacy surface survives in it.

    Counts are measured from the filesystem, never asserted, so a caller can tell a
    correct-but-retired checkout apart from a damaged one and from no checkout at all.
    """
    candidate = Path(candidate)
    status = _oaif_checkout_status(candidate)
    observed = observed_candidate_version(candidate)
    legacy = candidate / LEGACY_SPECIFICATION_DIRECTORY
    candidate_spec = candidate / CANDIDATE_SPECIFICATION_DIRECTORY
    return {
        "path": str(candidate),
        "present": candidate.is_dir(),
        "status": status,
        "observed_version": observed["version"],
        "version_source": observed["source"],
        "pinned_candidate_version": pinned_candidate_version(),
        # Only the legacy layout carries the surface this module reads. A 2.0.0 checkout
        # is deliberately not treated as resolvable: cutover is NOT_AUTHORIZED.
        "resolves_for_draft_surface": status == "legacy",
        "retired_paths": [name for name in RETIRED_LEGACY_SURFACE
                          if (candidate / name).exists()],
        "legacy_specification_count": (len(list(legacy.glob("draft-*.md")))
                                       if legacy.is_dir() else 0),
        "candidate_specification_count": (len(list(candidate_spec.glob("*.md")))
                                          if candidate_spec.is_dir() else 0),
    }


def _retirement_reason(candidate: Path, origin: str, source) -> str:
    """State plainly that a 2.0.0 checkout does not carry the retired DRAFT surface."""
    return (f"OAIF checkout at {candidate} is an OAIF 2.0.0 candidate checkout "
            f"(schemas/ and {CANDIDATE_SPECIFICATION_DIRECTORY}/) and does not carry the "
            f"retired DRAFT surface this module reads ({', '.join(RETIRED_LEGACY_SURFACE)}); "
            f"consumer cutover is NOT_AUTHORIZED at that revision and is tracked by "
            f"{CONSUMER_CUTOVER_ISSUE}; the candidate consumer path is "
            f"{CANDIDATE_CONSUMER_PACKAGE} (resolved from {origin}='{source}')")


def _unpinned_generation_reason(candidate: Path, origin: str, source) -> str:
    """Name the gate that refuses an unpinned generation, instead of calling it absent.

    The distinction matters for defect #1662: a current upstream checkout is neither "no checkout"
    nor "the 2.0.0 candidate", and a reason that says either sends a reader to the wrong owner.
    """
    observed = observed_candidate_version(candidate)
    return (f"OAIF checkout at {candidate} is in the candidate layout but attests to an unpinned "
            f"generation (candidate_version {observed['version']!r} read from "
            f"{observed['source']}; ZARC pins "
            f"{pinned_candidate_version()!r} in {CANDIDATE_PIN_PATH}). Recognising these bytes is "
            f"observation, not acceptance: consumer_cutover is NOT_AUTHORIZED upstream, so the pin "
            f"advance is an owner decision tracked by {CONSUMER_CUTOVER_ISSUE}; the candidate "
            f"consumer path is {CANDIDATE_CONSUMER_PACKAGE} "
            f"(resolved from {origin}='{source}')")


def _incomplete_reason(candidate: Path, origin: str, source) -> str:
    return (f"OAIF checkout at {candidate} lacks schemas/ and either "
            f"{LEGACY_SPECIFICATION_DIRECTORY}/ or {CANDIDATE_SPECIFICATION_DIRECTORY}/ "
            f"(resolved from {origin}='{source}')")


def resolve_oaif_root(root=None):
    """Resolve the OAIF checkout root. Return ``(path_or_none, reason)``.

    Precedence: an explicit ``root`` argument, then ``OAIF_ROOT`` from the
    environment, then the default candidates ``../OAIF`` and ``../../OAIF``
    relative to the repository root. For explicit and environment sources the
    named location must itself be a checkout this module can read (no
    fall-through). For the default candidates the first *legacy* checkout wins;
    an existing but incomplete directory does not mask a later legacy candidate.

    Only the legacy DRAFT layout satisfies this module, because only that layout
    carries the surface it reads. A 2.0.0 candidate checkout is reported as a
    retired surface with its own reason, never as an absent checkout and never as
    a valid one. A missing or invalid checkout yields ``(None, reason)``.
    """
    if root is not None:
        source, origin = str(root), "explicit"
    else:
        env = os.environ.get(OAIF_ROOT_ENVIRONMENT)
        if env:
            source, origin = env, OAIF_ROOT_ENVIRONMENT
        else:
            source, origin = None, "default"
    if source is not None:
        candidate = Path(source)
        if not candidate.is_absolute():
            candidate = repository_root() / candidate
        candidate = candidate.resolve()
        status = _oaif_checkout_status(candidate)
        if status == STATUS_LEGACY:
            return candidate, None
        if status == STATUS_ABSENT:
            return None, (f"OAIF checkout absent at {candidate} "
                          f"(resolved from {origin}='{source}')")
        if status == STATUS_PINNED:
            return None, _retirement_reason(candidate, origin, source)
        if status == STATUS_UNPINNED:
            return None, _unpinned_generation_reason(candidate, origin, source)
        return None, _incomplete_reason(candidate, origin, source)
    # Default: try each candidate in order; the first legacy checkout wins.
    resolved_base = repository_root()
    candidates = [ (resolved_base / rel).resolve() for rel in DEFAULT_OAIF_ROOT_CANDIDATES ]
    first_candidate_checkout = None
    first_unpinned_checkout = None
    first_incomplete = None
    for candidate in candidates:
        status = _oaif_checkout_status(candidate)
        if status == STATUS_LEGACY:
            return candidate, None
        if status == STATUS_PINNED and first_candidate_checkout is None:
            first_candidate_checkout = candidate
        if status == STATUS_UNPINNED and first_unpinned_checkout is None:
            first_unpinned_checkout = candidate
        if status == STATUS_INCOMPLETE and first_incomplete is None:
            first_incomplete = candidate
    listing = ", ".join(str(c) for c in candidates)
    if first_candidate_checkout is not None:
        return None, _retirement_reason(first_candidate_checkout, "default", listing)
    if first_unpinned_checkout is not None:
        return None, _unpinned_generation_reason(first_unpinned_checkout, "default", listing)
    if first_incomplete is not None:
        return None, (f"OAIF checkout at {first_incomplete} lacks schemas/ and either "
                      f"{LEGACY_SPECIFICATION_DIRECTORY}/ or "
                      f"{CANDIDATE_SPECIFICATION_DIRECTORY}/ "
                      f"(resolved from default: no legacy candidate among ({listing}))")
    return None, (f"OAIF checkout absent (resolved from default: no candidate "
                  f"directory exists among ({listing}))")


def resolve_pin_verified_root(root=None, pin_path=None):
    """Resolve the OAIF authority from the candidate pin, digests verified.

    Additive alongside ``resolve_oaif_root``, whose sibling-root behaviour is
    unchanged. ``root`` is only ever a *cache*: it is served when every pinned
    artifact in it hashes to the SHA-256 the authority record names. An absent
    record, a malformed record or mismatched cache bytes return an explicit
    named unresolved state and never fall back to unverified sibling content.

    Delegates to ``pin_resolution.resolve_pin_verified_root``; see that module
    for the state names and for what it deliberately does not verify.
    """
    return pin_resolution.resolve_pin_verified_root(root, pin_path)


def describe_pin_authority(pin_path=None):
    """Report the authority record itself, without reading any checkout.

    Delegates to ``pin_resolution.describe_pin_authority``.
    """
    return pin_resolution.describe_pin_authority(pin_path)


def _oaif_head_commit(root: Path):
    """Best-effort local resolution of the OAIF HEAD commit; no subprocess."""
    try:
        git = root / ".git"
        if git.is_file():
            # A linked worktree or submodule: .git is a gitdir pointer file.
            text = git.read_text(encoding="utf-8").strip()
            if not text.startswith("gitdir:"):
                return None
            git = Path(text.split(":", 1)[1].strip())
            if not git.is_absolute():
                git = root / git
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref:"):
            ref = head.split(":", 1)[1].strip()
            ref_file = git / ref
            if ref_file.is_file():
                return ref_file.read_text(encoding="utf-8").strip()
            packed = git / "packed-refs"
            if packed.is_file():
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if line.endswith(ref):
                        return line.split()[0]
            return None
        return head or None
    except OSError:
        return None


def _describe_vector_file(path: Path):
    """Hash and, when parseable, count the review vectors in a file."""
    entry = {"sha256": sha256_file(path), "exists": True}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entry["vector_count"] = None
        return entry
    vectors = data.get("vectors") if isinstance(data, dict) else None
    entry["vector_count"] = len(vectors) if isinstance(vectors, list) else None
    return entry


def load_surface(root=None):
    """Load the read-only DRAFT contract surface, or SKIP with a reason."""
    path, reason = resolve_oaif_root(root)
    if path is None:
        return {
            "status": "SKIPPED",
            "reason": reason,
            "oaif_root": None,
            "oaif_commit": "UNAVAILABLE",
            "contracts": {},
            "stateful": {"status": "SKIPPED", "reason": reason},
            "registry_entries": [],
        }
    contracts = {}
    for contract, files in SURFACE_FILES.items():
        described = {}
        for role, relative in files.items():
            target = path / relative
            if target.is_file():
                if role == "vectors":
                    described[role] = _describe_vector_file(target)
                else:
                    described[role] = {"sha256": sha256_file(target), "exists": True}
            else:
                described[role] = {"exists": False, "path": relative}
        contracts[contract] = described
    stateful = {"status": "ABSENT"}
    spec = path / STATEFUL_SPECIFICATION
    vectors = path / STATEFUL_VECTORS
    if spec.is_file():
        stateful["specification_sha256"] = sha256_file(spec)
    if vectors.is_file():
        stateful["vectors"] = _describe_vector_file(vectors)
        stateful["status"] = "AVAILABLE"
    registry_entries = []
    registry_file = path / REGISTRY
    if registry_file.is_file():
        try:
            registry = json.loads(registry_file.read_text(encoding="utf-8"))
            for entry in registry.get("entries", []):
                if entry.get("id") in SURFACE_FILES or entry.get("id") in STATEFUL_CONTRACTS:
                    registry_entries.append({
                        "id": entry.get("id"),
                        "revision": entry.get("revision"),
                        "status": entry.get("status"),
                        "rights_clearance": entry.get("rights_clearance"),
                    })
        except (OSError, ValueError):
            registry_entries = []
    return {
        "status": "AVAILABLE",
        "reason": None,
        "oaif_root": str(path),
        "oaif_commit": _oaif_head_commit(path) or "UNAVAILABLE",
        "contracts": contracts,
        "stateful": stateful,
        "registry_entries": registry_entries,
        "registry_sha256": (sha256_file(registry_file)
                            if registry_file.is_file() else None),
    }


def candidate_comparison(surface):
    """Compare the MIT experimental candidate against the DRAFT surface.

    Read-only. Verifies the candidate manifest's self-declared delivery digest
    and records that neither the candidate nor the DRAFT contracts carry
    normative admission. Approval remains PENDING (Programme D).
    """
    if surface.get("status") != "AVAILABLE":
        return {"status": "SKIPPED", "reason": surface.get("reason"),
                "normative_approval": "PENDING (Programme D)"}
    path = Path(surface["oaif_root"]) / CANDIDATE_DIRECTORY
    manifest_file = path / "manifest.json"
    delivery_file = path / "delivery.json"
    if not manifest_file.is_file() or not delivery_file.is_file():
        return {"status": "SKIPPED",
                "reason": f"candidate absent at {path}",
                "normative_approval": "PENDING (Programme D)"}
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        # Parse and hash the same snapshot, even during a checkout update.
        delivery_bytes = delivery_file.read_bytes()
        delivery = json.loads(delivery_bytes.decode("utf-8"))
        if not isinstance(manifest, dict) or not isinstance(delivery, dict):
            raise ValueError("manifest and delivery must be JSON objects")
        entries = manifest.get("contracts")
        if not isinstance(entries, list) or not entries or not all(
                isinstance(entry, dict) for entry in entries):
            raise ValueError("contracts must be a nonempty array of objects")
    except (OSError, ValueError) as exc:
        return {"status": "SKIPPED", "reason": f"candidate unreadable: {exc}",
                "normative_approval": "PENDING (Programme D)"}
    delivery_sha256 = hashlib.sha256(delivery_bytes).hexdigest()
    contracts = []
    for entry in entries:
        declared = entry.get("sha256")
        contracts.append({
            "id": entry.get("id"),
            "license": entry.get("license"),
            "declared_sha256": declared,
            "delivery_digest_matches": (entry.get("path") == "delivery.json"
                                        and declared == delivery_sha256),
        })
    return {
        "status": "COMPARED",
        "candidate_version": manifest.get("version"),
        "candidate_status": manifest.get("status"),
        "candidate_normative_admission": manifest.get("normative_admission"),
        "candidate_authority": manifest.get("authority"),
        "candidate_scope": manifest.get("scope"),
        "delivery_sha256": delivery_sha256,
        "contracts": contracts,
        "draft_surface_contracts": sorted(surface.get("contracts", {})),
        "relationship": (
            "CANDIDATE_IS_EXPERIMENTAL_MIT_SYNTHETIC_DELIVERY;"
            " DRAFT_CONTRACTS_ARE_REVIEW_PROPOSALS;"
            " NEITHER_CARRIES_NORMATIVE_ADMISSION"),
        "normative_approval": "PENDING (Programme D)",
    }


__all__ = [
    "OAIF_ROOT_ENVIRONMENT",
    "DEFAULT_OAIF_ROOT",
    "DEFAULT_OAIF_ROOT_CANDIDATES",
    "OBSERVATION_CONTRACT",
    "ENVELOPE_CONTRACT",
    "NEGOTIATED_ADMISSION_CONTRACT",
    "STATEFUL_CONTRACTS",
    "RETIRED_LEGACY_SURFACE",
    "CONSUMER_CUTOVER_ISSUE",
    "CANDIDATE_VERSION_FILE",
    "VERSION_MARKER_FILE",
    "PINNED_CANDIDATE_VERSION",
    "STATUS_ABSENT",
    "STATUS_LEGACY",
    "STATUS_PINNED",
    "STATUS_UNPINNED",
    "STATUS_INCOMPLETE",
    "LAYOUT_STATUSES",
    "pinned_candidate_version",
    "observed_candidate_version",
    "CANDIDATE_CONSUMER_PACKAGE",
    "CANDIDATE_PIN_PATH",
    "CANDIDATE_PIN_ENVIRONMENT",
    "describe_checkout",
    "resolve_oaif_root",
    "resolve_pin_verified_root",
    "describe_pin_authority",
    "load_surface",
    "candidate_comparison",
    "sha256_object",
]