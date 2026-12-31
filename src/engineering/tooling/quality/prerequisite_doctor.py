# SPDX-License-Identifier: Apache-2.0
"""Report whether this host can actually run the commands the README advertises [Z3-009].

README.md makes four preconditions for the quickstart -- a full Git checkout of the history,
Python 3.10+, OpenSSH, and Poppler for the publication gates -- and the governance gates shell
out to `git` and `ssh-keygen` while the publication gate shells out to `pdftotext`. Before this
module nothing in the product probed any of them: `grep -rli doctor src/engineering` returned
nothing, and the only self-check in the estate was the container's
(`docker/entrypoint.sh`, which writes `run/doctor.json` inside the container). A missing host
package therefore surfaced as an opaque gate failure rather than as a named prerequisite gap.

Every check answers with the value that was found, the record that advertises it, the code that
depends on it, and what to do about a gap. A probe that cannot be made is reported as `UNKNOWN`,
never as satisfied. The report is a readiness document, so it does not reuse the gate-result
envelope in `engineering.tooling.diagnostics`: that envelope records the verdict of one gate run
against the tree, and this records the state of the machine.

Run it with `zarc doctor` or `python -m engineering tooling ... prerequisite-doctor`; the JSON
form is `zarc doctor --json`.
"""
from __future__ import annotations

import argparse
import json
from importlib import metadata
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from engineering import cli
from engineering.tooling import output_bounded
from engineering.tooling.publication.check_terminology import pdftotext_frontend

SCHEMA = "zarc.prerequisite-report/1"
PROBE_TIMEOUT_SECONDS = 20
SATISFIED = "SATISFIED"
UNSATISFIED = "UNSATISFIED"
UNKNOWN = "UNKNOWN"

ROOT = Path(__file__).resolve().parents[4]
REQUIRES_PYTHON = re.compile(r'^requires-python\s*=\s*"([^"]+)"', re.MULTILINE)
POPLER_LOCK = ".github/dependencies/verification-poppler-lock.txt"


def _check(name, advertised_by, required_by, status, value, remediation):
    return {"name": name, "advertised_by": advertised_by, "required_by": required_by,
            "status": status, "value": value, "remediation": remediation}


def _first_line(text):
    return (text or "").strip().splitlines()[0] if (text or "").strip() else None


def check_python():
    """The interpreter floor README.md states, read from the distribution's own declaration."""
    advertised = "README.md quickstart (Python 3.10+)"
    required = "pyproject.toml requires-python"
    declared = None
    mode, root = cli._resolve_root()
    if mode == "checkout":
        try:
            declared = REQUIRES_PYTHON.search((root / "pyproject.toml").read_text(encoding="utf-8")).group(1)
        except (OSError, AttributeError):
            pass
    else:
        required = "zarc-engineering distribution metadata Requires-Python"
        try:
            declared = metadata.metadata("zarc-engineering").get("Requires-Python")
        except metadata.PackageNotFoundError:
            pass
    found = ".".join(str(part) for part in sys.version_info[:3])
    floor = re.search(r"(\d+)\.(\d+)", declared or "")
    if floor is None:
        return _check("python", advertised, required, UNKNOWN,
                      {"running": found, "declared": declared},
                      f"inspect {required} and install the required interpreter")
    minimum = (int(floor.group(1)), int(floor.group(2)))
    meets = sys.version_info[:2] >= minimum
    return _check("python", advertised, required, SATISFIED if meets else UNSATISFIED,
                  {"running": found, "declared": declared,
                   "implementation": platform.python_implementation()},
                  None if meets else f"install an interpreter satisfying requires-python "
                  f"{declared!r} from {required}; the gate surface is proven on that floor")


def check_git():
    """README requires a full checkout of the history, not a shallow clone."""
    advertised = "README.md quickstart (a full Git checkout of the history)"
    required = "tooling/governance/baseline_approval.py runs git for every approval act"
    path = shutil.which("git")
    if path is None:
        return _check("git", advertised, required, UNSATISFIED, {"program": None},
                      "install Git; the governance gates read revisions through it")
    try:
        shallow = _first_line(output_bounded(["git", "rev-parse", "--is-shallow-repository"],
                                             timeout=PROBE_TIMEOUT_SECONDS))
        commits = _first_line(output_bounded(["git", "rev-list", "--count", "HEAD"],
                                             timeout=PROBE_TIMEOUT_SECONDS))
        version = _first_line(output_bounded(["git", "--version"], timeout=PROBE_TIMEOUT_SECONDS))
    except (subprocess.SubprocessError, OSError) as error:
        return _check("git", advertised, required, UNKNOWN,
                      {"program": path, "error": f"{type(error).__name__}: {error}"},
                      "run `git rev-list --count HEAD` from the checkout to see the failure")
    complete = shallow == "false" and (commits or "").isdigit()
    return _check("git", advertised, required, SATISFIED if complete else UNSATISFIED,
                  {"program": path, "version": version, "shallow": shallow,
                   "revisions": int(commits) if (commits or "").isdigit() else commits},
                  None if complete else f"unshallow the checkout: git fetch --unshallow (measured "
                  f"--is-shallow-repository={shallow}, revisions={commits})")


def check_openssh():
    """OpenSSH is advertised, and the governance gate calls `ssh-keygen` by name."""
    advertised = "README.md quickstart (OpenSSH)"
    required = "tooling/governance/baseline_approval.py invokes ssh-keygen to verify signatures"
    keygen = shutil.which("ssh-keygen")
    banner = None
    try:
        result = subprocess.run(["ssh", "-V"], capture_output=True, text=True, check=False,
                                timeout=PROBE_TIMEOUT_SECONDS)
        banner = _first_line(result.stderr or result.stdout)
    except (subprocess.SubprocessError, OSError):
        banner = None
    satisfied = keygen is not None and banner is not None
    return _check("openssh", advertised, required, SATISFIED if satisfied else UNSATISFIED,
                  {"ssh_keygen": keygen, "banner": banner},
                  None if satisfied else "install the OpenSSH client; `ssh-keygen` must be on PATH "
                  "for the baseline approval act to verify a signature")


def check_pdftotext():
    """Which `pdftotext` is on PATH, and whether it is the front-end the gate was validated on."""
    advertised = "README.md quickstart (Poppler)"
    required = "tooling/publication/check_terminology.py extracts the committed PDF through pdftotext"
    frontend = pdftotext_frontend()
    family = frontend.get("front_end")
    validated = frontend.get("validated_version")
    if family == "absent":
        status, remediation = UNSATISFIED, (f"install the Poppler build CI uses, pinned in "
                                            f"{POPLER_LOCK} (validated version: {validated})")
    elif family != "poppler":
        status, remediation = UNSATISFIED, (f"put Poppler's pdftotext earlier on PATH than "
                                            f"{family}: the gate refuses a non-Poppler front-end "
                                            f"because the extracted text differs. The validated "
                                            f"build is pinned in {POPLER_LOCK}.")
    else:
        status, remediation = SATISFIED, None
    return _check("pdftotext", advertised, required, status,
                  {"front_end": family, "version": frontend.get("version"),
                   "banner": frontend.get("banner"), "validated_version": validated,
                   "probe": frontend.get("probe")}, remediation)


def check_node():
    """The provider-graph gates are `.mjs` scripts and run under Node."""
    advertised = "docs/guides/surface-prerequisites.md (Node for the provider-graph gates)"
    required = "tooling/verification/check_oaif_provider_graph.mjs is executed by node"
    path = shutil.which("node")
    version = None
    if path is not None:
        try:
            version = _first_line(output_bounded(["node", "--version"],
                                                 timeout=PROBE_TIMEOUT_SECONDS))
        except (subprocess.SubprocessError, OSError):
            version = None
    return _check("node", advertised, required,
                  SATISFIED if version else (UNKNOWN if path else UNSATISFIED),
                  {"program": path, "version": version},
                  None if version else "install Node; the OAIF provider-graph census is a .mjs script")


def check_surface():
    """Whether a source checkout backs the commands, or only an installed wheel does."""
    report = cli.version_report()
    checkout = report["surface"] == "checkout"
    return _check("checkout", "README.md (the commands read controlled schemas and fixtures from "
                  "the checkout)", "engineering/cli.py _resolve_root",
                  SATISFIED if checkout else UNSATISFIED,
                  {"surface": report["surface"], "product": report["product"],
                   "requirements_revision": report["requirements_revision"],
                   "source_commit": report["source_commit"]},
                  None if checkout else "run the commands from a full source checkout; the "
                  "installed wheel ships no repository documents or schemas")


CHECKS = (check_python, check_git, check_openssh, check_pdftotext, check_node, check_surface)


def build_report():
    checks = [check() for check in CHECKS]
    gaps = [c["name"] for c in checks if c["status"] != SATISFIED]
    return {"schema": SCHEMA, "verdict": "PASS" if not gaps else "FAIL",
            "gaps": gaps, "checks": checks}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check the prerequisites the README advertises")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--check", action="store_true",
                        help="CI form: the run is a gate, so a gap is a non-zero exit")
    args = parser.parse_args(argv)
    report = build_report()
    if args.json:
        print(json.dumps(report, sort_keys=True, indent=2))
    else:
        print(f"zarc doctor: {report['verdict']}")
        for check in report["checks"]:
            print(f"  {check['status']:<10} {check['name']}: {json.dumps(check['value'], sort_keys=True)}")
            print(f"               advertised by {check['advertised_by']}; needed by "
                  f"{check['required_by']}")
            if check["remediation"]:
                print(f"               remediation: {check['remediation']}")
    # A doctor that always exits zero is a print statement. A gap is a non-zero exit on
    # every form; `--check` is the flag a workflow names when it wants the refusal to be
    # explicit about being a gate.
    return 1 if report["verdict"] != "PASS" else 0


if __name__ == "__main__":
    sys.exit(main())
