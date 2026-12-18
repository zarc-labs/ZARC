# ZARC-VER-022 — candidate reviewer verdict reconciliation

The controlled requirement in docs/requirements/5.0.0/requirements.csv requires reviewer, organization, competence, conflict-of-interest declaration, date, evidence identity, scope and required independence.

`src/engineering/tooling/verification/acceptance_verdict.py` matches a supplied candidate verdict to a separately established gate policy and evidence fingerprint. It derives a candidate independence level from declared author identities and organizations, rejects mismatches, missing competence, unresolved conflicts, future dates and non-pass verdicts, and records the accountable reviewer and review date. Missing verdicts hold the gate input. Invalid metadata is refused.

The three independence levels in this proposal are SELF, SEPARATE_REVIEWER and EXTERNAL_ORGANIZATION. Real independence may require additional organizational or financial checks. The caller must establish the authoritative policy and author identities and verify the actual evidence, qualifications, declared conflicts, independence and decision signature. The evaluator does not authenticate any of those external facts, and a matching record never constitutes approval.

Run from repository root:

```sh
python -m unittest discover -s tests -t . -p test_acceptance_verdict.py -v
```

The synthetic regression exercises matching and missing verdicts, mismatched evidence and scope, self and same-organization reviews, declared conflicts, competence, review date and invalid inputs. No physical device is required. Independent recipient review and authorized gate acceptance remain NOT RUN.
