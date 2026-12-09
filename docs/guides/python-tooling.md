# Python tooling layout

The repository is a source-checkout engineering framework. The Python product
modules in `src/engineering/` and portal modules in `src/website/` retain
their existing public interfaces; native runtime, simulation fixtures, and
regression tests remain in their existing trees.

## Canonical locations

| Domain | Location |
| --- | --- |
| requirements | `src/engineering/tooling/requirements/` |
| architecture | `src/engineering/tooling/architecture/` |
| verification | `src/engineering/tooling/verification/` |
| dependencies | `src/engineering/tooling/dependencies/` |
| evidence | `src/engineering/tooling/evidence/` |
| governance | `src/engineering/tooling/governance/` |
| pipeline | `src/engineering/tooling/pipeline/` |
| studio | `src/engineering/tooling/studio/` |
| publication | `src/engineering/tooling/publication/` |
| simulation | `src/engineering/tooling/simulation/` |
| Existing pipeline | `src/engineering/pipeline/` |

The explicit catalog in `src/engineering/tooling/catalog.py` maps every
legacy Python tool to its canonical module and distinguishes executable
commands from libraries. There is one implementation per tool. The old
`tools/*.py` paths are compatibility entry points, not duplicate business
logic. Preserve them until all documented callers, test imports and
revision-bound trace references are migrated. Historical review identities
are never re-pinned merely because a file was moved.

## Developer interface

From the checkout root, set `PYTHONPATH` to include `src` and the root
(see README). Run:

```sh
python -m engineering --help
python -m engineering list
python -m engineering requirements verify
python -m engineering architecture trace --check
python -m engineering dependencies audit --help
python -m engineering publication build --output build/requirements-site
python -m engineering exchange --help
```

The optional `zarc` console entry point uses the same dispatcher in a
supported checkout environment. The dispatcher selects explicit registered
commands, preserves argument boundaries and subprocess exit codes, and does
not infer approval from a successful run. It is not a standalone wheel
distribution contract.

## Review and validation

This is a layout and entry-point migration, not a feature or acceptance
change. Existing product APIs, tests, simulation models, controlled
requirements, signatures, manifests and prior evidence are not rewritten.
The smoke workflow runs the compatibility and inventory tests on Python
changes. Full regression, native and Renode verification, and source-path
and evidence review remain mandatory before legacy entry points are removed.

No moved implementation or successful development test constitutes
independent qualification, physical validation or product acceptance.
