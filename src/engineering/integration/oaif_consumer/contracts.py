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
with a reason rather than raising, so callers can degrade gracefully.

No network access occurs here. Every digest is computed locally from bytes on
disk. The OAIF HEAD commit is resolved from the local ``.git`` metadata on a
best-effort basis; failure yields ``UNAVAILABLE`` rather than an error.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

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


def repository_root() -> Path:
    """Return the ZARC repository root (this file lives at src/.../contracts.py)."""
    return Path(__file__).resolve().parents[4]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_object(value) -> str:
    """Canonical JSON digest.

    Mirrors ``engineering.local_exchange.serialization.sha256_object``
    byte-for-byte (sorted keys, compact separators, ensure_ascii=False,
    allow_nan=False, UTF-8) so recorded digests stay interchangeable. It is
    re-implemented here because the committed 5.0.0 package-layering model
    does not permit an ``integration`` -> ``local_exchange`` import edge.
    """
    try:
        text = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"value is not canonically encodable: {exc}") from exc
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _oaif_checkout_status(candidate: Path) -> str:
    """Classify a candidate path: ``valid``, ``incomplete`` or ``absent``."""
    if not candidate.is_dir():
        return "absent"
    if (candidate / "schemas").is_dir() and (candidate / "specifications").is_dir():
        return "valid"
    return "incomplete"


def resolve_oaif_root(root=None):
    """Resolve the OAIF checkout root. Return ``(path_or_none, reason)``.

    Precedence: an explicit ``root`` argument, then ``OAIF_ROOT`` from the
    environment, then the default candidates ``../OAIF`` and ``../../OAIF``
    relative to the repository root. For explicit and environment sources the
    named location must itself be a valid checkout (no fall-through). For the
    default candidates the first *valid* checkout wins; an existing but
    incomplete directory does not mask a later valid candidate. A missing or
    invalid checkout yields ``(None, reason)``.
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
        if status == "valid":
            return candidate, None
        if status == "absent":
            return None, (f"OAIF checkout absent at {candidate} "
                          f"(resolved from {origin}='{source}')")
        return None, (f"OAIF checkout at {candidate} lacks schemas/ or specifications/ "
                      f"(resolved from {origin}='{source}')")
    # Default: try each candidate in order; the first valid checkout wins.
    resolved_base = repository_root()
    candidates = [ (resolved_base / rel).resolve() for rel in DEFAULT_OAIF_ROOT_CANDIDATES ]
    first_incomplete = None
    for candidate in candidates:
        status = _oaif_checkout_status(candidate)
        if status == "valid":
            return candidate, None
        if status == "incomplete" and first_incomplete is None:
            first_incomplete = candidate
    listing = ", ".join(str(c) for c in candidates)
    if first_incomplete is not None:
        return None, (f"OAIF checkout at {first_incomplete} lacks schemas/ or specifications/ "
                      f"(resolved from default: no valid candidate among ({listing}))")
    return None, (f"OAIF checkout absent (resolved from default: no candidate "
                  f"directory exists among ({listing}))")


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
    entry = {"sha256": _sha256_file(path), "exists": True}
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
                    described[role] = {"sha256": _sha256_file(target), "exists": True}
            else:
                described[role] = {"exists": False, "path": relative}
        contracts[contract] = described
    stateful = {"status": "ABSENT"}
    spec = path / STATEFUL_SPECIFICATION
    vectors = path / STATEFUL_VECTORS
    if spec.is_file():
        stateful["specification_sha256"] = _sha256_file(spec)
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
        "registry_sha256": (_sha256_file(registry_file)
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
    "resolve_oaif_root",
    "load_surface",
    "candidate_comparison",
    "sha256_object",
]