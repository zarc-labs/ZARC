# SPDX-License-Identifier: Apache-2.0
"""Conservative selected transport freshness contract; not clock synchronization."""
from dataclasses import dataclass
import re
from ._utilities import require_bounded_integer

MAX_NS = (1 << 63) - 1
PPM = 1000000


def integer(v, low=0, high=MAX_NS):
    return require_bounded_integer(v, low, high, 'clock field outside allocated bounds')


def name(v):
    if type(v) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',v) is None:
        raise ValueError('clock identity required')
    return v


@dataclass(frozen=True)
class Clock:
    id: str
    boot: int

    def __post_init__(self):
        name(self.id)
        integer(self.boot,1)


@dataclass(frozen=True)
class Correlation:
    producer: Clock
    receiver: Clock
    epoch: int
    producer_anchor_ns: int
    receiver_anchor_ns: int
    uncertainty_ns: int
    drift_ppm: int
    valid_until_receiver_ns: int

    def __post_init__(self):
        if type(self.producer) is not Clock or type(self.receiver) is not Clock:
            raise ValueError('allocated clock identities required')
        integer(self.epoch,1)
        integer(self.producer_anchor_ns)
        integer(self.receiver_anchor_ns)
        integer(self.uncertainty_ns)
        integer(self.drift_ppm,0,PPM)
        integer(self.valid_until_receiver_ns,self.receiver_anchor_ns)


@dataclass(frozen=True)
class Observation:
    producer: Clock
    sync_epoch: int
    timestamp_ns: int
    quality: str

    def __post_init__(self):
        if type(self.producer) is not Clock:
            raise ValueError('producer clock required')
        integer(self.sync_epoch,1)
        integer(self.timestamp_ns)
        if self.quality not in ('VALID','UNAVAILABLE','INVALID'):
            raise ValueError('unknown source quality')


@dataclass(frozen=True)
class Freshness:
    state: str
    age_lower_ns: int | None
    age_upper_ns: int | None
    uncertainty_ns: int | None
    reason: str


def assess(observation, receiver, receive_ns, correlation, *, max_age_ns, max_uncertainty_ns):
    """Project producer timestamp through a trusted, explicitly bounded correlation.

    drift_ppm bounds relative clock-rate error; anchor uncertainty covers correlation
    and timestamp uncertainty allocated by the caller. No synchronized clock is
    inferred from similar ticks, boot counters or network availability.
    """
    if type(observation) is not Observation or type(receiver) is not Clock:
        raise ValueError('clocked observation required')
    integer(receive_ns)
    integer(max_age_ns,1)
    integer(max_uncertainty_ns)
    def unavailable(reason):
        return Freshness('UNAVAILABLE',None,None,None,reason)
    if observation.quality != 'VALID':
        return unavailable('SOURCE_' + observation.quality)
    if correlation is None:
        return unavailable('NO_CORRELATION')
    if type(correlation) is not Correlation:
        raise ValueError('invalid correlation')
    c=correlation
    if (observation.producer != c.producer or receiver != c.receiver
            or observation.sync_epoch != c.epoch):
        return unavailable('CLOCK_OR_EPOCH_MISMATCH')
    if not c.receiver_anchor_ns <= receive_ns <= c.valid_until_receiver_ns:
        return unavailable('CORRELATION_EXPIRED_OR_NOT_ESTABLISHED')
    if observation.timestamp_ns < c.producer_anchor_ns:
        return unavailable('SAMPLE_PREDATES_CORRELATION')
    delta=observation.timestamp_ns-c.producer_anchor_ns
    projected=c.receiver_anchor_ns+delta
    error=c.uncertainty_ns+(delta*c.drift_ppm+PPM-1)//PPM
    if projected > MAX_NS or error > MAX_NS:
        return unavailable('ARITHMETIC_RANGE')
    age=receive_ns-projected
    low,high=age-error,age+error
    if high<0:
        return Freshness('INVALID',None,None,error,'FUTURE_SAMPLE')
    if high>MAX_NS or error>max_uncertainty_ns:
        return unavailable('UNCERTAINTY_BOUND')
    low=max(0,low)
    if low>max_age_ns:
        return Freshness('STALE',low,high,error,'AGE_EXCEEDED')
    if high>max_age_ns:
        return Freshness('UNAVAILABLE',low,high,error,'AGE_INCONCLUSIVE')
    return Freshness('VALID',low,high,error,'WITHIN_ALLOCATED_BOUND')
