# SPDX-License-Identifier: Apache-2.0
"""Six-node Genesis topology identity: declared vs recorded-Studio vs binder, and the synthetic gate.

Expected values here come from the pinned specification (vendored contract blob
`83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9`) and the recorded Studio revision
`b60e3241dac3231c570d2de249052ef7a1b79b6f`, transcribed by hand into the literals below, and from
the explicit product requirement that brake and warning members stay synthetic. They are not
regenerated from the module under test.

No emulator, toolchain, firmware or session runs here. Nothing in this file demonstrates that a
Genesis bench executed; it demonstrates that the six nodes are the same six nodes and that no
report this lane can produce is allowed to claim otherwise.
"""
from copy import deepcopy
from hashlib import sha1, sha256
import json
from pathlib import Path
import unittest

from engineering.simulation import genesis_topology_identity as gti

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "genesis"
STUDIO_SNAPSHOT = FIXTURES / "studio-create-genesis-project-b60e3241d.json"
CONTRACT_PATH = (ROOT / "src" / "engineering" / "integration" / "oaif" / "contract" / "edition6"
                 / "genesis-zonal.json")

# --- pinned specification literals (transcribed by hand, not derived from the module) ----------
CONTRACT_BLOB = "83e8a3d5bf16ad705ac4ff8dd81f36a819704eb9"
CONTRACT_SHA256 = "dac1e2f2fb8bfe8514e64c590b6610566df05a6fd31eec7be30e13542a4b5dc6"
# The contract digest the vendored record itself declares, repeated on all six `deployment` rows
# (edition6/genesis-zonal.json line 1107 onward). It is not the file digest above: an attestation has
# to name the declared pin the identity report carries, which is what apply_attestation compares.
DECLARED_CONTRACT_PIN = "sha256:b490a09b7f015dc429b8942bbf13da2b033609a3d204c5fe18469b70d573434f"
CONTRACT_BYTES = 25288
DECLARED_NODES = ("central", "front-left", "front-right", "rear-left", "rear-right", "cabin")
ZONE_SYMBOLS = {"central": 0, "frontLeft": 1, "frontRight": 2, "rearLeft": 3, "rearRight": 4,
                "cabin": 5}
CENTRAL_PLATFORM = "example-linux-hpc"
ZONE_PLATFORM = "example-zephyr-mcu"
# Studio createGenesisProject, verbatim node order at lab/project.mjs:93-100.
STUDIO_NODES = ("hpc", "front-left", "front-right", "rear-left", "rear-right", "cabin")
# snapshot.ecus = nodes.map(([id,label,x,z]) => ({id, name:label, xyz:[x,.6,z], cpu:40, cost:120,
# enabled:true, capabilities:['simulation']})).
STUDIO_NODE_PROPERTIES = {"cpu": 40, "cost": 120, "enabled": True, "capabilities": ["simulation"]}
# links = nodes.slice(1).map(([id]) => ({from:'hpc', to:id, kind:'network'})).
STUDIO_EDGES = (("hpc", "front-left"), ("hpc", "front-right"), ("hpc", "rear-left"),
                ("hpc", "rear-right"), ("hpc", "cabin"))
# const placement = {motion:'hpc', pose:'hpc', drive:'rear-left', steer:'front-left',
# brake:'front-right', energy:'rear-right'}.
STUDIO_PLACEMENT = {"motion": "hpc", "pose": "hpc", "drive": "rear-left", "steer": "front-left",
                    "brake": "front-right", "energy": "rear-right"}
# The pinned contract `service` array, rows for the three synthetic members.
SYNTHETIC_PROVIDERS = {"brakeRequest": "central", "brakeFeedback": "front-left",
                       "warning": "central"}
SYNTHETIC_MEANINGS = {"brakeRequest": "simulation-only-brake-request-permille",
                      "brakeFeedback": "simulation-only-brake-feedback-permille",
                      "warning": "simulated-obstacle-warning"}
SOURCE_COMMIT = "a4e693abd132edc0f1161f75acec21f623c41ba2"


def contract_bytes():
    return CONTRACT_PATH.read_bytes()


def contract():
    return json.loads(contract_bytes().decode("utf-8"))


def snapshot():
    return json.loads(STUDIO_SNAPSHOT.read_text(encoding="utf-8"))


def git_blob(raw):
    return sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


class PinnedContractIdentityTests(unittest.TestCase):
    def test_vendored_bytes_are_the_pinned_blob_and_length(self):
        raw = contract_bytes()
        self.assertEqual(len(raw), CONTRACT_BYTES)
        self.assertEqual(sha256(raw).hexdigest(), CONTRACT_SHA256)
        self.assertEqual(git_blob(raw), CONTRACT_BLOB)

    def test_assert_contract_identity_accepts_the_pinned_bytes(self):
        document = contract()
        self.assertIs(gti.assert_contract_identity(document, contract_bytes()), document)

    def test_a_re_vendored_contract_is_a_refusal_rather_than_a_quiet_upgrade(self):
        raw = contract_bytes().replace(b'"central"', b'"centre"', 1)
        self.assertNotEqual(len(raw), CONTRACT_BYTES)
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.assert_contract_identity(json.loads(raw.decode("utf-8")), raw)
        same_length = contract_bytes().replace(b'"bool"', b'"bopl"', 1)
        self.assertEqual(len(same_length), CONTRACT_BYTES)
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.assert_contract_identity(json.loads(same_length.decode("utf-8")), same_length)

    def test_load_contract_routes_through_the_single_oaif_authority(self):
        document = gti.load_contract()
        self.assertEqual(document["contract"]["id"], "org.example.genesis.zonal")
        self.assertEqual(document["contract"]["version"], "1.0.0")
        self.assertEqual(document["format"], "oaif/6.0.0")

    def test_module_pins_agree_with_the_authority_record(self):
        from engineering.integration.oaif import authority
        row = authority.authority().row(gti.CONTRACT_RELATIVE)
        self.assertEqual(gti.CONTRACT_BLOB, row.git_blob)
        self.assertEqual(gti.CONTRACT_BYTES, row.size)
        self.assertEqual(CONTRACT_SHA256, row.sha256)
        self.assertIn(gti.CONTRACT_RELATIVE, authority.authority().executed_paths)


class DeclaredTopologyTests(unittest.TestCase):
    def setUp(self):
        self.document = contract()
        self.rows = gti.declared_topology(self.document)

    def test_declaration_names_exactly_six_nodes_in_the_pinned_order(self):
        self.assertEqual(tuple(row["id"] for row in self.rows), DECLARED_NODES)

    def test_central_is_the_only_provider_and_the_other_five_are_zone_slots(self):
        roles = {row["id"]: row["role"] for row in self.rows}
        self.assertEqual(roles["central"], "central-provider")
        self.assertEqual([roles[name] for name in DECLARED_NODES[1:]], ["zone"] * 5)

    def test_platform_labels_split_one_linux_central_from_five_zephyr_mcus(self):
        by_id = {row["id"]: row for row in self.rows}
        self.assertEqual(by_id["central"]["platform"], CENTRAL_PLATFORM)
        for zone in DECLARED_NODES[1:]:
            self.assertEqual(by_id[zone]["platform"], ZONE_PLATFORM)

    def test_every_declared_node_is_evidenced_declared_and_nothing_stronger(self):
        self.assertEqual({row["deployment_evidence"] for row in self.rows}, {"declared"})
        self.assertEqual(len({row["declared_contract_sha256"] for row in self.rows}), 1)
        for row in self.rows:
            self.assertTrue(row["declared_contract_sha256"].startswith("sha256:"))

    def test_zone_enum_symbols_bind_to_the_declared_zone_literals(self):
        # The contract's own enum spells the zone in camel case; the mapping is transcribed from
        # edition6/genesis-zonal.json `contract.types[name=Zone].symbols`, not computed here.
        literal_by_symbol = {"central": "central", "frontLeft": "front-left",
                             "frontRight": "front-right", "rearLeft": "rear-left",
                             "rearRight": "rear-right", "cabin": "cabin"}
        self.assertEqual({row["zone_symbol"] for row in self.rows}, set(ZONE_SYMBOLS.values()))
        by_id = {row["id"]: row for row in self.rows}
        for zone, symbol in ZONE_SYMBOLS.items():
            self.assertEqual(by_id[literal_by_symbol[zone]]["zone_symbol"], symbol, zone)

    def test_declared_budgets_are_the_contracts_own_numbers(self):
        by_id = {row["id"]: row for row in self.rows}
        self.assertEqual(by_id["central"]["cpu"], 4000)
        self.assertEqual(by_id["central"]["memory_bytes"], 1073741824)
        self.assertEqual(by_id["central"]["bandwidth_bps"], 100000000)
        for zone in DECLARED_NODES[1:]:
            self.assertEqual(by_id[zone]["cpu"], 1000)
            self.assertEqual(by_id[zone]["memory_bytes"], 524288)

    def test_a_fifth_or_seventh_node_is_refused_not_relabelled(self):
        for mutation in ("drop", "add"):
            tampered = deepcopy(self.document)
            if mutation == "drop":
                tampered["node"] = tampered["node"][:5]
                tampered["deployment"] = tampered["deployment"][:5]
            else:
                tampered["node"] = tampered["node"] + [dict(tampered["node"][0], id="trailer")]
                tampered["deployment"] = tampered["deployment"] + [
                    dict(tampered["deployment"][0], node="trailer")]
            with self.subTest(mutation=mutation):
                with self.assertRaises(gti.GenesisIdentityRefusal):
                    gti.declared_topology(tampered)


class StudioSnapshotTests(unittest.TestCase):
    def test_snapshot_records_the_six_nodes_and_the_five_edge_star(self):
        parsed = gti.studio_snapshot(snapshot())
        self.assertEqual(tuple(parsed["node_ids"]), STUDIO_NODES)
        self.assertEqual(tuple(tuple(edge) for edge in parsed["edges"]), STUDIO_EDGES)
        self.assertEqual(parsed["placements"], STUDIO_PLACEMENT)

    def test_snapshot_fixture_matches_the_transcribed_studio_literals(self):
        record = snapshot()
        self.assertEqual(record["commit"], gti.STUDIO_COMMIT)
        self.assertEqual(record["source"], gti.STUDIO_SOURCE)
        self.assertIs(record["recorded"], True)
        self.assertEqual(len(record["nodes"]), 6)
        self.assertEqual(len(record["links"]), 5)
        for node in record["nodes"]:
            for key, value in STUDIO_NODE_PROPERTIES.items():
                self.assertEqual(node[key], value, node["id"] + "." + key)

    def test_snapshot_digest_is_stable_and_pin_shaped(self):
        first = gti.studio_snapshot(snapshot())["recorded_digest"]
        second = gti.studio_snapshot(snapshot())["recorded_digest"]
        self.assertEqual(first, second)
        self.assertTrue(first.startswith("sha256:"))

    def test_snapshot_rejects_a_seventh_node_and_a_zone_to_zone_edge(self):
        extra = snapshot()
        extra["nodes"].append({"id": "trailer", "name": "x", "xyz": [0, 0.6, 0], "cpu": 40,
                               "cost": 120, "enabled": True, "capabilities": ["simulation"]})
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.studio_snapshot(extra)
        meshed = snapshot()
        meshed["links"][0] = {"from": "front-left", "to": "front-right", "kind": "network"}
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.studio_snapshot(meshed)
        widened = snapshot()
        widened["nodes"][1]["capabilities"] = ["simulation", "actuation"]
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.studio_snapshot(widened)


class VocabularyBridgeTests(unittest.TestCase):
    def setUp(self):
        self.report = gti.identity_report(contract(), snapshot())

    def test_central_and_hpc_are_one_slot_and_no_other_alias_exists(self):
        aliased = [row for row in self.report["nodes"] if row["aliased"]]
        self.assertEqual(len(aliased), 1)
        self.assertEqual(aliased[0]["contract_id"], "central")
        self.assertEqual(aliased[0]["studio_id"], "hpc")
        self.assertEqual(self.report["counts"]["aliases"], 1)
        self.assertEqual(self.report["counts"]["zones_matching_verbatim"], 5)

    def test_binder_vocabulary_follows_studio_and_excludes_the_contract_literal(self):
        from engineering.simulation.genesis_deployment import GENESIS_NODES, GENESIS_ZONES
        self.assertEqual(set(GENESIS_ZONES), set(DECLARED_NODES[1:]))
        self.assertEqual(GENESIS_NODES, set(GENESIS_ZONES) | {"hpc"})
        self.assertNotIn("central", GENESIS_NODES)

    def test_capture_and_scenario_vocabularies_are_zones_only(self):
        from engineering.simulation.genesis_capture import ROLES as CAPTURE_ROLES
        from engineering.simulation.genesis_scenario import ROLES as SCENARIO_ROLES
        from engineering.simulation.genesis_diagnostics import REQUIRED_NODES
        self.assertEqual(tuple(CAPTURE_ROLES), DECLARED_NODES[1:])
        self.assertEqual(tuple(SCENARIO_ROLES), DECLARED_NODES[1:])
        self.assertEqual(REQUIRED_NODES, set(DECLARED_NODES[1:]) | {"hpc"})

    def test_scoped_virtual_links_reproduce_the_star_and_no_more(self):
        by_id = {row["contract_id"]: row for row in self.report["nodes"]}
        self.assertEqual(by_id["central"]["scoped_virtual_links"], list(DECLARED_NODES[1:]))
        for zone in DECLARED_NODES[1:]:
            self.assertEqual(by_id[zone]["scoped_virtual_links"], ["central"])
        self.assertEqual(self.report["counts"]["studio_edges"], 5)

    def test_report_neither_invents_a_seventh_node_nor_drops_one(self):
        self.assertEqual([row["contract_id"] for row in self.report["nodes"]], list(DECLARED_NODES))
        self.assertEqual([row["studio_id"] for row in self.report["nodes"]], list(STUDIO_NODES))


class ClaimClassTests(unittest.TestCase):
    def setUp(self):
        self.report = gti.identity_report(contract(), snapshot())

    def test_the_four_claim_classes_are_named_and_ordered(self):
        self.assertEqual(gti.CLAIM_CLASSES,
                         ("platform_description", "modeled", "executed", "unavailable"))
        self.assertEqual(self.report["claim_class_order"], list(gti.CLAIM_CLASSES))

    def test_every_execution_axis_is_unavailable_before_any_attestation(self):
        for row in self.report["nodes"]:
            self.assertEqual(row["claim_classes"]["executed"], "unavailable", row["contract_id"])
            self.assertIn("no run observed", row["claim_classes"]["unavailable"])
        self.assertEqual(self.report["status"], "DECLARED_ONLY")
        self.assertEqual(self.report["acceptance"], "NOT RUN")

    def test_classes_are_never_merged_into_one_field(self):
        for row in self.report["nodes"]:
            self.assertEqual(set(row["claim_classes"]), set(gti.CLAIM_CLASSES))
            self.assertGreater(len(set(row["claim_classes"].values())), 1,
                               "a node collapsed its claim classes into one verdict")

    def test_unsupported_models_and_limits_are_recorded_not_dropped(self):
        items = {row["item"] for row in self.report["unsupported"]}
        self.assertIn("genesis-hpc buildability as a Zephyr application", items)
        self.assertIn("common virtual clock across Renode and QEMU", items)
        self.assertIn("physical GPIO readback, actuation, safety or timing", items)

    def test_authorization_tokens_stay_fail_closed(self):
        authorization = self.report["authorization"]
        self.assertEqual(authorization, {
            "consumer_cutover": "NOT_AUTHORIZED", "normative_admission": "NOT_APPROVED",
            "release_authorization": "NOT_GRANTED", "rights_clearance": "NOT_RECORDED",
            "independent_review": "NOT_RUN", "upstream_status": "CONTRACT_REVIEW_CANDIDATE"})

    def test_an_empty_or_unpinned_attestation_upgrades_nothing(self):
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.apply_attestation(self.report, b"{}", "sha256:" + "0" * 64)
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.apply_attestation(self.report, b"", "sha256:" + "0" * 64)
        for row in self.report["nodes"]:
            self.assertEqual(row["claim_classes"]["executed"], "unavailable")

    def test_a_recorded_origin_attestation_is_refused_by_name(self):
        raw = attestation(observed=["central"], environment="recorded")
        with self.assertRaises(gti.GenesisIdentityRefusal) as caught:
            gti.apply_attestation(gti.identity_report(contract(), snapshot()), raw, pin(raw))
        self.assertIn("recorded fixtures", str(caught.exception))

    def test_an_attestation_naming_an_undeclared_node_is_refused(self):
        raw = attestation(observed=["central", "trailer"])
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.apply_attestation(gti.identity_report(contract(), snapshot()), raw, pin(raw))

    def test_a_partial_attestation_marks_the_rest_unavailable_instead_of_silent(self):
        raw = attestation(observed=["central"])
        upgraded = gti.apply_attestation(gti.identity_report(contract(), snapshot()), raw, pin(raw))
        self.assertEqual(upgraded["status"], "PARTIALLY_ATTESTED")
        self.assertEqual(upgraded["unattested_nodes"],
                         ["cabin", "front-left", "front-right", "rear-left", "rear-right"])
        by_id = {row["contract_id"]: row for row in upgraded["nodes"]}
        self.assertEqual(by_id["central"]["claim_classes"]["executed"],
                         "hosted-run attestation, digest-pinned")
        for name in upgraded["unattested_nodes"]:
            self.assertEqual(by_id[name]["claim_classes"]["executed"], "unavailable")

    def test_a_six_node_attestation_still_keeps_the_hardware_refusal_token(self):
        raw = attestation(observed=list(DECLARED_NODES))
        upgraded = gti.apply_attestation(gti.identity_report(contract(), snapshot()), raw, pin(raw))
        self.assertEqual(upgraded["status"], "ATTESTED_SIX_NODE")
        self.assertNotIn("unattested_nodes", upgraded)
        self.assertTrue(upgraded["physical_hil_claim"].startswith("UNAVAILABLE:"))


def attestation(observed, environment="hosted"):
    return json.dumps({
        "schema": "zarc.genesis-run-attestation/1", "environment": environment,
        "contract_path": gti.CONTRACT_RELATIVE, "contract_sha256": DECLARED_CONTRACT_PIN,
        "source_commit": SOURCE_COMMIT,
        "tool_versions": {"renode": "captured-in-hosted-ci", "zephyr": "captured-in-hosted-ci",
                          "zephyr_sdk": "captured-in-hosted-ci"},
        "artifact_sha256": {name + "/image": "2" * 64 for name in observed},
        "observed_nodes": observed,
    }, sort_keys=True).encode("utf-8")


def pin(raw):
    return "sha256:" + sha256(raw).hexdigest()


class SyntheticActuationPropertyTests(unittest.TestCase):
    """The mandate's explicit property: brake and warning stay synthetic. Asserted, not prose."""

    def setUp(self):
        self.document = contract()
        self.rows = {row["member"]: row for row in gti.synthetic_member_audit(self.document)}

    def test_all_three_members_are_present_read_only_and_simulation_marked(self):
        self.assertEqual(set(self.rows), set(gti.SYNTHETIC_ACTUATION_MEMBERS))
        for name, row in self.rows.items():
            self.assertIs(row["physical_actuation_path"], False, name)
            self.assertEqual(row["access"], "read", name)
            self.assertEqual(row["meaning"], SYNTHETIC_MEANINGS[name], name)
            self.assertEqual(row["claim_class"], "platform_description", name)

    def test_providers_are_declared_virtual_nodes(self):
        providers = {row["member"]: row["provider"] for row in self.document["service"]}
        for name, expected in SYNTHETIC_PROVIDERS.items():
            self.assertEqual(providers[name], expected, name)
            self.assertIn(providers[name], DECLARED_NODES)

    def test_mapped_targets_never_name_an_actuation_surface(self):
        for name in gti.SYNTHETIC_ACTUATION_MEMBERS:
            for target in self.rows[name]["mapped_targets"]:
                self.assertNotIn(target, gti.PHYSICAL_ACTUATION_TARGETS, name + " -> " + target)

    def test_losing_the_simulation_only_marker_is_a_refusal(self):
        tampered = deepcopy(self.document)
        for member in tampered["contract"]["members"]:
            if member["name"] == "brakeRequest":
                member["meaning"] = "brake-request-permille"
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.synthetic_member_audit(tampered)

    def test_write_access_on_a_brake_member_is_a_refusal(self):
        tampered = deepcopy(self.document)
        for member in tampered["contract"]["members"]:
            if member["name"] == "brakeRequest":
                member["access"] = "write"
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.synthetic_member_audit(tampered)

    def test_a_physical_actuation_binding_is_a_refusal(self):
        # Of the three synthetic members, the vendored contract maps only `warning`: its `mapping`
        # array is speed x2, frontLeftDistance, frontRightDistance, rearLeftWheelSpeed,
        # rearRightWheelSpeed, warning and requestDiagnostics -- there is no brakeRequest row, so
        # tampering one was a no-op and the gate below had nothing to refuse. The guard assertion
        # keeps this case from going vacuous again if the record is ever re-pinned.
        tampered = deepcopy(self.document)
        bound = [row for row in tampered["mapping"] if row["member"] == "warning"]
        self.assertTrue(bound, "the pinned contract no longer maps a synthetic member")
        for row in bound:
            row["target"] = "brake-actuator"
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.synthetic_member_audit(tampered)

    def test_assert_no_physical_actuation_passes_the_honest_report_and_refuses_a_tampered_one(self):
        report = gti.identity_report(self.document, snapshot())
        self.assertIs(gti.assert_no_physical_actuation(report), report)
        actuating = deepcopy_report(report)
        actuating["synthetic_members"][0]["physical_actuation_path"] = True
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.assert_no_physical_actuation(actuating)
        claimed = deepcopy_report(report)
        claimed["physical_hil_claim"] = "Hardware in the loop demonstrated"
        with self.assertRaises(gti.GenesisIdentityRefusal):
            gti.assert_no_physical_actuation(claimed)


def deepcopy_report(report):
    document = json.loads(json.dumps(report, default=str))
    return document


if __name__ == "__main__":
    unittest.main()
