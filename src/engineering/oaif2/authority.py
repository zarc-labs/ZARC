# SPDX-License-Identifier: Apache-2.0
"""Pinned-content access for the OAIF 2.0.0 review candidate.

`docs/governance/oaif-2-0-0-candidate-pin.json` is the only authority this
module trusts: it names an immutable upstream revision, the SHA-256 and byte
size of every artifact, and the expected contract digest of each example. Every
byte returned here is hash-verified against that record. A candidate tree whose
content does not match is a hard failure, never a silent fallthrough — the
draft consumer this is meant to supersede reported SKIP when its sibling
checkout was absent, which is indistinguishable from a passing run. When no
verifiable source exists the result is the explicit `UNRESOLVED` state.

Sources are tried in order: an explicitly passed root, `OAIF2_ROOT`, the
revision-keyed local cache, the conventional sibling checkouts, then (only when
`fetch=True`) a `git` fetch of the pinned revision. The cache is keyed by
revision and re-verified on every read, so a stale or hand-edited cache cannot
outlive the content it was built from. Nothing here authorises anything: the pin
is `CANDIDATE_NOT_AUTHORIZED`, and the gate table is checked against that status
on load and against the pinned upstream copy on comparison.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from engineering.output_policy import checkout_root
from engineering.oaif2.canonical import MAX_BYTES, canonical_file, load_document

PIN_SCHEMA_ID = "zarc.oaif-candidate-pin/1"
PIN_STATUS = "CANDIDATE_NOT_AUTHORIZED"
UPSTREAM_REPOSITORY = "zarc-labs/OAIF"
UPSTREAM_URL = "https://github.com/zarc-labs/OAIF"
ROOT_ENVIRONMENT = "OAIF2_ROOT"
CACHE_ENVIRONMENT = "OAIF2_CACHE_ROOT"
FETCH_TIMEOUT_SECONDS = 180
UNRESOLVED = "UNRESOLVED"
RESOLVED = "RESOLVED"
SIBLING_ROOTS = ("../OAIF", "../../OAIF")
WORKTREE = checkout_root(__file__)
PIN_PATH = WORKTREE / "docs" / "governance" / "oaif-2-0-0-candidate-pin.json"
CANONICAL_RULES = (
    "UTF-8",
    "object keys sorted by Unicode code point",
    "compact separators ',' and ':'",
    "no ASCII escaping beyond JSON requirements",
    "array order preserved",
    "file bytes end with exactly one LF",
    "digest is SHA-256 of the canonical bytes WITHOUT that LF",
)
REQUIRED_GATES = {
    "consumer_cutover": "NOT_AUTHORIZED",
    "release_authorization": "NOT_GRANTED",
    "normative_admission": "NOT_APPROVED",
    "rights_clearance": "NOT_RECORDED",
}
AUTHORIZED_WORDS = {"APPROVED", "AUTHORIZED", "GRANTED", "COMPLETE", "ELIGIBLE", "RUN", "PASSED"}
SCHEMA_ARTIFACTS = {
    "interface": "schemas/interface.schema.json",
    "value": "schemas/value.schema.json",
    "binding": "schemas/binding.schema.json",
    "composition": "schemas/composition.schema.json",
    "review_payload": "schemas/review-payload.schema.json",
}
PROFILES_ARTIFACT = "schemas/profiles.json"
RELEASE_GATES_ARTIFACT = "governance/release-gates.json"


class AuthorityError(ValueError):
    """Base class for every refusal this module makes."""


class PinError(AuthorityError):
    """The pin record is malformed, edited, or no longer a candidate pin."""


class UnknownArtifact(PinError):
    """The requested path is not one of the pinned artifacts."""


class DigestMismatch(AuthorityError):
    """Content is present but does not hash to the pinned value."""

    def __init__(self, path: str, source: str, expected: str, actual: str) -> None:
        self.path = path
        self.source = source
        self.expected = expected
        self.actual = actual
        super().__init__(f"{source}: {path} sha256 {actual} does not match pinned {expected}")


class Unresolved(AuthorityError):
    """No verifiable source for the pinned revision; reported, never faked."""

    state = UNRESOLVED

    def __init__(self, message: str, attempts: Iterable[str] = ()) -> None:
        self.attempts = list(attempts)
        detail = "; attempted: " + ", ".join(self.attempts) if self.attempts else ""
        super().__init__(f"{UNRESOLVED}: {message}{detail}")


@dataclass(frozen=True)
class Artifact:
    path: str
    sha256: str
    size: int

    def verify(self, content: bytes, source: str) -> None:
        if len(content) != self.size:
            raise DigestMismatch(self.path, source, self.sha256, f"size {len(content)}")
        actual = hashlib.sha256(content).hexdigest()
        if actual != self.sha256:
            raise DigestMismatch(self.path, source, self.sha256, actual)


@dataclass(frozen=True)
class Pin:
    path: Path
    revision: str
    repository: str
    candidate_version: str
    contract_format: str
    status: str
    artifacts: dict[str, Artifact]
    contract_digests: dict[str, str]
    gates: dict[str, str]
    canonical_rules: tuple[str, ...]
    record: dict[str, Any]
    findings: tuple[str, ...] = ()

    def artifact(self, relative: str) -> Artifact:
        try:
            return self.artifacts[relative]
        except KeyError:
            raise UnknownArtifact(
                f"{relative!r} is not pinned by {self.path.name}; pinned paths are "
                + ", ".join(sorted(self.artifacts))
            ) from None

    def gate(self, name: str) -> str:
        return self.gates[name]

    def paths(self, prefix: str = "") -> tuple[str, ...]:
        return tuple(sorted(p for p in self.artifacts if p.startswith(prefix)))


@dataclass(frozen=True)
class Resolved:
    path: str
    source: str
    revision: str
    sha256: str
    size: int
    content: bytes

    def summary(self) -> dict[str, Any]:
        return {"state": RESOLVED, "path": self.path, "source": self.source,
                "revision": self.revision, "sha256": self.sha256, "size": self.size}


def _fail_pin(source: str, message: str) -> None:
    raise PinError(f"{source}: {message}")


def _hex(value: Any, width: int) -> bool:
    return (isinstance(value, str) and len(value) == width
            and all(char in "0123456789abcdef" for char in value))


def _checked_path(value: Any, source: str, where: str) -> str:
    if not isinstance(value, str) or not value:
        _fail_pin(source, f"{where}: path must be a non-empty string")
    if "\\" in value:
        _fail_pin(source, f"{where}: path {value!r} must use forward slashes")
    if value.startswith("/"):
        _fail_pin(source, f"{where}: path {value!r} must be relative")
    parts = value.split("/")
    if any(part in ("", ".") or part == ".." for part in parts):
        _fail_pin(source, f"{where}: path {value!r} is not a normalised relative path")
    return value


def validate_pin(record: Any, source: str) -> Pin:
    """Self-validate the pin record and project it into a typed `Pin`."""
    if not isinstance(record, dict):
        _fail_pin(source, "pin must be a JSON object")
    if record.get("schema") != PIN_SCHEMA_ID:
        _fail_pin(source, f"schema must be {PIN_SCHEMA_ID!r}, got {record.get('schema')!r}")
    if record.get("status") != PIN_STATUS:
        _fail_pin(source, f"status must be {PIN_STATUS!r}, got {record.get('status')!r}; "
                          "this record does not carry the candidate authority")
    upstream = record.get("upstream")
    if not isinstance(upstream, dict):
        _fail_pin(source, "upstream must be an object")
    revision = upstream.get("revision")
    if not _hex(revision, 40):
        _fail_pin(source, f"upstream.revision must be 40 lowercase hex, got {revision!r}")
    if upstream.get("repository") != UPSTREAM_REPOSITORY:
        _fail_pin(source, f"upstream.repository must be {UPSTREAM_REPOSITORY!r}")
    if upstream.get("revision_url") != f"{UPSTREAM_URL}/tree/{revision}":
        _fail_pin(source, "upstream.revision_url must be the permalink for the pinned revision")
    if record.get("contract_format") != "oaif/2.0.0":
        _fail_pin(source, f"contract_format must be 'oaif/2.0.0', got {record.get('contract_format')!r}")
    if not isinstance(record.get("candidate_version"), str) or not record.get("candidate_version"):
        _fail_pin(source, "candidate_version must be a non-empty string")

    raw_artifacts = record.get("artifacts")
    if not isinstance(raw_artifacts, list) or not raw_artifacts:
        _fail_pin(source, "artifacts must be a non-empty list")
    artifacts: dict[str, Artifact] = {}
    for position, entry in enumerate(raw_artifacts):
        where = f"artifacts[{position}]"
        if not isinstance(entry, dict) or set(entry) != {"path", "sha256", "size"}:
            _fail_pin(source, f"{where} must carry exactly path, sha256, size")
        path = _checked_path(entry["path"], source, where)
        if not _hex(entry["sha256"], 64):
            _fail_pin(source, f"{where}: sha256 must be 64 lowercase hex")
        size = entry["size"]
        if isinstance(size, bool) or not isinstance(size, int) or not 0 < size <= MAX_BYTES:
            _fail_pin(source, f"{where}: size must be a positive integer within 1 MiB")
        if path in artifacts:
            _fail_pin(source, f"{where}: duplicate artifact path {path!r}")
        artifacts[path] = Artifact(path=path, sha256=str(entry["sha256"]), size=size)

    digests = record.get("contract_digests")
    if not isinstance(digests, dict) or not digests:
        _fail_pin(source, "contract_digests must be a non-empty object")
    for path, digest in sorted(digests.items()):
        _checked_path(path, source, "contract_digests key")
        if path not in artifacts:
            _fail_pin(source, f"contract_digests: {path!r} is not a pinned artifact")
        if not _hex(digest, 64):
            _fail_pin(source, f"contract_digests[{path!r}] must be 64 lowercase hex")

    authorization = record.get("authorization")
    gates = authorization.get("gates") if isinstance(authorization, dict) else None
    if not isinstance(gates, dict) or not gates:
        _fail_pin(source, "authorization.gates must be a non-empty object")
    for name, required in sorted(REQUIRED_GATES.items()):
        found = gates.get(name)
        if found != required:
            _fail_pin(source, f"authorization.gates.{name} must be {required!r}, got {found!r}")
    for name, value in sorted(gates.items()):
        if name in REQUIRED_GATES and isinstance(value, str) and value.upper() in AUTHORIZED_WORDS:
            _fail_pin(source, f"authorization.gates.{name} claims authorization ({value!r})")

    identity = record.get("canonical_identity")
    if not isinstance(identity, dict):
        _fail_pin(source, "canonical_identity must be an object")
    rules = identity.get("rules")
    if not isinstance(rules, list) or tuple(rules) != CANONICAL_RULES:
        _fail_pin(source, "canonical_identity.rules must be the seven declared rules, in order")
    if identity.get("rfc8785_compatible") is not False:
        _fail_pin(source, "canonical_identity.rfc8785_compatible must be false")
    if identity.get("surrogate_policy") != "refuse":
        _fail_pin(source, "canonical_identity.surrogate_policy must be 'refuse'")

    order = [entry["path"] for entry in raw_artifacts]
    findings: list[str] = []
    if order != sorted(order):
        findings.append(
            "artifacts[] is not in code-point path order; consumers must sort explicitly "
            "instead of relying on positional order"
        )
    return Pin(
        path=Path(source),
        revision=str(revision),
        repository=str(upstream["repository"]),
        candidate_version=str(record["candidate_version"]),
        contract_format=str(record["contract_format"]),
        status=str(record["status"]),
        artifacts=artifacts,
        contract_digests=dict(digests),
        gates=dict(gates),
        canonical_rules=tuple(rules),
        record=record,
        findings=tuple(findings),
    )


def load_pin(path: Path | str | None = None) -> Pin:
    """Read and self-validate the pin; the ZARC copy is the authority of record."""
    source = Path(path) if path is not None else PIN_PATH
    if not source.is_file():
        raise Unresolved(f"pin {source} is absent") from None
    try:
        content = source.read_bytes()
    except OSError as exc:
        raise Unresolved(f"pin {source} is unreadable: {exc}") from None
    return validate_pin(load_document(content, source.name), str(source))


def default_cache_root() -> Path:
    override = os.environ.get(CACHE_ENVIRONMENT)
    return Path(override) if override else Path(tempfile.gettempdir()) / "zarc-oaif2-authority"


def cache_dir(revision: str, root: Path | str | None = None) -> Path:
    base = Path(root) if root is not None else default_cache_root()
    return base / revision


def sources(root: Path | str | None = None, cache: Path | str | None = None) -> list[tuple[str, Path]]:
    """Ordered, labelled read candidates: explicit, environment, cache, siblings."""
    candidates: list[tuple[str, Path]] = []
    if root is not None:
        candidates.append(("explicit root", Path(root)))
    override = os.environ.get(ROOT_ENVIRONMENT)
    if override:
        candidates.append((f"${ROOT_ENVIRONMENT}", Path(override)))
    if cache is not None:
        candidates.append(("revision cache", Path(cache) / "files"))
    for sibling in SIBLING_ROOTS:
        candidates.append((f"sibling {sibling}", (WORKTREE / sibling).resolve()))
    return candidates


def resolve_from(pin: Pin, relative: str, root: Path | str, *, source: str = "root") -> Resolved:
    """Read one artifact from a candidate tree and hash-verify it against the pin."""
    artifact = pin.artifact(relative)
    base = Path(root)
    target = base / relative
    if not target.is_file():
        raise Unresolved(f"{source}: no {relative} under {base}", [source])
    content = target.read_bytes()
    artifact.verify(content, source)
    return Resolved(path=relative, source=source, revision=pin.revision,
                    sha256=artifact.sha256, size=artifact.size, content=content)


def _try_source(pin: Pin, relative: str, label: str, base: Path, attempts: list[str]) -> Resolved | None:
    artifact = pin.artifact(relative)
    if not base.is_dir():
        attempts.append(f"{label}: absent")
        return None
    target = base / relative
    if not target.is_file():
        attempts.append(f"{label}: no {relative}")
        return None
    try:
        content = target.read_bytes()
    except OSError as exc:
        attempts.append(f"{label}: unreadable {relative} ({exc.strerror or exc})")
        return None
    artifact.verify(content, label)
    return Resolved(path=relative, source=label, revision=pin.revision,
                    sha256=artifact.sha256, size=artifact.size, content=content)


def resolve_path(
    pin: Pin,
    relative: str,
    *,
    root: Path | str | None = None,
    cache: Path | str | None = None,
    fetch: bool = False,
    runner: Callable[..., Any] | None = None,
) -> Resolved:
    """Digest-verified content for `relative`, plus the source that satisfied the pin."""
    target = Path(cache) if cache is not None else cache_dir(pin.revision)
    attempts: list[str] = []
    tree = target / "tree"
    if fetch and not tree.is_dir():
        # The "git fetch" label is only truthful when the revision was actually
        # fetched. A failed fetch is recorded as an attempt and resolution still
        # falls through to the remaining sources, ending UNRESOLVED: a fetch
        # failure is never an acceptance.
        try:
            fetch_revision(pin, target, runner=runner)
        except (Unresolved, OSError) as exc:
            attempts.append(f"git fetch: {exc}")
    ordered = sources(root, target)
    if fetch:
        ordered = [("git fetch", tree)] + ordered
    for label, base in ordered:
        found = _try_source(pin, relative, label, base, attempts)
        if found is not None:
            return found
    raise Unresolved(
        f"no verifiable source for pinned artifact {relative!r} at revision {pin.revision}",
        attempts,
    ) from None


def resolve(
    pin: Pin,
    relative: str,
    *,
    root: Path | str | None = None,
    cache: Path | str | None = None,
    fetch: bool = False,
    runner: Callable[..., Any] | None = None,
) -> bytes:
    """Pinned bytes for `relative`, verified against `pin.artifacts[]`."""
    return resolve_path(pin, relative, root=root, cache=cache, fetch=fetch, runner=runner).content


def run_git(args: Sequence[str], cwd: Path, timeout: int = FETCH_TIMEOUT_SECONDS) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(cwd), timeout=timeout,
                          capture_output=True, text=True, encoding="utf-8")


def _check_git(action: str, result: Any) -> None:
    if getattr(result, "returncode", None) != 0:
        detail = str(getattr(result, "stderr", "") or "").strip()[:200]
        raise Unresolved(f"git {action} failed (exit {result.returncode}): {detail}", ["git fetch"])


def fetch_revision(pin: Pin, cache: Path | str, *, runner: Callable[..., Any] | None = None) -> Path:
    """Fetch the pinned revision into the cache tree; content is only trusted once verified."""
    target = Path(cache)
    tree = target / "tree"
    call = runner or run_git
    tree.mkdir(parents=True, exist_ok=True)
    if not (tree / ".git").is_dir():
        _check_git("init", call(["init", "-q", "--initial-branch=main", str(tree)], cwd=tree))
        _check_git("remote add", call(["-C", str(tree), "remote", "add", "origin", UPSTREAM_URL], cwd=tree))
    _check_git(f"fetch {pin.revision}",
               call(["-C", str(tree), "fetch", "-q", "--depth", "1", "origin", pin.revision], cwd=tree))
    _check_git(f"checkout {pin.revision}",
               call(["-C", str(tree), "checkout", "-q", "--force", "FETCH_HEAD", "--", "."], cwd=tree))
    return target


def materialize(
    pin: Pin,
    *,
    cache: Path | str | None = None,
    paths: Sequence[str] | None = None,
    root: Path | str | None = None,
    fetch: bool = False,
    runner: Callable[..., Any] | None = None,
) -> list[Resolved]:
    """Write digest-verified artifact bytes into the revision-keyed cache.

    Nothing unverified is ever written, and an unreadable requested path raises
    `Unresolved` rather than returning a short list: a partial cache must not
    look like a completed one.
    """
    target = Path(cache) if cache is not None else cache_dir(pin.revision)
    selected = tuple(paths) if paths is not None else pin.paths()
    for relative in selected:
        pin.artifact(relative)
    tree = target / "tree"
    if fetch and not tree.is_dir():
        fetch_revision(pin, target, runner=runner)
    ordered = ([("git fetch", tree)] if fetch else []) + sources(root, target)
    written: list[Resolved] = []
    missing: list[str] = []
    for relative in selected:
        attempts: list[str] = []
        found = None
        for label, base in ordered:
            found = _try_source(pin, relative, label, base, attempts)
            if found is not None:
                break
        if found is None:
            missing.append(f"{relative} ({', '.join(attempts)})")
            continue
        destination = target / "files" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(found.content)
        written.append(found)
    if missing:
        raise Unresolved(f"could not materialize {len(missing)} pinned artifact(s): "
                         + "; ".join(missing), [label for label, _ in ordered])
    manifest = {
        "revision": pin.revision,
        "state": pin.status,
        "verified": sorted(found.path for found in written),
        "count": len(written),
    }
    (target / "manifest.json").write_bytes(canonical_file(manifest))
    return written


def document(pin: Pin, relative: str, **kwargs: Any) -> Any:
    """Parse one pinned artifact by its declared extension, after digest verification."""
    return load_document(resolve(pin, relative, **kwargs), relative)


def schemas(pin: Pin, **kwargs: Any) -> dict[str, Any]:
    """The five pinned document schemas, keyed by the `model.py` document kind."""
    return {name: document(pin, path, **kwargs) for name, path in sorted(SCHEMA_ARTIFACTS.items())}


def profiles(pin: Pin, **kwargs: Any) -> dict[str, Any]:
    return document(pin, PROFILES_ARTIFACT, **kwargs)


def gate_comparison(pin: Pin, **kwargs: Any) -> dict[str, Any]:
    """Compare the pin's copied gate table against upstream's pinned original.

    The pin states its gates are verbatim from `governance/release-gates.json`,
    so a divergence means one side was edited after recording. This is what makes
    a tampered `consumer_cutover` value a failure instead of a claim.
    """
    record = document(pin, RELEASE_GATES_ARTIFACT, **kwargs)
    upstream = record.get("gates") if isinstance(record.get("gates"), dict) else {}
    if not upstream:
        raise PinError(f"{RELEASE_GATES_ARTIFACT}: no gates object")
    return {
        "format": record.get("format"),
        "upstream_status": record.get("status"),
        "pin_status": pin.status,
        "upstream": {key: upstream[key] for key in sorted(upstream)},
        "pin": {key: pin.gates[key] for key in sorted(pin.gates)},
        "divergent": sorted(key for key in set(upstream) & set(pin.gates)
                            if upstream[key] != pin.gates[key]),
        "only_upstream": sorted(set(upstream) - set(pin.gates)),
        "only_pin": sorted(set(pin.gates) - set(upstream)),
    }


__all__ = ["AUTHORIZED_WORDS", "AuthorityError", "Artifact", "CANONICAL_RULES",
           "CACHE_ENVIRONMENT", "DigestMismatch", "FETCH_TIMEOUT_SECONDS", "Pin", "PinError",
           "PROFILES_ARTIFACT", "RELEASE_GATES_ARTIFACT", "REQUIRED_GATES", "RESOLVED",
           "Resolved", "ROOT_ENVIRONMENT", "SCHEMA_ARTIFACTS", "SIBLING_ROOTS", "UNRESOLVED",
           "UnknownArtifact", "Unresolved", "cache_dir", "default_cache_root", "document",
           "fetch_revision", "gate_comparison", "load_pin", "materialize", "profiles",
           "resolve", "resolve_from", "resolve_path", "run_git", "schemas", "sources",
           "validate_pin"]
