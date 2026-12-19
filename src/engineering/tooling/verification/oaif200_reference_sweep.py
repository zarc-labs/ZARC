# SPDX-License-Identifier: Apache-2.0
"""Cross-repo documentation reference resolver for the OAIF 2.0.0 sweep.

Reports two defect classes over tracked Markdown/JSON/MJS/PY sources:

1. dangling relative links - a Markdown relative link that no legal base
   resolves.  A link is NOT dead until every base below has been tried,
   because this estate legitimately writes links from several authoring
   vantage points (repo root, the engineering package, the vendored
   upstream subset and the sibling repository root).  A naive single-base
   resolver produced 18 false positives in an earlier pass.
2. floating branch citations - a URL that reaches a repository through the
   mutable branches main/pre-main/master where the sentence means a
   revision.  Governance records must cite an immutable commit (ideally
   with its tree) because upstream OAIF moved 124 commits during the
   campaign while the hash pin held.

Usage:
  python -m engineering.tooling.verification.oaif200_reference_sweep ZARC_DIR [--studio DIR] [--json OUT] [--quiet]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
CODE_MD_LINK_RE = re.compile(r"`\]\(([^)\s]+)\)`")
BRANCH_URL_RE = re.compile(
    r"github\.com/(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/"
    r"(?P<kind>tree|blob|commit|releases/tag)/(?P<ref>[A-Za-z0-9_.\-/]+)"
)
MUTABLE_REFS = {"main", "pre-main", "master", "HEAD", "develop"}

# Extensions whose *content* is swept for references.
SWEEP_SUFFIXES = {".md", ".json", ".mjs", ".py", ".yml", ".yaml", ".txt", ".html", ".css"}
# Relative-link extraction is limited to authoring formats. A first pass over
# every swept suffix reported 62 "dead links", 58 of which were regex or
# template literals inside source code being read as Markdown link syntax.
LINK_SUFFIXES = {".md", ".html"}
# Positive control floor: both trees carry well over this many swept documents,
# so a run below it means the sweep did not actually read the repository.
MIN_FILES_PER_REPO = 150
# Byte-verified or machine-owned inputs: swept for reporting, never for repair.
EXEMPT_PREFIXES = (
    "docs/upstream/",          # vendored upstream bytes, immutable
    "tests/fixtures/oaif-200/",  # cross-repo byte-identical fixture
    "docs/governance/audit-snapshots/",  # immutable evidence snapshots
)
# Bases a relative link may legitimately be written against, in order.
RESOLVE_BASES = (
    "@filedir",        # the directory of the containing file (standard Markdown)
    ".",               # repository root
    "src/engineering",
    "docs",
    "docs/governance",
    "docs/upstream/oaif-2.0.0",
    "@sibling",        # root of the other repository, for cross-repo authoring
    "@oaif",           # sibling OAIF checkout, for paths that name upstream directly
)
IGNORED_TARGETS = re.compile(
    r"^(https?:|mailto:|#|data:|/|[A-Za-z]:\\|[A-Za-z0-9_.-]+\.[a-z]{2,}(?:/|$))"
)


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    return [p.decode("utf-8", "replace") for p in out.split(b"\0") if p]


def is_exempt(path: str) -> bool:
    return any(path.startswith(p) for p in EXEMPT_PREFIXES)


def candidate_roots(rel_from: str, repo: Path, sibling: Path | None,
                    oaif: Path | None = None) -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    for base in RESOLVE_BASES:
        if base == "@filedir":
            roots.append(("file-dir", (repo / rel_from).parent))
        elif base == "@sibling":
            if sibling is not None:
                roots.append(("sibling-repo-root", sibling))
        elif base == "@oaif":
            if oaif is not None:
                roots.append(("oaif-checkout-root", oaif))
        else:
            roots.append((base, repo / base))
    return roots


def target_resolves(target: str, rel_from: str, repo: Path, sibling: Path | None,
                    oaif: Path | None = None) -> str | None:
    """Return the name of the base that resolves target, or None."""
    # strip anchor and any line/region suffix used in this estate
    core = target.split("#", 1)[0]
    core = re.sub(r":[0-9]+(?:-[0-9]+)?$", "", core)
    if not core:
        return "same-document anchor" if target.startswith("#") else None
    for name, root in candidate_roots(rel_from, repo, sibling, oaif):
        p = (root / core).resolve()
        if p.exists():
            return name
    # A ../OAIF/... target is written against the estate layout, not the
    # containing directory; in a worktree it lands beside the worktree instead
    # of beside the checkout, so retry it against the explicit OAIF root.
    if oaif is not None and core.replace("\\", "/").startswith("../OAIF/"):
        p = (oaif / core.replace("\\", "/")[len("../OAIF/"):]).resolve()
        if p.exists():
            return "oaif-checkout-root"
    return None


def sweep(repo: Path, sibling: Path | None, label: str, oaif: Path | None = None) -> dict:
    dead_links: list[dict] = []
    branch_cites: list[dict] = []
    files = [
        f
        for f in tracked_files(repo)
        if Path(f).suffix in SWEEP_SUFFIXES and (repo / f).exists()
    ]
    for path in files:
        try:
            lines = (repo / path).read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        exempt = is_exempt(path)
        want_links = Path(path).suffix in LINK_SUFFIXES
        for lineno, line in enumerate(lines, 1):
            if want_links:
                for m in MD_LINK_RE.finditer(line):
                    target = m.group(1)
                    if IGNORED_TARGETS.match(target):
                        continue
                    if target_resolves(target, path, repo, sibling, oaif) is None:
                        dead_links.append(
                            {
                                "repository": label,
                                "path": path,
                                "line": lineno,
                                "target": target,
                                "exempt_source": exempt,
                                "text": line.strip()[:200],
                            }
                        )
            for m in BRANCH_URL_RE.finditer(line):
                ref = m.group("ref").split("/")[0]
                if ref in MUTABLE_REFS:
                    branch_cites.append(
                        {
                            "repository": label,
                            "path": path,
                            "line": lineno,
                            "kind": m.group("kind"),
                            "repo": m.group("repo"),
                            "ref": ref,
                            "exempt_source": exempt,
                            "text": line.strip()[:200],
                        }
                    )
    return {
        "repository": label,
        "files_swept": len(files),
        "dead_links": dead_links,
        "floating_branch_urls": branch_cites,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("zarc")
    ap.add_argument("--studio")
    ap.add_argument("--oaif")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    zarc = Path(args.zarc).resolve()
    studio = Path(args.studio).resolve() if args.studio else None
    oaif = Path(args.oaif).resolve() if args.oaif else None
    results = []
    results.append(sweep(zarc, studio, "zarc-labs/ZARC", oaif))
    if studio:
        results.append(sweep(studio, zarc, "zarc-labs/ZARC-Studio", oaif))
    payload = {"results": results,
               "totals": {
                   "dead_relative_links": sum(len(r["dead_links"]) for r in results),
                   "floating_branch_urls": sum(len(r["floating_branch_urls"]) for r in results),
               }}
    # Positive control FIRST: a failed run must not leave an artifact behind that
    # could be read as evidence. An earlier run silently swept 0 files because of
    # a delimiter bug and would have reported "zero findings".
    for r in results:
        if r["files_swept"] < MIN_FILES_PER_REPO:
            print(
                f"MEASUREMENT FAILURE: {r['repository']} swept only {r['files_swept']} files "
                f"(expected >= {MIN_FILES_PER_REPO}); no conclusion may be drawn from this run.",
                file=sys.stderr,
            )
            return 2
    if args.json:
        Path(args.json).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if not args.quiet:
        print(json.dumps(payload, indent=2))
    total_dead = payload["totals"]["dead_relative_links"]
    total_branch = payload["totals"]["floating_branch_urls"]
    print(f"SUMMARY dead_relative_links={total_dead} floating_branch_urls={total_branch}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
