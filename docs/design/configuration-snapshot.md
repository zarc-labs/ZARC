# Controlled configuration snapshot

Candidate SUP.8 (#365) review aid. The architecture baseline's recorded commit identifies historical input, not automatically the current reviewed revision. The tool reads Git objects for an explicit full commit, compares the architecture and requirements trees with the recorded commit, and checks the declared requirements artifact hashes against the selected commit's actual regular blobs. It reports added, removed and changed paths, including mode changes, and holds undeclared requirements paths. A missing historical commit remains unavailable rather than being replaced by the current tree. The baseline file itself may differ from its historical input; such differences are reported separately and require review, not automatic rewriting. They do not alone cause a content hold.

From a repository with the relevant Git history:

```sh
python -m engineering.tooling.evidence.configuration_snapshot --revision ACTUAL_40_HEX_COMMIT --output configuration-snapshot.json
```

Exit 1 is a review hold, not a finding of illegitimate change. Exit 0 means the bounded content comparison matches, excluding the baseline metadata file itself; neither result verifies signatures, branch protection, authenticity, full architecture correctness or independent approval. The tool does not inspect working-tree changes and never edits the baseline or refs. Keep report and exact commit as review inputs; the coordinator must disposition differences, retain authorized immutable references, and obtain real approval before baseline publication. Use a new output path for each report. Scoped tests: `python -m unittest discover -s tests -t . -p test_configuration_snapshot.py`.
