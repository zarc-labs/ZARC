# SPDX-License-Identifier: Apache-2.0
"""Conservative end-to-end chain budget reconciliation for software traces."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import re

MAX_NS=(1<<63)-1
MAX_STAGES=64
KINDS=('execution','communication','service')


def number(v,low=0,high=MAX_NS):
    if type(v) is not int or not low<=v<=high:
        raise ValueError('invalid time allocation')
    return v


def name(v):
    if type(v) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',v) is None:
        raise ValueError('identity required')
    return v


@dataclass(frozen=True)
class Stage:
    id:str
    kind:str
    response_ns:int
    freshness_ns:int

    def __post_init__(self):
        name(self.id)
        if self.kind not in KINDS:
            raise ValueError('unknown stage kind')
        number(self.response_ns,1)
        number(self.freshness_ns,1)


@dataclass(frozen=True)
class Point:
    clock:str
    epoch:int
    ns:int
    uncertainty_ns:int

    def __post_init__(self):
        name(self.clock)
        number(self.epoch,1)
        number(self.ns)
        number(self.uncertainty_ns)
        if self.ns+self.uncertainty_ns>MAX_NS:
            raise ValueError('time interval outside range')


@dataclass(frozen=True)
class Span:
    stage:str
    correlation:str
    start:Point
    end:Point
    quality:str

    def __post_init__(self):
        name(self.stage)
        name(self.correlation)
        if type(self.start) is not Point or type(self.end) is not Point:
            raise ValueError('explicit time intervals required')
        if self.quality not in ('VALID','UNAVAILABLE','INVALID'):
            raise ValueError('quality required')


def duration(a,b):
    """Interval bounds for a same-clock pair, or a refusal.

    Returns ``(low,high)`` nanosecond bounds, the string ``'INVALID'`` when the
    intervals cannot overlap, or ``None`` when no verdict is derivable, either
    because the pair crosses clocks or because the bounded interval exceeds the
    representable range. ``verdict`` interprets all three shapes.
    """
    if (a.clock,a.epoch)!=(b.clock,b.epoch):
        return None
    nominal=b.ns-a.ns
    uncertainty=a.uncertainty_ns+b.uncertainty_ns
    if nominal+uncertainty<0:
        return 'INVALID'
    if nominal+uncertainty>MAX_NS:
        return None
    return max(0,nominal-uncertainty),nominal+uncertainty


def causal_order(a,b):
    """Prove nondecreasing order using the full timestamp uncertainty.

    A pair that cannot be ordered within its uncertainty is ``'UNAVAILABLE'``
    rather than a violation: only a proven inversion is ``'INVALID'``.
    """
    if (a.clock,a.epoch)!=(b.clock,b.epoch):
        return 'UNAVAILABLE'
    low=b.ns-b.uncertainty_ns-a.ns-a.uncertainty_ns
    high=b.ns+b.uncertainty_ns-a.ns+a.uncertainty_ns
    if high<0:
        return 'INVALID'
    return 'WITHIN_BUDGET' if low>=0 else 'UNAVAILABLE'


def verdict(bounds,budget):
    if bounds is None:
        return 'UNAVAILABLE'
    if bounds=='INVALID':
        return 'INVALID'
    low,high=bounds
    if low>budget:
        return 'EXCEEDED'
    return 'WITHIN_BUDGET' if high<=budget else 'UNAVAILABLE'


class Chain:
    def __init__(self,id,revision,stages,*,response_ns,freshness_ns):
        name(id)
        name(revision)
        number(response_ns,1)
        number(freshness_ns,1)
        if (type(stages) is not tuple or not 1<=len(stages)<=MAX_STAGES
                or any(type(s) is not Stage for s in stages)
                or len({s.id for s in stages})!=len(stages)):
            raise ValueError('invalid stage inventory')
        if sum(s.response_ns for s in stages)>response_ns or any(s.freshness_ns>freshness_ns for s in stages):
            raise ValueError('incompatible end-to-end allocation')
        self._stages=stages
        self._response=response_ns
        self._freshness=freshness_ns
        self._plan=dict(id=id,revision=revision,response_ns=response_ns,freshness_ns=freshness_ns,
                        stages=[asdict(s) for s in stages])
        self.plan_sha256=sha256(json.dumps(self._plan,sort_keys=True,separators=(',',':')).encode()).hexdigest()

    def evaluate(self,correlation,source,spans):
        name(correlation)
        if type(source) is not Point or type(spans) is not tuple or len(spans)>MAX_STAGES:
            raise ValueError('bounded trace required')
        by_id={}
        for span in spans:
            if type(span) is not Span or span.stage in by_id or span.correlation!=correlation:
                raise ValueError('ambiguous trace correlation')
            by_id[span.stage]=span
        if not set(by_id)<={s.id for s in self._stages}:
            raise ValueError('unknown stage')
        rows=[]
        previous=None
        first=None
        for stage in self._stages:
            span=by_id.get(stage.id)
            if span is None or span.quality!='VALID':
                rows.append(dict(stage=stage.id,status='INVALID' if span is not None and span.quality=='INVALID' else 'UNAVAILABLE'))
                # A gap breaks the predecessor chain. The next observed stage is
                # ordered against the source rather than against a span that
                # was never established.
                previous=None
                continue
            response=duration(span.start,span.end)
            freshness=duration(source,span.end)
            ordering=causal_order(previous,span.start) if previous is not None else causal_order(source,span.start)
            source_order=causal_order(source,span.start)
            internal_order=causal_order(span.start,span.end)
            first=span.start if first is None else first
            previous=span.end
            states=(verdict(response,stage.response_ns),verdict(freshness,stage.freshness_ns),
                    ordering,source_order,internal_order)
            status=next((v for v in ('INVALID','EXCEEDED','UNAVAILABLE') if v in states),'WITHIN_BUDGET')
            rows.append(dict(stage=stage.id,response_bounds_ns=response,freshness_bounds_ns=freshness,
                             predecessor_order=ordering,source_order=source_order,
                             internal_order=internal_order,status=status))
        complete=len(by_id)==len(self._stages) and all(s.quality=='VALID' for s in by_id.values())
        response=duration(first,previous) if complete and first is not None and previous is not None else None
        freshness=duration(source,previous) if complete and previous is not None else None
        states=[r['status'] for r in rows]+[verdict(response,self._response),verdict(freshness,self._freshness)]
        status=next((v for v in ('INVALID','EXCEEDED','UNAVAILABLE') if v in states),'WITHIN_BUDGET')
        return dict(plan_sha256=self.plan_sha256,correlation=correlation,stages=rows,
                    response_bounds_ns=response,freshness_bounds_ns=freshness,status=status,
                    scope='SOFTWARE_TRACE',acceptance='NOT RUN')
