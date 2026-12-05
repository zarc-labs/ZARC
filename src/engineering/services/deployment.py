"""Pure candidate deployment/recovery state machine; no flashing or external device access."""
# SPDX-License-Identifier: MIT
from dataclasses import dataclass, replace
from .composition import is_bounded_integer

@dataclass(frozen=True)
class State:
    active_digest:str
    active_counter:int
    pending_digest:str|None=None
    pending_counter:int|None=None
    previous_digest:str|None=None
    previous_counter:int|None=None
    phase:str="READY"

def valid_digest(value):
    return isinstance(value,str) and len(value)==64 and all(c in "0123456789abcdef" for c in value)

def stage(state, digest, counter, *, signature_verified, compatible, maintenance_authorized):
    # Signature verification is an external provider precondition, not implemented here.
    if state.phase!="READY" or not all(x is True for x in (signature_verified,compatible,maintenance_authorized)):
        raise ValueError("update not admitted")
    if not valid_digest(digest) or not is_bounded_integer(counter) or counter<=state.active_counter:
        raise ValueError("invalid digest or rollback counter")
    return replace(state,pending_digest=digest,pending_counter=counter,phase="STAGED")

def activate(state, observed_digest):
    if state.phase!="STAGED" or observed_digest!=state.pending_digest:
        raise ValueError("activation identity mismatch")
    return replace(state,previous_digest=state.active_digest,previous_counter=state.active_counter,phase="HEALTH_PENDING")

def health(state, *, healthy, observed_digest, recovery_digest=None):
    if state.phase!="HEALTH_PENDING" or observed_digest!=state.pending_digest or type(healthy) is not bool:
        raise ValueError("health evidence not applicable")
    if healthy:
        return State(state.pending_digest,state.pending_counter)
    if recovery_digest!=state.previous_digest:
        return replace(state,phase="RECOVERY_BLOCKED")
    # Retain the prior accepted image and counter; the candidate was never accepted.
    return State(state.previous_digest,state.previous_counter)
