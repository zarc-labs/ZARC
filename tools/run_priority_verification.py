# SPDX-License-Identifier: MIT
"""Execute scoped priority regressions and retain exact-checkout outcomes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import subprocess
import sys
import unittest

from tools.record_unit_execution import RecordedResult, _suite_ids, checkout_identity

GROUPS = {
    "typed_observations": (
        "tests.simulation.test_observation_native",
        "tests.simulation.test_observation_receiver",
    ),
    "communication_contracts": (
        "tests.simulation.test_transport_contracts",
        "tests.simulation.test_communication_session",
    ),
    "uart": ("tests.simulation.test_communication_uart",),
    "can": ("tests.simulation.test_can_observation", "tests.simulation.test_communication_socketcan",
            "tests.simulation.test_can_bus_lifecycle", "tests.simulation.test_communication_isotp"),
    "ethernet": ("tests.simulation.test_ethernet_link", "tests.simulation.test_ethernet_linux",
                 "tests.simulation.test_gptp_quality", "tests.simulation.test_tsn_gate",
                 "tests.simulation.test_t1s_plca"),
    "diagnostics": ("tests.simulation.test_diagnostic_workflow",
                    "tests.simulation.test_diagnostic_uds",
                    "tests.simulation.test_diagnostic_doip",
                    "tests.simulation.test_diagnostic_isotp"),
    "service_interfaces": ("tests.simulation.test_service_ipc.ServiceIPC",
                           "tests.simulation.test_service_native.NativeService.test_provider_identity_admission",
                           "tests.simulation.test_service_native.NativeService.test_common_payload_refusal",
                           "tests.simulation.test_someip_discovery",
                           "tests.simulation.test_commonapi_contract",
                           "tests.engineering_services.test_service_registry",
                           "tests.engineering_services.test_transition_contract"),
    "review_controls": ("tests.test_implementation_assessment",
                        "tests.test_unit_execution_record",
                        "tests.test_structural_coverage_gate",
                        "tests.test_aggregate_verification",
                        "tests.test_ai_assessment_review",
                        "tests.test_acceptance_verdict",
                        "tests.engineering_services.test_component_outcomes",
                        "tests.engineering_services.test_configuration_applicability"),
    "incident_regression": ("tests.local_exchange.test_incident_reproduction",
                            "tests.local_exchange.test_observation_replay"),
}


def execute(root, output):
    revision = checkout_identity(root)
    groups = {}
    for name, selectors in GROUPS.items():
        suite = unittest.defaultTestLoader.loadTestsFromNames(selectors)
        discovered = list(_suite_ids(suite))
        if not discovered or len(set(discovered)) != len(discovered):
            raise ValueError("empty or duplicate selected test inventory: " + name)
        result = unittest.TextTestRunner(verbosity=2, resultclass=RecordedResult).run(suite)
        outcomes = dict(result.outcomes)
        for identity in discovered:
            outcomes.setdefault(identity, "INCOMPLETE")
        passed = result.wasSuccessful() and all(v == "PASS" for v in outcomes.values())
        groups[name] = dict(selectors=list(selectors), discovered=len(discovered),
                            outcomes=outcomes, summary=dict(Counter(outcomes.values())),
                            development_verdict="PASS" if passed else "NOT ALL PASSED")
    if checkout_identity(root) != revision:
        raise ValueError("checkout changed during verification")
    passed = all(g["development_verdict"] == "PASS" for g in groups.values())
    manifest = subprocess.check_output(
        ["git", "rev-parse", "HEAD:docs/requirements/5.0.0/manifest.json"],
        cwd=root, text=True).strip()
    report = dict(schema="zarc.priority-execution/1", source_commit=revision,
                  requirements_manifest_blob=manifest, python=sys.version,
                  platform=platform.platform(), groups=groups,
                  development_verdict="PASS" if passed else "NOT ALL PASSED",
                  acceptance="NOT RUN", scope="SELECTED_HOST_AND_VIRTUAL_KERNEL")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    return execute(Path.cwd(), args.output)


if __name__ == "__main__":
    raise SystemExit(main())
