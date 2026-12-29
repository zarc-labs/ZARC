"""Reconcile the declared version, the tag namespace and the published Release record.

PRD-059 asked for a check that does not stop at the repo-internal displays: the version
authority in ``pyproject.toml``, the release-shaped tag namespace on the remote, and the
published Release object with its assets and digests must agree, or the disagreement must
be carried by an explicitly recorded exception that has not expired. This module is that
check; the record it reads is ``docs/governance/release-identity-2026-12-25.json``.

It is a record-and-refuse tool, not a release tool. It never tags, never edits a Release,
never uploads or re-attaches an asset and never signs: with no arguments it re-measures the
committed record against the live tag namespace, and ``--live`` additionally asks GitHub
for the Release object over the read-only API. A finding exits 1 and says what a human has
to decide.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RECORD = ROOT / "docs" / "governance" / "release-identity-2026-12-25.json"
SCHEMA = "zarc.release-identity/1"
# A record older than this is treated as no longer describing the published surface.
MAX_RECORD_AGE_DAYS = 120
RELEASE_TAG = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
OPEN_PREFIXES = ("OPEN", "OWNER")
VERSION_GAP_KIND = "declared_version_ahead_of_tag_namespace"
PROJECT_VERSION = re.compile(r"\s*version\s*=\s*[\"'](?P<version>[^\"']*)[\"']\s*$")


class RecordError(ValueError):
    """The record is malformed enough that no verdict can be read from it."""


def declared_version(path: Path | None = None) -> str:
    """The ``pyproject.toml`` ``[project]`` version, the single authority."""
    body = (path or ROOT / "pyproject.toml").read_text(encoding="utf-8")
    table = None
    for line in body.splitlines():
        header = re.fullmatch(r"\[([^\]]+)\]", line.strip())
        if header:
            table = header.group(1)
            continue
        if table != "project":
            continue
        match = PROJECT_VERSION.match(line)
        if match:
            return match.group("version")
    raise RecordError("pyproject.toml declares no [project] version")


def release_tag_names(ref_listing: str) -> list[str]:
    """Release tags from a ``git ls-remote --tags`` listing.

    Peeled ``^{}`` rows and the ``archive/...`` rescue namespace are excluded: the rescue
    refs outnumber every other ref on this remote, and an unfiltered listing has already
    been misread here as proof that a tag does not exist.

    Limitation, stated rather than assumed: the object id git returns beside each ref is
    discarded here, and ``tag_namespace.release_tags`` stores names only, so the
    reconciliation is a *name-set* comparison. A tag that was moved to a different commit
    reconciles exactly as one that still points at the reviewed revision; closing that needs
    the ids recorded, which is a record-schema amendment rather than a reading change.
    """
    names = set()
    for line in ref_listing.splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        ref = fields[1]
        if not ref.startswith("refs/tags/") or ref.endswith("^{}"):
            continue
        tag = ref[len("refs/tags/"):]
        if tag.startswith("archive/"):
            continue
        if RELEASE_TAG.fullmatch(tag):
            names.add(tag)
    return sorted(names)


def live_release_tags(timeout: int = 60) -> list[str]:
    """The published tag namespace, read from the remote rather than from a count."""
    done = subprocess.run(["git", "ls-remote", "--tags", "origin", "refs/tags/v*"],
                          capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    if done.returncode != 0:
        raise RecordError(f"git ls-remote --tags origin failed rc={done.returncode}: "
                          f"{done.stderr.strip()[:200]}")
    return release_tag_names(done.stdout)


def load_record(path: Path = DEFAULT_RECORD) -> dict:
    raw = path.read_text(encoding="utf-8")
    record = json.loads(raw)
    if not isinstance(record, dict):
        raise RecordError("release identity record is not a JSON object")
    return record


def _day(value: str, field: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as error:
        raise RecordError(f"{field} is not an ISO date: {value!r}") from error


def _deviations(record: dict) -> list[dict]:
    rows = record.get("deviations")
    if not isinstance(rows, list):
        raise RecordError("deviations must be a list")
    return rows


def _retired_deviations(record: dict) -> list[tuple[str, dict]]:
    """Rows the record moved out of `deviations`, as (field, row).

    `check` read the `deviations` array and nothing else, so relabelling a live exception into a
    dated `deviations_retired_<date>` block silenced it completely -- measured on this checkout,
    `grep -rn deviations_retired src/ tests/` returned no hit while
    `docs/governance/release-identity-2026-12-25.json` already carries such a block. Retirement is
    still allowed; it just has to survive the same measurement the gate uses.
    """
    rows: list[tuple[str, dict]] = []
    for field, value in sorted(record.items()):
        if not field.startswith("deviations_retired"):
            continue
        if not isinstance(value, list):
            raise RecordError(f"{field} must be a list")
        for row in value:
            if not isinstance(row, dict):
                raise RecordError(f"{field} contains a row that is not an object")
            rows.append((field, row))
    return rows


def check(record: dict, tags: list[str], today: dt.date,
          authority: str | None = None) -> list[str]:
    """Findings about the record against the live tag namespace. Empty means reconciled."""
    findings: list[str] = []
    if record.get("schema") != SCHEMA:
        raise RecordError(f"unexpected record schema {record.get('schema')!r}")
    if not str(record.get("kind", "")).endswith("NOT_AN_APPROVAL"):
        findings.append("the record's kind no longer marks it a measured record rather than "
                        "an approval; a release identity record must not read as a sign-off")
    authority = declared_version() if authority is None else authority
    try:
        measured = _day(str(record.get("measured_at")), "measured_at")
    except RecordError as error:
        findings.append(str(error))
    else:
        age = (today - measured).days
        if age > MAX_RECORD_AGE_DAYS:
            findings.append(f"the release identity record was measured {age} days ago, past the "
                            f"{MAX_RECORD_AGE_DAYS}-day ceiling; a stale record cannot carry the "
                            "version/tag exception")
        if today < measured:
            findings.append(f"the record claims to have been measured in the future "
                            f"({measured.isoformat()})")
    try:
        expires = _day(str(record.get("recheck_by")), "recheck_by")
    except RecordError as error:
        findings.append(str(error))
    else:
        if expires < today:
            findings.append(f"the whole record expired for re-measurement on "
                            f"{expires.isoformat()}; re-measure the published surface")
        if expires < measured:
            findings.append("recheck_by precedes measured_at")

    declared = str((record.get("authority") or {}).get("declared_version", ""))
    if declared != authority:
        findings.append(f"the record names declared version {declared!r} but pyproject.toml "
                        f"now declares {authority!r}; re-measure the record")

    recorded_tags = (record.get("tag_namespace") or {}).get("release_tags")
    if not isinstance(recorded_tags, list):
        raise RecordError("tag_namespace.release_tags must be a list")
    if sorted(recorded_tags) != sorted(tags):
        findings.append(f"the record lists release tags {sorted(recorded_tags)} but the tag "
                        f"namespace on origin is {sorted(tags)}; published tags moved, so the "
                        "record is describing a release that is not the one readers find")

    gap = [d for d in _deviations(record) if d.get("kind") == VERSION_GAP_KIND]
    tagged = f"v{authority}"
    if tagged in tags:
        if gap:
            findings.append(f"a {tagged} tag now exists, so the recorded version/tag exception "
                            "is stale and must be removed or re-justified")
    else:
        if len(gap) != 1:
            findings.append(f"the authority declares {authority} and no {tagged} tag exists, "
                            "so exactly one declared_version_ahead_of_tag_namespace deviation "
                            f"must record that disagreement; found {len(gap)}")
        else:
            status = str(gap[0].get("status", ""))
            if not status.startswith(OPEN_PREFIXES):
                findings.append(f"the version/tag deviation is status {status!r} while the "
                                f"disagreement is still live; only an OPEN/OWNER-pending "
                                "exception may carry it")
    # A retirement has to be justified against the same measurement the gate uses. Before this,
    # only `record["deviations"]` was read (`_deviations`), so moving a live exception into a dated
    # `deviations_retired_<date>` block removed it from the check without any re-measurement.
    for field, row in _retired_deviations(record):
        label = f"{field} row {row.get('id', '?')}"
        if not row.get("retired_at") or not row.get("resolution"):
            findings.append(f"{label} is retired without a dated retirement and a resolution")
        if row.get("kind") == VERSION_GAP_KIND and tagged not in tags:
            findings.append(f"{label} is retired as a resolved version/tag gap, but the "
                            f"namespace still has no {tagged} tag while {authority} is declared; "
                            "the retirement is contradicted by the live listing")
    for row in _deviations(record):
        for field in ("id", "kind", "status", "detail", "recorded_at", "recheck_by"):
            if not row.get(field):
                findings.append(f"deviation {row.get('id', '?')} carries no {field}")
        try:
            expires = _day(str(row.get("recheck_by")), f"deviation {row.get('id')} recheck_by")
        except RecordError as error:
            findings.append(str(error))
            continue
        if expires < today:
            findings.append(f"deviation {row.get('id')} expired on {expires.isoformat()}; a "
                            "stale exception is a finding, not a waiver")

    release = record.get("published_release") or {}
    assets = release.get("assets")
    if not isinstance(assets, list) or not assets:
        raise RecordError("published_release.assets must be a non-empty list")
    names = [a.get("name") for a in assets]
    if len(set(names)) != len(names):
        findings.append("published_release.assets names an asset twice")
    for asset in assets:
        if not HEX64.fullmatch(str(asset.get("sha256", ""))):
            findings.append(f"asset {asset.get('name')} has no 64-hex sha256 recorded")
        if not isinstance(asset.get("size_bytes"), int) or asset["size_bytes"] <= 0:
            findings.append(f"asset {asset.get('name')} has no positive size recorded")

    manifest = record.get("release_sha256sums") or {}
    covers = [str(n) for n in manifest.get("covers", [])]
    omissions = manifest.get("omissions")
    if not isinstance(omissions, list):
        raise RecordError("release_sha256sums.omissions must be a list")
    omitted = [str(o.get("name")) for o in omissions]
    if len(covers) != manifest.get("entries"):
        findings.append(f"the record claims {manifest.get('entries')} manifest entries but "
                        f"names {len(covers)} covered assets")
    unknown = sorted({n for n in covers + omitted if n not in names})
    if unknown:
        findings.append(f"manifest coverage names assets absent from the Release: {unknown}")
    uncovered = sorted(n for n in names if n not in covers and n not in omitted)
    if uncovered:
        findings.append(f"published assets neither covered by the manifest nor recorded as an "
                        f"omission: {uncovered}")
    self_name = manifest.get("self") or "RELEASE-SHA256SUMS.txt"
    if self_name not in omitted:
        findings.append(f"the manifest must state its own exclusion; {self_name} is not listed "
                        "as an omission")
    for row in omissions:
        if not row.get("reason"):
            findings.append(f"manifest omission {row.get('name')} is stated without a reason")
    rule = str(manifest.get("coverage_rule_for_the_next_release_cut", ""))
    if "except the manifest itself" not in rule:
        findings.append("the coverage rule no longer states the rule this record exists to "
                        "hold: every release asset except the manifest itself")

    dist = record.get("certified_distribution_manifest") or {}
    entries = dist.get("manifest_entries")
    verifiable = dist.get("entries_verifiable_from_extraction_root")
    if not isinstance(entries, int) or not isinstance(verifiable, int):
        raise RecordError("certified_distribution_manifest must state integer manifest_entries "
                          "and entries_verifiable_from_extraction_root")
    if verifiable == entries:
        closed = [d for d in _deviations(record)
                  if str(d.get("id", "")).startswith("PRD-055")]
        if not closed or not any(str(d.get("status")).startswith("CLOSED") for d in closed):
            findings.append("the record says every manifest entry resolves from the extraction "
                            "root, so the PRD-055 deviation must be CLOSED with the run that "
                            "proved it")
        if dist.get("unreadable_entries_measured") not in (0,):
            findings.append("a verifiable manifest cannot still report unreadable entries")
    else:
        if verifiable + dist.get("unreadable_entries_measured", 0) != entries:
            findings.append("the manifest arithmetic does not add up: verifiable entries plus "
                            "unreadable entries must equal the entry count")
        prefix = str(dist.get("manifest_path_prefix", ""))
        if not prefix:
            findings.append("an unresolvable shipped manifest must record the path prefix that "
                            "makes it unresolvable")

    repro = record.get("reproducibility") or {}
    sdist = repro.get("sdist") or {}
    wheel = repro.get("wheel") or {}
    if wheel.get("identical") and not HEX64.fullmatch(str(wheel.get("sha256", ""))):
        findings.append("the wheel is claimed identical with no digest to show it")
    if sdist.get("identical"):
        if sdist.get("certified_sha256") != sdist.get("repeat_sha256"):
            findings.append("the sdist is recorded identical while the two digests differ")
    else:
        if not sdist.get("cause"):
            findings.append("the sdist digests differ and no cause is recorded")
        if not sdist.get("state_surfaces"):
            findings.append("the sdist digests differ and no surface states it; a claim of "
                            "byte-for-byte reproducibility would then be unqualified")
        if sdist.get("certified_bytes") == sdist.get("repeat_bytes"):
            findings.append("the sdist is recorded as differing in digest only, with equal byte "
                            "counts; re-measure the size difference")
    return findings


def _asset_row(asset: dict) -> str:
    """One ``name -> digest`` line, refused loudly if the platform returned a non-object."""
    if not isinstance(asset, dict):
        raise RecordError(f"platform returned a non-object asset entry: {str(asset)[:80]}")
    return f"{asset['name']}\t{asset.get('digest', '')}"


def platform_assets(repo: str, release_id: int, timeout: int = 60) -> dict[str, str]:
    """Live ``name -> sha256`` for a Release, from the read-only platform API.

    Uses `gh api` when it is authenticated and plain `curl` otherwise. Reading is permitted
    to this lane; nothing here can write.
    """
    endpoint = f"repos/{repo}/releases/{release_id}/assets?per_page=100"
    try:
        done = subprocess.run(["gh", "api", "--paginate", endpoint,
                               "--jq", '.[] | [.name, .digest] | @tsv'],
                              capture_output=True, text=True, timeout=timeout)
        if done.returncode != 0:
            raise RecordError(f"gh api failed rc={done.returncode}: {done.stderr.strip()[:200]}")
        rows = done.stdout
    except FileNotFoundError:
        url = f"https://api.github.com/{endpoint}"
        done = subprocess.run(["curl", "-s", "-L", url], capture_output=True,
                              text=True, timeout=timeout)
        if done.returncode != 0:
            raise RecordError(f"curl failed rc={done.returncode}")
        # An HTTP error body is JSON too: `curl -s -L` exits 0 for a 403 rate-limit or a 404, and
        # iterating the resulting object yields its *keys*, so `a['name']` raised TypeError past
        # main's except tuple and the leg that exists to refuse a comparison instead crashed.
        payload = json.loads(done.stdout)
        if not isinstance(payload, list):
            raise RecordError(f"platform returned a non-list asset payload: {str(payload)[:120]}")
        rows = "\n".join(_asset_row(a) for a in payload)
    out: dict[str, str] = {}
    for line in rows.splitlines():
        fields = line.split("\t")
        if len(fields) != 2:
            continue
        out[fields[0]] = fields[1].replace("sha256:", "")
    if not out:
        raise RecordError("the platform returned no release assets; the live comparison "
                          "cannot be made, so no agreement may be claimed")
    return out


def check_platform(record: dict, live: dict[str, str]) -> list[str]:
    """Findings comparing the committed asset digests against the platform's own."""
    findings = []
    for asset in (record.get("published_release") or {}).get("assets", []):
        name, want = asset.get("name"), str(asset.get("sha256"))
        if name not in live:
            findings.append(f"the Release no longer carries an asset named {name}")
        elif live[name] != want:
            findings.append(f"asset {name} digest moved: recorded {want}, platform "
                            f"{live[name]}; the published bytes are not what this record binds")
    extra = sorted(set(live) - {a.get("name") for a in
                                (record.get("published_release") or {}).get("assets", [])})
    if extra:
        findings.append(f"the Release carries assets this record does not name: {extra}")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--record", type=Path, default=DEFAULT_RECORD)
    parser.add_argument("--live", action="store_true",
                        help="also compare the committed asset digests against the read-only "
                             "Releases API (never writes)")
    args = parser.parse_args(argv)
    today = dt.date.today()
    try:
        record = load_record(args.record)
        # Read the authority once: `check` and the printed report must describe the same
        # pyproject.toml reading, and the tag query below can spend up to its timeout on the
        # network, so a second read could otherwise publish a version the findings never tested.
        authority = declared_version()
        # Read the published tag namespace exactly once and reuse it. `live_release_tags`
        # bounds the remote `git ls-remote` with a positive timeout and refuses on a
        # non-zero exit, so an unreachable origin cannot hang this gate; a second,
        # unbounded re-query here would both double the network round trip and let the
        # printed `release_tags` describe a namespace the verdict never measured.
        tags = live_release_tags()
        findings = check(record, tags, today, authority=authority)
        if args.live:
            release = record.get("published_release") or {}
            findings += check_platform(
                record, platform_assets(str(release.get("repo")), int(release["release_id"])))
    # A timed-out remote read is a refusal about the environment, not a traceback:
    # `subprocess.TimeoutExpired` is neither OSError nor ValueError, and `live_release_tags`
    # bounds its query with a positive timeout precisely so the leg can say so.
    except (RecordError, ValueError, OSError, subprocess.TimeoutExpired) as error:
        print(f"REFUSED: {error}")
        return 2
    print(json.dumps({"record": args.record.name, "checked_at": today.isoformat(),
                      "declared_version": authority,
                      "release_tags": tags,
                      "findings": findings}, indent=2, sort_keys=True))
    if findings:
        print(f"{len(findings)} finding(s); release identity is unreconciled")
        return 1
    print("release identity reconciled against the recorded exceptions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
