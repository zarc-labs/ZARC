"""Publish the current requirements and engineering portal as static HTML."""

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]

# Support the documented direct script invocation and the canonical module route.
# The guard is what keeps the import side-effect free: ROOT is derived from the
# source layout, so inside an installed wheel it names a path that does not exist
# and inserting it on every import would rewrite the consumer's import path.
if not __package__:
    sys.path.insert(0, str(ROOT / "src"))

from website.build import build as build_site, verify_baseline  # late import: the path is prepared above


def build(output: Path) -> None:
    verify_baseline()
    result = build_site(output)
    site = result["site"]
    counts = site.counts
    print(
        f"Built {result['pages']} pages from {counts['requirements']} requirements "
        f"and {counts['clauses']} scoped clauses at {site.checkout[:12]}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    # Parsing stays outside the guard: `--help` and a usage error are argparse's
    # exits, not build failures.
    output = parser.parse_args().output.resolve()
    try:
        build(output)
    except (OSError, ValueError, SystemExit, subprocess.CalledProcessError) as error:
        parser.exit(1, f"requirements portal: {error}\n")
