# SPDX-License-Identifier: Apache-2.0
"""Versioned selected host adapter capability and failure declarations."""
from dataclasses import asdict, dataclass
from types import MappingProxyType

from .protocol_runtime import PROVIDERS, OPERATIONS
from .service_ipc import MAX_FRAME


@dataclass(frozen=True)
class Contract:
    id: str
    version: str
    ordering: str
    delivery: str
    max_logical_bytes: int
    backpressure: str
    failure_mapping: tuple[tuple[str,str],...]
    operations: tuple[str,...]
    scope: str = 'SELECTED_LOCAL_HOST_FIXTURE'


FAILURES=(
    ('unsupported_identity','REFUSED_BEFORE_OPEN'),
    ('oversize_request','REFUSED_BEFORE_SEND'),
    ('provider_refusal','REFUSED_SESSION_INVALIDATED'),
    ('timeout','UNKNOWN_SESSION_INVALIDATED_NO_RETRY'),
    ('response_identity_mismatch','UNKNOWN_SESSION_INVALIDATED_NO_RETRY'),
    ('invalid_response','UNKNOWN_SESSION_INVALIDATED_NO_RETRY'),
    ('reset','EXPLICIT_REHANDSHAKE_REQUIRED'),
)
# Ordering and delivery describe the selected ZARC synchronous exchange, not
# an unqualified guarantee of the underlying protocol or physical network.
DETAILS=MappingProxyType({
    'unix-stream':('FIFO_BYTES_PER_CONNECTION','ONE_REQUEST_RESPONSE_NO_RETRY','FINITE_LISTENER_AND_FRAME_LIMIT'),
    'grpc':('UNARY_CORRELATION','ONE_RPC_OUTCOME_OR_UNKNOWN','SINGLE_SERVER_CONCURRENT_RPC_AND_FRAME_LIMIT'),
    'mqtt':('TOKEN_CORRELATION','QOS1_MAY_DUPLICATE_PROVIDER_CACHE_NOT_DURABLE','FINITE_QOS1_ACK_AND_REPLY_WAIT'),
    'dds':('TOKEN_CORRELATION','RELIABLE_BOUNDED_HISTORY_NOT_EXACTLY_ONCE','KEEP_LAST_8_RESOURCE_LIMIT_8'),
    'ros2':('SERVICE_FUTURE_CORRELATION','ONE_RPC_OUTCOME_OR_UNKNOWN','SINGLE_EXECUTOR_FINITE_SERVICE_AND_REPLY_WAIT'),
    'zenoh':('QUERY_CORRELATION','REJECT_MULTIPLE_OR_MISSING_REPLIES','NONBLOCKING_PROVIDER_GUARD_AND_TIMEOUT'),
    'quic':('ORDERED_BYTES_PER_STREAM','ONE_STREAM_OUTCOME_OR_UNKNOWN','BOUNDED_STREAM_BYTES_AND_FOUR_TASKS'),
    'http':('ONE_RESPONSE_PER_REQUEST','ONE_REQUEST_RESPONSE_NO_RETRY','FINITE_SERVER_FRAME_AND_SOCKET_TIMEOUT'),
    'websocket':('ORDERED_MESSAGES_PER_CONNECTION','ONE_REQUEST_RESPONSE_NO_RETRY','FOUR_CONNECTIONS_QUEUE_ONE_FRAME_LIMIT'),
})


def contracts():
    if {key[0] for key in PROVIDERS} != set(DETAILS):
        raise ValueError('provider inventory lacks semantic declaration')
    return tuple(Contract(id,version,*DETAILS[id][:2],MAX_FRAME,DETAILS[id][2],
                          FAILURES,tuple(sorted(OPERATIONS)))
                 for id,version in sorted(PROVIDERS))


def publish():
    """Detached machine-readable declarations; no acceptance promotion."""
    return dict(schema='zarc.host-transport-contracts/1',contracts=[asdict(c) for c in contracts()],
                acceptance='NOT RUN')


def admit(id,version,operations,max_logical_bytes):
    if (type(id) is not str or type(version) is not str
            or type(operations) is not tuple or not operations
            or any(type(op) is not str for op in operations)
            or len(set(operations)) != len(operations)
            or type(max_logical_bytes) is not int or not 1<=max_logical_bytes<=MAX_FRAME):
        raise ValueError('invalid selected request')
    for c in contracts():
        if (id,version)==(c.id,c.version):
            if not set(operations)<=set(c.operations) or max_logical_bytes>c.max_logical_bytes:
                raise ValueError('selected contract not supported')
            return c
    raise ValueError('unsupported provider edition')


# Independent bounded vocabularies: a corrupted or edited declaration table
# fails conformance instead of redefining what is legal.
ORDERING_VOCABULARY=frozenset((
    'FIFO_BYTES_PER_CONNECTION','UNARY_CORRELATION','TOKEN_CORRELATION',
    'SERVICE_FUTURE_CORRELATION','QUERY_CORRELATION','ORDERED_BYTES_PER_STREAM',
    'ONE_RESPONSE_PER_REQUEST','ORDERED_MESSAGES_PER_CONNECTION'))
DELIVERY_VOCABULARY=frozenset((
    'ONE_REQUEST_RESPONSE_NO_RETRY','ONE_RPC_OUTCOME_OR_UNKNOWN',
    'QOS1_MAY_DUPLICATE_PROVIDER_CACHE_NOT_DURABLE',
    'RELIABLE_BOUNDED_HISTORY_NOT_EXACTLY_ONCE','REJECT_MULTIPLE_OR_MISSING_REPLIES',
    'ONE_STREAM_OUTCOME_OR_UNKNOWN'))
BACKPRESSURE_VOCABULARY=frozenset((
    'FINITE_LISTENER_AND_FRAME_LIMIT','SINGLE_SERVER_CONCURRENT_RPC_AND_FRAME_LIMIT',
    'FINITE_QOS1_ACK_AND_REPLY_WAIT','KEEP_LAST_8_RESOURCE_LIMIT_8',
    'SINGLE_EXECUTOR_FINITE_SERVICE_AND_REPLY_WAIT','NONBLOCKING_PROVIDER_GUARD_AND_TIMEOUT',
    'BOUNDED_STREAM_BYTES_AND_FOUR_TASKS','FINITE_SERVER_FRAME_AND_SOCKET_TIMEOUT',
    'FOUR_CONNECTIONS_QUEUE_ONE_FRAME_LIMIT'))
FAILURE_OUTCOMES=frozenset(outcome for _,outcome in FAILURES)


def conformance():
    """Per-binding capability/mapping conformance for every selected host provider.

    Each published declaration is checked against the independent bounded
    vocabularies, the complete failure inventory and the declared operation
    coverage. A pass is DECLARED_CONFORMANT for the selected local host
    fixture only: measured provider resource bounds and production transport
    conformance are not established here.
    """
    records=[]
    for c in contracts():
        failures=dict(c.failure_mapping)
        if len(failures)!=len(c.failure_mapping):
            raise ValueError('duplicate failure mapping entry')
        if set(failures)!={name for name,_ in FAILURES}:
            raise ValueError('failure mapping does not cover the declared inventory')
        if any(outcome not in FAILURE_OUTCOMES for outcome in failures.values()):
            raise ValueError('failure target outside the bounded outcome vocabulary')
        if c.ordering not in ORDERING_VOCABULARY:
            raise ValueError('ordering declaration outside the bounded vocabulary')
        if c.delivery not in DELIVERY_VOCABULARY:
            raise ValueError('delivery declaration outside the bounded vocabulary')
        if c.backpressure not in BACKPRESSURE_VOCABULARY:
            raise ValueError('backpressure declaration outside the bounded vocabulary')
        if c.operations!=tuple(sorted(OPERATIONS)):
            raise ValueError('operation coverage does not match the declared inventory')
        if not 1<=c.max_logical_bytes<=MAX_FRAME:
            raise ValueError('declared frame size outside the bounded inventory')
        if c.scope!='SELECTED_LOCAL_HOST_FIXTURE':
            raise ValueError('undeclared conformance scope')
        records.append({'id':c.id,'version':c.version,'ordering':c.ordering,
                        'delivery':c.delivery,'backpressure':c.backpressure,
                        'max_logical_bytes':c.max_logical_bytes,
                        'failure_mapping':failures,'operations':list(c.operations),
                        'scope':c.scope,'status':'DECLARED_CONFORMANT'})
    return {'schema':'zarc.host-transport-conformance/1','contracts':records,
            'measured_provider_resource_bounds':'NOT RUN',
            'production_transport_conformance':'NOT RUN','acceptance':'NOT RUN'}
