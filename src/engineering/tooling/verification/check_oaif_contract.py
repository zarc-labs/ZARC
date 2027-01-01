# SPDX-License-Identifier: Apache-2.0
"""Execute the full frozen portable corpus through the native consumer."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
# Script route only: inside an installed wheel `REPO / "src"` names a directory that does not
# exist, and mutating the importer's sys.path at import time is forbidden by
# tests/test_tooling_catalog_reachability.py.
if not __package__ and str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from engineering.integration.oaif_corpus import native_contract_report, evaluate_portable_cases, read_portable_file
from engineering.integration.oaif_native import OAIF_RELEASE
from engineering.tooling import output_bounded, run_bounded



def git_value(checkout: Path, expression: str) -> str:
    return output_bounded(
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



def check_pair(oaif: Path, studio: Path, parser: argparse.ArgumentParser) -> int:
    oaif = oaif.resolve()
    studio = studio.resolve()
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
    run = run_bounded(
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
        "oaif": pin, "zarcCommit": git_value(REPO, "HEAD"),
        "studioCommit": git_value(studio, "HEAD"),
        "total": len(evidence), "passed": passed, "cases": evidence,
    }, ensure_ascii=False, indent=2))
    return 0 if passed == len(evidence) else 1




def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print each case result")
    parser.add_argument("--oaif", type=Path, help="frozen OAIF checkout for comparison")
    parser.add_argument("--studio", type=Path, help="Studio checkout for comparison")
    args = parser.parse_args(argv)
    if (args.oaif is None) != (args.studio is None):
        parser.error("--oaif and --studio must be supplied together")
    if args.oaif is not None:
        return check_pair(args.oaif, args.studio, parser)
    try:
        report = native_contract_report()
    except (OSError, ValueError) as error:
        parser.exit(1, f"Native contract verification failed: {error}\n")
    print(json.dumps(report, indent=2, sort_keys=True) if args.json else
          f"{report['status']}: {report['passed']}/{report['total']} portable cases; {report['scope']}")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
