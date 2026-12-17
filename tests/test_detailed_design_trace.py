"""Negative regressions for detailed-design trace section parsing."""
# SPDX-License-Identifier: Apache-2.0
import unittest
from copy import deepcopy

from engineering.tooling.architecture.check_detailed_design_trace import sections, ids, index, check, check_icd_dispositions


class DetailedDesignTraceTests(unittest.TestCase):
    def test_component_refs(self):
        doc = "## CMP-001 — Example\n\nAllocated entries (2): ZARC-PL-001, ZARC-PL-001.1.\n"
        self.assertEqual(sections(doc, "component")["CMP-001"][0], {"ZARC-PL-001", "ZARC-PL-001.1"})

    def test_icd_refs(self):
        doc = "## ICD-001 — INT-001: Example\n**Primary allocation (1):** ZARC-PL-001.\n"
        self.assertEqual(sections(doc, "interface")["INT-001"][0], {"ZARC-PL-001"})

    def test_count_duplicate_and_identity_refusal(self):
        bad = [
            ("## CMP-001 — X\nAllocated entries (2): ZARC-PL-001.\n", "component"),
            ("## CMP-001 — X\nAllocated entries (2): ZARC-PL-001, ZARC-PL-001.\n", "component"),
            ("## ICD-002 — INT-001: X\n**Primary allocation (1):** ZARC-PL-001.\n", "interface"),
            ("## CMP-001 — X\nAllocated entries (0): none\n## CMP-001 — Y\nAllocated entries (0): none\n", "component"),
        ]
        for doc, kind in bad:
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                sections(doc, kind)

    def test_index_refusal_and_empty_interface(self):
        with self.assertRaises(ValueError):
            index([{"id": "a"}, {"id": "a"}], "id")
        self.assertEqual(ids("-"), set())


    def test_icd_disposition_reconciliation(self):
        prefix = "**Secondary anchor dispositions:** "
        good = ("## ICD-001 — INT-001: Fixture\n**Primary allocation (0):** none\n"
                + prefix + "ZARC-PL-001: Fixture rationale.\n"
                "## ICD-002 — INT-002: Fixture\n**Primary allocation (0):** none\n"
                + prefix + "None outside primary allocation.\n")
        row = {"interface_id": "INT-001", "requirement_id": "ZARC-PL-001", "finding": "Fixture rationale."}
        registry = {"schema": "zarc.interface-anchor-reconciliation/1", "secondary_anchors": [row]}
        self.assertEqual(check_icd_dispositions(good, registry), 1)
        for doc in (good.replace(prefix + "ZARC-PL-001: Fixture rationale.\n", ""),
                    good.replace(prefix + "ZARC-PL-001: Fixture rationale.\n",
                                 (prefix + "ZARC-PL-001: Fixture rationale.\n") * 2),
                    good.replace("Fixture rationale.", "Contradictory rationale."),
                    good.replace("None outside primary allocation.", "Unknown.")):
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                check_icd_dispositions(doc, registry)
        for records in ([], [row, row], [{**row, "interface_id": "INT-999"}],
                        [{**row, "finding": ""}], [{**row, "finding": "One\nTwo"}]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                check_icd_dispositions(good, {**registry, "secondary_anchors": records})
        self.assertEqual(check_icd_dispositions(good, registry), 1)

    def test_full_baseline_shape_and_drift(self):
        requirements = [{"ID": f"ZARC-X-{i:03d}"} for i in range(1, 383)]
        clauses = [{"Clause_ID": f"ZARC-X-{i:03d}.1", "Parent_ID": f"ZARC-X-{i:03d}"}
                   for i in range(1, 47)]
        components = [{"Component_ID": f"CMP-{i:03d}", "Interface_IDs": f"INT-{i:03d}" if i <= 28 else "-",
                       "Subsystem": "SYS-X", "Decision": "ADR-0001", "Applicable_Profiles": "D", "Responsibility": "Own fixture."}
                      for i in range(1, 31)]
        interfaces = [{"Interface_ID": f"INT-{i:03d}", "ICD_Ref": f"ICD-{i:03d}", "Provider": f"CMP-{i:03d}",
                       "Consumer": "Fixture", "Purpose": "Test", "Data_Content": "ID", "Protocol_Binding": "JSON",
                       "Interaction_Pattern": "Request", "Requirements": "ZARC-X-001"} for i in range(1, 29)]
        def allocate(row, field):
            number = (int(row[field].split("-")[-1].split(".")[0]) - 1) % 30 + 1
            return {**row, "Component_ID": f"CMP-{number:03d}", "Interface_IDs": f"INT-{number:03d}" if number <= 28 else "-"}
        rt = [allocate({"Requirement_ID": row["ID"]}, "Requirement_ID") for row in requirements]
        ct = [allocate(row, "Clause_ID") for row in clauses]
        # Programme obligations remain controlled rows but are not component designs.
        for row in (rt[45], ct[45]):
            row.update(Component_ID="-", Interface_IDs="-", Subsystem="PROGRAMME", Disposition="OUTCOME")
        def allocations(field, key):
            return [r.get("Requirement_ID", r.get("Clause_ID")) for r in rt + ct if r[field] == key]
        comp_doc = ""
        for c in components:
            key = c["Component_ID"]
            refs = allocations("Component_ID", key)
            members = c["Interface_IDs"] if c["Interface_IDs"] != "-" else "None (controlled records)"
            comp_doc += (f"## {key} — Fixture\nArchitecture: SYS-X; ADR-0001. Profiles: D. Interfaces: {members}.\n"
                         f"Responsibility: Own fixture.\nAllocated entries ({len(refs)}): {', '.join(refs)}.\n")
        icd_doc = ""
        for x in interfaces:
            key = x["Interface_ID"]
            refs = allocations("Interface_IDs", key)
            icd_doc += (f"## {x['ICD_Ref']} — {key}: Fixture\nProvider: {x['Provider']}. Consumer: Fixture.\n"
                        "Purpose: Test.\n**Architecture data fields:** ID.\n**Selected binding and pattern:** JSON; Request.\n"
                        f"**Catalog anchors:** ZARC-X-001.\n**Primary allocation ({len(refs)}):** {', '.join(refs)}.\n")
        args = [requirements, clauses, rt, ct, components, interfaces, comp_doc, icd_doc, set()]
        report = check(*args)
        self.assertEqual(report["structural_verdict"], "PASS")
        self.assertEqual(report["programme_only_rows"], 2)
        self.assertEqual(report["component_allocated_rows"], 426)
        self.assertEqual(report["programme_only_ids"], ["ZARC-X-046", "ZARC-X-046.1"])
        self.assertEqual(report["acceptance"], "NOT RUN")
        for field, value in (("Subsystem", "SYS-X"), ("Disposition", "COMPONENT"),
                             ("Interface_IDs", "INT-016"), ("Component_ID", "CMP-016"),
                             ("Component_ID", "")):
            changed = deepcopy(args)
            changed[2][45][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                check(*changed)
        for index_, replacement in [(6, comp_doc.replace("Own fixture.", "Wrong owner.", 1)),
                                    (7, icd_doc.replace("JSON; Request.", "XML; Request.", 1)),
                                    (6, comp_doc + "`src/missing.py`\n"),
                                    (6, comp_doc.replace("ZARC-X-001,", "ZARC-X-002,", 1))]:
            changed = list(args)
            changed[index_] = replacement
            with self.subTest(index=index_), self.assertRaises(ValueError):
                check(*changed)
        changed = deepcopy(args)
        changed[3][0]["Parent_ID"] = "ZARC-X-002"
        with self.assertRaises(ValueError):
            check(*changed)


if __name__ == "__main__":
    unittest.main()
