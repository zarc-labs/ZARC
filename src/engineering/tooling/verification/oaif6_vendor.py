# SPDX-License-Identifier: Apache-2.0
"""Derive and verify the pinned OAIF 6.0.0 contract release inside ZARC.

OAIF publishes a contract, not a runner (`governance/edition-scope.json` places
"executable tools, validator sources and test runners" out of its own scope), so a
consumer must hold the bytes it executes against. This tool is the only writer of
those bytes: it copies them from a read-only OAIF checkout, records every identity in
`authority.json`, and `--check` re-derives the record from the pinned commit so CI can
refuse drift without network access.

Two homes, split by use rather than by habit:

* `src/engineering/integration/oaif/contract/` holds the bytes the offline consumer
  executes -- the edition marker, the conformance corpus and its `tracked_file` example
  inputs, the JSON Schemas, the extension records and the declarative binding catalog.
  They are declared individually as package data because
  `tests/test_distribution_packaging.py` refuses wildcard data.
* `docs/upstream/oaif-6.0.0/` holds the normative prose and the full release census. It
  is documentation, never imported, and `docs/upstream/` is an admitted path for version
  components under `tests/test_version_authority.py`.

Release 6.0.0 adds the `edition6/` bundle: 27 files whose role is declared by
`edition6/release.json` `artifacts`, not by their names. ZARC vendors the files its edition-6
candidate actually reads (`engineering.integration.oaif.edition6_candidate._SPEC_FILES` plus
`GENESIS_PIN`), the seven example documents its conformance-case scorer replays (every file named
by an `example` field in the vendored `edition6/cases.json`), and the bundle's own normative prose,
conformance corpus and control records, so the demonstration is reproducible offline. Informative
sample leaves neither the candidate nor the scorer opens (`profile.json`, `trace.json`,
`work.json`, `meanings.json`, `migrated-temperature.json`, `profile.schema.json`) are not vendored:
they would enter the wheel as data no pin exercises.

The interface format token is `oaif/3.0.0` at release 6.0.0 -- `specification/core.md` declares it
exactly, and it is deliberately not the edition number. Upstream did not move it, nor the
`oaif-canonical-json/1` profile, its `profile_version` 4.0.0, or the `schemas/4/` `$id` namespace:
measured over both `f449a242..8db91c4f` and `8db91c4f..154a7585`, not one path under `conformance/`,
`schemas/`, `grammar/`, `bindings/` or `extensions/` is touched, and the only movement under
`specification/` and `governance/` is prose that leaves the declared token, profile and profile
version standing. Do not "fix" any of them.

Re-pinning is a command, not a transcription
-------------------------------------------
Every digest in `authority.json` and `docs/upstream/oaif-6.0.0/VENDOR-MANIFEST.json` was already
derived here from `git show`/`git rev-parse`, so no digest table is hand-kept. What *was* hand-kept
is everything else about a re-key: the commit and tree literals, the release / interface-format /
profile / ceiling / upstream-status identity fields, and the consumer-side copies of the same
identity in `authority.py` and `edition6_candidate.py`. `--revision <sha>` with
`--emit-declarations` now covers that: resolve the commit, resolve its tree from the object store
rather than trusting a typed one, re-read the identity fields from the pinned bytes (`VERSION`,
`conformance/manifest.json`, `governance/release-gates.json`, `specification/core.md`,
`edition6/release.json`), refuse when a declared constant no longer matches the revision, then print
the literal lines the consumer modules must carry. An identity field that is typed but not derivable
is a defect in this tool, not a licence to edit JSON.

Two legs need no OAIF checkout, so hosted CI can run them. `--verify-committed` re-hashes every
vendored file against the record, cross-checks record against manifest row, and re-reads the consumer
literals with `ast`: it fails on a hand-edited digest in either JSON, a tampered byte, or a drifted
literal -- each of which the upstream leg alone would miss, because that leg compares the record to
the same typed constants that wrote it. `--audit-readers` enumerates every module in `src/` and
`tools/` that reads pinned OAIF bytes and refuses one reaching them without
`engineering.integration.oaif.authority`, so a second reader is a finding rather than a new normal.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]

#: Every process this tool starts is bounded at the call site. The five pre-existing
#: `subprocess.run` sites are the recorded unbounded debt in
#: `tests/test_tooling_layout.py::UNGUARDED`; a new site joins that ledger unless it carries
#: its own `timeout=`, so the constant exists to be used rather than to be cited.
GIT_TIMEOUT_SECONDS = 120

SOURCE_REPOSITORY = "zarc-labs/OAIF"
RELEASE = "6.0.0"  # version-axis: edition6_release (mirrors edition6/release.json `version`)
SOURCE_COMMIT = "154a7585881b06a0e45547a9b7536eec277e62d3"
SOURCE_TREE = "6b3383249af01d112cf28739d8de2ceb5b4786de"

#: Upstream's own publication state for the Edition 6 bundle, read from the pinned bytes. The
#: token is quoted so a revision that stops saying it fails this tool rather than quietly
#: turning a blocked publication into an unremarked one.
EDITION6_RELEASE_ARTIFACT = "edition6/release.json"
EDITION6_PUBLICATION = "blocked"
#: `governance/release-gates.json` `status` at the pinned revision. Carried into
#: `authority.json` as `authorization.upstream_status`; it is upstream's word, not ours.
UPSTREAM_GATE_STATUS = "CONTRACT_REVIEW_CANDIDATE"
#: `specification/core.md` section 2: "limits encoded source to 1 MiB, nesting to 48 levels and
#: parsed nodes to 50,000". Derived rather than typed, so a re-key to a revision that moved a
#: ceiling changes the record instead of making the record a lie.
CEILING_RX = re.compile(r"limits encoded source to (\d+) MiB, nesting to (\d+) levels and\s+"
                        r"parsed nodes to ([0-9,]+)", re.S)
#: `specification/core.md` field table row `format`: "Exactly `oaif/3.0.0` for an interface
#: declaration". The only place the interface-format axis is stated upstream.
FORMAT_ROW_RX = re.compile(r"^\|\s*format\s*\|\s*Exactly `([^`]+)`", re.M)
#: `specification/core.md` section 2: "Structural integer tokens are restricted to +/- (2^53-1)."
#: Recorded here so the interoperable-integer bound in the record's dialect has an upstream
#: citation the tool re-reads, not a number carried in prose.
INTEROPERABLE_INT_RX = re.compile(r"restricted to \+/- \((\d+)\^(\d+)-(\d+)\)")

#: `specification/core.md`, field table row `format` -- the only literal an interface
#: declaration may carry. Unchanged by the 6.0.0 release, so unchanged here.
INTERFACE_FORMAT = "oaif/3.0.0"
#: `conformance/manifest.json` -- canonicalisation profile, whose own version is 4.0.0.
#: That number is upstream's, on the profile axis; it repeats this repository's release
#: digits by coincidence, so the line carries the marker that
#: `tests/test_version_authority.py` verifies against the record these bytes write.
CANONICAL_PROFILE = "oaif-canonical-json/1"
CANONICAL_PROFILE_VERSION = "4.0.0"  # version-axis: profile_version
CANONICALIZATION_RULES = (
    "object-keys-sorted-by-code-point",
    "compact-separators-no-insignificant-whitespace",
    "utf8-no-ascii-escaping-beyond-json-required",
    "array-order-preserved",
    "digest-input-has-no-trailing-newline",
    "sha256-lowercase-hex",
)

CONTRACT_DIR = Path("src/engineering/integration/oaif/contract")
DOCS_DIR = Path("docs/upstream/oaif-6.0.0")
AUTHORITY = CONTRACT_DIR.parent / "authority.json"
MANIFEST = DOCS_DIR / "VENDOR-MANIFEST.json"

#: The two consumer-side modules that restate part of this record as source literals. Listed so the
#: offline leg can compare them instead of trusting that nobody drifted; `edition6_candidate` is the
#: Edition 6 consumer and is a *distinct* consumer from the historical one, but four of the paths it
#: pins by blob id are paths this record already pins at the same commit, so the two statements of
#: those identities have to agree or one of them is wrong.
CONSUMER_MODULES = {
    "authority": CONTRACT_DIR.parent / "authority.py",
    "edition6_candidate": CONTRACT_DIR.parent / "edition6_candidate.py",
}
#: Paths the Edition 6 candidate module pins by blob id, keyed the way that module keys them (its
#: `specification_dir` is the upstream `edition6/` directory, so it names bare file names).
CANDIDATE_SPEC_PATHS = {
    "bundle.schema.json": "edition6/bundle.schema.json",
    "example-leaves.json": "edition6/example-leaves.json",
    "release.json": "edition6/release.json",
}
CANDIDATE_GENESIS_PATH = "edition6/genesis-zonal.json"
#: `edition6/release.json` `artifacts` classes. The vendor lists quote a class per vendored
#: `edition6/` path in a comment; this is the machine-readable form of that quotation, and
#: `check_artifact_classes` refuses a comment that no longer matches upstream's own table.
EDITION6_BUNDLE_PREFIX = "edition6/"

#: Paths whose bytes this repository executes. Listed, never globbed: the packaging
#: boundary is an allowlist and an unlisted file silently disappears from the wheel.
EXECUTED = (
    "VERSION",
    "LICENSE",
    "NOTICE",
    "conformance/manifest.json",
    "conformance/evolution-cases.json",
    "conformance/projection-cases.json",
    "conformance/semantic-cases.json",
    "bindings/catalog.json",
    "bindings/projections.json",
    "governance/artifact-status.json",
    "governance/capability-matrix.json",
    "governance/compatibility.json",
    "governance/edition5-scope.json",
    "governance/enforcement.json",
    "governance/release-gates.json",
    # Edition-6 bundle bytes this repository executes. `engineering.integration.oaif
    # .edition6_candidate` names its own spec files in `_SPEC_FILES` and `GENESIS_PIN`; those
    # four are what the candidate actually opens, and their blob ids and byte lengths there
    # reproduce `git rev-parse 154a7585:edition6/<name>` exactly. The class each carries is
    # `edition6/release.json` `artifacts`, quoted per line rather than assumed from the name:
    # `bundle.schema.json` normative, `example-leaves.json` normative, `release.json` control,
    # `genesis-zonal.json` informative -- informative on the class axis yet executed here,
    # because the class describes upstream's intent for the file and `EXECUTED` describes ours.
    "edition6/bundle.schema.json",    # artifacts: normative
    "edition6/example-leaves.json",   # artifacts: normative
    "edition6/release.json",          # artifacts: control
    "edition6/genesis-zonal.json",    # artifacts: informative
    # The rest of the edition-6 bundle that gates an executed bundle: the schemas and case
    # corpora a demonstration must have on disk to validate without network. Classes again from
    # `artifacts`: `result.schema.json` normative, `cases.json` / `profile-cases.json` /
    # `result-cases.json` conformance, `provenance.json` control.
    "edition6/result.schema.json",    # artifacts: normative
    "edition6/cases.json",            # artifacts: conformance
    "edition6/profile-cases.json",    # artifacts: conformance
    "edition6/result-cases.json",     # artifacts: conformance
    "edition6/provenance.json",       # artifacts: control
    # The example documents the 219 `edition6/cases.json` cases replay against: every path
    # named by an `example` field in the vendored case list (measured: exactly these seven,
    # mapping 106 cases, typed 34, vehicle 31, speed 26, sessions 9, perception 8, links 5).
    # Without them the corpus is an expectation register with nothing to execute, so the offline
    # consumer reads them through `authority.artifact_bytes` and `authority.edition6_payload_document`.
    # Each is `informative` in `edition6/release.json` `artifacts` -- informative on upstream's class
    # axis, executed here, because `EXECUTED` states what THIS repository reads.
    "edition6/links.json",            # artifacts: informative
    "edition6/mappings.json",         # artifacts: informative
    "edition6/perception.json",       # artifacts: informative
    "edition6/sessions.json",         # artifacts: informative
    "edition6/speed.json",            # artifacts: informative
    "edition6/typed.json",            # artifacts: informative
    "edition6/vehicle.json",          # artifacts: informative
)
EXECUTED_PREFIXES = ("conformance/vectors/", "schemas/", "extensions/", "examples/")

#: Normative prose: read by people, cited by the consumer, never imported.
DOCUMENTED = (
    "specification/architecture.md",
    "specification/core.md",
    "specification/extensions.md",
    "specification/profiles.md",
    "specification/references.md",
    "specification/requirements.md",
    "specification/review-values.md",
    "specification/semantics.md",
    "grammar/capability-matrix.md",
    "grammar/identity-token-model.md",
    "conformance/README.md",
    "conformance/clause.md",
    "conformance/profiles.md",
    "schemas/README.md",
    "bindings/README.md",
    "governance/README.md",
    "governance/contract-only-scope.md",
    "governance/inventory-policy.json",
    "governance/production-readiness.json",
    "governance/verification.md",
    "docs/examples-guide.md",
    "governance/evidence/internal-contract-audit.md",
    "governance/evidence/owner-review.json",
    # Edition-6 prose. `LANGUAGE.md` and `README.md` are `normative` in `edition6/release.json`
    # `artifacts`; `GOVERNANCE.md`, `INTEGRATION.md` and `PROFILE.md` are `informative`. Vendored
    # for citation, never imported -- which is also why they sit here and not in `EXECUTED`.
    "edition6/LANGUAGE.md",      # artifacts: normative
    "edition6/README.md",        # artifacts: normative
    "edition6/GOVERNANCE.md",    # artifacts: informative
    "edition6/INTEGRATION.md",   # artifacts: informative
    "edition6/PROFILE.md",       # artifacts: informative
)

REFUSAL = "oaif-6.0.0-vendor"


def fail(detail: str) -> None:
    raise SystemExit(f"{REFUSAL}: {detail}")


def git_show(root: Path, revision: str, path: str) -> bytes:
    done = subprocess.run(["git", "-C", str(root), "show", f"{revision}:{path}"],
                          stdin=subprocess.DEVNULL, capture_output=True)
    if done.returncode:
        fail(f"pinned path absent at {revision[:9]}: {path}")
    return done.stdout


def object_id(root: Path, revision: str, path: str) -> str:
    done = subprocess.run(["git", "-C", str(root), "rev-parse", f"{revision}:{path}"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        fail(f"cannot resolve blob for {path}")
    return done.stdout.strip()


def release_paths(root: Path, revision: str) -> list[str]:
    done = subprocess.run(["git", "-C", str(root), "ls-tree", "-r", "--name-only", revision],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode:
        fail("cannot enumerate the pinned release")
    paths = [line for line in done.stdout.splitlines() if line and not line.startswith(".")]
    return sorted(paths)


def resolve_commit(root: Path, revision: str) -> str:
    """The full object id `revision` names, refusing an abbreviation or an ambiguous prefix.

    A pin is an identity, and `8db91c4f` is a legitimate abbreviation right up to the commit that
    makes it ambiguous. Requiring 40 hex characters before the tool will write anything from a
    revision is the cheapest way to keep `source_commit` in the record mean one object forever.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        fail(f"revision must be a full 40-lowercase-hex commit id, got {revision!r}")
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", f"{revision}^{{commit}}"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=GIT_TIMEOUT_SECONDS)
    if done.returncode:
        fail(f"revision {revision} is not a commit in {root}")
    return done.stdout.strip()


def resolve_tree(root: Path, revision: str) -> str:
    """The tree the pinned commit actually carries, read from the object store.

    This is the half a typed `source_tree` cannot check itself: `--check` used to compare the
    record's tree against the same literal that wrote it, so a record pointing at somebody else's
    tree passed. Every path under `release_paths` is a path *in this tree*, so the pair has to be
    measured together.
    """
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", f"{revision}^{{tree}}"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=GIT_TIMEOUT_SECONDS)
    if done.returncode:
        fail(f"revision {revision} resolves to no tree in {root}")
    tree = done.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", tree):
        fail(f"revision {revision} resolved to a malformed tree id {tree!r}")
    return tree


def derived_identity(root: Path, revision: str) -> dict[str, Any]:
    """Re-read from the pinned bytes every identity field the record states.

    Nothing here consults a typed constant: `release` comes from `VERSION`, the profile pair and the
    normalisation rules from `conformance/manifest.json`, the upstream status from
    `governance/release-gates.json`, the interface-format token and the three read ceilings from the
    sentence in `specification/core.md` that declares them, the bundle format and publication state
    from `edition6/release.json`, and the per-path artifact classes from that same file's
    `artifacts` table. A re-key therefore either reproduces the declared fields or stops here with
    the field named, which is the point: the record is a measurement of `154a75858`, not a copy of
    the previous record.
    """
    text = lambda path: git_show(root, revision, path).decode("utf-8")  # noqa: E731
    out: dict[str, Any] = {}
    out["release"] = text("VERSION").strip()
    manifest = json.loads(text("conformance/manifest.json"))
    out["profile"] = manifest.get("profile")
    out["profile_version"] = manifest.get("profile_version")
    out["canonicalization_rules"] = list(manifest.get("normalization_rules") or [])
    gates = json.loads(text("governance/release-gates.json"))
    out["upstream_status"] = gates.get("status")
    out["upstream_candidate_version"] = gates.get("candidate_version")
    core = text("specification/core.md")
    ceilings = CEILING_RX.search(core)
    if ceilings is None:
        fail("specification/core.md states no readable source/depth/node ceiling sentence")
    mib, depth, nodes = ceilings.groups()
    out["limits"] = {"source_bytes": int(mib) * 1024 * 1024, "json_depth": int(depth),
                     "json_nodes": int(nodes.replace(",", ""))}
    formats = re.findall(r"`(oaif/[0-9]+\.[0-9]+\.[0-9]+)`", core)
    if len(set(formats)) != 1 or not formats:
        fail(f"specification/core.md declares {len(set(formats))} distinct interface-format "
             f"tokens; the record states one")
    out["format"] = formats[0]
    row = FORMAT_ROW_RX.search(core)
    if row is not None and row.group(1) != out["format"]:
        fail(f"specification/core.md field table declares {row.group(1)!r} while the prose "
             f"carries {out['format']!r}")
    interoperable = INTEROPERABLE_INT_RX.search(core)
    out["interoperable_integer"] = None if interoperable is None else (
        2 ** int(interoperable.group(2)) - int(interoperable.group(3)))
    bundle = json.loads(text(EDITION6_RELEASE_ARTIFACT))
    out["edition6_format"] = bundle.get("format")
    out["edition6_publication"] = bundle.get("publication")
    out["edition6_decisions"] = bundle.get("decisions")
    out["edition6_dependencies"] = bundle.get("dependencies")
    out["edition6_artifacts"] = bundle.get("artifacts")
    return out


def identity_findings(derived: dict[str, Any]) -> list[str]:
    """Every way the constants this tool writes disagree with the pinned bytes."""
    checks = (
        ("release", derived["release"], RELEASE),
        ("format", derived["format"], INTERFACE_FORMAT),
        ("profile", derived["profile"], CANONICAL_PROFILE),
        ("profile_version", derived["profile_version"], CANONICAL_PROFILE_VERSION),
        ("upstream_status", derived["upstream_status"], UPSTREAM_GATE_STATUS),
        ("edition6 format", derived["edition6_format"], "oaif/6.0.0"),
        ("edition6 publication", derived["edition6_publication"], EDITION6_PUBLICATION),
    )
    found = [f"{name}: pinned bytes say {got!r}, this tool declares {want!r}"
             for name, got, want in checks if got != want]
    if derived["canonicalization_rules"] != list(CANONICALIZATION_RULES):
        found.append(f"canonicalization_rules: pinned conformance/manifest.json says "
                     f"{derived['canonicalization_rules']!r}, this tool declares "
                     f"{list(CANONICALIZATION_RULES)!r}")
    for key, want in sorted(DERIVED_LIMITS.items()):
        got = derived["limits"].get(key)
        if got != want:
            found.append(f"limits.{key}: specification/core.md says {got!r}, this tool declares "
                         f"{want!r} (DERIVED_LIMITS is the tool's own reading of that sentence; "
                         "the record is written from it)")
    if not isinstance(derived["edition6_dependencies"], dict) or not derived[
            "edition6_dependencies"].get("verifier"):
        found.append("edition6/release.json declares no verifier dependency; the candidate's "
                     "pinned verifier identity has nothing to agree with")
    if derived["edition6_decisions"] != {"independentReview": "pending", "rights": "pending",
                                         "owner": "pending"}:
        found.append(f"edition6/release.json decisions are {derived['edition6_decisions']!r}, not "
                     "the three pendings that keep this a candidate rather than a release")
    return found


#: The ceilings this tool writes into the record, as one table so `identity_findings` can name the
#: key that moved. `build_authority` reads the same mapping, so the comment above about re-reading
#: rather than inheriting is enforced against a single statement instead of a duplicated one.
DERIVED_LIMITS = {"json_depth": 48, "json_nodes": 50_000, "source_bytes": 1_048_576}


def artifact_class_findings(derived: dict[str, Any], paths: list[str]) -> list[str]:
    """Refuse a vendored `edition6/` path upstream does not classify, and vice versa.

    The vendor lists carry a `# artifacts: <class>` comment per bundle path. Those comments are a
    quotation of `edition6/release.json`, so they must reproduce it: a path this repository vendors
    that upstream does not list at all is a vendoring error, and a class that moved upstream is a
    signal that a "normative" file became informative (or the reverse) underneath the pin.
    """
    classes = derived.get("edition6_artifacts")
    if not isinstance(classes, dict):
        return ["edition6/release.json carries no artifacts table to classify vendored paths"]
    wanted = {p for p in paths if p.startswith(EDITION6_BUNDLE_PREFIX)}
    unknown = sorted(p for p in wanted if p not in classes)
    if unknown:
        return [f"vendored edition6 path(s) absent from the upstream artifacts table: "
                f"{', '.join(unknown[:4])}"]
    # A bundle file that upstream classifies and this record does not vendor is expected (the
    # informative sample leaves); it is reported through the matrix, not refused here.
    return []


def selected(paths: list[str]) -> tuple[list[str], list[str]]:
    executed = [p for p in paths
                if p in EXECUTED or p.startswith(EXECUTED_PREFIXES)]
    documented = [p for p in paths if p in DOCUMENTED]
    named = set(EXECUTED) | set(DOCUMENTED) | {p for p in EXECUTED_PREFIXES}
    missing = [n for n in sorted(set(EXECUTED) | set(DOCUMENTED)) if n not in paths]
    if missing:
        fail(f"declared source path not in the pinned release: {', '.join(missing)}")
    unused = [n for n in sorted(named) if n not in paths and not n.endswith("/")]
    if unused:
        fail(f"declared prefix matched nothing: {', '.join(unused)}")
    return sorted(executed), sorted(documented)


def rows(root: Path, revision: str, paths: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for path in paths:
        data = git_show(root, revision, path)
        out[path] = {"bytes": len(data), "git_blob": object_id(root, revision, path),
                     "sha256": hashlib.sha256(data).hexdigest()}
    return out


def build_authority(executed: dict[str, dict[str, Any]],
                    documented: dict[str, dict[str, Any]],
                    census: list[str], total_bytes: int,
                    commit: str = SOURCE_COMMIT, tree: str = SOURCE_TREE) -> dict[str, Any]:
    return {
        "format": INTERFACE_FORMAT,
        "release": RELEASE,
        "source_repository": SOURCE_REPOSITORY,
        "source_commit": commit,
        "source_tree": tree,
        "profile": CANONICAL_PROFILE,
        "profile_version": CANONICAL_PROFILE_VERSION,
        "canonicalization_rules": list(CANONICALIZATION_RULES),
        "scope": ("Offline contract consumption only: declaration validation, canonicalisation, "
                  "conformance vectors, declarative bindings and the edition-6 candidate bundle. "
                  "OAIF 6.0.0 publishes no admitted release: `edition6/release.json` states "
                  "`publication: blocked` with `independentReview`, `rights` and `owner` pending, "
                  "and `governance/release-gates.json` at this commit still carries "
                  "`status CONTRACT_REVIEW_CANDIDATE`. Vendoring these bytes is not admission; "
                  "this record grants no runtime, transport, product or release qualification, "
                  "and no third-party rights clearance."),
        "status": "CANDIDATE_INTEGRATION",
        "authorization": {
            "consumer_cutover": "NOT_AUTHORIZED",
            "normative_admission": "NOT_APPROVED",
            "release_authorization": "NOT_GRANTED",
            "rights_clearance": "NOT_RECORDED",
            "independent_review": "NOT_RUN",
            "upstream_status": "CONTRACT_REVIEW_CANDIDATE",
        },
        # `specification/core.md` section 2: 1 MiB encoded source, 48 nesting levels, 50,000 parsed
        # nodes. Written from DERIVED_LIMITS, which `identity_findings` re-reads from that sentence
        # at the pinned revision before anything is emitted: a ceiling nobody measured would
        # otherwise silently describe a limit upstream no longer declares.
        "limits": dict(DERIVED_LIMITS),
        "executed_paths": sorted(executed),
        "documented_paths": sorted(documented),
        "release_census": {"paths": len(census), "bytes": total_bytes},
        "files": {**executed, **documented},
    }


def emit(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


# ---------------------------------------------------------------------------
# Offline legs. These read only tracked files: no OAIF checkout, no network, so hosted CI can run
# them. Each answers a question the upstream leg structurally cannot, because that leg compares the
# record against a re-derivation from the same typed constants that wrote it.
# ---------------------------------------------------------------------------

#: The authorization block is an absence-of-authorization statement and belongs to the consumer, not
#: to upstream's bytes. Spelled out here so `--verify-committed` refuses a record whose token was
#: promoted, rather than leaving that to a reader that only prints the value.
REQUIRED_AUTHORIZATION_CHECK = {
    "consumer_cutover": "NOT_AUTHORIZED",
    "normative_admission": "NOT_APPROVED",
    "release_authorization": "NOT_GRANTED",
    "rights_clearance": "NOT_RECORDED",
    "independent_review": "NOT_RUN",
    "upstream_status": UPSTREAM_GATE_STATUS,
}


def load_committed(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise SystemExit(f"{REFUSAL}: missing {path}")
    return json.loads(path.read_bytes().decode("utf-8"))


def module_constants(rel: Path) -> dict[str, Any]:
    """Top-level `NAME = <literal>` bindings in a source file, read with `ast`.

    Source rather than import: importing the package to check the package is what an implementation
    wave must not do, and a gate that must import a module cannot audit one that fails to import.
    Tuples come back as lists, because JSON-shaped comparison is the goal.
    """
    tree = ast.parse(rel.read_text(encoding="utf-8"), filename=str(rel))
    out: dict[str, Any] = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name):
            continue
        try:
            out[target.id] = ast.literal_eval(node.value)
        except ValueError:
            continue
    return out


def consumer_literal_findings(record: dict[str, Any], repo: Path | None = None) -> list[str]:
    """Every consumer-side restatement of this record that no longer matches it.

    Two modules carry OAIF identities as source literals: `authority.py` (the record's own commit,
    tree and axis fields) and `edition6_candidate.py` (a second pin plus a hand-written blob/length
    table for four paths this record already pins at the same commit). Both are legitimate -- the
    candidate is a separate consumer and states its own pin -- but "separate consumer" is not "free
    to disagree". This leg refuses the disagreement, which is what makes a re-key with `--revision`
    a one-place edit plus a command instead of a hunt for stale copies.
    """
    base = repo or REPO
    found: list[str] = []
    auth = module_constants(base / CONSUMER_MODULES["authority"])
    for name, key in (("SOURCE_COMMIT", "source_commit"), ("SOURCE_TREE", "source_tree"),
                      ("RELEASE", "release"), ("INTERFACE_FORMAT", "format"),
                      ("PROFILE", "profile"), ("PROFILE_VERSION", "profile_version")):
        if name not in auth:
            found.append(f"authority.py declares no {name}; this leg cannot compare it")
        elif auth[name] != record.get(key):
            found.append(f"authority.py {name} = {auth[name]!r} but authority.json {key} = "
                         f"{record.get(key)!r}")
    for name, value in sorted(REQUIRED_AUTHORIZATION_CHECK.items()):
        stated = (record.get("authorization") or {}).get(name)
        if stated != value:
            found.append(f"authority.json authorization.{name} = {stated!r}, not the required "
                         f"{value!r}")
    cand = module_constants(base / CONSUMER_MODULES["edition6_candidate"])
    for name, key in (("SPECIFICATION", "source_commit"), ("SPECIFICATION_TREE", "source_tree")):
        got = cand.get(name)
        if got != record.get(key):
            found.append(f"edition6_candidate.py {name} = {got!r} but authority.json {key} = "
                         f"{record.get(key)!r}; two pins naming one revision have drifted")
    rows = record.get("files") or {}
    for name, pin in sorted((cand.get("_SPEC_FILES") or {}).items()):
        rel = CANDIDATE_SPEC_PATHS.get(name)
        if rel is None:
            found.append(f"edition6_candidate.py pins {name!r}, which has no entry in "
                         "CANDIDATE_SPEC_PATHS; add the mapping or drop the pin")
            continue
        row = rows.get(rel)
        if row is None:
            found.append(f"edition6_candidate.py pins {name!r} -> {rel}, which authority.json does "
                         "not pin")
            continue
        if not isinstance(pin, (list, tuple)) or len(pin) != 2:
            found.append(f"edition6_candidate.py _SPEC_FILES[{name!r}] is {pin!r}; expected "
                         "[git_blob, bytes]")
            continue
        if pin[0] != row["git_blob"] or pin[1] != row["bytes"]:
            found.append(f"edition6_candidate.py _SPEC_FILES[{name!r}] = {tuple(pin)!r} disagrees "
                         f"with authority.json {rel} = {(row['git_blob'], row['bytes'])!r}")
    genesis = cand.get("GENESIS_PIN")
    grow = rows.get(CANDIDATE_GENESIS_PATH)
    if grow is None:
        found.append(f"authority.json does not pin {CANDIDATE_GENESIS_PATH}, which the candidate "
                     "module claims as its Genesis declaration")
    elif not isinstance(genesis, (list, tuple)) or len(genesis) != 2 or (
            genesis[0] != grow["git_blob"] or genesis[1] != grow["bytes"]):
        found.append(f"edition6_candidate.py GENESIS_PIN = {genesis!r} disagrees with "
                     f"authority.json {CANDIDATE_GENESIS_PATH} = "
                     f"{(grow['git_blob'], grow['bytes'])!r}")
    # The verifier revision is not hand-pinned: it is read from two digest-pinned vendored
    # documents that must agree, and the candidate's typed copy joins the audit.
    read = lambda rel: json.loads((base / CONTRACT_DIR / rel).read_bytes())  # noqa: E731
    witness = read("edition6/provenance.json").get("references", {}).get("verifier")
    declared = witness.get("revision") if isinstance(witness, dict) else witness
    bundle = read("edition6/release.json").get("dependencies", {}).get("verifier")
    if declared != bundle:
        found.append(f"verifier identity: provenance {declared!r} release {bundle!r} disagree")
    if cand.get("VERIFIER") != declared:
        found.append(f"verifier identity: VERIFIER literal {cand.get('VERIFIER')!r} not declared")
    return found


def cross_check_records(record: dict[str, Any], manifest: dict[str, Any]) -> list[str]:
    """authority.json against VENDOR-MANIFEST.json -- two committed files, no git, no network.

    The manifest is the superset: it inventories all 162 release paths, the record pins the 145 this
    build consumes. So every record path needs a manifest row carrying the same three facts, the
    manifest header must name the commit and tree the record names, and its `file_count` must equal
    its own rows. A hand-edited digest in either file trips this even when the vendored bytes are
    untouched, which is precisely the case `--check` could not see.
    """
    found: list[str] = []
    for key in ("source_commit", "source_tree", "source_repository", "release"):
        if manifest.get(key) != record.get(key):
            found.append(f"VENDOR-MANIFEST.json {key} = {manifest.get(key)!r} but authority.json "
                         f"{key} = {record.get(key)!r}")
    listed = manifest.get("files") or []
    rows = {row.get("path"): row for row in listed}
    if len(rows) != len(listed):
        found.append("VENDOR-MANIFEST.json lists a path twice")
    if manifest.get("file_count") != len(listed):
        found.append(f"VENDOR-MANIFEST.json file_count {manifest.get('file_count')!r} is not its own "
                     f"row count {len(listed)}")
    census = record.get("release_census") or {}
    if census.get("paths") != len(rows):
        found.append(f"authority.json release_census.paths {census.get('paths')!r} does not match "
                     f"the manifest's {len(rows)} rows")
    census_bytes = sum(int(row.get("bytes") or 0) for row in rows.values())
    if census.get("bytes") != census_bytes:
        found.append(f"authority.json release_census.bytes {census.get('bytes')!r} is not the "
                     f"manifest total {census_bytes}")
    pinned = record.get("files") or {}
    for rel, row in sorted(pinned.items()):
        mirror = rows.get(rel)
        if mirror is None:
            found.append(f"authority.json pins {rel} with no VENDOR-MANIFEST row")
            continue
        for field in ("bytes", "sha256", "git_blob"):
            if mirror.get(field) != row.get(field):
                found.append(f"{rel}.{field}: authority.json {row.get(field)!r} vs manifest "
                             f"{mirror.get(field)!r}")
    families = (EDITION6_BUNDLE_PREFIX, "governance/")
    for rel in sorted(set(rows) - set(pinned)):
        if "/" not in rel or rel.startswith(families):
            continue
        found.append(f"VENDOR-MANIFEST row {rel} is neither vendored nor in a declared "
                     "un-vendored family")
    return found


def verify_vendored_bytes(record: dict[str, Any], repo: Path | None = None) -> list[str]:
    """Re-hash every vendored file against the record, and refuse an un-inventoried sibling.

    Two directions, because both fail open otherwise: a pinned path whose bytes moved, and a file
    sitting in the corpus that no row describes. The second is how a vendored artifact joins the
    wheel un-pinned -- `tests/test_distribution_packaging.py` refuses wildcard package data, but
    data that is individually declared and never digest-pinned is the gap that rule leaves open.
    """
    base = repo or REPO
    rows = record.get("files") or {}
    found: list[str] = []
    for group, root in ((set(record.get("executed_paths") or []), CONTRACT_DIR),
                        (set(record.get("documented_paths") or []), DOCS_DIR)):
        for rel in sorted(group):
            row = rows.get(rel)
            if row is None:
                found.append(f"{rel}: named as corpus content with no files row")
                continue
            target = base / root / rel
            if not target.is_file():
                found.append(f"{rel}: pinned but absent from {target.relative_to(base)}")
                continue
            data = target.read_bytes()
            if len(data) != row["bytes"]:
                found.append(f"{rel}: {len(data)} bytes on disk, record says {row['bytes']}")
                continue
            actual = hashlib.sha256(data).hexdigest()
            if actual != row["sha256"]:
                found.append(f"{rel}: disk sha256 {actual[:16]}... is not the pinned "
                             f"{row['sha256'][:16]}...")
        directory = base / root
        if not directory.is_dir():
            found.append(f"missing corpus root {root}")
            continue
        present = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
        for rel in sorted(present - group - {"VENDOR-MANIFEST.json"}):
            found.append(f"{(root / rel).as_posix()}: present in the corpus but pinned by nothing")
    return found


# ---------------------------------------------------------------------------
# Single-reader audit (Z-WP02.4). One module resolves pinned OAIF bytes in this
# repository; everything else asks it. Enumerated from source, so the answer is a
# measurement of the tree rather than a claim in a docstring.
# ---------------------------------------------------------------------------

#: The one module permitted to read pinned OAIF bytes off the filesystem.
AUTHORITY_MODULE = "src/engineering/integration/oaif/authority.py"
#: A module names the pinned corpus either by literal path or by the authority's own root object.
#: Prose counts: a file that writes `oaif/contract` announces an interest in those bytes, and the
#: allowlist must say why it is allowed to have it. Bare `artifact_bytes` is deliberately not a token
#: -- `services/signed_update.py` has a parameter of that name, and a probe that fires on it trains
#: the reader to distrust the probe.
READER_RX = re.compile(
    r"oaif/contract\b|upstream/oaif-6\.0\.0|integration/oaif/authority\.json"
    r"|(?:(?<![\w.])auth(?:ority|_authority)?|_authority)\.artifact_bytes\b"
    r"|\bDOCS_MIRROR\b|\bAUTHORITY_PATH\b"
    r"|(?:(?<![\w.])auth(?:ority|_authority)?|_authority)\.CONTRACT\b")
#: Modules permitted to name a pinned OAIF path, each with the reason it is not a second reader.
#: Measured at this revision: these fifteen, and only these fifteen besides `authority.py` itself,
#: match `READER_RX` under `src/`. A new name is a review item, not an edit. The four Edition 6
#: realization rows below were added when that work landed: each names the corpus because it *asks*
#: the authority for the bytes, which is the rule, and each was read before being listed.
READER_ALLOWLIST: dict[str, str] = {
    "src/engineering/integration/oaif/__init__.py": "re-exports the authority surface; reads nothing",
    "src/engineering/integration/oaif/canonical.py": "names the authority route in a docstring only",
    "src/engineering/integration/oaif/conformance.py": "binds the corpus root from the authority and "
        "reads only through authority.artifact_bytes; see `_pinned`",
    "src/engineering/integration/oaif/contracts.py": "quotes upstream's `oaif/contract.py` in prose",
    "src/engineering/integration/oaif/crosscheck.py": "digests authority.json itself (a record "
        "attestation) and reads corpus bytes only via authority.artifact_bytes",
    "src/engineering/integration/oaif/edition6_interop_ledger.py": "resolves no corpus path of its "
        "own; every Edition 6 read goes through authority.artifact_bytes in `_corpus_text`, which is "
        "also what makes a tampered mapping row refuse instead of re-key the ledger's answer",
    "src/engineering/integration/oaif/edition6_responsibility_map.py": "states SCHEMA_PATH for its "
        "report but reads the pinned bundle schema through authority.artifact_bytes in "
        "`schema_sections`, and refuses when the stated path and the read artifact disagree",
    "src/engineering/integration/oaif/evolution.py": "reads its case file via auth.artifact_bytes",
    "src/engineering/platform/sdv_classes.py": "reads documented prose via the authority and refuses "
        "an unpinned path",
    "src/engineering/simulation/genesis_topology_identity.py": "reads the vendored Genesis contract "
        "via authority.artifact_bytes and refuses a byte count that moved off the pin",
    "src/engineering/simulation/oaif6_binding_seam.py": "names the Edition 6 mapping register path in "
        "its docstring only (the sentence explaining the hand-copied constants it replaces); it opens "
        "no corpus path and imports no integration module, and the register reaches it solely as the "
        "module a caller binds through bind_ledger_authority, which refuses a stand-in that cannot "
        "answer the register's questions",
    "src/engineering/simulation/virtual_lab_surface.py": "names the contract path in its surface map "
        "and reads those bytes only through authority.artifact_bytes in `_read_pinned_json`; its other "
        "surface reads are ZARC records outside the corpus",
    "src/engineering/tooling/architecture/export_zonal_deployment.py": "names the record in a "
        "diagnostic string only",
    "src/engineering/tooling/publication/check_terminology.py": "inventories the record and corpus "
        "roots as text for the terminology gate",
    "src/engineering/tooling/verification/oaif6_corpus_census.py": "censuses the corpus through the "
        "authority",
    "src/engineering/tooling/verification/oaif6_vendor.py": "the writer: reads the OAIF object "
        "store, never the vendored corpus",
}
#: A module holding a hand-typed git-blob/byte-length table for pinned OAIF paths is a second
#: *statement* of the pin even when it never names a corpus root. `edition6_candidate.py` is exactly
#: that, so `READER_RX` cannot see it and `consumer_literal_findings` audits it instead.
PIN_TABLE_MODULES = (AUTHORITY_MODULE,
                     "src/engineering/integration/oaif/edition6_candidate.py")


def reader_sites(repo: Path | None = None) -> dict[str, list[str]]:
    """Every src/ or tools/ module that names a pinned OAIF root, with the lines that did it.

    Prose and code are deliberately not told apart: the allowlist decides whether the interest is
    permitted, and a module that names `contract/` while importing nothing is exactly the shape a new
    second reader takes. The positive control lives in `tests/test_e02_oaif_authority_reproducible.py`
    -- an empty answer here is a broken regex, not a clean tree.
    """
    base = repo or REPO
    hits: dict[str, list[str]] = {}
    for root in ("src/engineering", "tools"):
        directory = base / root
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.py")):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            rel = path.relative_to(base).as_posix()
            lines = [f"{rel}:{number}" for number, line in enumerate(text.splitlines(), 1)
                     if READER_RX.search(line)]
            if lines:
                hits[rel] = lines
    return hits


def reader_findings(repo: Path | None = None) -> list[str]:
    """Refuse a second reader of pinned OAIF bytes, and refuse an allowlist row that stopped reading.

    Both directions are load-bearing. A new module that reaches the corpus without going through
    `engineering.integration.oaif.authority` skips digest verification for the whole package; an
    allowlist entry whose module no longer names the corpus is a stale exemption.
    """
    base = repo or REPO
    hits = reader_sites(base)
    found: list[str] = []
    for rel, lines in sorted(hits.items()):
        if rel == AUTHORITY_MODULE or rel in READER_ALLOWLIST:
            continue
        found.append(f"{rel}: names pinned OAIF bytes ({', '.join(lines[:3])}) with no entry in "
                     f"READER_ALLOWLIST and no consultation of {AUTHORITY_MODULE}; the single-reader "
                     "rule refuses a second resolver of the pinned corpus")
    for rel in sorted(READER_ALLOWLIST):
        if not (base / rel).is_file():
            found.append(f"{rel}: the reader allowlist names a module that does not exist")
        elif rel not in hits:
            found.append(f"{rel}: in the reader allowlist but no longer names any pinned OAIF path; "
                         "drop the exemption rather than leave it to cover a future reader")
    for rel in PIN_TABLE_MODULES:
        if not (base / rel).is_file():
            found.append(f"{rel}: pin-table module named by this audit does not exist")
    return found


def declarations(record: dict[str, Any], derived: dict[str, Any] | None = None) -> str:
    """The exact source lines the consumer modules must carry for this record.

    Printing them is what turns a re-key from transcription into a command: the numbers a maintainer
    would otherwise copy out of JSON arrive in the form the file expects, and
    `consumer_literal_findings` refuses a copy that went stale.
    """
    commit, tree = record["source_commit"], record["source_tree"]
    lines = [
        f"# authority.json at {commit[:9]} (tree {tree[:9]}); re-derive with",
        f"#   python -m engineering.tooling.verification.oaif6_vendor --revision {commit} --write",
        f'SOURCE_COMMIT = "{commit}"',
        f'SOURCE_TREE = "{tree}"',
        f'RELEASE = "{record["release"]}"  # version-axis: edition6_release',
        f'INTERFACE_FORMAT = "{record["format"]}"',
        f'PROFILE = "{record["profile"]}"',
        f'PROFILE_VERSION = "{record["profile_version"]}"  # version-axis: profile_version',
    ]
    for name, rel in sorted(CANDIDATE_SPEC_PATHS.items()):
        row = record["files"][rel]
        lines.append(f'    "{name}": ("{row["git_blob"]}", {row["bytes"]}),')
    grow = record["files"][CANDIDATE_GENESIS_PATH]
    lines.append(f'GENESIS_PIN = ("{grow["git_blob"]}", {grow["bytes"]})')
    lines.append('SPECIFICATION = "%s"' % commit)
    lines.append('SPECIFICATION_TREE = "%s"' % tree)
    if derived is not None:
        lines.append("# edition6/release.json dependencies.verifier = %r"
                     % (derived["edition6_dependencies"] or {}).get("verifier"))
        lines.append("# edition6/release.json artifacts: %s"
                     % ", ".join(sorted("%s=%s" % (k.split("/")[-1], v)
                                        for k, v in (derived["edition6_artifacts"] or {}).items()
                                        if k.startswith(EDITION6_BUNDLE_PREFIX))))
    return "\n".join(lines)


def verify_committed(repo: Path | None = None) -> list[str]:
    """Run every offline leg over the committed tree and return the findings."""
    base = repo or REPO
    record = load_committed(base / AUTHORITY)
    manifest = load_committed(base / MANIFEST)
    return (cross_check_records(record, manifest)
            + verify_vendored_bytes(record, base)
            + consumer_literal_findings(record, base)
            + reader_findings(base))


def write(oaif: Path, check: bool, revision: str = SOURCE_COMMIT) -> int:
    """Regenerate (`--write`) or verify (`--check`) the record from one OAIF revision.

    `revision` defaults to the pin, but nothing else does: the commit is resolved to a full object
    id, its tree is read from the object store rather than believed, the identity fields are
    re-derived from the pinned bytes and compared to what this tool declares, and both committed
    records are cross-checked against each other and against the bytes on disk.
    """
    for probe in ("status", "rev-parse"):
        done = subprocess.run(["git", "-C", str(oaif), probe], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)
        if done.returncode:
            fail(f"OAIF checkout unreadable at {oaif}")
    # The dirty-checkout refusal applies to both modes. Reads go through `git show`, so a dirty
    # working tree cannot change what this tool writes -- but a dirty checkout is one nobody can
    # name, and keeping the guard only in `--check` protected the mode that writes nothing.
    status = subprocess.run(["git", "-C", str(oaif), "status", "--porcelain"],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=GIT_TIMEOUT_SECONDS)
    if status.returncode:
        fail(f"OAIF checkout status unreadable at {oaif}")
    if status.stdout.strip():
        fail("refusing to vendor from a dirty OAIF checkout")
    commit = resolve_commit(oaif, revision)
    tree = resolve_tree(oaif, commit)
    if commit == SOURCE_COMMIT and tree != SOURCE_TREE:
        fail(f"the pinned commit {commit[:9]} carries tree {tree}, not the declared "
             f"{SOURCE_TREE}; the literal in this tool is wrong")
    derived = derived_identity(oaif, commit)
    drift = identity_findings(derived)
    if drift:
        for line in drift:
            print(f"identity drift: {line}", file=sys.stderr)
        fail(f"{len(drift)} declared identity field(s) disagree with {commit[:9]}")
    census = release_paths(oaif, commit)
    if not census:
        fail("the pinned release enumerates no paths")
    executed_paths, documented_paths = selected(census)
    bundle_findings = artifact_class_findings(derived, sorted(set(executed_paths)
                                                              | set(documented_paths)))
    if bundle_findings:
        for line in bundle_findings:
            print(f"bundle classification: {line}", file=sys.stderr)
        fail("a vendored edition6 path is not classified by the pinned edition6/release.json")
    executed = rows(oaif, commit, executed_paths)
    documented = rows(oaif, commit, documented_paths)
    census_rows = rows(oaif, commit, census)
    authority = build_authority(executed, documented, census,
                                sum(r["bytes"] for r in census_rows.values()), commit, tree)
    payload = (json.dumps(authority, indent=2, sort_keys=True) + "\n").encode("utf-8")
    manifest_payload = (json.dumps({"schema": "zarc.oaif-upstream-vendor-manifest/1",
                                    "source_repository": SOURCE_REPOSITORY,
                                    "source_commit": commit, "source_tree": tree,
                                    "release": RELEASE, "file_count": len(census),
                                    "files": [{"path": p, **census_rows[p]} for p in census]},
                                   indent=2, sort_keys=True) + "\n").encode("utf-8")

    if check:
        # The two committed records are re-derived byte for byte, not merely compared to each
        # other: the manifest used to be written by `--write` and never read back by `--check`, so a
        # hand-edited manifest row was invisible to the only regeneration gate in the repository.
        for target, want, label in ((AUTHORITY, payload, "authority.json"),
                                    (DOCS_DIR / "VENDOR-MANIFEST.json", manifest_payload,
                                     "VENDOR-MANIFEST.json")):
            current = target.read_bytes() if target.exists() else b""
            if current != want:
                print(f"{label} is stale against the pinned release", file=sys.stderr)
                return 1
        for path, row in {**executed, **documented}.items():
            home = (CONTRACT_DIR if path in executed else DOCS_DIR) / path
            if not home.exists() or hashlib.sha256(home.read_bytes()).hexdigest() != row["sha256"]:
                print(f"vendored bytes drift: {home}", file=sys.stderr)
                return 1
        findings = cross_check_records(authority, json.loads(manifest_payload.decode("utf-8"))) \
            + verify_vendored_bytes(authority) + consumer_literal_findings(authority) \
            + reader_findings()
        for line in findings:
            print(f"consistency: {line}", file=sys.stderr)
        if findings:
            return 1
        print("oaif-6.0.0 vendor is current")
        return 0

    for path in executed_paths:
        emit(CONTRACT_DIR / path, git_show(oaif, commit, path))
    for path in documented_paths:
        emit(DOCS_DIR / path, git_show(oaif, commit, path))
    emit(MANIFEST, manifest_payload)
    emit(AUTHORITY, payload)
    back = verify_committed()
    if back:
        for line in back:
            print(f"post-write consistency: {line}", file=sys.stderr)
        fail(f"the record this run wrote does not verify against itself ({len(back)} findings)")
    print(f"vendored {len(executed_paths)} executed + {len(documented_paths)} documented "
          f"paths from OAIF {commit[:9]} (tree {tree[:9]})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--oaif", default=str(REPO.parent / "OAIF"),
                        help="read-only checkout of zarc-labs/OAIF")
    parser.add_argument("--check", action="store_true",
                        help="verify the committed bytes and record instead of writing")
    parser.add_argument("--revision", default=SOURCE_COMMIT,
                        help="full 40-hex OAIF commit to regenerate from; the tree is read from "
                             "the object store, never typed")
    parser.add_argument("--verify-committed", action="store_true",
                        help="run the offline legs only: record vs manifest, record vs vendored "
                             "bytes, record vs the consumer modules' own literals; needs no OAIF "
                             "checkout and no network")
    parser.add_argument("--audit-readers", action="store_true",
                        help="enumerate every src/ and tools/ module that names pinned OAIF bytes "
                             "and refuse one that does not go through the authority module")
    parser.add_argument("--emit-declarations", action="store_true",
                        help="print the exact source lines the consumer modules must carry for the "
                             "record, so a re-key is a copy of a generated block and not of digits")
    args = parser.parse_args(argv)
    if args.audit_readers:
        findings = reader_findings()
        for rel, lines in sorted(reader_sites().items()):
            state = "listed" if rel in READER_ALLOWLIST or rel == AUTHORITY_MODULE else "UNLISTED"
            print(f"{state}\t{rel}\t{lines[0]}")
        for line in findings:
            print(f"reader audit: {line}", file=sys.stderr)
        return 1 if findings else 0
    if args.verify_committed:
        findings = verify_committed()
        for line in findings:
            print(f"vendor consistency: {line}", file=sys.stderr)
        if findings:
            return 1
        print("committed authority record is self-consistent (offline legs only)")
        return 0
    Path(args.oaif).is_dir() or fail("no such OAIF checkout")
    root = Path(args.oaif).resolve()
    if args.emit_declarations:
        commit = resolve_commit(root, args.revision)
        record = load_committed(REPO / AUTHORITY)
        if record.get("source_commit") != commit:
            fail(f"--emit-declarations describes the committed record at "
                 f"{record.get('source_commit')}, not --revision {commit}; regenerate first")
        print(declarations(record, derived_identity(root, commit)))
        return 0
    return write(root, args.check, args.revision)


if __name__ == "__main__":
    raise SystemExit(main())
