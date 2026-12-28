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
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[4]

SOURCE_REPOSITORY = "zarc-labs/OAIF"
RELEASE = "6.0.0"
SOURCE_COMMIT = "154a7585881b06a0e45547a9b7536eec277e62d3"
SOURCE_TREE = "6b3383249af01d112cf28739d8de2ceb5b4786de"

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
                    census: list[str], total_bytes: int) -> dict[str, Any]:
    return {
        "format": INTERFACE_FORMAT,
        "release": RELEASE,
        "source_repository": SOURCE_REPOSITORY,
        "source_commit": SOURCE_COMMIT,
        "source_tree": SOURCE_TREE,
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
        # nodes. Re-read at `154a75858` rather than inherited: that text states the same three
        # figures, so the ceiling stays honest, and a bump nobody measured would silently describe
        # a limit upstream no longer declares.
        "limits": {"json_depth": 48, "json_nodes": 50_000, "source_bytes": 1_048_576},
        "executed_paths": sorted(executed),
        "documented_paths": sorted(documented),
        "release_census": {"paths": len(census), "bytes": total_bytes},
        "files": {**executed, **documented},
    }


def emit(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def write(oaif: Path, check: bool) -> int:
    for probe in ("status", "rev-parse"):
        done = subprocess.run(["git", "-C", str(oaif), probe], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True)
        if done.returncode:
            fail(f"OAIF checkout unreadable at {oaif}")
    if check:
        done = subprocess.run(["git", "-C", str(oaif), "status", "--porcelain"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if done.stdout.strip():
            fail("refusing to vendor from a dirty OAIF checkout")
    census = release_paths(oaif, SOURCE_COMMIT)
    if not census:
        fail("the pinned release enumerates no paths")
    executed_paths, documented_paths = selected(census)
    executed = rows(oaif, SOURCE_COMMIT, executed_paths)
    documented = rows(oaif, SOURCE_COMMIT, documented_paths)
    census_rows = rows(oaif, SOURCE_COMMIT, census)
    authority = build_authority(executed, documented, census,
                                sum(r["bytes"] for r in census_rows.values()))
    payload = (json.dumps(authority, indent=2, sort_keys=True) + "\n").encode("utf-8")

    if check:
        current = AUTHORITY.read_bytes() if AUTHORITY.exists() else b""
        if current != payload:
            print("authority.json is stale against the pinned release", file=sys.stderr)
            return 1
        for path, row in {**executed, **documented}.items():
            home = (CONTRACT_DIR if path in executed else DOCS_DIR) / path
            if not home.exists() or hashlib.sha256(home.read_bytes()).hexdigest() != row["sha256"]:
                print(f"vendored bytes drift: {home}", file=sys.stderr)
                return 1
        print("oaif-6.0.0 vendor is current")
        return 0

    for path in executed_paths:
        emit(CONTRACT_DIR / path, git_show(oaif, SOURCE_COMMIT, path))
    for path in documented_paths:
        emit(DOCS_DIR / path, git_show(oaif, SOURCE_COMMIT, path))
    emit(DOCS_DIR / "VENDOR-MANIFEST.json",
         (json.dumps({"schema": "zarc.oaif-upstream-vendor-manifest/1",
                      "source_repository": SOURCE_REPOSITORY,
                      "source_commit": SOURCE_COMMIT, "source_tree": SOURCE_TREE,
                      "release": RELEASE, "file_count": len(census),
                      "files": [{"path": p, **census_rows[p]} for p in census]}, indent=2, sort_keys=True) + "\n")
         .encode("utf-8"))
    emit(AUTHORITY, payload)
    print(f"vendored {len(executed_paths)} executed + {len(documented_paths)} documented "
          f"paths from OAIF {SOURCE_COMMIT[:9]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--oaif", default=str(REPO.parent / "OAIF"),
                        help="read-only checkout of zarc-labs/OAIF")
    parser.add_argument("--check", action="store_true",
                        help="verify the committed bytes and record instead of writing")
    args = parser.parse_args(argv)
    Path(args.oaif).is_dir() or fail("no such OAIF checkout")
    return write(Path(args.oaif).resolve(), args.check)


if __name__ == "__main__":
    raise SystemExit(main())
