# OAIF contract-only scope

OAIF owns the portable interface contract. It does not own a realization.

## OAIF responsibilities

- normative grammar and semantic clauses;
- contract identity, types, units and constraints;
- interaction, lifecycle, composition and evolution rules;
- declarative bindings with exact scope and limitations;
- portable conformance vectors and expected results;
- provenance, governance, release and evidence records;
- portable expected results.

## External realization responsibilities

- runtime engines and middleware;
- production SDKs and code generation;
- drivers, hardware, buses and deployment;
- performance, safety and product qualification;
- independent implementation and peer interoperability campaigns;
- ZARC and ZARC-Studio integration.

## Current-tree rule

The OAIF working tree must contain only current contract material, portable cases, documentation and governance. Experimental work, native peers, implementation-specific tests, research drafts and superseded collection material are relocated to the OAIF-verification archive and are not release inputs.

## Claims

OAIF may claim that a declaration conforms to the checked contract language. It must not infer external interoperability, native support or qualification from a local schema pass or reference validator run.
