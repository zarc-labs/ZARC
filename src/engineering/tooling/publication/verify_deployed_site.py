"""Compare the deployed Pages portal against the revision `main` carries.

The portal build and its content checks are gated (`smoke-test.yml`, `verify.yml` and
`publish-engineering-portal.yml` all run `engineering publication build`/`verify`), but
every one of those checks runs against a site built fresh inside the job. Nothing read
the deployed response, so a green `main` said nothing about whether the public site still
reflects `main`. Measured at the revision this module landed: `GET
https://zarc-labs.github.io/ZARC/` returned HTTP 200 in 40949 bytes whose
`zarc-source-revision` meta tag names `f1ce97117f89cc1e6fb2eee16fb7063dde36ca5a`, an
ancestor of `main` that sits 292 commits behind it -- the same magnitude as the stale
deployment the audit recorded, and invisible to every gate in the repository.

Publication stays `workflow_dispatch`-only by owner decision (audit finding L-13), so the
deployed site legitimately lags. This module does not pretend otherwise: it separates a
revision that is on `main`'s line (drift, bounded by a ratchet ceiling) from one that is
not (the deployed bytes came from somewhere else), and it records the numbers instead of
asserting freshness.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

from engineering.tooling import run_bounded

PORTAL_URL = "https://zarc-labs.github.io/ZARC/"
MARKER = "zarc-source-revision"
MAX_BYTES = 4 * 1024 * 1024
# Ratchet ceiling, not a tolerated value: 292 is the measured distance between the deployed
# revision and main when this gate landed, so any *increase* fails. Lowering it as the drift
# is repaired is the owner's call; raising it to accommodate new drift is not a lane's.
DRIFT_CEILING = 292
META_TAG = re.compile(r"<meta\b[^>]*>", re.I)
CONTENT = re.compile(r"""content\s*=\s*["']([^"']*)["']""", re.I)
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class DeploymentCheckError(RuntimeError):
    """The deployed artifact could not be read or interpreted."""


def parse_source_revision(html: str) -> str:
    """The `zarc-source-revision` meta value in a portal document.

    Raises `DeploymentCheckError` when the marker is absent or is not a full commit
    object id, because both cases mean the artifact cannot be tied to a revision.
    """
    for tag in META_TAG.findall(html):
        if MARKER not in tag:
            continue
        found = CONTENT.search(tag)
        value = (found.group(1).strip() if found else "")
        if not value:
            raise DeploymentCheckError(f"{MARKER} meta tag carries no content value")
        if not HEX40.match(value):
            raise DeploymentCheckError(f"{MARKER} is not a 40-character object id: {value!r}")
        return value
    raise DeploymentCheckError(f"deployed document carries no {MARKER} meta tag")


def fetch(url: str = PORTAL_URL, timeout: int = 30) -> tuple[int, int, str]:
    """Read-only GET. Returns (status, measured bytes, text)."""
    request = urllib.request.Request(url, method="GET",
                                     headers={"User-Agent": "zarc-portal-freshness-check"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
            status = getattr(response, "status", 200)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise DeploymentCheckError(f"fetch of {url} failed: {error}") from error
    if len(raw) > MAX_BYTES:
        raise DeploymentCheckError(f"deployed document exceeds the {MAX_BYTES} byte bound")
    return status, len(raw), raw.decode("utf-8", errors="replace")


def git(root: Path, *arguments: str) -> str:
    try:
        completed = run_bounded(("git", "-C", str(root), *arguments), capture_output=True, text=True)
    except subprocess.TimeoutExpired as error:
        raise DeploymentCheckError(
            f"git {' '.join(arguments)} did not finish inside the process bound") from error
    if completed.returncode != 0:
        raise DeploymentCheckError(f"git {' '.join(arguments)} failed: {completed.stderr.strip()}")
    return completed.stdout.strip()


def remote_main(remote: str = "origin", branch: str = "main", root: Path | None = None) -> str:
    """The tip `remote` currently publishes for `branch` (read-only ls-remote)."""
    output = git(root or Path(__file__).resolve().parents[4], "ls-remote", "--heads", remote, branch)
    if not output:
        raise DeploymentCheckError(f"{remote} publishes no {branch} ref")
    return output.split()[0]


def relation(root: Path, deployed: str, admitted: str) -> dict:
    """Whether `deployed` is on `admitted`'s history line, and how far behind it sits."""
    try:
        git(root, "cat-file", "-e", f"{deployed}^{{commit}}")
        present = True
    except DeploymentCheckError:
        present = False
    if not present:
        return {"on_main_line": None, "commits_behind": None, "reason": "revision object unavailable"}
    try:
        ancestor = run_bounded(("git", "-C", str(root), "merge-base", "--is-ancestor", deployed, admitted),
                               capture_output=True).returncode == 0
    except subprocess.TimeoutExpired as error:
        raise DeploymentCheckError(
            "git merge-base --is-ancestor did not finish inside the process bound") from error
    if not ancestor:
        return {"on_main_line": False, "commits_behind": None,
                "reason": "deployed revision is not an ancestor of the admitted revision"}
    behind = int(git(root, "rev-list", "--count", f"{deployed}..{admitted}") or 0)
    return {"on_main_line": True, "commits_behind": behind, "reason": ""}


def classify(deployed: str, admitted: str, link: dict, ceiling: int = DRIFT_CEILING) -> str:
    """current | drift | foreign | unavailable -- never an approval claim."""
    if link.get("on_main_line") is None:
        return "unavailable"
    if link.get("on_main_line") is False:
        return "foreign"
    behind = link.get("commits_behind")
    if behind == 0:
        return "current"
    return "drift" if behind > ceiling else "within-recorded-drift"


def check(root: Path, url: str = PORTAL_URL, admitted: str | None = None, remote: str = "origin",
          timeout: int = 30, ceiling: int = DRIFT_CEILING) -> dict:
    """One measured comparison of the deployed portal against `main`."""
    status, size, html = fetch(url, timeout=timeout)
    deployed = parse_source_revision(html)
    admitted = admitted or remote_main(remote=remote, root=root)
    link = relation(root, deployed, admitted)
    verdict = classify(deployed, admitted, link, ceiling)
    return {"schema": "zarc.deployed-portal-freshness/1", "url": url, "http_status": status,
            "measured_bytes": size, "deployed_revision": deployed, "admitted_revision": admitted,
            "commits_behind": link["commits_behind"], "on_main_line": link["on_main_line"],
            "drift_ceiling": ceiling, "verdict": verdict, "detail": link["reason"],
            "publication_trigger": "workflow_dispatch only (audit finding L-13)"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=PORTAL_URL)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[4]))
    parser.add_argument("--admitted", default=None,
                        help="revision the deployed site must sit on; defaults to the remote main tip")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--ceiling", type=int, default=DRIFT_CEILING)
    arguments = parser.parse_args(argv)
    root = Path(arguments.root).resolve()
    try:
        report = check(root, url=arguments.url, admitted=arguments.admitted, remote=arguments.remote,
                       timeout=arguments.timeout, ceiling=arguments.ceiling)
    except DeploymentCheckError as error:
        print(json.dumps({"schema": "zarc.deployed-portal-freshness/1", "url": arguments.url,
                          "verdict": "unreachable", "detail": str(error)}, indent=2))
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] in ("current", "within-recorded-drift") else 1


if __name__ == "__main__":
    raise SystemExit(main())
