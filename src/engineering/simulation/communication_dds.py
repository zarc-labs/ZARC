# SPDX-License-Identifier: Apache-2.0
"""Opt-in local DDS experiment with a bounded typed sample and finite wait."""
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from time import monotonic, sleep
from uuid import uuid4

SDK = '11.0.1'
CONFIG = ('<CycloneDDS><Domain><General><Interfaces>'
          '<NetworkInterface address="127.0.0.1" multicast="false"/>'
          '</Interfaces><AllowMulticast>false</AllowMulticast></General>'
          '<Discovery><Peers><Peer Address="127.0.0.1"/></Peers></Discovery>'
          '</Domain></CycloneDDS>')

PROFILE_SCHEMA = 'zarc.dds-binding-profile/1'
BINDING = 'CYCLONE_DDS'
DOMAIN = 93
ADMITTED_PROFILE = 'loopback-typed-sample-reliable-volatile'
SUPPORTED_FEATURES = (
    'typed-uint32-sample-admission',
    'reliable-volatile-bounded-qos',
    'unique-topic-per-run',
    'finite-match-and-receive-wait',
    'loopback-only-discovery',
    'ordered-epoch-sequence-samples',
)
UNSUPPORTED_FEATURES = (
    'version-mismatch-negotiation',
    'link-loss-and-recovery',
    'ethernet-edge-profile',
    'independent-protocol-peer',
    'physical-phy-evidence',
)
PROFILE_FIELDS = frozenset({
    'schema', 'binding', 'sdk', 'domain', 'configuration_sha256',
    'admitted_profile', 'supported_features', 'unsupported_features',
    'independent_peer', 'acceptance',
})


def validate(epoch, sequence, value):
    for number in (epoch, sequence, value):
        if type(number) is not int or not 0 <= number <= 0xffffffff:
            raise ValueError('DDS sample range')
    if not epoch or not sequence:
        raise ValueError('zero epoch or sequence')
    return epoch, sequence, value


def validate_profile_declaration(report):
    """Refuse a profile declaration that claims beyond the admitted binding."""
    if not isinstance(report, dict) or set(report) != PROFILE_FIELDS:
        raise ValueError('DDS binding profile fields')
    if report['schema'] != PROFILE_SCHEMA:
        raise ValueError('unsupported DDS binding profile schema')
    if report['binding'] != BINDING or report['sdk'] != SDK or report['domain'] != DOMAIN:
        raise ValueError('declaration names a different binding')
    if report['admitted_profile'] != ADMITTED_PROFILE:
        raise ValueError('declaration names an unadmitted profile')
    if report['configuration_sha256'] != sha256(CONFIG.encode('utf-8')).hexdigest():
        raise ValueError('DDS configuration identity mismatch')
    if not isinstance(report['supported_features'], list):
        raise ValueError('DDS supported feature list')
    if not isinstance(report['unsupported_features'], list):
        raise ValueError('DDS unsupported feature list')
    if set(report['supported_features']) & set(report['unsupported_features']):
        raise ValueError('feature claimed both supported and unsupported')
    if (report['supported_features'] != list(SUPPORTED_FEATURES)
            or report['unsupported_features'] != list(UNSUPPORTED_FEATURES)):
        raise ValueError('DDS feature inventory mismatch')
    if set(report['unsupported_features']) != set(UNSUPPORTED_FEATURES):
        raise ValueError('unsupported feature boundary incomplete')
    if report['independent_peer'] != 'NOT RUN' or report['acceptance'] != 'NOT RUN':
        raise ValueError('profile declaration cannot record execution')
    return report


def binding_profile():
    """Declare the admitted DDS binding, its profile and its feature boundary.

    The declaration names the exact transport, SDK version and loopback
    configuration, and lists only the features the opt-in fixture actually
    exercises. Interoperability with an independent protocol peer, version
    mismatch handling, link loss and recovery, Ethernet edge coverage and
    physical PHY evidence stay outside this software boundary.
    """
    return validate_profile_declaration({
        'schema': PROFILE_SCHEMA,
        'binding': BINDING,
        'sdk': SDK,
        'domain': DOMAIN,
        'configuration_sha256': sha256(CONFIG.encode('utf-8')).hexdigest(),
        'admitted_profile': ADMITTED_PROFILE,
        'supported_features': list(SUPPORTED_FEATURES),
        'unsupported_features': list(UNSUPPORTED_FEATURES),
        'independent_peer': 'NOT RUN',
        'acceptance': 'NOT RUN',
    })


def exchange():
    """Run only in a dedicated test process/domain; no fallback to fake DDS."""
    if version('cyclonedds') != SDK:
        raise RuntimeError('selected Cyclone DDS Python version unavailable')
    from cyclonedds.domain import Domain, DomainParticipant
    from cyclonedds.idl import IdlStruct
    from cyclonedds.idl.types import uint32
    from cyclonedds.pub import DataWriter
    from cyclonedds.sub import DataReader
    from cyclonedds.topic import Topic
    from cyclonedds.qos import Policy, Qos
    from cyclonedds.util import duration

    @dataclass
    class Observation(IdlStruct, typename='ZarcFixtureObservation'):
        epoch: uint32
        sequence: uint32
        value: uint32

    domain = Domain(93, CONFIG)
    if domain is None:
        raise RuntimeError('DDS domain unavailable')
    sender, receiver = DomainParticipant(93), DomainParticipant(93)
    topic = 'zarc_fixture_' + uuid4().hex
    source = Topic(sender, topic, Observation)
    target = Topic(receiver, topic, Observation)
    qos = Qos(Policy.Reliability.Reliable(max_blocking_time=duration(milliseconds=200)),
              Policy.History.KeepLast(1), Policy.ResourceLimits(max_samples=4,
              max_instances=1, max_samples_per_instance=4), Policy.Durability.Volatile)
    writer, reader = DataWriter(sender, source, qos=qos), DataReader(receiver, target, qos=qos)
    deadline = monotonic() + 3
    while not writer.get_matched_subscriptions():
        if monotonic() >= deadline:
            raise TimeoutError('DDS peer unavailable')
        sleep(.02)
    received = []
    for expected in ((1, 1, 42), (1, 2, 43), (2, 1, 44)):
        writer.write(Observation(*validate(*expected)))
        while monotonic() < deadline:
            samples = reader.take(1)
            if samples and type(samples[0]) is Observation:
                sample = samples[0]
                observed = validate(sample.epoch, sample.sequence, sample.value)
                if observed != expected:
                    raise ValueError('DDS sample mismatch')
                received.append(observed)
                break
            sleep(.02)
        else:
            raise TimeoutError('DDS observation unavailable')
    return {'transport': 'CYCLONE_DDS', 'sdk': SDK, 'sample': received[0],
            'samples': received, 'acceptance': 'NOT RUN'}
