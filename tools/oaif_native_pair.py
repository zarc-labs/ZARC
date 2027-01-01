# SPDX-License-Identifier: Apache-2.0
"""Compare independent ZARC and Studio native semantic-value implementations.

Run on the hosted candidate runner with three explicit repository checkouts:
    python tools/oaif_native_pair.py --oaif <checkout> --studio <checkout>

This checks semantic-library and timing exact values, declaration admission,
typed values, measurement documents, static composition, representation declarations and finite interaction histories, encoding, domain catalogs, module sets and engineering packages; it is not full product interoperability or release approval.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ZARC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ZARC / "src"))
from engineering.integration.oaif_native import OAIF_RELEASE
from engineering.integration.oaif_corpus import evaluate_portable_cases, read_portable_file


def git_value(checkout: Path, expression: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", expression], text=True
    ).strip()


NODE_EVALUATOR = """
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { OAIF_RELEASE, evaluateSemanticValueCase } =
  await import(pathToFileURL(process.argv[1]).href);
const { evaluateTimingValueCase, admitTimingDocument } =
  await import(pathToFileURL(process.argv[2]).href);
const { admitSemanticLibrary } = await import(pathToFileURL(process.argv[3]).href);
const { admitValueDocument, parseValueDocumentInput } = await import(pathToFileURL(process.argv[4]).href);
const { admitMeasurementDocument } = await import(pathToFileURL(process.argv[5]).href);
const { admitComposition } = await import(pathToFileURL(process.argv[6]).href);
const { admitRepresentations } = await import(pathToFileURL(process.argv[7]).href);
const { admitInteractions } = await import(pathToFileURL(process.argv[8]).href);
const { encodingOutcome } = await import(pathToFileURL(process.argv[9]).href);
const { admitDomainCatalog } = await import(pathToFileURL(process.argv[10]).href);
const { admitModuleSet } = await import(pathToFileURL(process.argv[11]).href);
const { admitEngineeringPackage } = await import(pathToFileURL(process.argv[12]).href);
const parsed = parseValueDocumentInput(readFileSync(0, 'utf8'));
const { suites, declarations, encodingCases } = parsed.document;
const results = suites.flatMap(({ name, document, cases }) => cases.map(testCase => ({
  id: testCase.id, actual: name === "timing" ?
    evaluateTimingValueCase(document, testCase) :
    evaluateSemanticValueCase(document, testCase),
})));
for (const { name, schema, cases, library } of declarations) {
  for (const { id, document } of cases) {
    results.push({ id, actual: name === "timing" ? admitTimingDocument(document,schema) :
      name === "semantic-library" ? admitSemanticLibrary(document,schema) :
      name === "value-document" ? admitValueDocument(document,schema,parsed.isIntegerToken) :
      name === "measurement-document" ? admitMeasurementDocument(document,schema) :
      name === "composition" ? admitComposition(document,library,schema) :
      name === "representations" ? admitRepresentations(document,library,schema,parsed.isIntegerToken) :
      name === "interaction" ? admitInteractions(document,library,schema,parsed.isIntegerToken) :
      name === "domain-catalog" ? admitDomainCatalog(document,schema,parsed.isIntegerToken) :
      name === "engineering-package" ? admitEngineeringPackage(document,schema,parsed.isIntegerToken) :
      admitModuleSet(document,schema,parsed.isIntegerToken) });
  }
}
for (const testCase of encodingCases) results.push({id:testCase.id,actual:encodingOutcome(testCase.text)});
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
    expected, python_results, suites, declaration_suites, encoding_cases = evaluate_portable_cases(
        lambda name: read_portable_file(name, contract))
    run = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_EVALUATOR,
         str(studio / "core/oaif-values.mjs"), str(studio / "core/oaif-timing.mjs"),
         str(studio / "core/oaif-semantics.mjs"), str(studio / "core/oaif-value-document.mjs"),
         str(studio / "core/oaif-measurement-document.mjs"), str(studio / "core/oaif-composition.mjs"),
         str(studio / "core/oaif-representations.mjs"), str(studio / "core/oaif-interactions.mjs"),
         str(studio / "core/oaif-encoding.mjs"), str(studio / "core/oaif-domain-catalog.mjs"),
         str(studio / "core/oaif-module-set.mjs"), str(studio / "core/oaif-engineering-package.mjs")],
        input=json.dumps({"suites": suites, "declarations": declaration_suites, "encodingCases": encoding_cases}),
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
        "scope": "all 459 released portable contract cases; not product interoperability or release approval",
        "oaif": pin, "zarcCommit": git_value(ZARC, "HEAD"),
        "studioCommit": git_value(studio, "HEAD"),
        "total": len(evidence), "passed": passed, "cases": evidence,
    }, ensure_ascii=False, indent=2))
    return 0 if passed == len(evidence) else 1


if __name__ == "__main__":
    raise SystemExit(main())
