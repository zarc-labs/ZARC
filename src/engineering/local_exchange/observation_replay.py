# SPDX-License-Identifier: Apache-2.0
"""Read-only, bounded replay of a selected synthetic scalar observation scenario."""
from .incident_reproduction import build_reproduction
from .serialization import sha256_object
from engineering.simulation import typed_observation as wire
from engineering.simulation.observation_receiver import Clock, Receiver, Route

SCENARIO = "zarc.synthetic-observation-replay/1"
MAX_SAMPLES = 256


def replay(record, authorization, *, authorized_policy_sha256, binding, max_age):
    """Rebuild the approved export, then replay only its selected scalar samples.

    Logical ticks are the export's relative ticks, not physical time. No
    hardware access, control operation, recorder mutation or product verdict.
    Every replayed record carries the schema-required ``fixture`` origin and
    each output row reports it, so a replay can never read as a live capture.
    """
    package = build_reproduction(record, authorization,
                                 authorized_policy_sha256=authorized_policy_sha256)
    body = package["body"]
    samples = body["stimuli"]
    if body["missing_stimuli"] or not 1 <= len(samples) <= MAX_SAMPLES:
        raise ValueError("incomplete or oversized replay")
    if any(s["relative_tick"] > wire.U32 or
           (s["valid"] and type(s["value"]) is not int) for s in samples):
        raise ValueError("selected scalar scenario requires bounded integer samples")
    receiver = Receiver([Route("replay", "fixture", "source", binding, max_age)])
    receiver.open("replay", 1, 1, Clock("source", "host", 1, 0, 0))
    outputs = []
    for generation, sample in enumerate(samples):
        tick = sample["relative_tick"]
        receiver.advance(tick)
        observation = dict(version=1, producer="fixture", epoch=1,
                           generation=generation, tick=tick,
                           quality=1 if sample["valid"] else 2,
                           origin="fixture",
                           value=sample["value"] if sample["valid"] else 0)
        outcome = receiver.receive("replay", 1, "snapshot" if generation == 0 else "event",
                                   wire.encode(observation, binding))
        view = receiver.view("replay")
        outputs.append(dict(id=sample["id"], relative_tick=tick, generation=generation,
                            outcome=outcome, status=view["status"], origin=view["origin"],
                            value=view["value"]))
    report = dict(schema=SCENARIO, reproduction_sha256=package["sha256"],
                  binding=binding, max_age=max_age, outputs=outputs,
                  scope="SYNTHETIC_HOST_LOGICAL_TIME", acceptance="NOT RUN")
    return dict(body=report, sha256=sha256_object(report))
