"""Apply W-B selector pairs to the candidate-implementation link register.

For each {requirement_id, file, classes?, add_source_paths?} entry: derive the selector
names by AST from the test file (never from prose), prove they pass the repository's OWN
validator (generate_implementation_register.validated_unit_test_ids), then append them to
that row's unit_test_ids plus the carrier file to its test_paths.

Provable containment, all checked before a single byte is written:
  * the document round-trips byte-identically under the dumps settings used to write it;
  * row count is unchanged;
  * exactly the named rows differ, and only in test_paths / unit_test_ids / source_paths;
  * every pre-existing value in an untouched row is unchanged.

Usage: C:/Python314/python.exe apply-selectors.py <config.json> [--dry-run]
"""
import ast
import json
import pathlib
import sys

sys.path.insert(0, ".")
sys.path.insert(0, "src")

REG = pathlib.Path("docs/design/engineering-services/candidate-implementation-links.json")
DUMPS = dict(indent=2, ensure_ascii=False)
EDITABLE = {"test_paths", "unit_test_ids", "source_paths"}


def selectors_for(path, classes):
    src = pathlib.Path(path).read_text(encoding="utf-8-sig")
    tree = ast.parse(src, filename=str(path))
    module = str(path).replace("\\", "/")[:-3].split("tests/", 1)[1].replace("/", ".")
    out = []
    for cls in tree.body:
        if isinstance(cls, ast.ClassDef) and (not classes or cls.name in classes):
            for fn in cls.body:
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test_"):
                    out.append(f"tests.{module}.{cls.name}.{fn.name}")
    if not out:
        raise SystemExit(f"no selectors derived for {path} classes={classes}")
    return out, src


def main():
    cfg = json.load(open(sys.argv[1], encoding="utf-8"))
    dry = "--dry-run" in sys.argv
    raw_bytes = REG.read_bytes()
    crlf = b"\r\n" in raw_bytes
    raw = raw_bytes.decode("utf-8").replace("\r\n", "\n")
    doc = json.loads(raw)
    if json.dumps(doc, **DUMPS) + "\n" != raw:
        raise SystemExit("register does not round-trip byte-identically; refusing a rewrite")
    from engineering.pipeline.generate_implementation_register import validated_unit_test_ids

    rows = {r["requirement_id"]: r for r in doc["links"]}
    before = {r["requirement_id"]: json.dumps(r, sort_keys=True) for r in doc["links"]}
    touched, report = set(), []

    for item in cfg:
        rid, carrier = item["requirement_id"], item["file"]
        row = rows.get(rid)
        if row is None:
            raise SystemExit(f"no such row: {rid}")
        sels, src = selectors_for(carrier, item.get("classes") or [])
        if rid not in src:
            raise SystemExit(f"{carrier} never cites {rid}; the link would be unprovable")
        row.setdefault("test_paths", [])
        if carrier not in row["test_paths"]:
            row["test_paths"] = row["test_paths"] + [carrier]
        for extra in item.get("add_source_paths") or []:
            if not pathlib.Path(extra).is_file():
                raise SystemExit(f"{rid}: source path {extra} does not exist")
            if extra not in row.setdefault("source_paths", []):
                row["source_paths"] = row["source_paths"] + [extra]
        row["unit_test_ids"] = sorted(set(row.get("unit_test_ids") or []) | set(sels))
        validated_unit_test_ids(pathlib.Path("."), row)
        touched.add(rid)
        report.append((rid, len(sels), len(item.get("add_source_paths") or [])))
        print(f"{rid}: +{len(sels)} selectors (+{len([carrier])} test_path, "
              f"+{len(item.get('add_source_paths') or [])} source_path)")

    after = {r["requirement_id"]: json.dumps(r, sort_keys=True) for r in doc["links"]}
    assert len(before) == len(after), "row count changed"
    for rid in before:
        if rid in touched:
            b, a = json.loads(before[rid]), json.loads(after[rid])
            for key in set(b) | set(a):
                if key not in EDITABLE and json.dumps(b.get(key), sort_keys=True) != json.dumps(a.get(key), sort_keys=True):
                    raise SystemExit(f"{rid}: non-selector field {key!r} changed; refusing")
        elif before[rid] != after[rid]:
            raise SystemExit(f"untouched row {rid} changed; refusing")
    if dry:
        print("DRY RUN - nothing written")
        return
    text = json.dumps(doc, **DUMPS) + "\n"
    if crlf:
        text = text.replace("\n", "\r\n")
    REG.write_bytes(text.encode("utf-8"))
    print(f"written: {len(report)} rows of {len(after)}; bytes {len(raw_bytes)} -> {REG.stat().st_size}"
          f" (newline style {'CRLF' if crlf else 'LF'} preserved)")


if __name__ == "__main__":
    main()
