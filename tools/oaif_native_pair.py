# SPDX-License-Identifier: Apache-2.0
"""Compare independent ZARC and Studio native semantic-value implementations.

Run on the hosted candidate runner with three explicit repository checkouts:
    python tools/oaif_native_pair.py --oaif <checkout> --studio <checkout>

This checks semantic-library and timing exact values, declaration admission,
typed values, measurement documents, static composition, representation declarations and finite interaction histories, encoding, domain catalogs, module sets and engineering packages; it is not full product interoperability or release approval.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

ZARC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ZARC / "src"))
from engineering.integration.oaif_native import OAIF_RELEASE, encoding_outcome, evaluate_semantic_value_case
from engineering.integration.oaif_timing import admit_timing_document, evaluate_timing_value_case
from engineering.integration.oaif_semantics import admit_semantic_library
from engineering.integration.oaif_value_document import admit_value_document
from engineering.integration.oaif_measurement_document import admit_measurement_document
from engineering.integration.oaif_composition import admit_composition
from engineering.integration.oaif_representations import admit_representations
from engineering.integration.oaif_interactions import admit_interactions
from engineering.integration.oaif_domain_catalog import admit_domain_catalog
from engineering.integration.oaif_module_set import admit_module_set
from engineering.integration.oaif_engineering_package import admit_engineering_package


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


def mutate_example(example, operations, removals=()):
    """Apply the portable set operations to a fresh declaration fixture."""
    result = deepcopy(example)
    for operation in operations:
        pointer = operation["path"]
        if not pointer.startswith("/"):
            raise ValueError(f"Expected non-root JSON pointer: {pointer!r}")
        tokens = [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]
        parent = result
        for token in tokens[:-1]:
            parent = parent[int(token)] if isinstance(parent, list) else parent[token]
        last = tokens[-1]
        value = deepcopy(operation["value"])
        if isinstance(parent, list):
            if last == "-":
                parent.append(value)
            else:
                parent[int(last)] = value
        else:
            parent[last] = value
    for pointer in removals:
        if not pointer.startswith("/"):
            raise ValueError(f"Expected non-root JSON pointer: {pointer!r}")
        tokens = [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]
        parent = result
        for token in tokens[:-1]:
            parent = parent[int(token)] if isinstance(parent, list) else parent[token]
        del parent[int(tokens[-1]) if isinstance(parent, list) else tokens[-1]]
    return result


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
    suites = []
    expected = {}
    python_results = {}
    for name, evaluator in (("semantic-library", evaluate_semantic_value_case),
                            ("timing", evaluate_timing_value_case)):
        document = json.loads((contract / f"{name}.example.json").read_text(encoding="utf-8"))
        corpus = json.loads((contract / f"{name}.values.json").read_text(encoding="utf-8"))
        if not corpus:
            parser.error(f"Empty corpus: {name}")
        inputs = []
        for case in corpus:
            case_id = case["id"]
            if case_id in expected:
                parser.error(f"Duplicate case identifier: {case_id}")
            expected[case_id] = case["expect"]
            inputs.append({key: value for key, value in case.items() if key != "expect"})
            python_results[case_id] = evaluator(document, inputs[-1])
        suites.append({"name": name, "document": document, "cases": inputs})
    declaration_suites = []
    for name, admit in (("timing", admit_timing_document),
                        ("semantic-library", admit_semantic_library),
                        ("value-document", admit_value_document),
                        ("measurement-document", admit_measurement_document),
                        ("composition", admit_composition),
                        ("representations", admit_representations),
                        ("interaction", admit_interactions),
                        ("domain-catalog", admit_domain_catalog)):
        schema = json.loads((contract / f"{name}.schema.json").read_text(encoding="utf-8"))
        library = None
        if name in ("composition", "representations", "interaction"):
            schema = {dependency: json.loads((contract / f"{dependency}.schema.json").read_text(encoding="utf-8"))
                      for dependency in (name,"semantic-library")}
            library = json.loads((contract / "semantic-library.example.json").read_text(encoding="utf-8"))
        if name == "domain-catalog":
            schema = {dependency: json.loads((contract / f"{dependency}.schema.json").read_text(encoding="utf-8"))
                      for dependency in (name,"semantic-library")}
        if name in ("value-document", "measurement-document"):
            schema = {dependency: json.loads((contract / f"{dependency}.schema.json").read_text(encoding="utf-8"))
                      for dependency in (name,"timing","semantic-library")}
        example = json.loads((contract / f"{name}.example.json").read_text(encoding="utf-8"))
        corpus = json.loads((contract / f"{name}.cases.json").read_text(encoding="utf-8"))
        if not corpus:
            parser.error(f"Empty declaration corpus: {name}")
        cases = []
        for case in corpus:
            case_id = case["id"]
            if case_id in expected:
                parser.error(f"Duplicate case identifier: {case_id}")
            document = mutate_example(example, case.get("set", []), case.get("remove", []))
            expected[case_id] = case["expect"]
            python_results[case_id] = admit(document, library, schema) if name in ("composition", "representations", "interaction") else admit(document, schema)
            cases.append({"id": case_id, "document": document})
        declaration_suites.append({"name": name, "schema": schema, "cases": cases, "library": library})
    all_schemas = {name: json.loads((contract / f"{name}.schema.json").read_text(encoding="utf-8"))
                   for name in ("semantic-library", "timing", "composition", "interaction",
                                "representations", "value-document", "measurement-document",
                                "domain-catalog", "module-set", "engineering-package")}
    for name in ("module-set", "module-set.extended", "module-set.domain", "engineering-package"):
        admit = admit_engineering_package if name == "engineering-package" else admit_module_set
        example = json.loads((contract / f"{name}.example.json").read_text(encoding="utf-8"))
        corpus = json.loads((contract / f"{name}.cases.json").read_text(encoding="utf-8"))
        if not corpus:
            parser.error(f"Empty declaration corpus: {name}")
        cases = []
        for case in corpus:
            cid = case["id"]
            if cid in expected:
                parser.error(f"Duplicate case identifier: {cid}")
            document = mutate_example(example, case.get("set", []), case.get("remove", []))
            expected[cid] = case["expect"]
            python_results[cid] = admit(document, all_schemas)
            cases.append({"id": cid, "document": document})
        declaration_suites.append({"name": name, "schema": all_schemas, "cases": cases})
    encoding_corpus = json.loads((contract / "encoding.cases.json").read_text(encoding="utf-8"))
    if not encoding_corpus:
        parser.error("Empty encoding corpus")
    encoding_cases = []
    for case in encoding_corpus:
        case_id = case["id"]
        if case_id in expected:
            parser.error(f"Duplicate case identifier: {case_id}")
        expected[case_id] = case["expect"]
        python_results[case_id] = encoding_outcome(case["text"])
        encoding_cases.append({"id": case_id, "text": case["text"]})
    if len(expected) != 459:
        parser.error(f"Expected 459 released cases, observed {len(expected)}")
    run = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_EVALUATOR,
         str(studio / "next/src/oaif-values.mjs"), str(studio / "next/src/oaif-timing.mjs"),
         str(studio / "next/src/oaif-semantics.mjs"), str(studio / "next/src/oaif-value-document.mjs"),
         str(studio / "next/src/oaif-measurement-document.mjs"), str(studio / "next/src/oaif-composition.mjs"),
         str(studio / "next/src/oaif-representations.mjs"), str(studio / "next/src/oaif-interactions.mjs"),
         str(studio / "next/src/oaif-encoding.mjs"), str(studio / "next/src/oaif-domain-catalog.mjs"),
         str(studio / "next/src/oaif-module-set.mjs"), str(studio / "next/src/oaif-engineering-package.mjs")],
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
