# SPDX-License-Identifier: Apache-2.0
"""API-level journey legs for the 7.0.0 release-candidate demonstration run.

These legs have no console command of their own: the recording, replay, variant-comparison and
WP13 canonical export/reimport surfaces are library functions that the committed suites call
directly (`tests/local_exchange/test_studio_recording.py`, `tests/test_wp13_export_reimport.py`).
This module calls the same functions and writes the resulting bytes into the run directory so the
evaluator journey is backed by retained artifacts rather than by a test log.

Nothing here runs hardware, a emulator, a browser or a native provider. Every document keeps the
honesty markers the underlying modules emit (`acceptance: NOT RUN`, `alignment: NOT ASSERTED`,
`native_ecu_execution: NOT RUN`); this driver adds no verdict of its own.

Usage: python drivers/demo_steps.py <leg> <repo-root> <artifact-dir> <commit>
"""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

GENESIS_SNAPSHOT = "tests/fixtures/genesis/studio-create-genesis-project-b60e3241d.json"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _json(path: Path, document) -> None:
    _write(path, json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True,
                            allow_nan=False) + "\n")


def _scenario(root: Path, commit: str, mutate=None):
    sys.path.insert(0, str(root / "src"))
    from engineering.simulation import genesis_reference_scenario as ref
    if mutate is not None:
        ref.SUBSYSTEMS = {key: copy.deepcopy(value)
                          for key, value in ref.SUBSYSTEMS.items()}
        mutate(ref)
    studio = json.loads((root / GENESIS_SNAPSHOT).read_text(encoding="utf-8"))
    return ref, ref.run(commit, studio)


def leg_contract_topology(root: Path, out: Path, commit: str) -> int:
    """Step 3b: load the pinned OAIF zonal contract as a six-node multi-ECU project."""
    sys.path.insert(0, str(root / "src"))
    from engineering.integration.oaif import authority
    from engineering.simulation.genesis_topology_identity import (
        CONTRACT_BLOB, CONTRACT_BYTES, CONTRACT_RELATIVE, DECLARED_NODES, declared_topology,
        digest, load_contract, synthetic_member_audit)
    from engineering.simulation.genesis_reference_scenario import canonical
    contract = load_contract()
    nodes = declared_topology(contract)
    members = synthetic_member_audit(contract)
    document = {
        "leg": "load-multi-ecu-project/oaif-zonal-contract",
        "source_commit": commit,
        "contract_path": CONTRACT_RELATIVE,
        "contract_bytes_vendored": len(authority.artifact_bytes(CONTRACT_RELATIVE)),
        "contract_bytes_pinned": CONTRACT_BYTES,
        "contract_blob_pinned": CONTRACT_BLOB,
        "contract_document_digest": digest(canonical(contract)),
        "declared_node_count": len(nodes),
        "declared_nodes": [{"id": n["id"], "zone": n["zone"], "platform": n["platform"],
                            "role": n["role"], "deployment_evidence": n["deployment_evidence"]}
                           for n in nodes],
        "declared_node_ids_match_module": [n["id"] for n in nodes] == list(DECLARED_NODES),
        "synthetic_actuation_members": [m["member"] for m in members],
        "members_with_physical_actuation_path":
            sum(1 for m in members if m["physical_actuation_path"]),
        "native_ecu_execution": "NOT RUN",
        "acceptance": "NOT RUN",
        "scope": "DECLARED_CONFIGURATION_ONLY_NOT_AN_EXECUTION_RESULT",
    }
    _json(out / "oaif-zonal-topology.json", document)
    return 0 if len(nodes) == len(DECLARED_NODES) else 1


def leg_signal_outputs(root: Path, out: Path, commit: str) -> int:
    """Step 6: emit the scenario's time-series and discrete signal outputs as files."""
    _, result = _scenario(root, commit)
    peripherals = {f"{node}/{port}": kind for node, spec
                   in sorted(result["final_observation"]["configuration"].items())
                   for port, kind in sorted(spec["peripherals"].items())}
    series = out / "signals-time-series.csv"
    with series.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["tick", "logical_time_ms", "node", "port", "value", "kind"])
        for row in result["history"]:
            for port, value in sorted(row["ports"].items()):
                node, _, name = port.partition("/")
                writer.writerow([row["tick"], row["logical_time_ms"], node, name, value,
                                 peripherals.get(port, "derived")])
    discrete = out / "signals-discrete.csv"
    with discrete.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["port", "tick", "declared_value", "kind"])
        for port in sorted(result["signal_plan"]):
            for index, value in enumerate(result["signal_plan"][port], start=1):
                writer.writerow([port, index, value, "declared-stimulus"])
    summary = {
        "leg": "signal-outputs",
        "source_commit": commit,
        "scenario_id": result["scenario"]["id"],
        "scenario_definition_digest": result["scenario"]["definition_digest"],
        "time_series_rows": sum(len(r["ports"]) for r in result["history"]),
        "time_series_ticks": len(result["history"]),
        "time_series_file": series.name,
        "time_series_sha256": hashlib.sha256(series.read_bytes()).hexdigest(),
        "discrete_declared_samples": sum(len(v) for v in result["signal_plan"].values()),
        "discrete_ports": sorted(result["signal_plan"]),
        "discrete_file": discrete.name,
        "discrete_sha256": hashlib.sha256(discrete.read_bytes()).hexdigest(),
        "clock": result["scenario"]["clock"],
        "physical_timing": result["physical_timing"],
        "native_ecu_execution": result["native_ecu_execution"],
        "acceptance": "NOT RUN",
    }
    _json(out / "signal-outputs-summary.json", summary)
    return 0


def _observations(result, source: str):
    for row in result["history"]:
        for port, value in sorted(row["ports"].items()):
            node, _, name = port.partition("/")
            yield dict(source=source, provider="FUNCTIONAL_MODEL", clock="LOGICAL_TICK",
                       domain=node, tick=row["tick"], signal=name, unit="raw",
                       value=int(value), quality="FUNCTIONAL_MODEL")


def leg_recording_replay(root: Path, out: Path, commit: str) -> int:
    """Step 7: seal a recording of the baseline run, then replay it through the sealed reader."""
    sys.path.insert(0, str(root / "src"))
    from engineering.local_exchange import studio_recording as rec
    _, result = _scenario(root, commit)
    path = out / "recording-baseline.jsonl"
    path.unlink(missing_ok=True)
    seal = rec.record(path, [_observations(result, "genesis-baseline")], commit,
                      revision_state="MEASURED")
    replay = rec.query(path, source="genesis-baseline", domain="cabin", signal="fan")
    document = {
        "leg": "save-recording-and-replay",
        "source_commit": commit,
        "recording_schema": rec.SCHEMA,
        "recording_path": path.name,
        "recorded_rows": seal["rows"],
        "recording_sha256": seal["sha256"],
        "replay_selector": {"source": "genesis-baseline", "domain": "cabin", "signal": "fan"},
        "replay_matched": replay["matched"],
        "replay_truncated": replay["truncated"],
        "replay_observations": [{k: r[k] for k in ("tick", "signal", "value", "unit", "clock")}
                                for r in replay["observations"]],
        "replay_header": replay["recording"],
        "source_authentication": "NOT VERIFIED",
        "acceptance": "NOT RUN",
    }
    _json(out / "recording-replay.json", document)
    return 0 if seal["sha256"] == replay["recording"]["sha256"] else 1


def leg_variant_comparison(root: Path, out: Path, commit: str) -> int:
    """Step 8: run the scenario twice under two thermal thresholds and diff the observable duty."""
    sys.path.insert(0, str(root / "src"))
    from engineering.local_exchange import studio_recording as rec
    ref_base, baseline = _scenario(root, commit)
    threshold = ref_base.SUBSYSTEMS["thermal"]["threshold"]

    def raise_threshold(ref):
        ref.SUBSYSTEMS["thermal"]["threshold"] = threshold + 2000

    _, revised = _scenario(root, commit, mutate=raise_threshold)
    first, second = out / "recording-baseline.jsonl", out / "recording-revised.jsonl"
    for path in (first, second):
        path.unlink(missing_ok=True)
    a = rec.record(first, [_observations(baseline, "genesis-baseline")], commit,
                   revision_state="MEASURED")
    b = rec.record(second, [_observations(revised, "genesis-revised")], commit,
                   revision_state="MEASURED")
    comparison = rec.compare(first, second)
    base_fan = [(r["tick"], r["value"]) for r in
                rec.query(first, source="genesis-baseline", domain="cabin", signal="fan")
                ["observations"]]
    rev_fan = [(r["tick"], r["value"]) for r in
               rec.query(second, source="genesis-revised", domain="cabin", signal="fan")
               ["observations"]]
    checks = {c["id"]: c for c in baseline["evaluation"]["checks"]}
    revised_checks = {c["id"]: c for c in revised["evaluation"]["checks"]}
    first_divergent = next((t for t, (x, y) in enumerate(zip(base_fan, rev_fan), start=1)
                           if x[1] != y[1]), None)
    document = {
        "leg": "compare-two-parameter-variants",
        "source_commit": commit,
        "variant_axis": "SUBSYSTEMS['thermal']['threshold']",
        "baseline_threshold": threshold,
        "revised_threshold": threshold + 2000,
        "baseline_scenario_definition_digest": baseline["scenario"]["definition_digest"],
        "revised_scenario_definition_digest": revised["scenario"]["definition_digest"],
        "definition_digests_differ":
            baseline["scenario"]["definition_digest"] != revised["scenario"]["definition_digest"],
        "baseline_evidence_digest": baseline["evidence_digest"],
        "revised_evidence_digest": revised["evidence_digest"],
        "baseline_recording_sha256": a["sha256"],
        "revised_recording_sha256": b["sha256"],
        "recordings_differ": a["sha256"] != b["sha256"],
        "cabin_fan_duty_baseline": [{"tick": t, "duty": v} for t, v in base_fan],
        "cabin_fan_duty_revised": [{"tick": t, "duty": v} for t, v in rev_fan],
        "first_divergent_tick": first_divergent,
        "thermal_check_baseline": checks["CHK-SUB-THERMAL"],
        "thermal_check_revised": revised_checks["CHK-SUB-THERMAL"],
        "comparison_alignment": comparison["alignment"],
        "comparison_acceptance": comparison["acceptance"],
        "comparison_recording_digests": [r["recording"]["sha256"]
                                         for r in comparison["recordings"]],
        "explanation": (
            "Raising the declared thermal threshold by 2000 engineering units (0.01 degC) delays "
            "fan actuation: on the baseline the duty leaves zero at logical tick {b} and saturates "
            "at the declared {smax} ceiling, while on the revised variant it stays at zero until "
            "tick {r} and peaks at {rpeak} before the ramp turns over. The revised variant also "
            "fails its own CHK-SUB-THERMAL monotone_above_threshold assertion because the stimulus "
            "turns over and descends back through the raised threshold inside the same 12-tick "
            "window, so the law no longer has room to climb monotonically. This is "
            "the observable difference; it is a behaviour of the ZARC software model under claim "
            "class modeled, with acceptance NOT RUN.".format(
                b=next((t for t, v in base_fan if v), "?"),
                r=next((t for t, v in rev_fan if v), "?"),
                smax=checks["CHK-SUB-THERMAL"]["observed"]["peak_fan"],
                rpeak=revised_checks["CHK-SUB-THERMAL"]["observed"]["peak_fan"])),
        "native_ecu_execution": baseline["native_ecu_execution"],
        "acceptance": "NOT RUN",
        "product_acceptance": "NOT RUN",
        "limits": baseline["limits"],
    }
    _json(out / "variant-comparison.json", document)
    return 0 if document["recordings_differ"] and document["first_divergent_tick"] else 1


def leg_wp13_roundtrip(root: Path, out: Path, commit: str) -> int:
    """Step 9b/10: WP13 canonical export, re-import from the exported bytes, re-export, compare."""
    sys.path.insert(0, str(root / "src"))
    import importlib
    # The package re-exports the `canonical` *function*, which shadows the module attribute, so the
    # module has to be taken through importlib -- exactly as tests/test_wp13_export_reimport.py does.
    K = importlib.import_module("engineering.integration.oaif.canonical")
    from engineering.integration.oaif_corpus_bundle import CORPUS_BYTES
    rows = []
    for name in sorted(CORPUS_BYTES):
        if not name.endswith(".example.json"):
            continue
        data = CORPUS_BYTES[name]
        document = K.load_document(data, name)
        exported = K.canonical_file(document)
        reimported = K.load_document(exported, name)
        reexported = K.canonical_file(reimported)
        rows.append({
            "document": name,
            "source_sha256": hashlib.sha256(data).hexdigest(),
            "export_sha256": hashlib.sha256(exported).hexdigest(),
            "reexport_sha256": hashlib.sha256(reexported).hexdigest(),
            "bytes_identical": exported == reexported,
            "digest": K.digest(reimported),
            "identity_preserved": K.digest(document) == K.digest(reimported),
        })
    refused = []
    # The names must carry the .json suffix: `load_document` dispatches on the extension before it
    # applies any content rule, so an unlabelled name refuses on "expected .json, .yaml or .yml"
    # and every row below would look like a pass while testing nothing.
    for label, blob in (("duplicate-key.json", b'{"a":1,"a":2}'),
                        ("float-token.json", b'{"a":1.5}'),
                        ("array-topped.json", b"[1,2]"),
                        ("non-integer-nested.json", b'{"a":{"b":1.25}}'),
                        ("over-safe-int.json", b'{"a":9223372036854775808}')):
        try:
            K.load_document(blob, label)
            refused.append({"stimulus": label, "outcome": "ADMITTED-UNEXPECTEDLY"})
        except Exception as error:  # the WP13 readers refuse by type, not by code
            refused.append({"stimulus": label, "outcome": "REFUSED",
                            "error_type": type(error).__name__,
                            "rule_refused": str(error)[:200]})
    document = {
        "leg": "wp13-export-reimport-reexport",
        "source_commit": commit,
        "canonical_profile": "OAIF canonical JSON (specification/core.md section 2, not RFC 8785)",
        "documents": rows,
        "round_trips": len(rows),
        "all_bytes_identical": all(r["bytes_identical"] for r in rows),
        "all_identity_preserved": all(r["identity_preserved"] for r in rows),
        "invalid_stimuli": refused,
        "all_invalid_refused": all(r["outcome"] == "REFUSED" for r in refused),
        "note": "Byte idempotence over ZARC's own canonicaliser. This is not conformance to the "
                "OAIF specification and not product acceptance.",
        "acceptance": "NOT RUN",
    }
    _json(out / "wp13-export-reimport.json", document)
    return 0 if document["all_bytes_identical"] and document["all_invalid_refused"] else 1


def leg_missing_prerequisite(root: Path, out: Path, commit: str) -> int:
    """Measure the feedback each genuinely absent host prerequisite actually gives.

    Every probe here calls the same function the gated capability calls, so the recorded error text
    is the product's own refusal and not this driver's guess. An absent prerequisite is an
    environmental exclusion: the capability it gates stays NOT RUN, never a pass and never a defect.
    """
    import shutil
    probes = {}

    def record(label, command, callable_, gated):
        try:
            value = callable_()
            probes[label] = {"command": command, "present": True,
                             "measured": str(value)[:200], "error_text": ""}
        except Exception as error:  # the refusal text is the measurement
            probes[label] = {"command": command, "present": False,
                             "error_type": type(error).__name__,
                             "error_text": (str(error) or repr(error))[:300]}
        probes[label]["gated_capability"] = gated
        probes[label]["status"] = "NOT RUN on this host" if not probes[label]["present"] \
            else "available"

    record("torch_inference_evaluation", "python -c 'import torch'",
           lambda: __import__("torch").__version__,
           "tests/platform/test_inference_evaluation.py")
    record("tkinter_studio_desktop", "python -c 'import tkinter'",
           lambda: __import__("tkinter").TkVersion,
           "tests/local_exchange/test_studio_recording_gui.py (opt-in ZARC_STUDIO_GUI_TEST=1)")
    sys.path.insert(0, str(root / "src"))
    from engineering.simulation import communication_socketcan as socketcan
    probes["socketcan_prerequisite_module"] = {
        "command": "python -c 'from engineering.simulation.communication_socketcan"
                   " import virtual_interface; virtual_interface()'",
        "gated_capability": "SocketCAN CAN-FD exchange on vcan-zarc at mtu 72",
        "interface": socketcan.INTERFACE, "required_mtu": socketcan.FD.size}
    try:
        socketcan.virtual_interface()
        probes["socketcan_prerequisite_module"].update(
            {"present": True, "status": "available", "error_text": ""})
    except Exception as error:
        probes["socketcan_prerequisite_module"].update(
            {"present": False, "status": "NOT RUN on this host",
             "error_type": type(error).__name__, "error_text": str(error)[:300]})
    chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                   if (path := shutil.which(name))), None)
    probes["browser_for_site_verification"] = {
        "command": "shutil.which over google-chrome, chromium, chromium-browser "
                   "(the same list verify_experience_browser.py:132-133 uses)",
        "present": chrome is not None, "measured": chrome or "none found",
        "other_browsers_on_path": {n: shutil.which(n) for n in ("firefox", "webkitgtk")},
        "gated_capability": "python -m engineering publication verify-experience-browser <site>",
        "status": "available" if chrome else "NOT RUN on this host"}

    def vcan_namespace():
        check = subprocess.run(["unshare", "-rn", "--mount", "bash", "-c",
                                "ip link add dev vcan-zarc type vcan && ip link set up dev "
                                "vcan-zarc && ip -details -json link show dev vcan-zarc"],
                               capture_output=True, text=True, timeout=120)
        if check.returncode:
            return {"present": False, "error_text": (check.stderr or "").strip()[:300]}
        record = json.loads(check.stdout)[0]
        return {"present": True, "ifname": record["ifname"], "kind":
                record.get("linkinfo", {}).get("info_kind"), "mtu": record["mtu"],
                "flags": record["flags"]}

    probes["vcan_inside_private_netns"] = {
        "command": "unshare -rn --mount bash -c 'ip link add dev vcan-zarc type vcan "
                   "&& ip link set up dev vcan-zarc'",
        "gated_capability": "the SocketCAN leg only exists inside a private network namespace",
        **vcan_namespace()}
    if probes["vcan_inside_private_netns"].get("mtu") not in (None, socketcan.FD.size):
        probes["vcan_inside_private_netns"]["status"] = (
            "available but rejected by ZARC: this kernel brings a fresh vcan up at mtu "
            + str(probes["vcan_inside_private_netns"]["mtu"]) + " while "
            "communication_socketcan.virtual_interface() requires mtu == CAN FD struct size "
            + str(socketcan.FD.size) + " (communication_socketcan.py:52-63), so the caller must "
            "set mtu 72 explicitly before the exchange runs")
    document = {"leg": "missing-optional-prerequisite", "source_commit": commit,
                "probes": probes,
                "classification": "environmental exclusion",
                "note": "None of these legs is a pass and none is a defect: the capabilities they "
                        "would exercise stay NOT RUN on this host, and this record says which "
                        "prerequisite each one is missing."}
    _json(out / "missing-prerequisites.json", document)
    return 0


LEGS = {
    "contract-topology": leg_contract_topology,
    "signals": leg_signal_outputs,
    "recording": leg_recording_replay,
    "variants": leg_variant_comparison,
    "wp13": leg_wp13_roundtrip,
    "prerequisites": leg_missing_prerequisite,
}


def main(argv):
    if len(argv) != 5 or argv[2] not in LEGS:
        print(__doc__)
        return 2
    return LEGS[argv[2]](Path(argv[1]).resolve(), Path(argv[3]).resolve(), argv[4])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
