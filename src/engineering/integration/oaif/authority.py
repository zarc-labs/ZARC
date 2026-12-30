# SPDX-License-Identifier: Apache-2.0
"""The single authority for the OAIF release this build consumes.

One file states what is consumed: ``authority.json``, written by
``engineering.tooling.verification.oaif6_vendor`` and nothing else. It pins the upstream
repository, commit and tree, the release, the interface format, the canonicalisation profile,
the read-dialect ceilings, and a ``{bytes, git_blob, sha256}`` row for every vendored path. This
module is the reader for that record; it is not a second source of truth and it holds no expected
digests of its own.

Resolution is from the ``contract/`` directory beside this file, not from a checkout. There is no
sibling-directory lookup, no network fetch, no revision-keyed cache and no fallback root: the bytes
a wheel ships ARE the authority, which is the whole reason a pip install can answer "which OAIF is
this build against". A path that is not in the record is refused, and a file whose bytes disagree
with its row raises :class:`DigestMismatch` rather than resolving to a different answer.

The authorization fields are carried in the measured state, not the desirable one. Upstream's own
``governance/release-gates.json`` says ``CONTRACT_REVIEW_CANDIDATE`` and lists what it does not
claim; the record here says ``consumer_cutover NOT_AUTHORIZED``, ``rights_clearance NOT_RECORDED``,
``normative_admission NOT_APPROVED``, ``release_authorization NOT_GRANTED`` and independent review
``NOT_RUN``. :func:`authorization_findings` exists so that drift toward an authorised word is a
failure rather than an edit, and :func:`gate_comparison` exists so a divergence between this
record and the pinned upstream text is a failure rather than a claim.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from engineering.integration.oaif.canonical import (
    InvalidContract, load_document, load_edition6_payload, load_schema_carrier, read_json_source,
)
from engineering.output_policy import checkout_root

HOME = Path(__file__).resolve().parent
CONTRACT = HOME / "contract"
AUTHORITY_PATH = HOME / "authority.json"
#: The normative prose mirror. It is documentation, not package data: an installed wheel ships
#: the executed corpus under `contract/` and not this tree, so its absence is reported as
#: `NOT_SHIPPED` rather than as a verification failure. The root comes from the shared helper
#: rather than this file's own depth: `parents[N]` here would be an assertion about where this
#: module happens to sit, which is the defect [Z1-006] records and
#: `tests/test_checkout_anchor_ledger.py` refuses.
DOCS_MIRROR = checkout_root(__file__) / "docs" / "upstream" / "oaif-6.0.0"

#: `authority.json` `format` -- the interface-format axis. Distinct from `release`:
#: `specification/core.md` still declares the interface format literally as `oaif/3.0.0` at
#: release 6.0.0; the 5.0.0..6.0.0 diff touches no file under `specification/` at all.
INTERFACE_FORMAT = "oaif/3.0.0"
#: `authority.json` `release` -- the contract-release axis. It carries the axis marker for
#: `tests/test_version_authority.py` because upstream's Edition 6 release and this product's
#: 6.0.0 declaration are the same digits by identity, not by derivation: the value is read from
#: the vendored `contract/edition6/release.json` `version` field, so the exemption is verified
#: against upstream bytes rather than claimed by the marker.
RELEASE = "6.0.0"  # version-axis: edition6_release
#: The Edition 6 *bundle* format token, from `edition6/release.json` `format`. A fourth axis:
#: `INTERFACE_FORMAT` above is what an interface declaration must carry (upstream still spells that
#: `oaif/3.0.0` at release 6.0.0), and this is what the Edition 6 bundle document carries. Reading
#: one as the other is how a bundle token ends up validating an interface declaration.
EDITION6_BUNDLE_FORMAT = "oaif/6.0.0"
#: `edition6/release.json` `publication`. A fail-closed statement of upstream's own state, not a
#: ceiling to relax: the day it changes, the candidate route stops and says so.
EDITION6_PUBLICATION = "blocked"
#: The canonicalisation profile and its version; a third axis, not the release. The
#: literal repeats our release's digits by coincidence (upstream's profile is at 4.0.0
#: while `release` on the row above is at 6.0.0), so it carries the axis marker that
#: `tests/test_version_authority.py` verifies against `authority.json` rather than
#: treating it as a second declaration of the product version.
PROFILE = "oaif-canonical-json/1"
PROFILE_VERSION = "4.0.0"  # version-axis: profile_version
RECORD_SCHEMA = "zarc.oaif-authority/2"
#: Per-path verification states. `NOT_SHIPPED` is not a failure: it means the record names a
#: normative-prose path whose documentation tree an installed wheel does not carry.
RESOLVED = "RESOLVED"
UNRESOLVED = "UNRESOLVED"
NOT_SHIPPED = "NOT_SHIPPED"
UNKNOWN = "UNKNOWN"
UPSTREAM_REPOSITORY = "zarc-labs/OAIF"
SOURCE_COMMIT = "154a7585881b06a0e45547a9b7536eec277e62d3"
SOURCE_TREE = "6b3383249af01d112cf28739d8de2ceb5b4786de"

#: Vendored artifacts read as document schemas, keyed by the `model.py` document kind.
SCHEMA_ARTIFACTS = {
    "interface": "schemas/interface.schema.json",
    "value": "schemas/value.schema.json",
    "binding": "schemas/binding.schema.json",
    "composition": "schemas/composition.schema.json",
    "review_payload": "schemas/review-payload.schema.json",
    "binding_catalog": "schemas/binding-catalog.schema.json",
}
SCHEMA_SUFFIX = ".schema.json"
PROFILES_ARTIFACT = "schemas/profiles.json"
RELEASE_GATES_ARTIFACT = "governance/release-gates.json"
ARTIFACT_STATUS_ARTIFACT = "governance/artifact-status.json"

#: The consumer-side dispositions this build is allowed to state, and the only values
#: they may hold. Every one is an absence of authorization, because that is what was
#: measured; promoting a value here is a governance act, not an edit to this line.
REQUIRED_AUTHORIZATION = {
    "consumer_cutover": "NOT_AUTHORIZED",
    "release_authorization": "NOT_GRANTED",
    "normative_admission": "NOT_APPROVED",
    "rights_clearance": "NOT_RECORDED",
    "independent_review": "NOT_RUN",
    "upstream_status": "CONTRACT_REVIEW_CANDIDATE",
}
#: Words that would turn an open disposition into a claim. Compared case-insensitively
#: against substrings, so ``AUTHORIZED``, ``PRE_AUTHORIZED`` and ``NOT_AUTHORIZED_BUT_CLOSE``
#: all trip the same finding.
AUTHORIZED_WORDS = ("APPROVED", "AUTHORIZED", "GRANTED", "COMPLETE", "ELIGIBLE", "PASSED")
#: `AUTHORIZED_WORDS` minus the ones that legitimately appear inside a NEGATED value.
#: `NOT_AUTHORIZED` is the required state for `consumer_cutover`, so the word list cannot
#: be applied blind to every field; the negation is what makes it safe.
NEGATIONS = ("NOT_", "NO_", "NON_", "UN")


class AuthorityError(ValueError):
    """The authority record is unreadable, self-inconsistent, or not the release this module reads."""


class RecordError(AuthorityError):
    """`authority.json` violates the shape this reader is written against."""


class UnknownArtifact(AuthorityError):
    """A path was requested that the pinned record does not name."""


class DigestMismatch(AuthorityError):
    """Vendored bytes disagree with the digest the record holds for them."""


@dataclass(frozen=True)
class Artifact:
    """One pinned path with the three facts the record asserts about it."""

    relative: str
    size: int
    sha256: str
    git_blob: str


@dataclass(frozen=True)
class Resolved:
    """A pinned path whose bytes were read and hash-verified from the vendored corpus."""

    relative: str
    path: Path
    sha256: str
    size: int
    source: str = "vendored"


@dataclass(frozen=True)
class Authority:
    """The parsed, validated `authority.json` for this build."""

    record: dict[str, Any]
    path: Path
    repository: str
    commit: str
    tree: str
    release: str
    interface_format: str
    profile: str
    profile_version: str
    status: str
    scope: str
    limits: dict[str, int]
    authorization: dict[str, str]
    canonicalization_rules: tuple[str, ...]
    files: dict[str, Artifact]
    executed_paths: tuple[str, ...]
    documented_paths: tuple[str, ...]
    findings: tuple[str, ...]

    def paths(self, prefix: str = "") -> list[str]:
        """Every pinned vendored path, or those starting with `prefix`, sorted."""
        return sorted(rel for rel in self.files if rel.startswith(prefix))

    def row(self, relative: str) -> Artifact:
        if relative not in self.files:
            raise UnknownArtifact(f"{relative} is not in the pinned release record")
        return self.files[relative]

    def gate(self, name: str) -> str:
        return self.authorization.get(name, "UNRECORDED")

    def __len__(self) -> int:
        return len(self.files)


def _hex(value: Any, width: int) -> bool:
    return isinstance(value, str) and len(value) == width and all(c in "0123456789abcdef" for c in value)


def _checked_path(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise RecordError(f"{where}: path must be a non-empty string")
    if any(part in {"", ".", ".."} for part in value.split("/")) or "\\" in value or ":" in value or "\x00" in value:
        raise RecordError(f"{where}: path must be a relative POSIX path inside the corpus: {value!r}")
    return value


def checked_path(value: Any, where: str = "requested path") -> str:
    """The record's own relative-path rule, offered to callers that take a path from a document.

    Public because it is not an implementation detail of parsing `authority.json`: a corpus file that
    names another file (a conformance vector's `input.path`, a manifest row's `path`) hands this
    package a path from *upstream bytes*, and the only safe reading of that is the same one the
    record's keys are held to. Callers that skip it can be talked into a path outside the corpus.
    """
    return _checked_path(value, where)


def _parse_files(record: dict[str, Any]) -> dict[str, Artifact]:
    rows = record.get("files")
    if not isinstance(rows, dict) or not rows:
        raise RecordError("files: must be a non-empty object of path rows")
    files: dict[str, Artifact] = {}
    for relative, row in rows.items():
        rel = _checked_path(relative, "files")
        if not isinstance(row, dict):
            raise RecordError(f"files[{rel}]: row must be an object")
        size, sha, blob = row.get("bytes"), row.get("sha256"), row.get("git_blob")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise RecordError(f"files[{rel}].bytes: must be a non-negative integer")
        if not _hex(sha, 64):
            raise RecordError(f"files[{rel}].sha256: must be 64 lowercase hex characters")
        if not _hex(blob, 40):
            raise RecordError(f"files[{rel}].git_blob: must be 40 lowercase hex characters")
        files[rel] = Artifact(rel, size, sha, blob)
    return files


def _parse_paths(record: dict[str, Any], key: str, files: dict[str, Artifact]) -> tuple[str, ...]:
    value = record.get(key)
    if not isinstance(value, list) or not value:
        raise RecordError(f"{key}: must be a non-empty list")
    out = tuple(sorted(_checked_path(item, f"{key}[{index}]") for index, item in enumerate(value)))
    missing = sorted(set(out) - set(files))
    if missing:
        raise RecordError(f"{key}: {len(missing)} path(s) have no files row: {missing[:4]}")
    if len(set(out)) != len(out):
        raise RecordError(f"{key}: duplicate path entries")
    return out


def validate_record(record: Any, source: str) -> Authority:
    """Build the :class:`Authority` for `record`, refusing anything this reader cannot honour."""
    if not isinstance(record, dict):
        raise RecordError(f"{source}: authority record must be an object")
    for field in ("source_repository", "source_commit", "source_tree", "release", "format",
                  "profile", "profile_version", "status", "scope"):
        if not isinstance(record.get(field), str) or not record[field]:
            raise RecordError(f"{source}: {field} must be a non-empty string")
    if not _hex(record["source_commit"], 40):
        raise RecordError(f"{source}: source_commit must be 40 lowercase hex characters")
    if not _hex(record["source_tree"], 40):
        raise RecordError(f"{source}: source_tree must be 40 lowercase hex characters")
    if record["source_repository"] != UPSTREAM_REPOSITORY:
        raise RecordError(f"{source}: source_repository {record['source_repository']!r} is not "
                          f"{UPSTREAM_REPOSITORY!r}")
    if record["release"] != RELEASE or record["format"] != INTERFACE_FORMAT:
        raise RecordError(f"{source}: this reader serves release {RELEASE} with interface format "
                          f"{INTERFACE_FORMAT}; the record says {record['release']} / "
                          f"{record['format']}")
    if record["profile"] != PROFILE or record["profile_version"] != PROFILE_VERSION:
        raise RecordError(f"{source}: canonicalisation profile must be {PROFILE} at "
                          f"{PROFILE_VERSION}; the record says {record['profile']} at "
                          f"{record['profile_version']}")
    # The two identity constants above are a *declaration by this consumer*, not a copy of the
    # record: they are what this build believes it is against. Before this check they could disagree
    # with the record without anything noticing, which is a second pin in all but effect. A re-key
    # therefore has to move the record and this module together, and `oaif6_vendor
    # --verify-committed` is the leg that prints the lines to move.
    if record["source_commit"] != SOURCE_COMMIT or record["source_tree"] != SOURCE_TREE:
        raise RecordError(f"{source}: this reader serves {UPSTREAM_REPOSITORY} at "
                          f"{SOURCE_COMMIT[:9]} (tree {SOURCE_TREE[:9]}); the record names "
                          f"{record['source_commit'][:9]} / {record['source_tree'][:9]}")
    files = _parse_files(record)
    executed = _parse_paths(record, "executed_paths", files)
    documented = _parse_paths(record, "documented_paths", files)
    # "Executed paths not vendored" is what `_parse_paths` already refused by the time this line
    # runs: it raises `<key>: N path(s) have no files row` for any entry of either leg that the
    # record vendors no bytes for (authority.py `_parse_files`/`_parse_paths`), and that is what
    # "not vendored" means for a record. The set-difference this site used to compute was
    # `executed - record["executed_paths"]`, and `executed` is that same list sorted and checked,
    # so it was empty for every input the function accepts and the branch could not fire. The
    # guarantee is pinned where it is enforced, in `_parse_paths` and at
    # `tests/test_oaif_canonical_core.py:298`; it is not restated here as an unreachable second copy.

    limits = record.get("limits")
    if not isinstance(limits, dict):
        raise RecordError(f"{source}: limits must be an object")
    for name in ("source_bytes", "json_depth", "json_nodes"):
        value = limits.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise RecordError(f"{source}: limits.{name} must be a positive integer")

    authorization = record.get("authorization")
    if not isinstance(authorization, dict) or not authorization:
        raise RecordError(f"{source}: authorization must be a non-empty object")
    for name, value in sorted(authorization.items()):
        if not isinstance(value, str) or not value:
            raise RecordError(f"{source}: authorization.{name} must be a non-empty string")

    rules = record.get("canonicalization_rules")
    if not isinstance(rules, list) or not all(isinstance(r, str) and r for r in rules):
        raise RecordError(f"{source}: canonicalization_rules must be a list of non-empty strings")

    findings: list[str] = []
    findings.extend(authorization_findings(authorization))
    return Authority(
        record=record,
        path=Path(source),
        repository=record["source_repository"],
        commit=record["source_commit"],
        tree=record["source_tree"],
        release=record["release"],
        interface_format=record["format"],
        profile=record["profile"],
        profile_version=record["profile_version"],
        status=record["status"],
        scope=record["scope"],
        limits=dict(limits),
        authorization={str(k): str(v) for k, v in sorted(authorization.items())},
        canonicalization_rules=tuple(rules),
        files=files,
        executed_paths=executed,
        documented_paths=documented,
        findings=tuple(findings),
    )


def authorization_findings(authorization: dict[str, Any]) -> list[str]:
    """Every way this authorization block differs from the measured state.

    Two checks, both deliberately blunt. First, a required disposition that has moved off its
    recorded value. Second, any affirmative-authorisation word appearing in a value that is not a
    negation of it -- a newly invented ``PARTIAL_CUTOVER_AUTHORIZED`` trips the first check only if
    it replaces a required key, and the second catches it either way.
    """
    findings: list[str] = []
    for name, required in sorted(REQUIRED_AUTHORIZATION.items()):
        if name not in authorization:
            findings.append(f"authorization.{name} is absent; the record must state {required!r}")
        elif str(authorization[name]) != required:
            findings.append(f"authorization.{name} is {authorization[name]!r}, not the measured "
                            f"{required!r}")
    for name, value in sorted(authorization.items()):
        text = str(value).upper()
        if any(text.startswith(neg) for neg in NEGATIONS):
            continue
        for word in AUTHORIZED_WORDS:
            if word in text:
                findings.append(f"authorization.{name} = {value!r} asserts {word!r} without a negation")
    return findings


def load(path: Path | str | None = None) -> Authority:
    """Read and validate `authority.json` (or `path`) without touching the corpus bytes."""
    target = Path(path) if path is not None else AUTHORITY_PATH
    if not target.is_file():
        raise AuthorityError(f"authority record not found: {target}")
    raw = target.read_bytes()
    if len(raw) > 4 * 1024 * 1024:
        raise AuthorityError(f"authority record exceeds the reader bound: {target}")
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise AuthorityError(f"{target}: not readable UTF-8 JSON: {exc}") from exc
    return validate_record(record, str(target))


_CACHE: list[Authority | None] = [None]


def authority(*, refresh: bool = False) -> Authority:
    """The process-wide authority, loaded once unless `refresh` is set."""
    if refresh or _CACHE[0] is None:
        _CACHE[0] = load()
    return _CACHE[0]  # type: ignore[return-value]


def artifact_path(relative: str, auth: Authority | None = None) -> Path:
    """The on-disk location of a pinned path, refusing anything the record does not name."""
    record = auth or authority()
    record.row(relative)
    return CONTRACT / relative


def artifact_bytes(relative: str, *, auth: Authority | None = None) -> bytes:
    """Vendored bytes for `relative`, hash-verified against the record.

    A missing file, a length that moved, and a digest that moved are three distinct failures; all
    three refuse rather than resolve, so no caller can read unverified upstream bytes by accident.
    """
    record = auth or authority()
    row = record.row(relative)
    target = CONTRACT / relative
    if not target.is_file():
        raise DigestMismatch(f"{relative}: pinned but not present under {target.relative_to(HOME.parent)}")
    data = target.read_bytes()
    if len(data) != row.size:
        raise DigestMismatch(f"{relative}: {len(data)} bytes on disk, record says {row.size}")
    actual = hashlib.sha256(data).hexdigest()
    if actual != row.sha256:
        raise DigestMismatch(f"{relative}: sha256 {actual[:16]}... is not the pinned "
                             f"{row.sha256[:16]}...")
    return data


def git_blob_id(data: bytes) -> str:
    """The Git blob identity of `data`, computed from the bytes and nothing else.

    The record states two digests per path -- a SHA-256 and the upstream Git blob id -- and only one
    of them is recomputable from the vendored file by an ordinary hash. A blob id is
    ``sha1("blob <len>\\0" + bytes)``, so the pair can be checked against each other with no checkout
    and no network. That is what makes a *partially* hand-edited row fail: update the SHA-256 and
    leave the blob id, and :func:`verify_corpus` reports the disagreement instead of trusting it.
    """
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def resolve(relative: str, *, auth: Authority | None = None) -> Resolved:
    """Read a pinned artifact and report its verified digest, length and source label."""
    data = artifact_bytes(relative, auth=auth)
    return Resolved(relative, CONTRACT / relative, hashlib.sha256(data).hexdigest(), len(data))


def document(relative: str, *, auth: Authority | None = None) -> Any:
    """Parse a pinned artifact through the package's own read dialect.

    This is the only way upstream bytes enter Python here: ``load_document`` enforces the bounded,
    duplicate-refusing, non-float-accepting read the profile declares, so a caller cannot get a
    document by a looser second route.
    """
    return load_document(artifact_bytes(relative, auth=auth), relative)


def schemas(*, auth: Authority | None = None) -> dict[str, Any]:
    """The pinned document schemas, keyed by the `model.py` document kind.

    Carriers, not instance documents: read on the carrier route so a numeric bound upstream writes
    as a JSON number still parses. Byte integrity comes from `artifact_bytes` either way.
    """
    return {kind: schema_carrier(rel, auth=auth) for kind, rel in sorted(SCHEMA_ARTIFACTS.items())}


def schema_carriers(*, auth: Authority | None = None) -> tuple[str, ...]:
    """Every vendored path declared to be a JSON Schema carrier.

    Derived from the record rather than typed here, so a schema that leaves the corpus leaves the
    exemption with it, and one that arrives is covered without anyone editing this file.
    """
    record = auth or authority()
    return tuple(sorted(p for p in record.executed_paths if p.endswith(SCHEMA_SUFFIX)))


def schema_carrier(relative: str, *, auth: Authority | None = None) -> Any:
    """Read a pinned JSON Schema carrier. Refuses anything that is not one.

    The distinction is upstream's, not a convenience: `specification/core.md` section 2 bans
    non-integer numeric tokens from what an author may *declare*, while `edition6/LANGUAGE.md`
    states that same ban as a rule about payload validation, and upstream's own CI compiles the
    bundle schema with `Draft202012Validator`. Since `154a75858` the bundle schema bounds its float
    fields with the IEEE-754 limits, which are unwritable under the declaration rule, so the two
    classes cannot share one reader. Every ceiling, the duplicate-key refusal and the non-finite
    refusal still apply, and a carrier's bytes stay hash-pinned.
    """
    record = auth or authority()
    if not relative.endswith(SCHEMA_SUFFIX):
        raise AuthorityError(f"{relative}: not a schema carrier (read it as a document)")
    if relative not in schema_carriers(auth=record):
        raise AuthorityError(f"{relative}: not a pinned carrier in this release")
    return load_schema_carrier(artifact_bytes(relative, auth=record), relative)


def profiles(*, auth: Authority | None = None) -> dict[str, Any]:
    return document(PROFILES_ARTIFACT, auth=auth)


#: The Edition 6 conformance case list. Its `example` fields name the payload documents the
#: corpus replays, so it is also the evidence for which executed paths may reach the payload
#: read route -- derived from digest-pinned bytes rather than typed in here, exactly like
#: :func:`schema_carriers` derives the carrier exemption.
EDITION6_CASES_ARTIFACT = "edition6/cases.json"


def edition6_case_examples(*, auth: Authority | None = None) -> tuple[str, ...]:
    """Every `edition6/` example document named by the vendored Edition 6 case list.

    Read through the same bounded dialect as the rest of the corpus (duplicate keys refused,
    integers inside the safe interval); the top-level array is a published case list, so this
    parses the source directly instead of going through :func:`document`, which would refuse
    it as a non-object. A `set` overlay value outside the dialect would make the list itself
    unreadable -- refused here as an `AuthorityError` rather than half-counted.
    """
    record = auth or authority()
    if EDITION6_CASES_ARTIFACT not in record.executed_paths:
        raise AuthorityError(f"{EDITION6_CASES_ARTIFACT}: not a pinned executed path in this release")
    raw = artifact_bytes(EDITION6_CASES_ARTIFACT, auth=record)
    try:
        cases = read_json_source(raw.decode("utf-8"))
    except (InvalidContract, UnicodeError, json.JSONDecodeError) as exc:
        raise AuthorityError(f"{EDITION6_CASES_ARTIFACT}: case list unreadable: {exc}") from exc
    if not isinstance(cases, list) or not cases:
        raise AuthorityError(f"{EDITION6_CASES_ARTIFACT}: expected a non-empty top-level array")
    names: set[str] = set()
    for position, case in enumerate(cases):
        if not isinstance(case, dict) or not isinstance(case.get("example"), str) or not case["example"]:
            raise AuthorityError(f"{EDITION6_CASES_ARTIFACT}[{position}]: case carries no example name")
        names.add(_checked_path(f"edition6/{case['example']}", f"case[{position}].example"))
    missing = sorted(names - set(record.executed_paths))
    if missing:
        raise AuthorityError(f"{EDITION6_CASES_ARTIFACT} names unpinned payloads: {missing[:4]}")
    return tuple(sorted(names))


def edition6_payload_document(relative: str, *, auth: Authority | None = None) -> Any:
    """Read a corpus-named Edition 6 example on the payload dialect.

    The narrow place where `edition6/LANGUAGE.md`'s numeric law -- finite float64 fields are
    payload data, not declaration defects -- is admitted into this package: reachable only for
    a path named by the vendored `edition6/cases.json`, bytes still hash-pinned through
    :func:`artifact_bytes`, and every ceiling, the duplicate-key refusal and the safe-integer
    bound still apply. Documents the strict :func:`load_document` accepts are read on that
    route first; see `crosscheck.crosscheck` for the per-file, evidence-driven order.
    """
    record = auth or authority()
    if relative not in edition6_case_examples(auth=record):
        raise AuthorityError(f"{relative}: not an example document named by the vendored case list")
    return load_edition6_payload(artifact_bytes(relative, auth=record), relative)


#: The two vendored Edition 6 control documents that state the verifier identity. Both are rows of
#: this record, so the identity is read *out of the pinned bytes* instead of being typed a second
#: time here: ``authority.json`` has no verifier key, and inventing one would be a hand-kept pin for
#: a repository this record cannot attest. What the pinned bytes DO attest is upstream's own
#: declaration of which checker it built the bundle against -- which is the weaker, honest statement.
EDITION6_PROVENANCE_ARTIFACT = "edition6/provenance.json"
EDITION6_RELEASE_ARTIFACT = "edition6/release.json"
#: The repository upstream names as the verifier, and the only one :func:`verifier_identity` accepts.
VERIFIER_REPOSITORY = "zarc-labs/OAIF-verification"
_HEX40 = "0123456789abcdef"


def _is_full_hex(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 40 and all(c in _HEX40 for c in value)


def verifier_identity(*, auth: Authority | None = None) -> dict[str, Any]:
    """The verifier revision the vendored Edition 6 bundle declares, read from the pinned bytes.

    Two digest-pinned documents state it and have to agree: ``edition6/provenance.json``
    `references.verifier.repository` / `.revision`, and ``edition6/release.json`
    `dependencies.verifier`. Either alone would be a single witness; a re-key that moved one and not
    the other is exactly the drift this function refuses rather than passes through. The bundle
    format token and the publication state are re-read on the same pass because the answer depends
    on them: an ``oaif/6.0.0`` bundle whose publication is no longer ``blocked`` is a different
    claim than the one this record makes, and a verifier identity quoted from it would be inherited
    from a document this package has not re-reviewed.

    What this attests is upstream's declaration. What it does NOT attest is any byte of the other
    repository: no row of this record names a path in it, so the verifier's tree identity stays
    outside this package's authority and is checked only against a provisioned checkout
    (``edition6_candidate._check_checkout``). A caller that reads this as a conformance result has
    over-read it.
    """
    record = auth or authority()
    provenance = document(EDITION6_PROVENANCE_ARTIFACT, auth=record)
    release = document(EDITION6_RELEASE_ARTIFACT, auth=record)
    references = provenance.get("references") if isinstance(provenance, dict) else None
    declared = references.get("verifier") if isinstance(references, dict) else None
    if not isinstance(declared, dict):
        raise AuthorityError(f"{EDITION6_PROVENANCE_ARTIFACT}: references.verifier is "
                             f"{declared!r}; the bundle declares no verifier to read")
    repository = declared.get("repository")
    if repository != VERIFIER_REPOSITORY:
        raise AuthorityError(f"{EDITION6_PROVENANCE_ARTIFACT}: names {repository!r} as the verifier, "
                             f"not {VERIFIER_REPOSITORY!r}; this reader would be mislabelling it")
    revision = declared.get("revision")
    if not _is_full_hex(revision):
        raise AuthorityError(f"{EDITION6_PROVENANCE_ARTIFACT}: verifier revision {revision!r} is not "
                             "a full 40-lowercase-hex commit id; an abbreviation is not an identity")
    dependency = release.get("dependencies") if isinstance(release, dict) else None
    stated = dependency.get("verifier") if isinstance(dependency, dict) else None
    if stated != revision:
        raise AuthorityError(f"{EDITION6_RELEASE_ARTIFACT} declares verifier {stated!r} while "
                             f"{EDITION6_PROVENANCE_ARTIFACT} declares {revision!r}; two pinned "
                             "documents of one identity disagree")
    bundle_format = release.get("format") if isinstance(release, dict) else None
    if bundle_format != EDITION6_BUNDLE_FORMAT:
        raise AuthorityError(f"{EDITION6_RELEASE_ARTIFACT}: bundle format {bundle_format!r} is not "
                             f"{EDITION6_BUNDLE_FORMAT!r}; the identity below describes a bundle of "
                             "a different edition")
    publication = release.get("publication") if isinstance(release, dict) else None
    if publication != EDITION6_PUBLICATION:
        raise AuthorityError(f"{EDITION6_RELEASE_ARTIFACT}: publication {publication!r} is not "
                             f"{EDITION6_PUBLICATION!r}; a bundle upstream has published is not the "
                             "candidate this record consumes, and its verifier pin is unreviewed")
    return {"repository": repository, "revision": revision,
            "license_blob": declared.get("licenseBlob"),
            "distributed": declared.get("distributed"),
            "bundle_format": bundle_format, "publication": publication,
            "declared_by": [EDITION6_PROVENANCE_ARTIFACT, EDITION6_RELEASE_ARTIFACT],
            "attests": "upstream's declaration of its own checker, not a ZARC verification result"}


def release_gates(*, auth: Authority | None = None) -> dict[str, Any]:
    return document(RELEASE_GATES_ARTIFACT, auth=auth)


def artifact_status(*, auth: Authority | None = None) -> dict[str, str]:
    return document(ARTIFACT_STATUS_ARTIFACT, auth=auth)


def gate_comparison(*, auth: Authority | None = None) -> dict[str, Any]:
    """Compare this build's authorization block against upstream's own pinned gate text.

    The two sides are different records with different owners: upstream's ``governance/
    release-gates.json`` states upstream's gates, ``authority.json`` states what ZARC may act on.
    A name present on both sides must agree, and upstream's ``non_claims`` must still be present --
    deleting them is how a contract-review candidate quietly becomes an approved dependency.
    """
    record = auth or authority()
    upstream = release_gates(auth=record)
    gates = upstream.get("gates") if isinstance(upstream.get("gates"), dict) else {}
    non_claims = upstream.get("non_claims")
    shared = sorted(set(gates) & set(record.authorization))
    divergent = sorted(key for key in shared if gates[key] != record.authorization[key])
    return {
        "upstream_format": upstream.get("format"),
        "upstream_status": upstream.get("status"),
        "upstream_candidate_version": upstream.get("candidate_version"),
        "record_status": record.status,
        "record_release": record.release,
        "upstream": {key: gates[key] for key in sorted(gates)},
        "record": {key: record.authorization[key] for key in sorted(record.authorization)},
        "shared": shared,
        "divergent": divergent,
        "only_upstream": sorted(set(gates) - set(record.authorization)),
        "only_record": sorted(set(record.authorization) - set(gates)),
        "non_claims_present": bool(non_claims) if isinstance(non_claims, list) else False,
        "non_claims": list(non_claims) if isinstance(non_claims, list) else [],
    }


def verify_corpus(*, auth: Authority | None = None) -> dict[str, Any]:
    """Hash-verify every pinned path and report per-path state.

    Two roots, because the record covers two kinds of material. The 118 executed paths are the
    corpus the build runs against and live under ``contract/`` beside this file; the 28 documented
    paths are normative prose and live under ``docs/upstream/oaif-6.0.0/``. A path the record names
    that is absent from its own root, or whose bytes disagree with it, is ``UNRESOLVED``. Prose
    whose mirror is not present -- an installed wheel ships the corpus, not the documentation tree
    -- is ``NOT_SHIPPED`` and does not fail the status, because that is a packaging fact rather
    than a drift claim; ``counts`` reports all three so a reader sees what was and was not checked.

    Returns a report rather than raising, so a caller sees every drifted path instead of only the
    first. ``status`` is ``PASS`` only when every executed path verified.
    """
    record = auth or authority()
    executed = set(record.executed_paths)
    documented = set(record.documented_paths)
    prose_present = DOCS_MIRROR.is_dir()
    paths: dict[str, dict[str, Any]] = {}
    for relative in record.paths():
        row = record.row(relative)
        root = CONTRACT if relative in executed else DOCS_MIRROR
        if relative not in executed and not prose_present:
            paths[relative] = {"state": NOT_SHIPPED,
                               "reason": f"normative prose mirror absent: {DOCS_MIRROR}"}
            continue
        target = root / relative
        if not target.is_file():
            paths[relative] = {"state": UNRESOLVED,
                               "reason": f"{relative}: pinned but absent from {target}"}
            continue
        data = target.read_bytes()
        if len(data) != row.size:
            paths[relative] = {"state": UNRESOLVED,
                               "reason": f"{relative}: {len(data)} bytes on disk, record says "
                                         f"{row.size}"}
            continue
        actual = hashlib.sha256(data).hexdigest()
        if actual != row.sha256:
            paths[relative] = {"state": UNRESOLVED,
                               "reason": f"{relative}: sha256 {actual[:16]}... is not the pinned "
                                         f"{row.sha256[:16]}..."}
            continue
        if git_blob_id(data) != row.git_blob:
            # The SHA-256 reproduced and the blob id did not: the row was written by two different
            # measurements. A record is only one statement if both halves of it can be checked
            # against the same bytes, so this is drift rather than a cosmetic mismatch.
            paths[relative] = {"state": UNRESOLVED,
                               "reason": f"{relative}: bytes hash to the pinned sha256 but to blob "
                                         f"{git_blob_id(data)[:16]}..., not the pinned "
                                         f"{row.git_blob[:16]}..."}
            continue
        paths[relative] = {"state": RESOLVED, "sha256": actual, "size": len(data),
                           "git_blob": row.git_blob, "root": "contract" if relative in executed
                           else "docs-mirror", "executed": relative in executed,
                           "documented": relative in documented}
    blocked = sorted(p for p, item in paths.items() if item["state"] == UNRESOLVED)
    executed_blocked = [p for p in blocked if p in executed]
    return {
        "schema": RECORD_SCHEMA,
        # Only the executed corpus gates the verdict; absent prose is a packaging fact.
        "status": "PASS" if not executed_blocked else UNRESOLVED,
        "source": {"repository": record.repository, "commit": record.commit, "tree": record.tree},
        "release": record.release,
        "interface_format": record.interface_format,
        "profile": {"id": record.profile, "version": record.profile_version},
        "limits": dict(record.limits),
        "authorization": {k: record.authorization[k] for k in sorted(record.authorization)},
        "counts": {"pinned": len(paths),
                   "verified": sum(1 for i in paths.values() if i["state"] == RESOLVED),
                   "executed": len(executed), "documented": len(documented),
                   "not_shipped": sum(1 for i in paths.values() if i["state"] == NOT_SHIPPED),
                   "unresolved": len(blocked)},
        "roots": {"contract": str(CONTRACT), "docs_mirror": str(DOCS_MIRROR),
                  "docs_mirror_present": prose_present},
        "findings": list(record.findings),
        "paths": paths,
        "unresolved": blocked,
    }


def corpus_digests(records: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Aggregate ``{path, sha256}`` verification rows into a plain path-to-digest map."""
    return {str(row["path"]): str(row["sha256"]) for row in records if "sha256" in row}


UNKNOWN = "UNKNOWN"

__all__ = ["ARTIFACT_STATUS_ARTIFACT", "AUTHORIZED_WORDS", "AUTHORITY_PATH", "Artifact",
           "Authority", "AuthorityError", "CONTRACT", "DigestMismatch", "EDITION6_BUNDLE_FORMAT",
           "EDITION6_CASES_ARTIFACT", "EDITION6_PROVENANCE_ARTIFACT", "EDITION6_PUBLICATION",
           "EDITION6_RELEASE_ARTIFACT", "VERIFIER_REPOSITORY",
           "HOME",
           "INTERFACE_FORMAT", "NOT_SHIPPED", "NEGATIONS", "PROFILES_ARTIFACT", "PROFILE", "PROFILE_VERSION",
           "RECORD_SCHEMA", "RELEASE", "RELEASE_GATES_ARTIFACT", "RESOLVED", "REQUIRED_AUTHORIZATION",
           "SOURCE_COMMIT", "SOURCE_TREE", "UNKNOWN", "UNRESOLVED", "UnknownArtifact",
           "Resolved", "SCHEMA_ARTIFACTS", "UPSTREAM_REPOSITORY", "artifact_bytes", "artifact_path",
           "artifact_status", "authorization_findings", "authority", "corpus_digests",
           "document", "edition6_case_examples", "edition6_payload_document",
           "gate_comparison", "git_blob_id", "load", "profiles", "release_gates", "resolve",
           "schemas", "validate_record", "verifier_identity", "verify_corpus"]
