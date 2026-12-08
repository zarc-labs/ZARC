# ENG-020 scoped component outcomes

Candidate design for CMP-027 / INT-022 (ADR-0019). Acceptance remains NOT RUN.

The controlled ZARC-ENG-020 requirement separates third-party component
conformance outcomes from project endorsement and product qualification.
The candidate projection in src/engineering/services/component_outcomes.py
accepts a pinned inventory of exact component versions, artifact fingerprints,
profile editions, scope identifiers, fixture versions and explicit limitation
identifiers. The four reported outcome classes are ADMITTED, FAILED, WITHDRAWN
and UNREVIEWED. Reviewed outcomes require an evidence fingerprint;
UNREVIEWED has no verdict fingerprint. Duplicate scope identities and
unsupported fields are refused.

The canonical output is deterministic and records the input fingerprint.
Every outcome explicitly marks project endorsement, commercial endorsement,
product qualification and certification NOT ASSERTED. Evidence verification
is NOT PERFORMED; a supplied outcome is never a new admission decision.
The output grants neither admission nor publication authority.

The tests cover all four outcome classes, version separation, missing scope,
duplicate identity, malformed evidence and unsupported claim fields. Run:

    python -m unittest tests.engineering_services.test_component_outcomes -v

Remaining: bind outcome evidence to a verified independent conformance
execution, admit the limitation vocabulary and profile catalogue, reconcile
withdrawal history and accountable reviewer decisions, integrate approved
public ecosystem publication, and obtain independent review. This candidate
must not be presented as a certification or approved public register.
