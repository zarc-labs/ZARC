"""Candidate organization-level committee ballot evaluation (ZARC-STD-002)."""
# SPDX-License-Identifier: Apache-2.0
from collections import defaultdict
from dataclasses import dataclass
import re


def _identifier(value):
    return type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", value) is not None


@dataclass(frozen=True)
class Seat:
    seat_id: str
    organization: str
    voting_group: str
    affiliations: tuple
    recused: bool

    def __post_init__(self):
        if not all(_identifier(x) for x in (self.seat_id, self.organization, self.voting_group)):
            raise ValueError("invalid seat identity")
        if (type(self.affiliations) is not tuple or not self.affiliations
                or not all(_identifier(x) for x in self.affiliations)
                or len(set(self.affiliations)) != len(self.affiliations)
                or self.organization not in self.affiliations
                or type(self.recused) is not bool):
            raise ValueError("incomplete affiliation or recusal disclosure")


def evaluate_ballot(seats, ballots):
    """Evaluate the proposed anti-capture rule; never authorize a real decision.

    Input affiliations and common-control groups must be externally validated.
    Any disclosed shared affiliation must be represented by one voting group.
    A recusal excludes the entire group for this ballot. A group's submitted
    ballots must agree; conflicting ballots are held, not counted. Seats that
    submitted nothing are disclosed in 'non_voting_seats' and 'non_voting_groups'
    instead of being dropped, and an eligible group with no ballot at all holds.
    """
    if type(seats) not in (tuple, list) or not seats or not all(type(s) is Seat for s in seats):
        raise ValueError("invalid roster")
    if type(ballots) is not dict:
        raise ValueError("invalid ballot mapping")
    roster = {}
    affiliation_groups = {}
    groups = defaultdict(list)
    for seat in seats:
        if seat.seat_id in roster:
            raise ValueError("duplicate seat")
        roster[seat.seat_id] = seat
        groups[seat.voting_group].append(seat)
        for affiliation in seat.affiliations:
            if affiliation_groups.setdefault(affiliation, seat.voting_group) != seat.voting_group:
                raise ValueError("shared affiliation split across voting groups")
    if any(type(k) is not str or k not in roster or type(v) is not str
           or v not in ("YES", "NO", "ABSTAIN") for k, v in ballots.items()):
        raise ValueError("unknown seat or invalid vote")
    eligible = []
    excluded = []
    conflicts = []
    silent = []
    votes = {}
    for group, members in sorted(groups.items()):
        submitted = {ballots[s.seat_id] for s in members if s.seat_id in ballots}
        if any(s.recused for s in members):
            if submitted:
                raise ValueError("ballot submitted by recused voting group")
            excluded.append(group)
            continue
        eligible.append(group)
        if not submitted:
            silent.append(group)
        if len(submitted) > 1:
            conflicts.append(group)
        elif submitted:
            votes[group] = submitted.pop()
    # Candidate policy: three independent groups minimum, strict majority of
    # eligible groups for quorum and approval, at least two affirmative groups.
    minimum = max(3, len(eligible) // 2 + 1)
    approval_threshold = max(2, len(eligible) // 2 + 1)
    yes = sum(v == "YES" for v in votes.values())
    # Seats in an eligible group that submitted nothing are disclosed, not dropped:
    # one submitted ballot stands in for the whole group only when the record says so.
    non_voting_seats = sorted(s.seat_id for s in seats
                              if s.seat_id not in ballots and s.voting_group in eligible
                              and not s.recused)
    non_voting_groups = sorted({roster[seat_id].voting_group for seat_id in non_voting_seats})
    reasons = []
    if len(eligible) < 3:
        reasons.append("INSUFFICIENT_INDEPENDENT_GROUPS")
    if len(votes) < minimum:
        reasons.append("QUORUM_NOT_MET")
    if conflicts:
        reasons.append("CONFLICTING_GROUP_BALLOTS")
    if silent:
        reasons.append("ELIGIBLE_GROUP_WITHOUT_BALLOT")
    if yes < approval_threshold:
        reasons.append("APPROVAL_THRESHOLD_NOT_MET")
    return {
        "requirement_id": "ZARC-STD-002",
        "policy": "candidate-organization-majority/1",
        "eligible_groups": eligible,
        "recused_groups": excluded,
        "conflicting_groups": conflicts,
        "non_voting_seats": non_voting_seats,
        "non_voting_groups": non_voting_groups,
        "groups_without_ballot": silent,
        "seats_total": len(seats),
        "seats_submitted": len(ballots),
        "group_votes": votes,
        "quorum_required": minimum,
        "affirmative_required": approval_threshold,
        "affirmative_count": yes,
        "result": "RULE_SATISFIED" if not reasons else "HOLD",
        "reasons": reasons,
        "authorization_verified": False,
        "acceptance": "NOT RUN",
    }
