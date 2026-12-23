# SPDX-License-Identifier: Apache-2.0
"""Fail-closed source baseline and regression evidence gate (not formal acceptance)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

# Frozen docs/requirements tree, measured with: git rev-parse HEAD:docs/requirements
# Re-pinned 2026-12-23 to b84e0edc, the tree this source produces. Register amendment
# 167d1a437 moved the register: it de-versioned the controlled paths, so the tree that
# the sentinel previously bound at docs/requirements/5.0.0 became the tree of
# docs/requirements, and mapping-1.0.0-to-5.0.0.csv was renamed
# requirement-id-mapping.csv in the same step. The comparison path changed and the
# value did not, which is the drift this pin now records; see
# docs/governance/release-1.0.0-baseline-2026-12-18.md sections 8.6 and 8.7, per this
# file's own rule that "a register amendment re-pins this sentinel". This is an
# evidence binding that detects unrecorded register drift. It is not an approval, an
# acceptance, a signature or a freeze, and it freezes no unapproved baseline:
# docs/requirements/approval.json stays status PENDING with signer null.
BASELINE_TREE = "b84e0edcb33d91bb3d48cfcdd5862d2f87e110ca"
SUITES = (
    ("local-exchange", ("discover","-s","tests/local_exchange","-t",".")),
    ("simulation", ("discover","-s","tests/simulation","-t",".")),
    ("portal-link-installer", ("tests.test_studio_portal_link",
                               "tests.test_studio_portable","tests.test_studio_install")),
)


def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()


def run(output):
    commit=git("rev-parse","HEAD")
    if git("rev-parse","HEAD:docs/requirements")!=BASELINE_TREE:
        raise ValueError("Frozen requirement tree differs")
    if git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Tracked source is dirty")
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)
    results=[]
    for name,args in SUITES:
        log=output/(name+".log")
        with log.open("wb") as file:
            run=subprocess.run([sys.executable,"-m","unittest",*args,"-v"],
                               stdout=file,stderr=subprocess.STDOUT,timeout=900,check=False)
        results.append({"suite":name,"exit_code":run.returncode,
                        "log_sha256":hashlib.sha256(log.read_bytes()).hexdigest()})
    if git("rev-parse","HEAD")!=commit or git("status","--porcelain","--untracked-files=no"):
        raise ValueError("Source changed during regression")
    status="PASS" if all(r["exit_code"]==0 for r in results) else "FAIL"
    report={"schema":"zarc.studio-regression-gate/1","source_commit":commit,
            "baseline_tree":BASELINE_TREE,"host_regression":status,
            "results":results,"native_execution":"NOT ASSERTED",
            "desktop_browser_execution":"NOT ASSERTED","formal_acceptance":"NOT RUN"}
    with (output/"report.json").open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,sort_keys=True)
    return int(status!="PASS")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    raise SystemExit(run(parser.parse_args().output))
