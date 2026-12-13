# Candidate dependency-change and evidence policy

The new shadow selection function compares explicit semantic identity pins over
eight dependency classes: requirement, interface, configuration, implementation,
toolchain, resource, timing and authority. It is not a new source authority or
a substitute for the H0 workspace validator. An actual adapter must compute
each pin from reviewed typed source data, capture the complete dependency graph,
and bind it to a particular check/configuration. Unknown, missing and changed
inputs cannot authorize retention. An unchanged candidate is only an eligibility
classification, never a permission or a recipient acceptance. All checks
remain in required_execution; mandatory execution cannot be reduced.

The reference fixture lists eight independently written-from-the-function
expected cases but is authored within this project; it is not an approved or
independently validated reference set. The test executes classification for
each case and compares missed affected and unnecessary rechecks. Separate tests
cover unknown, missing, wrong configuration and nonpassing prior observations.
No source result is modified. No synthetic result is native timing, resource,
or safety evidence. Authority approval and full source/engine integration remain
required before a real regression-selection decision.

```sh
python -m unittest tests.local_exchange.test_evidence_validity -v
```

H0 change-impact also now aggregates shared evidence across every referencing
verification rather than accepting the first encountered status. Missing
dependency/verification links remain unresolved; nonpassing source observations
are held. The original H0 oracle and controlled baseline stay unchanged.
Candidate relationships: ZARC-ENG-007, ZARC-ENG-008, ZARC-VER-021,
ZARC-VER-021.1. Product acceptance NOT RUN, C0.

## Explicit evidence scope (ZARC-ENG-005)

`assess_scoped_dependency_change` builds on the existing dependency analysis.
Each check declares an owner, a source scope and a requested scope. The source
binds the existing evidence digest. Both scopes declare exact configuration,
workload digest, method ID/version, assumptions, validity boundaries and
invalidation triggers covering the check dependency inventory. Missing,
unbound or incompatible fields produce field-specific issues with the declared
owner (or UNASSIGNED), hold reuse and require rechecking. Exact equality is
only candidate compatibility, not authenticated evidence or approval. The
legacy dependency classification remains non-authorizing. Actual workload bytes,
validity semantics, dependency completeness and independent review remain open.

```sh
python -m unittest tests.local_exchange.test_scoped_evidence_validity -v
```
