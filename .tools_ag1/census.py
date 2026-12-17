#!/usr/bin/env python
"""Read-only census helper for candidate-implementation-links.json."""
import json
import sys

P = "docs/design/engineering-services/candidate-implementation-links.json"


def load(path=P):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "census"
    d = load()
    links = d["links"]
    if mode == "census":
        zt = [l for l in links if not l.get("test_paths")]
        zw = [l for l in links if not l.get("workflow")]
        print("schema:", d.get("schema"))
        print("scope:", json.dumps(d.get("scope"), indent=1)[:2000])
        print("total links:", len(links))
        print("zero-test:", len(zt))
        print("zero-workflow:", len(zw))
        keys = set()
        for l in links:
            keys |= set(l)
        print("keys:", sorted(keys))
        print("ZERO_TEST:", " ".join(l["requirement_id"] for l in zt))
        print()
        print("ZERO_WF:", " ".join(l["requirement_id"] for l in zw))
    elif mode == "show":
        want = set(sys.argv[2:])
        for l in links:
            if l["requirement_id"] in want:
                print(json.dumps(l, indent=1))
    elif mode == "raw":
        for l in links:
            if l["requirement_id"] == sys.argv[2]:
                sys.stdout.write(json.dumps(l, indent=1, sort_keys=True))


main()
