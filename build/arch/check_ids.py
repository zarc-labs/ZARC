import csv, re, sys, pathlib

root = pathlib.Path(__file__).resolve().parents[2]
reqs = {}
with open(root / "docs/requirements/5.0.0/requirements.csv", newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        reqs[row["ID"].strip()] = row
clauses = set()
cl_path = root / "docs/requirements/5.0.0/clauses.csv"
if cl_path.exists():
    with open(cl_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            clauses.add(row[list(row.keys())[0]].strip())

arch = root / "docs/architecture/5.0.0"
pat = re.compile(r"ZARC-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3}")
bad = {}
files = list(arch.rglob("*.md"))
for fp in files:
    text = fp.read_text(encoding="utf-8")
    for m in set(pat.findall(text)):
        if m not in reqs:
            bad.setdefault(fp.relative_to(root).as_posix(), set()).add(m)
for f, ids in sorted(bad.items()):
    print(f)
    for i in sorted(ids):
        print("   ", i)
print("files scanned:", len(files), "unknown ids:", sum(len(v) for v in bad.values()))
