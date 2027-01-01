# SPDX-License-Identifier: Apache-2.0
"""Compare independent ZARC and Studio native semantic-value implementations.

Run on the hosted candidate runner with three explicit repository checkouts:
    python tools/oaif_native_pair.py --oaif <checkout> --studio <checkout>

This checks only the semantic-library exact-value corpus, not declaration
admission, encoding, full product interoperability, or release approval.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ZARC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ZARC / "src"))
from engineering.integration.oaif_native import OAIF_RELEASE, evaluate_semantic_value_case


def git_value(checkout: Path, expression: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", expression], text=True
    ).strip()


NODE_EVALUATOR = """
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { OAIF_RELEASE, evaluateSemanticValueCase } =
  await import(pathToFileURL(process.argv[1]).href);
const { library, cases } = JSON.parse(readFileSync(0, 'utf8'));
const results = cases.map(testCase => ({
  id: testCase.id, actual: evaluateSemanticValueCase(library, testCase),
}));
console.log(JSON.stringify({ pin: OAIF_RELEASE, results }));
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oaif", required=True, type=Path)
    parser.add_argument("--studio", required=True, type=Path)
    args = parser.parse_args()
    oaif = args.oaif.resolve()
    studio = args.studio.resolve()
    pin = {
        "repository": OAIF_RELEASE.repository,
        "version": OAIF_RELEASE.version,
        "commit": OAIF_RELEASE.commit,
        "tree": OAIF_RELEASE.tree,
        "tag": OAIF_RELEASE.tag,
    }
    observed = {
        "version": (oaif / "VERSION").read_text(encoding="utf-8").strip(),
        "commit": git_value(oaif, "HEAD"),
        "tree": git_value(oaif, "HEAD^{tree}"),
    }
    if any(observed[key] != pin[key] for key in observed):
        parser.error("OAIF checkout differs from the native release authority")
    contract = oaif / "contract"
    library = json.loads((contract / "semantic-library.example.json").read_text(encoding="utf-8"))
    corpus = json.loads((contract / "semantic-library.values.json").read_text(encoding="utf-8"))
    if not corpus or len({case["id"] for case in corpus}) != len(corpus):
        parser.error("Expected a nonempty corpus with unique identifiers")
    inputs = [{key: value for key, value in case.items() if key != "expect"} for case in corpus]
    expected = {case["id"]: case["expect"] for case in corpus}
    python_results = {
        case["id"]: evaluate_semantic_value_case(library, case) for case in inputs
    }
    run = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_EVALUATOR,
         str(studio / "next/src/oaif-values.mjs")],
        input=json.dumps({"library": library, "cases": inputs}),
        text=True, capture_output=True, check=True,
    )
    response = json.loads(run.stdout)
    if response["pin"] != pin:
        parser.error("Studio release authority differs from ZARC")
    node_results = {row["id"]: row["actual"] for row in response["results"]}
    if len(response["results"]) != len(expected) or node_results.keys() != expected.keys():
        parser.error("Studio returned missing, duplicate or unexpected case identifiers")
    evidence = []
    for case_id, outcome in expected.items():
        python_result = python_results[case_id]
        node_result = node_results[case_id]
        evidence.append({
            "id": case_id, "expected": outcome, "zarc": python_result,
            "studio": node_result, "passed": outcome == python_result == node_result,
        })
    passed = sum(row["passed"] for row in evidence)
    print(json.dumps({
        "scope": "semantic-library exact-value operations only",
        "oaif": pin, "zarcCommit": git_value(ZARC, "HEAD"),
        "studioCommit": git_value(studio, "HEAD"),
        "total": len(evidence), "passed": passed, "cases": evidence,
    }, ensure_ascii=False, indent=2))
    return 0 if passed == len(evidence) else 1


if __name__ == "__main__":
    raise SystemExit(main())
