# SPDX-License-Identifier: Apache-2.0
"""Opt-in local DDS experiment with a bounded typed sample and finite wait."""
from dataclasses import dataclass
from importlib.metadata import version
from time import monotonic, sleep
from uuid import uuid4

SDK = '11.0.1'
CONFIG = ('<CycloneDDS><Domain><General><Interfaces>'
          '<NetworkInterface address="127.0.0.1" multicast="false"/>'
          '</Interfaces><AllowMulticast>false</AllowMulticast></General>'
          '<Discovery><Peers><Peer Address="127.0.0.1"/></Peers></Discovery>'
          '</Domain></CycloneDDS>')


def validate(epoch, sequence, value):
    for number in (epoch, sequence, value):
        if type(number) is not int or not 0 <= number <= 0xffffffff:
            raise ValueError('DDS sample range')
    if not epoch or not sequence:
        raise ValueError('zero epoch or sequence')
    return epoch, sequence, value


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
    expected = validate(1, 1, 42)
    writer.write(Observation(*expected))
    while monotonic() < deadline:
        for sample in reader.take(1):
            if type(sample) is Observation:
                observed = validate(sample.epoch, sample.sequence, sample.value)
                if observed != expected:
                    raise ValueError('DDS sample mismatch')
                return {'transport': 'CYCLONE_DDS', 'sdk': SDK,
                        'sample': observed, 'acceptance': 'NOT RUN'}
        sleep(.02)
    raise TimeoutError('DDS observation unavailable')
