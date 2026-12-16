# SPDX-License-Identifier: Apache-2.0
"""Selected service transition admission and observed completion contract."""
from dataclasses import dataclass
import re

MAX_TICK = (1 << 63) - 1
MAX_TRANSITIONS = 128


def name(v):
    if type(v) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',v) is None:
        raise ValueError('allocated identity required')
    return v


@dataclass(frozen=True)
class Transition:
    source: str
    target: str
    owner: str
    prerequisites: tuple[str,...]
    deadline_ticks: int
    failure_state: str

    def __post_init__(self):
        for v in (self.source,self.target,self.owner,self.failure_state):
            name(v)
        if self.source == self.target or self.failure_state == self.target:
            raise ValueError('ambiguous transition')
        if (type(self.prerequisites) is not tuple or len(self.prerequisites)>64
                or len(set(self.prerequisites))!=len(self.prerequisites)):
            raise ValueError('bounded unique prerequisites required')
        for p in self.prerequisites:
            name(p)
        if type(self.deadline_ticks) is not int or not 1<=self.deadline_ticks<=MAX_TICK:
            raise ValueError('positive finite transition deadline required')


class Lifecycle:
    """Single serialized logical owner. Completion must be independently observed."""
    def __init__(self, states, transitions, initial):
        if type(states) is not tuple or not 1<=len(states)<=64 or len(set(states))!=len(states):
            raise ValueError('bounded state inventory')
        for state in states:
            name(state)
        if initial not in states or type(transitions) is not tuple or not 1<=len(transitions)<=MAX_TRANSITIONS:
            raise ValueError('invalid initial state or transition inventory')
        self._rules={}
        for rule in transitions:
            if type(rule) is not Transition or not {rule.source,rule.target,rule.failure_state}<=set(states):
                raise ValueError('unallocated transition state')
            key=rule.source,rule.target
            if key in self._rules:
                raise ValueError('duplicate transition')
            self._rules[key]=rule
        self.state=initial
        self.tick=0
        self._sequence=0
        self._pending=None
        self.reason=None

    def advance(self,tick,*,trusted):
        if trusted is not True or type(tick) is not int or not self.tick<=tick<=MAX_TICK:
            raise ValueError('trusted monotonic tick required')
        self.tick=tick
        if self._pending and tick>=self._pending[2]:
            rule,_,_=self._pending
            self.state,self.reason=rule.failure_state,'TIMEOUT'
            self._pending=None

    def begin(self,target,*,principal,facts):
        name(target)
        name(principal)
        if self._pending is not None:
            return 'BUSY',None
        rule=self._rules.get((self.state,target))
        if rule is None:
            return 'INVALID_TRANSITION',None
        if principal!=rule.owner:
            return 'DENIED',None
        if type(facts) is not dict or set(facts)!=set(rule.prerequisites) or any(v is not True for v in facts.values()):
            return 'PRECONDITION',None
        if self._sequence==MAX_TICK or self.tick>MAX_TICK-rule.deadline_ticks:
            return 'EXHAUSTED',None
        self._sequence+=1
        self._pending=(rule,self._sequence,self.tick+rule.deadline_ticks)
        self.reason=None
        return 'ADMITTED',self._sequence

    def observe(self,ticket,outcome,tick,*,trusted):
        if trusted is not True or type(ticket) is not int or outcome not in ('COMPLETED','FAILED'):
            raise ValueError('trusted transition outcome required')
        self.advance(tick,trusted=trusted)
        if self._pending is None or ticket!=self._pending[1]:
            return 'STALE'
        rule,_,_=self._pending
        self.state=rule.target if outcome=='COMPLETED' else rule.failure_state
        self.reason=outcome
        self._pending=None
        return 'OK'

    def snapshot(self):
        return dict(state=self.state,tick=self.tick,reason=self.reason,
                    pending=None if self._pending is None else dict(
                        target=self._pending[0].target,ticket=self._pending[1],deadline=self._pending[2]))
