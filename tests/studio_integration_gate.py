# SPDX-License-Identifier: MIT
"""Fail-closed source baseline and regression evidence gate (not formal acceptance)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

BASELINE_TREE = "83f09139ee6e50739ad8e84e1aef7990c8283247"
SUITES = (
    ("local-exchange", ("discover","-s","tests/local_exchange","-t",".")),
    ("simulation", ("discover","-s","tests/simulation","-t",".")),
    ("portal-installer", ("tests.test_studio_workspace","tests.test_studio_portal",
                          "tests.test_studio_portable","tests.test_studio_install")),
)


def git(*args):
    return subprocess.check_output(["git",*args],text=True).strip()


def run(output):
    commit=git("rev-parse","HEAD")
    if git("rev-parse","HEAD:docs/requirements/5.0.0")!=BASELINE_TREE:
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
