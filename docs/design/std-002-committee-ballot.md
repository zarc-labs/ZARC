# ZARC-STD-002 — candidate organization-level voting

Requirement and acceptance criteria: controlled requirements/5.0.0/requirements.csv, ZARC-STD-002.

The evaluator in `src/engineering/tooling/governance/committee_ballot.py` provides a deterministic hardware-independent implementation of a proposed anti-capture rule. Each seat declares its organization, voting group, affiliations and recusal. Shared disclosed affiliations cannot be split across groups. Multiple seats in one group yield at most one vote; conflicting votes hold the ballot. A recusal excludes the entire group and votes submitted by that group are refused.

Candidate quorum requires at least three eligible independent groups, with participation of at least three groups and a strict majority of all eligible groups. Approval requires a strict majority of all eligible groups and at least two distinct affirmative groups. Abstention counts toward quorum, not approval. These thresholds are an engineering proposal, not an approved charter.

Run from repository root:

```sh
python -m unittest discover -s tests -t . -p test_committee_ballot.py -v
```

The tests cover sponsor seat multiplication, shared affiliations, recusal, conflicting votes, quorum, abstention and malformed records. The output records counted and excluded groups and refusal reasons. No physical device is needed.

This tool does not verify identities, organizational independence, actual conflicts of interest or membership authority. The accountable committee must approve the rule and verify the roster and disclosures independently before using it. It cannot grant an authorized verdict; product acceptance remains NOT RUN. The controlled requirements and approval records are unchanged.
