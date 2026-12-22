# SPDX-License-Identifier: Apache-2.0
"""Programme E04 — read-only verification of existing ZARC identity behavior.

Wave-1 scope (plan §7.4): this module verifies the CURRENT ZARC identity and
artifact-chain behavior that the shared project identity design in
``docs/governance/prog-e/e04-project-identity.md`` builds on. It changes no
production code. Repository fixtures and published documents are only read;
every write goes to a temporary directory. ``GAP_REGISTER`` below maps each
cross-repo handshake point (H0-H8) from the design document to current
reality (implemented / partial / missing), and
``test_gap_register_matches_design_document`` keeps the register and the
design document in agreement.

Run with ``PYTHONPATH=src`` from the worktree root (editable-install hazard).
"""
import hashlib
from copy import deepcopy
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from engineering.local_exchange import studio_project, studio_protocol, studio_recording, studio_sessions
from engineering.local_exchange.incident_reproduction import build_reproduction
from engineering.local_exchange.model import load_workspace
from engineering.local_exchange.observation_replay import replay
from engineering.local_exchange.package_integrity import check_correspondence
from engineering.local_exchange.provenance import assess_provenance
from engineering.local_exchange.registry import SchemaError, SchemaRegistry
from engineering.local_exchange.serialization import canonical_bytes, sha256_file, sha256_object, write_json
from engineering.local_exchange.studio_capture_view import CaptureView
from engineering.local_exchange.trace_integrity import assess_trace_integrity
from engineering.platform.configuration_identity import STAGES, reconcile_identities
from engineering.platform.local_build_identity import collect_built_identity
from engineering.services import evidence
from simulation.renode.lab import CASES

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_FIXTURE = ROOT / "tests" / "fixtures" / "local-engineering" / "supplier-workspace"
PROTOCOL_DOCUMENT = ROOT / "interfaces" / "schemas" / "studio-bridge" / "provider-protocol.json"
DESIGN_DOC = ROOT / "docs" / "governance" / "prog-e" / "e04-project-identity.md"

# Gap register: each design handshake point (e04-project-identity.md §4)
# mapped to current reality, with the verified evidence behind the status.
GAP_REGISTER = {
    "H0": {
        "status": "implemented",
        "evidence": ("studio_protocol.advertisement/negotiate over the published "
                     "interfaces/schemas/studio-bridge/provider-protocol.json; "
                     "test_studio_protocol_advertisement_and_negotiation, "
                     "test_host_readiness_publishes_negotiated_state"),
    },
    "H1": {
        "status": "missing",
        "evidence": ("Studio project persistence (lab/project.mjs, C02 PR #634 open) "
                     "has no zarc_identity pin block; PENDING merged C02 #634. "
                     "ZARC-side pins verified by test_workspace_fixture_loads_with_pinned_digests"),
    },
    "H2": {
        "status": "missing",
        "evidence": ("built-stage identity records exist in ZARC "
                     "(configuration_identity + local_build_identity, verified by "
                     "test_configuration_identity_chain and test_built_stage_digests) "
                     "but Studio does not consume them; PENDING merged C13 #639"),
    },
    "H3": {
        "status": "missing",
        "evidence": ("deployed stage identity is carried by the ZARC stage chain with "
                     "deployment_authority=False; Studio surfacing PENDING merged C13 #639"),
    },
    "H4": {
        "status": "partial",
        "evidence": ("provider-bridge handshake carries the protocol version only, not a "
                     "project identity echo; PENDING merged B09 #1354. Verified by "
                     "test_studio_protocol_advertisement_and_negotiation"),
    },
    "H5": {
        "status": "partial",
        "evidence": ("trace_integrity/provenance/change_impact implemented and clean on the "
                     "pinned fixture (test_supplier_fixture_trace_and_provenance_are_clean); "
                     "Studio diagnostics not bound; PENDING merged C13 #639"),
    },
    "H6": {
        "status": "partial",
        "evidence": ("studio_recording seal (header source_commit, footer sha256) verified by "
                     "test_studio_recording_seal_footer_and_revision_pin; Studio sessions do "
                     "not verify the seal; PENDING merged C02 #634 + C13 #639"),
    },
    "H7": {
        "status": "missing",
        "evidence": ("observation_replay binds reproduction_sha256 and forces fixture origin "
                     "(test_reproduction_and_replay_pins); Studio replay sessions not bound; "
                     "PENDING merged C13 #639"),
    },
    "H8": {
        "status": "missing",
        "evidence": ("verification envelopes (services/evidence, package_integrity, "
                     "self-pinned identity reports) verified by test_verification_record_seal_and_verify "
                     "and test_exchange_package_manifest_correspondence; Studio verification "
                     "view not bound; PENDING merged C13 #639"),
    },
}


def capture_row(mode, variant, **changes):
    row = {"schema": "zarc.multi-ecu-observation/1", "mode": mode, "variant": variant,
           "role": "sensor", "quality": "UNVERIFIED_OBSERVATION", "environment": "SIL",
           "acceptance": "NOT RUN", "reverse_authority": False,
           "clock_domain": "sensor.device-uptime", "lifecycle": "READY", "observation": None}
    row.update(changes)
    return row


def recording_row(tick):
    return {"source": "uart", "provider": "UART_REPLAY", "clock": "DEVICE_UPTIME_MS",
            "domain": "body.device-uptime", "tick": tick, "signal": "duty", "unit": "%",
            "value": tick % 101, "quality": "UNVERIFIED_OBSERVATION"}


class WorkspacePinTests(unittest.TestCase):
    """Configuration-stage identity: manifest pins, schema pins, trace, provenance."""

    def test_workspace_fixture_loads_with_pinned_digests(self):
        workspace = load_workspace(WORKSPACE_FIXTURE)
        self.assertEqual(workspace.load_errors, [])
        self.assertEqual(workspace.workspace_id, "WS-H0-SYNTHETIC-001")
        self.assertEqual(workspace.configuration_id, "CFG-H0-001")
        self.assertEqual(workspace.profiles, ["H0", "P-INTEROP"])
        self.assertTrue(workspace.files)
        for record in workspace.files:
            self.assertIsNotNone(record.actual_sha256)
            self.assertEqual(record.actual_sha256, record.declared_sha256)

    def test_tampered_workspace_file_is_refused_without_touching_the_fixture(self):
        before = sha256_file(WORKSPACE_FIXTURE / "needs.json")
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "workspace"
            shutil.copytree(WORKSPACE_FIXTURE, copy)
            (copy / "needs.json").write_bytes((copy / "needs.json").read_bytes() + b" ")
            workspace = load_workspace(copy)
            codes = {error["code"] for error in workspace.load_errors}
            self.assertIn("DIGEST_MISMATCH", codes)
        self.assertEqual(sha256_file(WORKSPACE_FIXTURE / "needs.json"), before)

    def test_schema_registry_pins_exact_bytes_and_majors(self):
        registry = SchemaRegistry()
        schemas = registry.all_schemas()
        self.assertGreaterEqual(len(schemas), 12)
        for resolved in schemas.values():
            self.assertEqual(resolved.sha256, sha256_file(resolved.path))
        with self.assertRaises(SchemaError) as raised:
            registry.resolve("zarc.workspace/2.0.0")
        self.assertEqual(raised.exception.code, "SCHEMA_INCOMPATIBLE")

    def test_supplier_fixture_trace_and_provenance_are_clean(self):
        workspace = load_workspace(WORKSPACE_FIXTURE)
        self.assertEqual(assess_trace_integrity(workspace), [])
        inventories = [(path, document) for path, document in workspace.role("inventory")]
        self.assertTrue(inventories)
        result = assess_provenance(workspace.manifest, inventories)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["source_authenticity"], "NOT VERIFIED")
        self.assertEqual(result["acceptance"], "NOT RUN")


class VerificationRecordTests(unittest.TestCase):
    """Verification-stage identity: sealed development result envelopes."""

    def test_verification_record_seal_and_verify(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "observation.json").write_text('{"value": 1}', encoding="utf-8")
            configuration = {"profile": "H0", "target": "ecu"}
            record = evidence.record(root, identity="EVD-E04-1", configuration=configuration,
                                     observations=["observation.json"], source_commit="a" * 40,
                                     environment="SIL", state="PASS")
            self.assertEqual(record["schema"], "zarc.verification-record/1")
            self.assertEqual(record["configuration_sha256"], sha256_object(configuration))
            self.assertEqual(record["source_commit"], "a" * 40)
            self.assertEqual(record["acceptance"], "NOT RUN")
            self.assertEqual(record["conformance"], "C0")
            self.assertEqual(record["artifacts"]["observation.json"]["sha256"],
                             sha256_file(root / "observation.json"))
            write_json(root / "record.json", record)
            trusted = sha256_file(root / "record.json")
            verified = evidence.verify(root, trusted)
            self.assertEqual(verified["integrity"], "PASS")
            self.assertEqual(verified["acceptance"], "NOT RUN")
            with self.assertRaises(ValueError):
                evidence.verify(root, "b" * 64)
            (root / "observation.json").write_text('{"value": 2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "artifact integrity mismatch"):
                evidence.verify(root, trusted)
            with self.assertRaises(ValueError):
                evidence.record(root, identity="bad identity!", configuration=configuration,
                                observations=["observation.json"], source_commit="a" * 40,
                                environment="SIL", state="PASS")
            with self.assertRaises(ValueError):
                evidence.record(root, identity="EVD-E04-2", configuration=configuration,
                                observations=["observation.json"], source_commit="short",
                                environment="SIL", state="PASS")


class ConfigurationIdentityChainTests(unittest.TestCase):
    """Build/deployment-stage identity: five-stage chain, pins, self-sealed report."""

    def setUp(self):
        stages = {}
        records = []
        for index, stage in enumerate(STAGES):
            allocation = {"origin": "src-" + stage, "organization": "org-e04", "scope": "lab",
                          "max_age_ms": 1000, "configuration_sha256": str(index) * 64,
                          "image_sha256": "a" * 64 if index >= 2 else None,
                          "components": {"svc": "b" * 64}}
            stages[stage] = allocation
            records.append({"controller": "ecu-1", "stage": stage,
                            **{k: deepcopy(v) for k, v in allocation.items() if k != "max_age_ms"},
                            "captured_ms": 990, "uncertainty_ms": 5, "quality": "VALID"})
        self.plan = {"schema": "zarc.configuration-identity-plan/1", "configuration": "cfg-e04",
                     "controllers": [{"id": "ecu-1", "stages": stages}]}
        self.evidence = {"schema": "zarc.configuration-identity-evidence/1",
                         "configuration": "cfg-e04", "plan_sha256": sha256_object(self.plan),
                         "records": records}

    def reconcile(self, **overrides):
        args = {"expected_plan_sha256": sha256_object(self.plan),
                "expected_evidence_sha256": sha256_object(self.evidence), "as_of_ms": 1000}
        return reconcile_identities(self.plan, self.evidence, **{**args, **overrides})

    def test_five_stage_chain_matches_and_report_self_pins(self):
        self.assertEqual(list(STAGES), ["intended", "configured", "built", "deployed", "observed"])
        report = self.reconcile()
        self.assertEqual(report["result"], "MATCH")
        self.assertFalse(report["deployment_authority"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        self.assertEqual(report["source_authentication"], "NOT RUN")
        self.assertEqual(report["report_sha256"],
                         sha256_object({k: v for k, v in report.items() if k != "report_sha256"}))

    def test_tampered_observation_holds_and_pin_mismatch_refuses(self):
        self.evidence["records"][2]["image_sha256"] = "c" * 64
        report = self.reconcile()
        self.assertEqual(report["result"], "HOLD")
        self.assertIn("IDENTITY_MISMATCH", {finding["code"] for finding in report["findings"]})
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.reconcile(expected_evidence_sha256="0" * 64)

    def test_built_stage_digests_computed_from_local_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            component = root / "svc.bin"
            component.write_bytes(b"\x01\x02\x03")
            configuration = root / "config.json"
            configuration.write_text('{"profile": "H0"}', encoding="utf-8")
            manifest = {"schema": "zarc.local-build-inventory/1", "controller": "ecu-1",
                        "origin": "build-lab", "organization": "org-e04", "scope": "lab",
                        "components": ["svc"]}
            record = collect_built_identity(manifest,
                                            expected_manifest_sha256=sha256_object(manifest),
                                            configuration_path=configuration, image_path=None,
                                            component_paths={"svc": component},
                                            captured_ms=10, uncertainty_ms=1)
            self.assertEqual(record["stage"], "built")
            self.assertEqual(record["quality"], "VALID")
            self.assertEqual(record["components"]["svc"], hashlib.sha256(b"\x01\x02\x03").hexdigest())
            self.assertEqual(record["configuration_sha256"], sha256_file(configuration))
            self.assertIsNone(record["image_sha256"])
            component.write_bytes(b"\x09")
            changed = collect_built_identity(manifest,
                                             expected_manifest_sha256=sha256_object(manifest),
                                             configuration_path=configuration, image_path=None,
                                             component_paths={"svc": component},
                                             captured_ms=11, uncertainty_ms=1)
            self.assertNotEqual(changed["components"]["svc"], record["components"]["svc"])
            with self.assertRaisesRegex(ValueError, "invalid pinned build inventory"):
                collect_built_identity(manifest, expected_manifest_sha256="0" * 64,
                                       configuration_path=configuration, image_path=None,
                                       component_paths={"svc": component},
                                       captured_ms=12, uncertainty_ms=1)


class ExchangePackageTests(unittest.TestCase):
    """Exchange-artifact identity: H0 manifest correspondence is fail-closed."""

    def test_exchange_package_manifest_correspondence(self):
        declaration = {"declaration_id": "CD-E04", "level": "C0", "configuration_id": "CFG-E04",
                       "requirement_set": "requirements-v3.0.0", "evidence_ids": [], "verdicts": []}
        manifest = {"schema_registry": [{"schema_id": "schema-e04", "sha256": "a" * 64}],
                    "artifacts": [{"artifact_id": "ART-CONFORMANCE", "path": "artifacts/conformance.json",
                                   "role": "conformance"},
                                  {"artifact_id": "ART-RESULT", "path": "artifacts/result.json",
                                   "role": "validation"}],
                    "evidence": [{"evidence_id": "EVD-E04", "artifact_id": "ART-RESULT", "claimed": False}],
                    "configuration_id": "CFG-E04", "requirement_set": "requirements-v3.0.0",
                    "conformance": {"declaration_id": "CD-E04", "level": "C0",
                                    "declaration_artifact": "artifacts/conformance.json",
                                    "evidence_ids": [], "verdicts": []}}
        records = [("schema-e04", "a" * 64)]
        self.assertEqual(check_correspondence(manifest, records, declaration), [])
        manifest["evidence"][0]["artifact_id"] = "absent"
        codes = {row["code"] for row in check_correspondence(manifest, records, declaration)}
        self.assertIn("EVIDENCE_SOURCE_UNRESOLVED", codes)
        manifest["evidence"][0]["artifact_id"] = "ART-RESULT"
        records[0] = ("schema-e04", "b" * 64)
        codes = {row["code"] for row in check_correspondence(manifest, records, declaration)}
        self.assertIn("SCHEMA_CORRESPONDENCE", codes)


class StudioHandshakeTests(unittest.TestCase):
    """Cross-repo handshake: provider-bridge advertisement, negotiation, readiness."""

    def test_studio_protocol_advertisement_and_negotiation(self):
        document = studio_protocol.advertisement()
        self.assertEqual(document["schema"], "zarc.studio-provider-bridge-protocol/1")
        self.assertEqual(document["protocol_version"], "1.0.0")
        self.assertEqual(document["compatibility"], "exact_major_within_supported_range")
        self.assertEqual(document["acceptance"], "NOT RUN")
        # The published document on disk is the single definition the Studio
        # supervisor reads; a damaged copy is refused, never repaired.
        self.assertEqual(json.loads(PROTOCOL_DOCUMENT.read_text(encoding="utf-8")), document)
        advertised = studio_protocol.advertise()
        self.assertEqual(advertised["protocol_version"], "1.0.0")
        self.assertEqual(studio_protocol.negotiate("1.0.0")["state"], "compatible")
        self.assertEqual(studio_protocol.negotiate(None)["state"], "absent")
        self.assertEqual(studio_protocol.negotiate("1.x")["state"], "invalid")
        self.assertEqual(studio_protocol.negotiate("2.0.0")["state"], "incompatible")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "provider-protocol.json"
            damaged = deepcopy(document)
            damaged["acceptance"] = "PASS"
            path.write_text(json.dumps(damaged), encoding="utf-8")
            with self.assertRaises(ValueError):
                studio_protocol.advertisement(path)

    def test_host_readiness_publishes_negotiated_state(self):
        readiness = studio_sessions.host_readiness()
        self.assertEqual(readiness["schema"], "zarc.studio-host-readiness/1")
        self.assertEqual(readiness["protocol_version"], "1.0.0")
        self.assertEqual(readiness["protocol_compatibility"]["state"], "absent")
        self.assertEqual(readiness["acceptance"], "NOT RUN")
        self.assertEqual(readiness["native_execution"], "NOT RUN")
        stated = studio_sessions.host_readiness("1.0.0")
        self.assertEqual(stated["protocol_compatibility"]["state"], "compatible")


class RecordingReplayTests(unittest.TestCase):
    """Recording/replay identity: sealed recordings, reproduction pins, capture modes."""

    def test_studio_recording_seal_footer_and_revision_pin(self):
        revision = "a" * 40
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.jsonl"
            result = studio_recording.record(path, [[recording_row(tick) for tick in range(3)]],
                                             revision, revision_state="MEASURED")
            self.assertEqual(result["rows"], 3)
            lines = path.read_bytes().splitlines()
            header = json.loads(lines[0])
            self.assertEqual(header["schema"], "zarc.studio-recording/2")
            self.assertEqual(header["source_commit"], revision)
            self.assertEqual(header["source_revision_state"], "MEASURED")
            self.assertEqual(header["acceptance"], "NOT RUN")
            self.assertFalse(header["reverse_authority"])
            footer = json.loads(lines[-1])
            self.assertEqual(footer["rows"], 3)
            self.assertEqual(footer["sha256"],
                             hashlib.sha256(b"\n".join(lines[:-1]) + b"\n").hexdigest())
            queried = studio_recording.query(path)
            self.assertEqual(queried["recording"]["sha256"], result["sha256"])
            path.write_bytes(path.read_bytes() + b"\n")
            with self.assertRaises(ValueError):
                studio_recording.query(path)
            with self.assertRaisesRegex(ValueError, "Invalid source revision"):
                studio_recording.record(Path(directory) / "bad.jsonl", [[recording_row(1)]],
                                        "not-a-commit", revision_state="MEASURED")

    def test_studio_recording_placeholder_revision_is_disclosed(self):
        """A placeholder revision seals only under an explicit PLACEHOLDER state."""
        placeholder = "0" * 40
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "placeholder.jsonl"
            result = studio_recording.record(path, [[recording_row(1)]],
                                             placeholder, revision_state="PLACEHOLDER")
            header = json.loads(path.read_bytes().splitlines()[0])
            self.assertEqual(header["source_commit"], placeholder)
            self.assertEqual(header["source_revision_state"], "PLACEHOLDER")
            self.assertEqual(studio_recording.query(path)["recording"]
                             ["source_revision_state"], "PLACEHOLDER")
            self.assertEqual(result["source_revision_state"], "PLACEHOLDER")
            mismatched = Path(directory) / "mismatched.jsonl"
            with self.assertRaisesRegex(ValueError, "cannot be declared MEASURED"):
                studio_recording.record(mismatched, [[recording_row(1)]],
                                        placeholder, revision_state="MEASURED")
            fabricated = Path(directory) / "fabricated.jsonl"
            with self.assertRaisesRegex(ValueError, "all-zero placeholder"):
                studio_recording.record(fabricated, [[recording_row(1)]],
                                        "a" * 40, revision_state="PLACEHOLDER")
            invalid = Path(directory) / "invalid-state.jsonl"
            with self.assertRaisesRegex(ValueError, "Invalid source revision state"):
                studio_recording.record(invalid, [[recording_row(1)]],
                                        "a" * 40, revision_state="ESTIMATED")

    def test_capture_view_identity_modes(self):
        view = CaptureView("LIVE_CAPTURE", "baseline")
        with self.assertRaises(ValueError):
            view.append(capture_row("RECORDED_REPLAY", "baseline"))
        view.append(capture_row("LIVE_CAPTURE", "baseline"))
        snapshot = view.snapshot()
        self.assertEqual(snapshot["freshness"], "PROVISIONAL")
        self.assertEqual(snapshot["nodes"]["sensor"]["lifecycle"], "READY")
        self.assertEqual(snapshot["acceptance"], "NOT RUN")
        self.assertFalse(snapshot["reverse_authority"])
        view.finish(False)
        self.assertEqual(view.snapshot()["freshness"], "STALE")

    def test_reproduction_and_replay_pins(self):
        record = {"schema": "zarc.incident-observations/1", "incident_id": "E04-1",
                  "recorder": {"id": "fixture", "version": "1", "record_ref": "R1",
                               "record_sha256": "a" * 64},
                  "clock": {"id": "logical", "ticks_per_second": 1000},
                  "observations": [{"id": "sample", "tick": 100, "valid": True, "value": 7},
                                   {"id": "hidden", "image": "not-exported"}]}
        policy = {"schema": "zarc.incident-disclosure/1", "id": "P-E04", "purpose": "regression",
                  "record_sha256": sha256_object(record), "approved_stimuli": ["sample"],
                  "model": {"id": "observation-fixture", "version": "1", "sha256": "b" * 64,
                            "limitations": ["Synthetic logical time only."]}}
        pin = sha256_object(policy)
        package = build_reproduction(record, policy, authorized_policy_sha256=pin)
        result = replay(record, policy, authorized_policy_sha256=pin, binding="json", max_age=2)
        self.assertEqual(result["body"]["schema"], "zarc.synthetic-observation-replay/1")
        self.assertEqual(result["body"]["reproduction_sha256"], package["sha256"])
        self.assertEqual(result["sha256"], sha256_object(result["body"]))
        self.assertEqual(result["body"]["acceptance"], "NOT RUN")
        self.assertEqual({row["origin"] for row in result["body"]["outputs"]}, {"fixture"})
        self.assertNotIn("not-exported", str(result))
        record["observations"][0]["value"] = 8
        with self.assertRaises(ValueError):
            replay(record, policy, authorized_policy_sha256=pin, binding="json", max_age=2)

    def test_studio_project_identity_validation(self):
        # Execution-stage pin: a project binds one full 40-hex source commit;
        # seals are canonical-digest envelopes; invalid identities are refused.
        value = {"schema": studio_project.SCHEMA, "name": "E04 project",
                 "source_commit": "a" * 40, "cases": [CASES[0]], "timeout": 60}
        project = studio_project.project(value)
        self.assertEqual(project["source_commit"], "a" * 40)
        sealed = studio_project.seal({"x": 1})
        self.assertEqual(sealed["record_sha256"],
                         hashlib.sha256(canonical_bytes({"x": 1})).hexdigest())
        for changes in ({"source_commit": "short"}, {"name": ""}, {"cases": []},
                        {"timeout": 0}, {"schema": "other/1"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    studio_project.project({**value, **changes})


class GapRegisterTests(unittest.TestCase):
    """The gap register and the design document must stay in agreement."""

    def test_gap_register_matches_design_document(self):
        text = DESIGN_DOC.read_text(encoding="utf-8")
        self.assertIn("tests/test_e04_project_identity.py", text)
        self.assertIn("No-manual-file-moving workflow contract", text)
        rows = [match.group(0) for match in
                re.finditer(r"^\| H\d+ \|.*$", text, flags=re.MULTILINE)]
        document_ids = {row.split("|")[1].strip() for row in rows}
        self.assertEqual(document_ids, set(GAP_REGISTER))
        for line in rows:
            handshake = line.split("|")[1].strip()
            status_cell = line.rstrip("|").split("|")[-1].strip()
            entry = GAP_REGISTER[handshake]
            self.assertIn(entry["status"], ("implemented", "partial", "missing"))
            self.assertTrue(entry["evidence"])
            self.assertTrue(status_cell.startswith(entry["status"]),
                            f"{handshake} document status {status_cell!r} disagrees with "
                            f"register status {entry['status']!r}")

    def test_register_statuses_cover_all_nine_handshake_points(self):
        self.assertEqual(sorted(GAP_REGISTER), ["H0", "H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"])
        implemented = [key for key, entry in GAP_REGISTER.items() if entry["status"] == "implemented"]
        self.assertEqual(implemented, ["H0"])


if __name__ == "__main__":
    unittest.main()