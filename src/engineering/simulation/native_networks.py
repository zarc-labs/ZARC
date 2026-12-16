"""Optional native simulator fixtures; no fallback masquerades as a native run."""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from pathlib import Path
import shlex
import shutil
import tempfile

from .native_models import _report, _run, _tool

SYSTEMC = r'''#include <systemc>
#include <tlm>
#include <tlm_utils/simple_target_socket.h>
#include <tlm_utils/simple_initiator_socket.h>
#include <iostream>
struct Target : sc_core::sc_module {
    tlm_utils::simple_target_socket<Target> socket;
    Target(sc_core::sc_module_name n) : sc_module(n), socket("socket") {
        socket.register_b_transport(this, &Target::transport);
    }
    void transport(tlm::tlm_generic_payload& tx, sc_core::sc_time& delay) {
        if (tx.get_command() != tlm::TLM_READ_COMMAND || tx.get_data_length() != 1) {
            tx.set_response_status(tlm::TLM_COMMAND_ERROR_RESPONSE); return;
        }
        tx.get_data_ptr()[0] = 42;
        delay += sc_core::sc_time(10, sc_core::SC_NS);
        tx.set_response_status(tlm::TLM_OK_RESPONSE);
    }
};
struct Initiator : sc_core::sc_module {
    tlm_utils::simple_initiator_socket<Initiator> socket;
    SC_HAS_PROCESS(Initiator);
    Initiator(sc_core::sc_module_name n) : sc_module(n), socket("socket") { SC_THREAD(run); }
    void run() {
        unsigned char data = 0;
        tlm::tlm_generic_payload tx;
        tx.set_command(tlm::TLM_READ_COMMAND); tx.set_address(0);
        tx.set_data_ptr(&data); tx.set_data_length(1); tx.set_streaming_width(1);
        sc_core::sc_time delay = sc_core::SC_ZERO_TIME;
        socket->b_transport(tx, delay); wait(delay);
        if (!tx.is_response_ok() || data != 42 || sc_core::sc_time_stamp() != sc_core::sc_time(10, sc_core::SC_NS))
            SC_REPORT_FATAL("fixture", "unexpected result");
        std::cout << "ZARC_TLM_RESULT 42 10\n";
        sc_core::sc_stop();
    }
};
int sc_main(int, char**) {
    Target target("target"); Initiator initiator("initiator");
    initiator.socket.bind(target.socket); sc_core::sc_start(); return 0;
}
'''
NS3 = r'''#include <ns3/core-module.h>
#include <ns3/network-module.h>
#include <iostream>
int main() {
    ns3::Ptr<ns3::Packet> packet = ns3::Create<ns3::Packet>(16);
    ns3::Simulator::Schedule(ns3::MilliSeconds(2), [packet]() {
        std::cout << "ZARC_NS3_RESULT " << packet->GetSize() << ' '
                  << ns3::Simulator::Now().GetMilliSeconds() << '\n';
    });
    ns3::Simulator::Run(); ns3::Simulator::Destroy(); return 0;
}
'''
OMNET_CPP = r'''#include <omnetpp.h>
#include <iostream>
using namespace omnetpp;
class Fixture : public cSimpleModule {
    void initialize() override { scheduleAt(SimTime(1, SIMTIME_MS), new cMessage("tick")); }
    void handleMessage(cMessage* message) override {
        if (simTime() != SimTime(1, SIMTIME_MS)) throw cRuntimeError("fixture time mismatch");
        std::cout << "ZARC_OMNET_RESULT 1\n"; delete message;
    }
};
Define_Module(Fixture);
'''
OMNET_NED = '''simple Fixture { parameters: @class(Fixture); }
network Bench { submodules: fixture: Fixture; }
'''
OMNET_INI = '''[General]
network = Bench
sim-time-limit = 2ms
cmdenv-express-mode = false
'''


def _pkg_available(packages):
    import subprocess
    if not shutil.which("pkg-config") or not shutil.which("g++"):
        return False
    return subprocess.run(["pkg-config", "--exists", *packages], capture_output=True).returncode == 0


def _compile_fixture(provider, packages, source, marker, result, standard):
    if not _pkg_available(packages):
        raise RuntimeError(f"required local SDK unavailable: {provider}")
    compiler, config = _tool("g++"), _tool("pkg-config")
    with tempfile.TemporaryDirectory(prefix="zarc-native-") as temp:
        root = Path(temp)
        (root / "fixture.cpp").write_text(source, encoding="utf-8")
        versions = _run([config, "--modversion", *packages], root).strip()
        flags = shlex.split(_run([config, "--cflags", "--libs", *packages], root))
        _run([compiler, standard, "fixture.cpp", "-o", "fixture", *flags], root, timeout=120)
        output = _run([str(root / "fixture")], root)
        if output.splitlines().count(marker) != 1:
            raise ValueError(f"{provider} fixture result missing")
        return _report(provider, versions, {"fixture.cpp": source}, result)


def run_systemc():
    return _compile_fixture("SystemC/TLM", ("systemc",), SYSTEMC,
                            "ZARC_TLM_RESULT 42 10", {"read_value": 42, "annotated_delay_ns": 10}, "-std=c++17")


def run_ns3():
    return _compile_fixture("ns-3", ("ns3-core", "ns3-network"), NS3,
                            "ZARC_NS3_RESULT 16 2", {"packet_bytes": 16, "event_time_ms": 2}, "-std=c++20")


def run_omnet():
    makemake, make, runner = (_tool(name) for name in ("opp_makemake", "make", "opp_run"))
    with tempfile.TemporaryDirectory(prefix="zarc-omnet-") as temp:
        root = Path(temp)
        sources = {"fixture.cc": OMNET_CPP, "Bench.ned": OMNET_NED, "omnetpp.ini": OMNET_INI}
        for name, source in sources.items():
            (root / name).write_text(source, encoding="utf-8")
        version = _run([runner, "-v"], root).strip()
        _run([makemake, "-f", "-o", "zarc_fixture"], root)
        _run([make, "MODE=release", "-j2"], root, timeout=120)
        output = _run([str(root / "zarc_fixture"), "-u", "Cmdenv", "-f", "omnetpp.ini"], root)
        if output.splitlines().count("ZARC_OMNET_RESULT 1") != 1:
            raise ValueError("OMNeT++ fixture result missing")
        return _report("OMNeT++", version, sources, {"event_time_ms": 1})


def observe_carla(port=2000):
    """Explicit loopback simulator observation only; never spawns or controls actors."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("invalid local simulator port")
    try:
        import carla
    except ImportError as exc:
        raise RuntimeError("trusted CARLA Python API unavailable") from exc
    client = carla.Client("127.0.0.1", port)
    client.set_timeout(3.0)
    world = client.get_world()
    snapshot = world.get_snapshot()
    actors = world.get_actors().filter("vehicle.*")
    if len(actors) > 256:
        raise ValueError("vehicle inventory limit exceeded")
    observations = []
    for actor in sorted(actors, key=lambda actor: actor.id):
        sample = snapshot.find(actor.id)
        if sample is None:
            observations.append({"actor_id": actor.id, "quality": "UNAVAILABLE"})
            continue
        point, velocity = sample.get_transform().location, sample.get_velocity()
        values = [point.x, point.y, point.z, velocity.x, velocity.y, velocity.z]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("non-finite simulator observation")
        observations.append({"actor_id": actor.id, "quality": "SIMULATED", "position_m": values[:3],
                             "velocity_m_s": values[3:]})
    time = snapshot.timestamp.elapsed_seconds
    if not math.isfinite(time) or time < 0:
        raise ValueError("invalid simulator time")
    return _report("CARLA observation", client.get_server_version(), {},
                   {"client_version": client.get_client_version(), "frame": snapshot.frame,
                    "elapsed_seconds": time, "vehicles": observations, "reverse_authority": False})
