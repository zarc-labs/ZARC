# SPDX-License-Identifier: Apache-2.0
"""Native evaluation of every case in the frozen portable corpus."""
from copy import deepcopy
from hashlib import sha256
import json
from .oaif_corpus_bundle import CORPUS_BYTES, CORPUS_DIGESTS
from .oaif_native import OAIF_RELEASE
from .oaif_native import encoding_outcome, evaluate_semantic_value_case
from .oaif_timing import admit_timing_document, evaluate_timing_value_case
from .oaif_semantics import admit_semantic_library
from .oaif_value_document import admit_value_document
from .oaif_measurement_document import admit_measurement_document
from .oaif_composition import admit_composition
from .oaif_representations import admit_representations
from .oaif_interactions import admit_interactions
from .oaif_domain_catalog import admit_domain_catalog
from .oaif_module_set import admit_module_set
from .oaif_engineering_package import admit_engineering_package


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



def evaluate_portable_cases(read):
    suites = []
    expected = {}
    python_results = {}
    for name, evaluator in (("semantic-library", evaluate_semantic_value_case),
                            ("timing", evaluate_timing_value_case)):
        document = read(f"{name}.example.json")
        corpus = read(f"{name}.values.json")
        if not corpus:
            raise ValueError(f"Empty corpus: {name}")
        inputs = []
        for case in corpus:
            case_id = case["id"]
            if case_id in expected:
                raise ValueError(f"Duplicate case identifier: {case_id}")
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
        schema = read(f"{name}.schema.json")
        library = None
        if name in ("composition", "representations", "interaction"):
            schema = {dependency: read(f"{dependency}.schema.json")
                      for dependency in (name,"semantic-library")}
            library = read("semantic-library.example.json")
        if name == "domain-catalog":
            schema = {dependency: read(f"{dependency}.schema.json")
                      for dependency in (name,"semantic-library")}
        if name in ("value-document", "measurement-document"):
            schema = {dependency: read(f"{dependency}.schema.json")
                      for dependency in (name,"timing","semantic-library")}
        example = read(f"{name}.example.json")
        corpus = read(f"{name}.cases.json")
        if not corpus:
            raise ValueError(f"Empty declaration corpus: {name}")
        cases = []
        for case in corpus:
            case_id = case["id"]
            if case_id in expected:
                raise ValueError(f"Duplicate case identifier: {case_id}")
            document = mutate_example(example, case.get("set", []), case.get("remove", []))
            expected[case_id] = case["expect"]
            python_results[case_id] = admit(document, library, schema) if name in ("composition", "representations", "interaction") else admit(document, schema)
            cases.append({"id": case_id, "document": document})
        declaration_suites.append({"name": name, "schema": schema, "cases": cases, "library": library})
    all_schemas = {name: read(f"{name}.schema.json")
                   for name in ("semantic-library", "timing", "composition", "interaction",
                                "representations", "value-document", "measurement-document",
                                "domain-catalog", "module-set", "engineering-package")}
    for name in ("module-set", "module-set.extended", "module-set.domain", "engineering-package"):
        admit = admit_engineering_package if name == "engineering-package" else admit_module_set
        example = read(f"{name}.example.json")
        corpus = read(f"{name}.cases.json")
        if not corpus:
            raise ValueError(f"Empty declaration corpus: {name}")
        cases = []
        for case in corpus:
            cid = case["id"]
            if cid in expected:
                raise ValueError(f"Duplicate case identifier: {cid}")
            document = mutate_example(example, case.get("set", []), case.get("remove", []))
            expected[cid] = case["expect"]
            python_results[cid] = admit(document, all_schemas)
            cases.append({"id": cid, "document": document})
        declaration_suites.append({"name": name, "schema": all_schemas, "cases": cases})
    encoding_corpus = read("encoding.cases.json")
    if not encoding_corpus:
        raise ValueError("encoding.cases.json: expected at least one released case")
    encoding_cases = []
    for case in encoding_corpus:
        case_id = case["id"]
        if case_id in expected:
            raise ValueError(f"Duplicate case identifier: {case_id}")
        expected[case_id] = case["expect"]
        python_results[case_id] = encoding_outcome(case["text"])
        encoding_cases.append({"id": case_id, "text": case["text"]})
    if len(expected) != 459:
        raise ValueError(f"Expected 459 released cases, observed {len(expected)}")
    return expected, python_results, suites, declaration_suites, encoding_cases

def read_portable_file(name, contract_directory=None):
    """Read an exact released schema or corpus blob, refusing substitutions."""
    if name.endswith(".schema.json"):
        from .oaif_admission import SCHEMA_DIGESTS
        from .oaif_schema_bundle import SCHEMA_BYTES
        key = name.removesuffix(".schema.json")
        raw = SCHEMA_BYTES[key] if contract_directory is None else (contract_directory / name).read_bytes()
        digest = SCHEMA_DIGESTS[key]
    else:
        raw = CORPUS_BYTES[name] if contract_directory is None else (contract_directory / name).read_bytes()
        digest = CORPUS_DIGESTS[name]
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Frozen contract bytes differ: {name}")
    return json.loads(raw)


def native_contract_report(contract_directory=None):
    expected, actual, *_ = evaluate_portable_cases(lambda name: read_portable_file(name, contract_directory))
    rows = [{"id": name, "expected": wanted, "actual": actual[name],
             "passed": wanted == actual[name]} for name, wanted in expected.items()]
    passed = sum(row["passed"] for row in rows)
    return {"release": OAIF_RELEASE.version, "commit": OAIF_RELEASE.commit,
            "tree": OAIF_RELEASE.tree, "total": len(rows), "passed": passed,
            "status": "PASS" if passed == len(rows) else "FAIL",
            "scope": "portable contract cases only; no runtime qualification or product acceptance",
            "cases": rows}
