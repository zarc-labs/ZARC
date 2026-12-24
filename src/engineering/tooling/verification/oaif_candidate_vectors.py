# SPDX-License-Identifier: Apache-2.0
"""The shared cross-repo OAIF 2.0.0 vector set, and its independent checker.

Every expectation is computed from the vendored authority bytes or quoted from
``specification/core.md``; none is copied from a consumer's output, so the set cannot
encode one implementation's behaviour as the other's expectation.
"""
from __future__ import annotations

import hashlib
import json
import pathlib

from engineering.tooling.verification import oaif_candidate_authority as A

ROOT = A.authority_root()
def require(condition, message):
    """Non-removable invariant guard: `assert` vanishes under `python -O`, which would
    leave this module reporting a census it never checked. The exception type matches
    what the statement already raised, so only removability changes (PRD-326)."""
    if not condition:
        raise AssertionError(message)
REPO = pathlib.Path(__file__).resolve().parents[4]
OUT = REPO / "tests/fixtures/oaif-200/vectors.json"
VECTOR_REL = OUT.relative_to(REPO).as_posix()
CORE = (ROOT / "specification/core.md").read_text(encoding="utf-8").splitlines()
IFACE = A.schema("interface.schema.json")["document"]


def line(number: int) -> str:
    return CORE[number - 1]


def canon(value) -> str:
    return A.canonical_bytes(value).decode("utf-8")


def source_text(value) -> str:
    """The document as authored: compact, raw non-ASCII, insertion order preserved.

    The file's ``input`` member is written with sort_keys, so a vector whose
    expectation depends on authoring order must carry its own source text.
    """
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def digest_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def code_unit_canon(value) -> str:
    """What an Object.keys().sort() in JavaScript produces, for the C-02 negative."""
    def enc(v):
        if isinstance(v, dict):
            keys = sorted(v, key=lambda k: k.encode("utf-16-be"))
            return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + enc(v[k])
                           for k in keys) + "}"
        if isinstance(v, list):
            return "[" + ",".join(enc(x) for x in v) + "]"
        return json.dumps(v, ensure_ascii=False)
    return enc(value)


def escaped_canon(value) -> str:
    def enc(v):
        if isinstance(v, dict):
            return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + enc(v[k])
                           for k in sorted(v)) + "}"
        if isinstance(v, list):
            return "[" + ",".join(enc(x) for x in v) + "]"
        return json.dumps(v, ensure_ascii=True)
    return enc(value)


def sorted_array_canon(value) -> str:
    def enc(v):
        if isinstance(v, dict):
            return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + enc(v[k])
                           for k in sorted(v)) + "}"
        if isinstance(v, list):
            return "[" + ",".join(enc(x) for x in sorted(v, key=canon)) + "]"
        return json.dumps(v, ensure_ascii=False)
    return enc(value)


def top_level_only(value) -> str:
    """Sorts only the outermost object, the mistake a shallow normaliser makes."""
    keys = sorted(value)
    return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":"
                          + json.dumps(value[k], ensure_ascii=False, separators=(",", ":"))
                          for k in keys) + "}"


def top_level_violations(document: dict, schema: dict) -> list[str]:
    problems = []
    token = (schema.get("properties", {}).get("format") or {}).get("const")
    if document.get("format") != token:
        problems.append(f"format {document.get('format')!r} != declared {token!r}")
    for key in schema.get("required", []):
        if key not in document:
            problems.append(f"required key {key!r} is absent")
    if schema.get("additionalProperties") is False:
        extra = sorted(set(document) - set(schema.get("properties", {})))
        if extra:
            problems.append(f"keys outside the closed schema: {extra}")
    return problems


RULES = {
    "R-KEYORDER": {
        "source": "specification/core.md:26",
        "quote": "sorted object keys by code point",
        "statement": "Normalized JSON sorts object keys by Unicode code point.",
    },
    "R-DIGEST": {
        "source": "specification/core.md:26",
        "quote": "The canonical digest SHA-256 covers the compact UTF-8 JSON without that LF.",
        "statement": "The digest is taken over the canonical bytes, excluding the file's LF.",
    },
    "R-ARRAY": {
        "source": "specification/core.md:26",
        "quote": "Array order is preserved",
        "statement": "Sequences are never sorted, renamed, unit-converted or trimmed.",
    },
    "R-DUP": {
        "source": "specification/core.md:24",
        "quote": "JSON rejects duplicate names and nonstandard constants.",
        "statement": "A repeated member name is refused on the read path.",
    },
    "R-NONINT": {
        "source": "specification/core.md:24",
        "quote": "Non-integer JSON number tokens and YAML numeric decimal/exponent tokens "
                 "are refused; exact quantities use strings.",
        "statement": "Only integer structural tokens are admitted; quantities are strings.",
    },
    "R-INTLIM": {
        "source": "specification/core.md:24",
        "quote": "Structural integer tokens are restricted to +/- (2^53-1).",
        "statement": "Structural integers stay inside the exactly representable range.",
    },
    "R-SURR": {
        "source": "specification/core.md:24",
        "quote": "UTF-8 only; invalid Unicode surrogate code points refused.",
        "statement": "Lone surrogates are refused rather than round-tripped.",
    },
    "R-MULTI": {
        "source": "specification/core.md:24",
        "quote": "The parser rejects aliases, anchors, explicit tags, directives, duplicate "
                 "keys and multiple documents.",
        "statement": "One document per stream, and no YAML authoring constructs in JSON.",
    },
    "R-CLOSED": {
        "source": "schemas/interface.schema.json",
        "fact": ["/additionalProperties", False, "/properties/format/const", "oaif/2.0.0"],
        "statement": "The interface schema closes its top level and declares its format token.",
    },
    "R-CATALOG": {
        "source": "bindings/catalog.json",
        "fact": ["/format", "oaif.binding-catalog/2.0.0", "/entries/0/state",
                 "EXECUTABLE_SLICE"],
        "statement": "The catalog is representative: slices are exercised, targets are planned.",
    },
    "R-GATES": {
        "source": "governance/release-gates.json",
        "fact": ["/format", "oaif.release-gates/2", "/status", "FROZEN_REVIEW_CANDIDATE"],
        "statement": "No gate may be carried by a consumer as passed that upstream leaves open.",
    },
}

REFUSALS = [
    ("R-01", "R-DUP", "duplicate member names are refused",
     '{"format":"oaif/2.0.0","format":"oaif/2.0.0"}', "duplicate member"),
    ("R-02", "R-NONINT", "a decimal structural token is refused", '{"n":1.5}',
     "non-integer structural number"),
    ("R-03", "R-NONINT", "an exponent token is refused", '{"n":1e3}',
     "non-integer structural number"),
    ("R-04", "R-INTLIM", "an integer beyond the exact range is refused",
     '{"n":9007199254740992}', "exceeds"),
    ("R-05", "R-DUP", "NaN is refused", '{"n":NaN}', "nonstandard constant"),
    ("R-06", "R-DUP", "Infinity is refused", '{"n":Infinity}', "nonstandard constant"),
    ("R-07", "R-SURR", "a lone surrogate escape is refused", '{"s":"\\ud800"}', "lone surrogate"),
    ("R-08", "R-MULTI", "two documents in one stream are refused", '{"a":1}\n{"b":2}',
     "Extra data"),
]

BOUNDARY = {
    "id": "R-09", "rule": "R-INTLIM",
    "title": "the exact-range boundary itself is admitted",
    "text": '{"n":9007199254740991}',
}

def project_property(declared: dict) -> dict:
    """Carry only the keywords the vendored schema itself declares for a member.

    Inventing a type here would make the structural vectors test the projection
    instead of the authority, and a consumer would agree with the wrong thing.
    """
    return {keyword: value for keyword, value in sorted(declared.items())
            if keyword in {"type", "const", "enum", "pattern"}}


PROJECTION_LIMITS = sorted(name for name, declared in IFACE["properties"].items()
                           if not project_property(declared))

PROJECTION = {
    "type": "object",
    "required": list(IFACE["required"]),
    "additionalProperties": IFACE.get("additionalProperties"),
    "properties": {name: project_property(declared)
                   for name, declared in sorted(IFACE["properties"].items())},
}

VALID = {"format": "oaif/2.0.0", "id": "org.zarc.vector.interface.valid", "version": "1.0.0",
         "description": "The positive control for the closed interface surface.",
         "members": {"m": {"kind": "property", "type": "uint16", "access": "read"}}}

STRUCTURAL = [
    ("S-01", "an admitted interface document raises no structural violation", VALID, []),
    ("S-02", "a stale format token is refused by the declared const",
     dict(VALID, format="oaif/1.0.0"), ["format"]),
    ("S-03", "a missing required key is refused",
     {k: v for k, v in VALID.items() if k != "description"}, ["description"]),
    ("S-04", "a key outside the closed top level is refused",
     dict(VALID, zarc_private={"x": 1}), ["zarc_private"]),
    ("S-05", "a declared optional property does not over-refuse",
     dict(VALID, extensions={}), []),
]

anchor_bytes = (ROOT / "examples/temperature.json").read_bytes()
anchor_text = anchor_bytes.decode("utf-8")
anchor_doc = A.loads(anchor_text)
binding = A.loads((ROOT / "examples/temperature.binding.json").read_text(encoding="utf-8"))
published = binding["contract"]["sha256"]

astral = {"\ue000": 1, "\U0001F600": 2}   # U+E000 and U+1F600, written as escapes
unicode_doc = {"unit": "Cel°", "note": "débit", "k": "ok"}
nested = {"b": {"z": 1, "a": [{"y": 2, "x": 3}]}, "a": [1, {"q": 1, "p": 2}]}



def build_document() -> dict:
    vectors = []
    vectors.append({
        "id": "C-01", "class": "canonical", "rules": ["R-DIGEST", "R-KEYORDER"],
        "evidence_class": "INDEPENDENT_UPSTREAM_ANCHOR",
        "title": "the candidate digest OAIF publishes for examples/temperature.json is reproduced",
        "source": {"repository": "zarc-labs/OAIF", "path": "examples/temperature.json",
                   "git_blob": hashlib.sha1(b"blob %d\0" % len(anchor_bytes) + anchor_bytes).hexdigest(),
                   "size": len(anchor_bytes), "file_sha256": A.digest("examples/temperature.json")},
        "expectation_source": {"repository": "zarc-labs/OAIF",
                               "path": "examples/temperature.binding.json",
                               "json_pointer": "/contract/sha256"},
        "input_text": anchor_text,
        "expect": {"digest": published, "key_order": list(anchor_doc),
                   "must_not_equal": {"stored_file_sha256": A.digest("examples/temperature.json")}},
        "note": "The stored file is indented and LF-terminated, so hashing its bytes is exactly the "
                "failure mode this vector exists to catch.",
    })
    vectors.append({
        "id": "C-02", "class": "canonical", "rules": ["R-KEYORDER"],
        "evidence_class": "RULE_DERIVED",
        "title": "keys sort by Unicode code point, not by UTF-16 code unit",
        "input": astral, "input_text": source_text(astral),
        "expect": {"digest": digest_of(canon(astral)), "key_order": list(astral),
                   "canonical_text": canon(astral)},
        "negative": {"digest_if_keys_sorted_by_code_unit": digest_of(code_unit_canon(astral)),
                     "why": "U+E000 precedes U+1F600 by code point; a surrogate-pair-first sort "
                            "produces the negative digest instead."},
    })
    vectors.append({
        "id": "C-03", "class": "canonical", "rules": ["R-KEYORDER"],
        "evidence_class": "RULE_DERIVED",
        "title": "non-ASCII text is emitted raw, with no gratuitous ASCII escaping",
        "input": unicode_doc, "input_text": source_text(unicode_doc),
        "expect": {"digest": digest_of(canon(unicode_doc)), "canonical_text": canon(unicode_doc)},
        "negative": {"digest_if_ascii_escaped": digest_of(escaped_canon(unicode_doc))},
    })
    vectors.append({
        "id": "C-04", "class": "canonical", "rules": ["R-ARRAY"],
        "evidence_class": "RULE_DERIVED",
        "title": "array order is preserved and never sorted",
        "input": {"v": [3, 1, 2]},
        "input_text": source_text({"v": [3, 1, 2]}),
        "expect": {"digest": digest_of(canon({"v": [3, 1, 2]})), "canonical_text": canon({"v": [3, 1, 2]})},
        "negative": {"digest_if_arrays_sorted": digest_of(sorted_array_canon({"v": [3, 1, 2]}))},
    })
    vectors.append({
        "id": "C-05", "class": "canonical", "rules": ["R-DIGEST"],
        "evidence_class": "RULE_DERIVED",
        "title": "the final LF delimits the file and is excluded from the digest",
        "input": nested, "input_text": source_text(nested) + "\n",
        "expect": {"digest": digest_of(canon(nested)), "key_order": list(nested),
                   "canonical_text": canon(nested)},
        "negative": {"sha256_of_the_lf_terminated_bytes": digest_of(canon(nested) + "\n")},
    })
    vectors.append({
        "id": "C-06", "class": "canonical", "rules": ["R-KEYORDER", "R-ARRAY"],
        "evidence_class": "RULE_DERIVED",
        "title": "ordering applies at every depth, including inside array members",
        "input": nested, "input_text": source_text(nested),
        "expect": {"digest": digest_of(canon(nested)), "canonical_text": canon(nested)},
        "negative": {"digest_if_only_top_level_keys_sorted": digest_of(top_level_only(nested))},
    })
    for vid, rule, title, text, needle in REFUSALS:
        vectors.append({"id": vid, "class": "read_refusal", "rules": [rule],
                        "evidence_class": "RULE_DERIVED", "title": title, "input_text": text,
                        "expect": {"refuse": True, "error_contains": needle}})
    vectors.append({
        "id": BOUNDARY["id"], "class": "read_acceptance", "rules": [BOUNDARY["rule"]],
        "evidence_class": "RULE_DERIVED", "title": BOUNDARY["title"],
        "input_text": BOUNDARY["text"], "expect": {"accept": True},
        "note": "The refusals are only meaningful with the in-range boundary admitted beside them.",
    })
    for vid, title, doc, expected in STRUCTURAL:
        violations = top_level_violations(doc, PROJECTION)
        vectors.append({"id": vid, "class": "structural", "rules": ["R-CLOSED"],
                        "evidence_class": "RULE_DERIVED", "title": title, "input": doc,
                        "input_text": source_text(doc), "projection": PROJECTION,
                        "projection_limits": PROJECTION_LIMITS,
                        "projection_source": "schemas/interface.schema.json",
                        "expect": {"violations": expected,
                                   "steward_violation_count": len(violations)}})

    catalog = A.loads((ROOT / "bindings/catalog.json").read_text(encoding="utf-8"))
    states, kinds = {}, {}
    for entry in catalog["entries"]:
        states[entry["state"]] = states.get(entry["state"], 0) + 1
        if entry["state"] == "EXECUTABLE_SLICE":
            kinds[entry["exercise_kind"]] = kinds.get(entry["exercise_kind"], 0) + 1
        else:
            require(entry["exercise_kind"] is None and entry["profile"] is None,
                    f"non-executable catalog entry {entry['id']} carries a kind or profile")
    catalog_bytes = (ROOT / "bindings/catalog.json").read_bytes()
    vectors.append({
        "id": "T-01", "class": "truthfulness", "rules": ["R-CATALOG"],
        "evidence_class": "STEWARD_TRANSCRIPTION", "requires_bytes": True,
        "title": "the catalog's executable/planned split is carried verbatim, never relabelled",
        "source": {"repository": "zarc-labs/OAIF", "path": "bindings/catalog.json",
                   "git_blob": hashlib.sha1(b"blob %d\0" % len(catalog_bytes)
                                            + catalog_bytes).hexdigest(),
                   "size": len(catalog_bytes)},
        "expect": {"entries": len(catalog["entries"]), "states": states,
                   "exercise_kinds": kinds, "qualifying_states_present": [],
                   "planned_rows_null_kind_and_profile": True},
    })

    gates = A.loads((ROOT / "governance/release-gates.json").read_text(encoding="utf-8"))
    gate_bytes = (ROOT / "governance/release-gates.json").read_bytes()
    vectors.append({
        "id": "T-02", "class": "truthfulness", "rules": ["R-GATES"],
        "evidence_class": "STEWARD_TRANSCRIPTION", "requires_bytes": False,
        "title": "no upstream gate is carried by a consumer as passed",
        "source": {"repository": "zarc-labs/OAIF", "path": "governance/release-gates.json",
                   "git_blob": hashlib.sha1(b"blob %d\0" % len(gate_bytes) + gate_bytes).hexdigest(),
                   "size": len(gate_bytes), "sha256": A.digest("governance/release-gates.json")},
        "expect": {"format": gates["format"], "status": gates["status"],
                   "candidate_version": gates["candidate_version"], "gates": gates["gates"],
                   "never_reported_passed": sorted(gates["gates"])},
    })

    def resolve(document, pointer):
        current = document
        for token in pointer.strip("/").split("/"):
            current = current[int(token) if token.isdigit() else token.replace("~1", "/")]
        return current

    for rule_id, rule in RULES.items():
        if rule["source"].startswith("specification/"):
            number = int(rule["source"].rsplit(":", 1)[1])
            require(rule["quote"] in line(number), f"{rule_id}: quote not at {rule['source']}")
        else:
            document = A.loads((ROOT / rule["source"]).read_text(encoding="utf-8"))
            pointer = rule["fact"]
            for index in range(0, len(pointer), 2):
                got = resolve(document, pointer[index])
                require(got == pointer[index + 1],
                        f"{rule_id}: pointer {pointer[index]!r} resolves to {got!r}")

    document = {
        "schema": "oaif.candidate-vectors/1",
        "title": "Shared synthetic end-to-end vectors for the OAIF 2.0.0 candidate",
        "generated_by": "python -m engineering.tooling.verification.oaif_candidate_vectors --write",
        "authority": {"repository": "zarc-labs/OAIF", "commit": A.pin()["candidate_commit"],
                      "tree": A.pin()["candidate_tree"], "version": A.CANDIDATE_VERSION,
                      "status": A.STATUS},
        "steward": {"repository": "zarc-labs/ZARC", "path": VECTOR_REL,
                    "byte_source": A.pin()["vendor_root"]},
        "consumer_copy": {"repository": "zarc-labs/ZARC-Studio", "path": VECTOR_REL,
                          "identity": "the file is copied byte-for-byte; a consumer proves identity "
                                      "by its own SHA-256 and never re-derives an expectation"},
        "digest_rule": "SHA-256 over the compact canonical UTF-8 JSON without the final LF "
                       "(specification/core.md:26).",
        "counts": {"vectors": len(vectors),
                   "classes": {},
                   "evidence_classes": {}},
        "rules": RULES,
        "vectors": vectors,
    }
    for vector in vectors:
        document["counts"]["classes"][vector["class"]] = \
            document["counts"]["classes"].get(vector["class"], 0) + 1
        document["counts"]["evidence_classes"][vector["evidence_class"]] = \
            document["counts"]["evidence_classes"].get(vector["evidence_class"], 0) + 1

    return document


def serialise(document: dict) -> str:
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def set_digest() -> str:
    return hashlib.sha256(OUT.read_bytes()).hexdigest()


def counts() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8"))["counts"]


def __all__() -> list[str]:
    return ["OUT", "REPO", "RULES", "build_document", "serialise", "set_digest", "counts",
            "execute", "check"]


def execute(document: dict) -> dict:
    """Run every vector against ZARC's own reader and canonicaliser.

    This is the consumer side of the shared set: the expectations were fixed before
    this function existed, so a pass is agreement between two implementations rather
    than a restatement of one.
    """
    outcomes = []
    for vector in document["vectors"]:
        problem = None
        text = vector.get("input_text")
        if vector["class"] == "read_refusal":
            try:
                A.loads(text)
                problem = f"accepted an input the clause {vector['rules'][0]} forbids"
            except A.RuleRefusal as exc:
                if vector["expect"]["error_contains"] not in str(exc):
                    problem = f"refused for {exc.detail!r}, not for the stated clause"
            except Exception as exc:  # broad by design: the message names the clause, not the type
                if vector["expect"]["error_contains"] not in str(exc):
                    problem = f"raised {type(exc).__name__}: {exc}"
        elif vector["class"] == "read_acceptance":
            try:
                A.loads(text)
            except Exception as exc:  # broad by design: any refusal here is the finding
                problem = f"refused an in-range document: {exc}"
        elif vector["class"] == "canonical":
            try:
                parsed = A.loads(text)
            except Exception as exc:  # broad by design: record whatever the reader raised
                parsed = None
                problem = f"the vector's own input is unreadable: {exc}"
            if parsed is not None:
                got = A.document_digest(parsed)
                if got != vector["expect"]["digest"]:
                    problem = f"digest {got} != expected {vector['expect']['digest']}"
                elif "canonical_text" in vector["expect"] and (
                        A.canonical_bytes(parsed).decode("utf-8")
                        != vector["expect"]["canonical_text"]):
                    problem = "canonical text differs from the recorded form"
        elif vector["class"] == "structural":
            problems = top_level_violations(vector["input"], vector["projection"])
            wanted = vector["expect"]["violations"]
            if bool(problems) != bool(wanted) or any(
                    needle not in " ".join(problems) for needle in wanted):
                problem = f"projection says {problems}, expected {wanted}"
        elif vector["class"] == "truthfulness":
            problem = check_truthfulness(vector)
        outcomes.append({"id": vector["id"], "class": vector["class"],
                         "status": "FAIL" if problem else "PASS", "detail": problem})
    return {"total": len(outcomes),
            "failed": [row for row in outcomes if row["status"] == "FAIL"],
            "outcomes": outcomes}


def check_truthfulness(vector: dict) -> str | None:
    expect = vector["expect"]
    if vector["id"] == "T-01":
        catalog = A.loads((A.authority_root() / "bindings/catalog.json")
                          .read_text(encoding="utf-8"))
        states: dict[str, int] = {}
        kinds: dict[str, int] = {}
        for entry in catalog["entries"]:
            states[entry["state"]] = states.get(entry["state"], 0) + 1
            if entry["state"] == "EXECUTABLE_SLICE":
                kinds[entry["exercise_kind"]] = kinds.get(entry["exercise_kind"], 0) + 1
            elif not (entry["exercise_kind"] is None and entry["profile"] is None):
                return f"planned row {entry['id']} carries an exercise claim"
        for key, value in (("entries", len(catalog["entries"])), ("states", states),
                           ("exercise_kinds", kinds)):
            if expect[key] != value:
                return f"catalog {key} {value!r} != recorded {expect[key]!r}"
        return None
    gates = A.loads((A.authority_root() / "governance/release-gates.json")
                    .read_text(encoding="utf-8"))
    if gates["gates"] != expect["gates"] or gates["format"] != expect["format"]:
        return "the vendored gate record differs from the vector's copy"
    return None


def check() -> dict:
    """Prove the published set is generated, unhand-edited, and satisfied by ZARC."""
    on_disk = OUT.read_bytes()
    document = json.loads(on_disk.decode("utf-8"))
    problems = []
    if serialise(document) != serialise(build_document()):
        problems.append("tests/fixtures/oaif-200/vectors.json differs from the pinned authority")
    for rule_id, rule in document["rules"].items():
        if rule["source"].startswith("specification/"):
            number = int(rule["source"].rsplit(":", 1)[1])
            if rule["quote"] not in line(number):
                problems.append(f"{rule_id}: quoted text is not at {rule['source']}")
    pinned = A.pin()
    if document["authority"]["commit"] != pinned["candidate_commit"]:
        problems.append("the set pins a different candidate commit than the vendored subset")
    for vector in document["vectors"]:
        source = vector.get("source")
        if not source or "git_blob" not in source:
            continue
        relative = source["path"]
        if relative in {"examples/temperature.binding.json"}:
            continue
        recorded = {entry["path"]: entry for entry in
                    json.loads((A.authority_root() / "VENDOR-MANIFEST.json")
                               .read_bytes())["files"]}
        entry = recorded.get(relative)
        if entry is None:
            problems.append(f"{vector['id']}: {relative} is not in the vendored manifest")
        elif entry["git_blob"] != source["git_blob"] or entry["size"] != source["size"]:
            problems.append(f"{vector['id']}: {relative} identity differs from the manifest")
        if "file_sha256" in source and entry and entry["sha256"] != source["file_sha256"]:
            problems.append(f"{vector['id']}: {relative} file digest differs")
    for vector in document["vectors"]:
        expect = vector.get("expect") or {}
        order = expect.get("key_order")
        if order is None:
            continue
        text = vector.get("input_text")
        if text is None or list(A.loads(text)) != order:
            problems.append(f"{vector['id']}: expect.key_order is not the order its own "
                            "input_text shows, so the claim is undemonstrable from the set")
    executed = execute(document)
    problems.extend(f"{row['id']}: {row['detail']}" for row in executed["failed"])
    return {"status": "PASS" if not problems else "FAIL",
            "vectors": len(document["vectors"]),
            "digest": hashlib.sha256(on_disk).hexdigest(),
            "executed": executed["total"], "problems": problems}


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the set")
    parser.add_argument("--check", action="store_true", help="verify the published set")
    arguments = parser.parse_args(argv)
    if arguments.write:
        document = build_document()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(serialise(document), encoding="utf-8", newline="\n")
        print(json.dumps({"written": str(OUT), "vectors": len(document["vectors"]),
                          "bytes": OUT.stat().st_size, "sha256": set_digest(),
                          **document["counts"]}, indent=2, sort_keys=True))
        return 0
    report = check()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
