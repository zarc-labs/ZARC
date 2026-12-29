# SPDX-License-Identifier: Apache-2.0
"""The cross-repo operation matrix cannot rot silently: every row's ZARC half is re-derived.

`docs/governance/oaif6-studio-operation-matrix-2026-12-28.json` is the ledger the mandate asks for:
one row per Studio-observable provider action, carrying the Studio surface, the ZARC schema/API, the
backend `path:line`, the unit/clock/provenance convention and a terminal status. A ledger of that kind
is only worth committing if it can be *proved* to still describe the code, because the failure mode it
exists to prevent is a register that quietly keeps asserting a moved or deleted function.

Two halves, deliberately different in strength:

  * the ZARC half runs on every pre-merge campaign with no network, no Studio tree and no execution.
    For each row it re-reads the recorded source file and requires the recorded callable to be
    declared at the recorded line according to the AST — not according to a string match that a
    comment or a docstring could satisfy — then requires `studio_operations.CATALOG` to agree with the
    row's status. It also asserts the four axes stay separate, that nothing maps provider
    unavailability to success, and that the matrix's load-bearing premise (the published contract is
    a header with no operation vocabulary) still reproduces from the contract file's own keys.
  * the Studio half needs a tree at `b60e3241dac3231c570d2de249052ef7a1b79b6f`. CI supplies it through
    `ZARC_STUDIO_BASIS_DIR`; without it those tests skip **with a stated reason** rather than passing
    vacuously. The mutation controls do not depend on it: they perturb the row itself and prove the
    anchor assertion goes red.

What a pass does not claim: no operation was executed, no provider was contacted, nothing was
admitted, approved, cut over, released or qualified.
`interfaces/schemas/studio-bridge/provider-protocol.json` keeps `acceptance: NOT RUN`, and this file
asserts that it still does rather than trusting the record.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from engineering.local_exchange import studio_operations as ops
from engineering.local_exchange import studio_protocol as protocol

ROOT = Path(__file__).resolve().parents[1]
MATRIX_REL = "docs/governance/oaif6-studio-operation-matrix-2026-12-28.json"
PROTOCOL_REL = "interfaces/schemas/studio-bridge/provider-protocol.json"
PIN_REL = ".github/zarc-studio-pin.json"
STUDIO_REVISION = "b60e3241dac3231c570d2de249052ef7a1b79b6f"
MODULE = "engineering.local_exchange.studio_operations"

# The matrix schema token and the canonical content seal, both measured once against the committed
# document. They are constants here on purpose: a pin the test re-derives from the same document it
# is checking cannot contradict it.
MATRIX_SCHEMA = "zarc.oaif6-studio-operation-matrix/1"
# Re-pinned 2026-12-29: the committed record gained two dated top-level keys, `enforcement_2026-12-29` and
# `pin_premise_2026-12-29`. Additive only, and proved so rather than asserted -- against HEAD the new
# document's key set differed by exactly those two names with nothing removed, and `rows`, `basis` and every
# other pre-existing value compared equal, while the previous constant was confirmed to still seal the
# committed bytes exactly as pinned. Re-pinned a SECOND time the same evening for the appended
# `pin_premise_2026-12-29b`: again exactly one added top-level name, every prior value equal, insertion
# proven to preserve the file's own CRLF byte style rather than a reformat, and the old constant
# confirmed against HEAD's bytes before the write. `canonical_seal` itself is still untouched.
# committed bytes exactly as pinned. `canonical_seal` is untouched: it remains key-sorted, separator-minimal
# UTF-8 over the whole document, which is what makes a content edit visible here.
MATRIX_CANONICAL_SEAL = "6a734d5f58fd226b1dde76dd40633c35f54205405be9fad7cbb9a4f2c6f61381"


def canonical_seal(document) -> str:
    """Content seal: key-sorted, separator-minimal, UTF-8."""
    return hashlib.sha256(json.dumps(document, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def rekeyed(value):
    """Same content with every mapping's key order reversed; lists keep their order."""
    if isinstance(value, dict):
        return {key: rekeyed(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [rekeyed(item) for item in value]
    return value


def matrix_document(path: Path = ROOT / MATRIX_REL) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def module_source(dotted: str) -> str:
    """The real source of a module in this checkout, read from disk.

    Deliberately not `inspect.getsource`: an installed wheel can carry a different copy than the
    checkout, and the matrix anchors are checkout anchors.
    """
    relative = Path(*dotted.split(".")).with_suffix(".py")
    for base in (ROOT / "src", ROOT):
        candidate = base / relative
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    raise AssertionError("no source file for module " + dotted + " under src/ or the root")


def declaration_line(dotted: str, name: str):
    """The line on which `name` is declared at module level, per the AST, or None."""
    tree = ast.parse(module_source(dotted))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                and node.name == name:
            return node.lineno
    return None


#: Columns the mandate names for the ledger. `operation` is the row key, so thirteen in all.
COLUMNS = ("operation", "studio_wp", "studio_surface", "studio_revision", "oaif_rule_case",
           "zarc_schema_api", "backend_source", "target_provider", "units_clock_provenance",
           "expected_observation", "hosted_evidence_slot", "final_status",
           "remaining_external_owner")


def check_anchor(row: dict) -> tuple[str, str, int]:
    """Re-derive one row's ZARC-side half. Raises AssertionError when the row no longer describes code.

    Shared by the catalog test and by the mutation controls so both exercise the same predicate.
    Returns the resolved (module, symbol, declaration line) so a caller can cross-check the half the
    predicate itself ignores: `zarc_schema_api` contributes only its last segment here, so a row whose
    api names a different package would otherwise pass.
    """
    source = row["backend_source"]
    path, _, number = source.rpartition(":")
    assert number.isdigit(), "malformed path:line in row " + row["operation"]
    assert path.startswith("src/engineering/"), source + " is not a source path under src/engineering"
    dotted = ".".join(Path(path[len("src/"):]).with_suffix("").parts)
    api = row["zarc_schema_api"]
    assert api.endswith("()"), api + " must name a callable"
    name = api[:-2].rsplit(".", 1)[-1]
    actual = declaration_line(dotted, name)
    assert actual is not None, ("row " + row["operation"] + " anchors " + source + " but "
                               + repr(name) + " is not declared at module level in " + dotted)
    assert actual == int(number), ("row " + row["operation"] + " anchors " + source + " but "
                                  + repr(name) + " is now declared at line " + str(actual))
    return dotted, name, actual


def status_disagreements(rows: list) -> list[str]:
    """Every matrix row whose head status is not what the registry says for the same operation.

    Extracted 2026-12-29 (deep review) so the mutation control below can call the predicate that
    actually enforces the agreement, instead of comparing a value the test itself assigned against a
    constant. The currency test asserts the list is empty; the control asserts it names the row.
    """
    catalogued = {entry["operation"]: entry for entry in ops.catalog()}
    out: list[str] = []
    for row in rows:
        entry = catalogued.get(row["operation"])
        if entry is None:
            out.append(row["operation"] + ": matrix row is absent from the registry")
            continue
        head = row["final_status"].split(":", 1)[0]
        if head != entry["status"]:
            out.append(f"{row['operation']}: matrix {head!r} disagrees with registry {entry['status']!r}")
    return out


def revision_disagreements(rows: list, basis: str = STUDIO_REVISION) -> list[str]:
    """Every matrix row that measures a Studio tree other than the recorded basis."""
    return [f"{row['operation']} cites {row['studio_revision']}, not the basis {basis}"
            for row in rows if row["studio_revision"] != basis]


class MatrixShapeTests(unittest.TestCase):
    """The ledger is machine-readable and carries every column the mandate named."""

    def setUp(self):
        self.doc = matrix_document()
        self.rows = self.doc["rows"]

    def test_header_and_basis(self):
        self.assertEqual(self.doc["schema"], "zarc.oaif6-studio-operation-matrix/1")
        self.assertEqual(self.doc["recorded"], "2026-12-28")
        self.assertEqual(self.doc["provenance"], "DELEGATED_AGENT_GENESIS_2026-12-28")
        self.assertEqual(self.doc["review_status"], "NOT_RECORDED")
        self.assertEqual(self.doc["basis"]["studio_revision_measured"], STUDIO_REVISION)
        self.assertEqual(self.doc["basis"]["action_vocabulary"], ["discover", "run"])
        self.assertIn("tests/test_studio_operation_matrix.py", self.doc["read_by"])

    def test_every_column_present_on_every_row(self):
        # `columns` names the twelve mandate-specified report columns; `operation` is the row key and
        # is deliberately not repeated in it, so the assertion is a subset test plus a full-row test
        # rather than an equality against one list.
        self.assertEqual(sorted(self.doc["columns"]), sorted(COLUMNS[1:]))
        self.assertEqual(len(self.doc["columns"]), 12)
        self.assertGreaterEqual(len(self.rows), 19)
        for row in self.rows:
            for column in COLUMNS:
                self.assertIn(column, row, str(row.get("operation")) + " lacks column " + column)
                self.assertIsInstance(row[column], str,
                                      row["operation"] + "." + column + " must be text")
                self.assertTrue(row[column].strip(),
                                row["operation"] + "." + column + " is empty")

    def test_required_coverage_is_named(self):
        """The mandate lists the coverage it expects. Assert the operations are actually there, not
        that some plausible-sounding row exists."""
        present = {row["operation"] for row in self.rows}
        for needed in ("project.inspect", "provider.availability", "run.launch", "run.progress",
                       "artifact.list", "observation.subscribe", "replay.import", "replay.export",
                       "result.compare", "result.navigate", "provider.discover"):
            self.assertIn(needed, present, "the matrix carries no row for " + needed)
        for capability in ops.INTERACTIVE:
            self.assertIn("run.control." + capability, present,
                          "the matrix carries no refusal row for " + capability)

    def test_status_vocabulary_is_closed(self):
        allowed = set(ops.STATUS_VOCABULARY)
        for row in self.rows:
            head = row["final_status"].split(":", 1)[0]
            self.assertIn(head, allowed, row["operation"] + " has an undeclared status: "
                          + row["final_status"])
            if head == "BLOCKED_EXTERNAL":
                self.assertTrue(row["final_status"].split(":", 1)[-1].strip(),
                                row["operation"] + ": BLOCKED_EXTERNAL must name its reason")
                self.assertNotEqual(row["remaining_external_owner"], "none",
                                    row["operation"] + ": a blocked row must name an owner")
            if head in ("UNSUPPORTED_EXPLICIT", "NOT_IN_SCOPE"):
                self.assertNotEqual(row["expected_observation"].strip(), "",
                                    row["operation"] + ": a refusal row must state what is observed")

    def test_every_row_points_at_the_measured_studio_revision(self):
        self.assertEqual(revision_disagreements(self.rows), [],
                         "a matrix row was re-anchored onto a Studio tree that is not the recorded basis")

    def test_matrix_records_that_the_pin_is_not_the_basis(self):
        """The mandate asked for the completed handoff and the live pin is not it. Asserted rather
        than narrated: if the pin is advanced onto a workbench-carrying revision, the record's
        justification goes stale and this forces a re-measurement instead of leaving prose behind."""
        pin = json.loads((ROOT / PIN_REL).read_text(encoding="utf-8"))
        self.assertNotEqual(pin["studio_commit"], STUDIO_REVISION,
                            "the pin now equals the matrix basis; re-measure why_not_the_pin before "
                            "trusting this record")
        for marker in ("25,801", "217,356", "0 `edition6/` occurrences"):
            self.assertIn(marker, self.doc["basis"]["why_not_the_pin"])

    def test_unit_and_clock_premises_reproduce_from_the_record(self):
        clock = self.doc["basis"]["clock_units"]
        self.assertIn("nanoseconds", clock["bridge_result_clock"])
        self.assertIn("milliseconds", clock["bridge_soak_application"])
        self.assertEqual(clock["observation_keys"],
                         ["clock", "combined", "native_app", "qemu_time_domain", "scope"])
        self.assertIn("microseconds", clock["studio_trace_clock"])
        self.assertIn("m/s", clock["studio_speed_unit"])
        self.assertIn("1000", clock["timeout_units"],
                      "the seconds/milliseconds factor between the two timeout axes must stay stated")
        self.assertIn("sha256", clock["digest_algorithms"])
        self.assertIn("sha1", clock["digest_algorithms"])

    def test_axis_vocabulary_conflict_is_recorded(self):
        """Studio itself carries three terminal vocabularies. If someone unifies them upstream, this
        record has to change; asserting the three here is what makes that visible."""
        layers = self.doc["basis"]["axis_vocabulary_conflict"]["layers"]
        self.assertEqual(len(layers), 3)
        self.assertIn("succeeded", layers["core/contracts.mjs operation lifecycle"])
        self.assertIn("TIMED_OUT", layers["runtime/bridge.mjs supervisor result"])
        self.assertIn("DEPLOYED", layers["services/runtime-session-manager.mjs display state"])

    def test_out_of_mandate_surfaces_are_recorded_as_excluded(self):
        joined = " ".join(self.doc["not_in_scope_recorded"]).lower()
        for phrase in ("physical", "production", "certification"):
            self.assertIn(phrase, joined)


class ZarcAnchorTests(unittest.TestCase):
    """Every row's ZARC half is re-derived from source, and the registry has to agree with it."""

    def setUp(self):
        self.rows = matrix_document()["rows"]

    def test_backend_source_resolves_to_the_declared_symbol_at_the_declared_line(self):
        """Repaired 2026-12-29 (deep review): the old body counted iterations.

        `checked` was incremented unconditionally inside the loop, so `assertEqual(checked, len(rows))`
        could not fail for any content of the matrix -- it re-stated the loop that had just run. The
        counter is replaced by the values the predicate returns, and those values are then compared
        against the row's own text, which checks a half `check_anchor` does not look at: it derives the
        module from `backend_source` and the symbol from the last dotted segment of `zarc_schema_api`,
        so an api naming a different package passed unnoticed. Measured on the committed matrix: 20 of
        20 rows agree on all three.
        """
        resolved = {row["operation"]: check_anchor(row) for row in self.rows}
        self.assertEqual(len(resolved), 20, "the matrix no longer carries the 20 rows this gate was written for")
        for row in self.rows:
            dotted, name, line = resolved[row["operation"]]
            self.assertEqual(line, int(row["backend_source"].rsplit(":", 1)[1]),
                             row["operation"] + ": the resolved declaration line is not the cited one")
            self.assertEqual(row["zarc_schema_api"], dotted + "." + name + "()",
                             row["operation"] + ": zarc_schema_api names a package other than the "
                             "module its own backend_source points at")

    def test_registry_and_matrix_agree_on_every_status(self):
        by_name = {}
        for row in self.rows:
            self.assertNotIn(row["operation"], by_name, "duplicate operation in the matrix")
            by_name[row["operation"]] = row
        catalogued = {entry["operation"]: entry for entry in ops.catalog()}
        self.assertEqual(set(by_name), set(catalogued),
                         "the matrix and the registry enumerate different operations, so one of them "
                         "has drifted")
        self.assertEqual(status_disagreements(self.rows), [],
                         "matrix head status disagrees with the registry")

    def test_backend_anchor_module_matches_the_api_the_row_names(self):
        for row in self.rows:
            dotted = row["zarc_schema_api"].rsplit(".", 1)[0]
            try:
                module_source(dotted)
            except AssertionError:
                self.fail(row["operation"] + ": zarc_schema_api names " + dotted
                          + " but no such module is in this checkout")

    def test_implemented_rows_are_callable_and_refusal_rows_refuse_explicitly(self):
        for row in self.rows:
            entry = ops.operation(row["operation"])
            module = __import__(entry["backend"][0], fromlist=["*"])
            target = getattr(module, entry["backend"][1])
            self.assertTrue(callable(target), row["operation"] + ": the anchor is not callable")
            if entry["status"] == "IMPLEMENTED":
                self.assertIsNone(entry["cause"],
                                  row["operation"] + " implements but carries a refusal cause")
            else:
                record = ops.unsupported(row["operation"])
                self.assertEqual(record["status"], entry["status"],
                                 row["operation"] + ": the unsupported record drifted")
                self.assertIsNotNone(record["cause"], row["operation"] + " refuses with no cause")
                self.assertTrue(record["reason"].strip(),
                                row["operation"] + " refuses with no reason")
                self.assertNotEqual(record["axis_terminal"], "COMPLETED",
                                    row["operation"] + ": a refusal reported a completed terminal")
                self.assertNotEqual(record["axis_operation"], "accepted",
                                    row["operation"] + ": a refusal reported acceptance")

    def test_controlled_refusal_rows_carry_studios_own_literal(self):
        """The interactive refusals quote Studio. A ZARC paraphrase would let the two drift apart
        while both sides stayed green."""
        for capability in ops.INTERACTIVE:
            entry = ops.operation("run.control." + capability)
            # Only five of the six are *unsupported*. physical-health is refused because the mandate
            # excludes real actuation, which is the weaker NOT_IN_SCOPE claim the matrix register
            # records for it. Both are refusals; neither may read as a success.
            expected = "NOT_IN_SCOPE" if capability == "physical-health" else "UNSUPPORTED_EXPLICIT"
            self.assertEqual(entry["status"], expected, capability + " is not refused as recorded")
            self.assertIn(ops.INTERACTIVE_REFUSAL, entry["reason"],
                          capability + " does not carry Studio's literal")
            self.assertEqual(entry["capability"], capability)
            self.assertEqual(entry["cause"], "not_exposed")

    def test_published_contract_is_still_a_header_only(self):
        """The load-bearing premise of this whole ledger. If a future revision gives the schema an
        operation vocabulary, this matrix stops being the only operation-level record and must be
        reconciled against it rather than left to contradict it."""
        document = json.loads((ROOT / PROTOCOL_REL).read_text(encoding="utf-8"))
        self.assertEqual(sorted(document), sorted(protocol.FIELDS),
                         "provider-protocol.json now declares fields beyond the header; reconcile "
                         "the matrix against it instead of asserting the old shape")
        self.assertEqual(document["acceptance"], "NOT RUN",
                         "the fail-closed token was changed; this lane must not do that")
        self.assertEqual(document["protocol_version"], "1.0.0")
        self.assertEqual(document["schema"], protocol.SCHEMA)
        self.assertEqual(document["compatibility"], protocol.RULE)
        for forbidden in ("operations", "requests", "responses", "events", "artifacts", "units"):
            self.assertNotIn(forbidden, document,
                             "the schema now enumerates " + forbidden + "; this record's premise "
                             "that the operation surface is unstated no longer holds")

    def test_registry_document_seals_and_carries_the_fail_closed_token(self):
        document = ops.registry_document()
        self.assertEqual(document["schema"], ops.REGISTRY_SCHEMA)
        self.assertEqual(document["studio_revision"], STUDIO_REVISION)
        self.assertEqual(document["protocol"], protocol.advertise())
        self.assertEqual(document["status_vocabulary"], list(ops.STATUS_VOCABULARY))
        self.assertEqual(document["interactive_refusal"], ops.INTERACTIVE_REFUSAL)
        sealed = json.dumps({key: value for key, value in document.items() if key != "record_sha256"},
                           sort_keys=True, separators=(",", ":"), default=list)
        self.assertEqual(hashlib.sha256(sealed.encode("utf-8")).hexdigest(),
                         document["record_sha256"], "the sealed registry no longer reproduces")


class AxisSeparationTests(unittest.TestCase):
    """Mandate: operations, terminal result, provider health and display state are four axes."""

    def test_axis_vocabularies_are_not_relabelled_copies(self):
        sizes = ops.axis_disjointness()["sizes"]
        self.assertEqual(sizes, {"operation": len(ops.AXIS_OPERATION),
                                 "terminal": len(ops.AXIS_TERMINAL),
                                 "health": len(ops.AXIS_HEALTH),
                                 "display": len(ops.AXIS_DISPLAY)})
        self.assertGreaterEqual(min(sizes.values()), 4)
        self.assertNotEqual(set(ops.AXIS_OPERATION), set(ops.AXIS_TERMINAL))
        self.assertNotEqual(set(ops.AXIS_TERMINAL), set(ops.AXIS_DISPLAY))
        self.assertFalse(set(ops.AXIS_HEALTH) & set(ops.AXIS_TERMINAL))
        self.assertFalse(set(ops.AXIS_HEALTH) & set(ops.AXIS_OPERATION),
                         "a shared token would let one status field stand for two axes")

    def test_display_never_follows_health(self):
        """`project_display` takes exactly one argument. Asserting the signature is the point: adding
        a health parameter is precisely how this axis gets collapsed."""
        tree = ast.parse(module_source(MODULE))
        node = next(item for item in tree.body
                    if isinstance(item, ast.FunctionDef) and item.name == "project_display")
        self.assertEqual([argument.arg for argument in node.args.args], ["terminal"],
                         "project_display now reads more than the terminal result; the display axis "
                         "must derive from the terminal result only")
        self.assertEqual(ops.project_display("COMPLETED"), "STOPPED")
        self.assertEqual(ops.project_display("CANCELLED"), "STOPPED")
        self.assertEqual(ops.project_display("TIMED_OUT"), "STOPPED")
        self.assertEqual(ops.project_display("FAILED"), "FAILED")
        self.assertEqual(ops.project_display("NOT_STARTED"), "CONFIGURED",
                         "a run that never started must not be displayed as stopped")
        with self.assertRaises(ValueError):
            ops.project_display("available")

    def test_unavailable_provider_is_never_a_success_record(self):
        record = ops.availability("p01-native", {}, "compatible")
        self.assertEqual(record["axis_health"], "unavailable")
        self.assertEqual(record["capabilities"], [], "an unavailable provider advertised capabilities")
        self.assertEqual(record["axis_operation"], "refused_unavailable")
        self.assertEqual(record["axis_terminal"], "NOT_STARTED")
        self.assertTrue(any(entry["capability"] in ("run-batch", "import-recorded")
                            for entry in record["unsupported"]))
        # positive control: the same profile with every tool answers differently, so the refusal came
        # from the missing tools and not from a hardcoded denial
        ready = ops.availability("p01-native", {n: True for n in ops.PROFILES["p01-native"]},
                                "compatible")
        self.assertEqual(ready["axis_health"], "available")
        self.assertIn("run-batch", ready["capabilities"])
        self.assertEqual(ready["missing_tools"], [])

    def test_health_is_not_derived_from_the_protocol_axis(self):
        """Studio sets `health: p.health` independently of negotiation (runtime/bridge.mjs:411). A
        protocol mismatch withdraws capabilities; it does not make the provider unreachable."""
        tools = {name: True for name in ops.PROFILES["native-core"]}
        incompatible = ops.availability("native-core", tools, "incompatible")
        self.assertEqual(incompatible["axis_health"], "available",
                         "the protocol axis moved the health axis; they must stay separate")
        self.assertEqual(incompatible["capabilities"], [])
        self.assertEqual(incompatible["axis_operation"], "refused_protocol")
        self.assertEqual(len(incompatible["unsupported"]),
                         len(ops.PROTOCOL_WITHDRAWN) + len(ops.INTERACTIVE))
        for state in ("absent", "invalid"):
            withdrawn = ops.availability("native-core", tools, state)
            self.assertEqual(withdrawn["capabilities"], [])
            self.assertEqual(withdrawn["axis_operation"], "refused_protocol")
            self.assertEqual(withdrawn["axis_health"], "available")

    def test_missing_tools_not_exposed_and_blocked_are_three_different_causes(self):
        missing = ops.availability("native-core",
                                  {"cmake": True, "ctest": True, "cc": False, "c++": True},
                                  "compatible")
        self.assertEqual(missing["axis_operation"], "refused_unavailable")
        self.assertEqual(missing["missing_tools"], ["cc"])
        not_exposed = ops.unsupported("run.progress")
        self.assertEqual(not_exposed["cause"], "not_exposed")
        self.assertEqual(not_exposed["axis_operation"], "refused_capability")
        blocked = ops.grant_state()
        self.assertEqual(blocked["cause"], "blocked_external")
        self.assertEqual(blocked["axis_operation"], "refused_capability")
        self.assertNotEqual(missing["axis_operation"], not_exposed["axis_operation"],
                            "unavailability and non-exposure collapsed onto one operation axis value")
        self.assertNotEqual(not_exposed["reason"], blocked["reason"])

    def test_unsupported_protocol_is_never_a_failed_operation(self):
        refused = ops.availability("native-core", {n: True for n in ops.PROFILES["native-core"]},
                                  "incompatible")
        self.assertEqual(refused["axis_terminal"], "NOT_STARTED",
                         "a protocol refusal read as though something ran and ended")
        failed_axes, _ = ops.terminal_projection(1, "FAILED")
        self.assertEqual(failed_axes["axis_terminal"], "FAILED")
        self.assertNotEqual(refused["axis_operation"], failed_axes["axis_operation"])

    def test_exit_state_pairing_matches_the_measured_client(self):
        for code, state in ((0, "COMPLETED"), (130, "CANCELLED"), (1, "FAILED"), (1, "TIMED_OUT")):
            axes, _ = ops.terminal_projection(code, state)
            self.assertEqual(axes["axis_operation"], "accepted")
            self.assertEqual(axes["axis_terminal"], state)
        axes, reason = ops.terminal_projection(0, "FAILED")
        self.assertEqual(axes["axis_operation"], "refused_capability")
        self.assertIn("not a pairing", reason)
        silent_axes, silent_reason = ops.terminal_projection(None, None)
        self.assertEqual(silent_axes["axis_terminal"], "NOT_STARTED",
                         "no answer received must not read as a completed run")
        self.assertIn("no supervisor answer", silent_reason)

    def test_launch_never_advertises_interactive_control(self):
        request = ops.launch_request("native-core-scenario", "/srv/zarc", "a" * 40,
                                    timeout=120, value=50)
        self.assertEqual(request["interactive_control"], "refused")
        self.assertEqual(request["interactive_reason"], ops.INTERACTIVE_REFUSAL)
        self.assertEqual(request["axis_terminal"], "NOT_STARTED")
        self.assertEqual(request["acceptance"], "NOT RUN")
        self.assertEqual(request["origin"], "fresh-native-core-scenario")
        self.assertEqual(request["axis_operation"], "accepted")
        self.assertEqual(request["axis_display"], "CONFIGURED")

    def test_launch_refuses_what_the_client_refuses(self):
        good = {"profile": "native-core", "source": "/x", "commit": "a" * 40}
        for kwargs in ({"profile": "nope", "source": "/x", "commit": "a" * 40},
                       {"profile": "native-core", "source": "relative/path", "commit": "a" * 40},
                       {"profile": "native-core", "source": "", "commit": "a" * 40},
                       {"profile": "native-core", "source": 5, "commit": "a" * 40},
                       {"profile": "native-core", "source": "/x", "commit": "abc"},
                       {"profile": "native-core", "source": "/x", "commit": "A" * 40},
                       {**good, "timeout": 99999},
                       {**good, "timeout": 0},
                       {**good, "value": 5}):
            with self.assertRaises(ValueError, msg=repr(kwargs)):
                ops.launch_request(**kwargs)
        # a Windows-style absolute path is absolute to Node's isAbsolute(), so it must be admitted
        self.assertEqual(ops.launch_request("native-core", "C:/workspace/z", "a" * 40)["profile"],
                         "native-core")
        # value is admitted only on the one profile that carries a batch value, and only in range
        self.assertEqual(ops.launch_request("native-core-scenario", "/x", "a" * 40,
                                           value=0)["value"], 0)
        self.assertEqual(ops.launch_request("native-core-scenario", "/x", "a" * 40,
                                           value=100)["value"], 100)
        with self.assertRaises(ValueError):
            ops.launch_request("native-core-scenario", "/x", "a" * 40, value=101)
        with self.assertRaises(ValueError):
            ops.launch_request("native-core-scenario", "/x", "a" * 40, value=True)
        # p01-sustained carries the widened ceiling the client gives it
        self.assertTrue(ops.launch_request("p01-sustained", "/x", "a" * 40, timeout=14400))

    def test_profile_table_matches_the_recorded_count(self):
        basis = matrix_document()["basis"]
        self.assertEqual(len(ops.PROFILES), basis["profile_count"])
        self.assertEqual(set(ops.PROFILE_ORIGIN), set(ops.PROFILES))
        self.assertEqual(set(ops.PROFILES), {
            "native-service", "native-core-scenario", "native-core", "host-guests",
            "host-guest-pair", "host-vehicle", "host-socket", "qemu-vectors", "renode-capture",
            "runtime-qemu-grant", "runtime-lockstep", "p01-native", "p01-sustained",
            "renode-native", "qemu-zephyr-native"})
        # renode-capture is the only replay-mode profile, and that is what makes import-recorded and
        # run-batch mutually exclusive claims rather than two names for one thing
        self.assertEqual([name for name in ops.PROFILES if ops.profile_mode(name) == "replay"],
                         ["renode-capture"])
        self.assertIn("import-recorded", ops.required_caps("renode-capture"))
        self.assertNotIn("run-batch", ops.required_caps("renode-capture"))
        self.assertIn("host-batch-resource-observation", ops.required_caps("native-service"))

    def test_artifact_descriptors_refuse_what_studio_refuses(self):
        made = ops.artifact_descriptors({"build/a.log": "b" * 64, "src/c.bin": "c" * 64},
                                       root="isolated-source")
        self.assertEqual(made["count"], 2)
        self.assertEqual([entry["path"] for entry in made["artifacts"]], ["build/a.log", "src/c.bin"])
        for entry in made["artifacts"]:
            self.assertIs(entry["deployed"], False)
            self.assertIs(entry["production_update"], False)
            self.assertEqual(len(entry["descriptor_id"]), 64)
        self.assertEqual(len({entry["descriptor_id"] for entry in made["artifacts"]}), 2)
        self.assertEqual(made["acceptance"], "NOT RUN")
        # deterministic identity: the same inventory yields the same descriptors
        again = ops.artifact_descriptors({"build/a.log": "b" * 64, "src/c.bin": "c" * 64},
                                        root="isolated-source")
        self.assertEqual([entry["descriptor_id"] for entry in again["artifacts"]],
                         [entry["descriptor_id"] for entry in made["artifacts"]])
        # and the root is part of the identity, so a different provenance is a different descriptor
        elsewhere = ops.artifact_descriptors({"build/a.log": "b" * 64}, root="other")
        self.assertNotEqual(elsewhere["artifacts"][0]["descriptor_id"],
                            made["artifacts"][0]["descriptor_id"])
        for bad in ({"abs": "/etc/passwd"}, {"../out": "d" * 64}, {"a/../b": "d" * 64},
                    {"": "d" * 64}, {"ok": "not-a-digest"}, {"ok": "e" * 40}, {"ok": "f" * 63}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                ops.artifact_descriptors(bad)
        with self.assertRaises(ValueError):
            ops.artifact_descriptors([])
        with self.assertRaises(ValueError):
            ops.artifact_descriptors({1: "b" * 64})

    def test_observation_axes_name_units_and_refuse_new_keys(self):
        made = ops.observation_axes({"clock": {"last_ns": 1}, "scope": "x"})
        self.assertIn("nanoseconds", made["keys"]["clock"])
        self.assertIn("mixed_unit_warning", made)
        self.assertEqual(made["acceptance"], "NOT RUN")
        for offending in ({"frames": []}, {"clock": {}, "extra": 1}, [], "nope"):
            with self.assertRaises(ValueError, msg=repr(offending)):
                ops.observation_axes(offending)

    def test_grant_state_stays_not_requested(self):
        record = ops.grant_state()
        self.assertEqual(record["status"], "BLOCKED_EXTERNAL")
        self.assertEqual(record["state"], "not-requested")
        self.assertIsNone(record["grant_id"])
        self.assertEqual(record["axis_terminal"], "NOT_STARTED")
        self.assertEqual(record["acceptance"], "NOT RUN")

    def test_discover_withdraws_the_surface_on_an_unusable_advertisement(self):
        stated = protocol.advertise()["protocol_version"]
        compatible = ops.discover_operations(stated)
        self.assertEqual(compatible["protocol_compatibility"]["state"], "compatible")
        self.assertTrue(compatible["operations"])
        self.assertEqual(compatible["operations_withdrawn_by_protocol"], [])
        self.assertEqual(compatible["acceptance"], "NOT RUN")
        self.assertEqual(compatible["progress_stream"], "UNSUPPORTED_EXPLICIT")
        self.assertEqual(compatible["interactive_control"], "UNSUPPORTED_EXPLICIT")
        self.assertEqual(compatible["actions"], ["discover", "run"])
        self.assertEqual(sorted(compatible["profiles"]), sorted(ops.PROFILES))
        drifted = ops.discover_operations("9.9.9")
        self.assertEqual(drifted["protocol_compatibility"]["state"], "incompatible")
        self.assertEqual(drifted["operations"], [],
                         "an incompatible protocol still advertised operations")
        self.assertTrue(drifted["operations_withdrawn_by_protocol"],
                        "the withdrawal was applied silently instead of reported")
        self.assertEqual(drifted["operations_withdrawn_by_protocol"], compatible["operations"])
        absent = ops.discover_operations()
        self.assertEqual(absent["protocol_compatibility"]["state"], "absent")
        self.assertNotEqual(absent["protocol_compatibility"]["state"],
                            drifted["protocol_compatibility"]["state"],
                            "absent and incompatible must stay distinguishable")
        self.assertEqual(absent["operations"], [])

    def test_unknown_operation_is_a_refusal_not_a_default(self):
        for name in ("made.up", "", None, 3, ["run.launch"], {"a": 1}):
            record = ops.unsupported(name)
            self.assertEqual(record["status"], "UNSUPPORTED_EXPLICIT", repr(name) + " defaulted")
            self.assertEqual(record["cause"], "unknown_operation")
            self.assertEqual(record["axis_operation"], "refused_unknown_operation")
            self.assertEqual(record["axis_terminal"], "NOT_STARTED")
            self.assertTrue(record["reason"].strip())
            self.assertEqual(ops.status_of(name), "UNSUPPORTED_EXPLICIT")

    def test_catalog_cannot_be_mutated_through_the_public_copy(self):
        first = ops.catalog()[0]
        first["status"] = "IMPLEMENTED"
        first["operation"] = "tampered"
        self.assertNotEqual(ops.catalog()[0]["operation"], "tampered",
                            "catalog() leaks the registry's own dicts")
        self.assertNotIn("tampered", ops.operation_ids())


class MutationControlTests(unittest.TestCase):
    """The anchor assertion has to go red when a row is stale, or it is decoration."""

    def row_for(self, operation: str) -> dict:
        return next(dict(row) for row in matrix_document()["rows"] if row["operation"] == operation)

    def test_anchor_drift_by_a_few_lines_is_caught(self):
        row = self.row_for("provider.availability")
        check_anchor(row)  # positive control: the row is sound before the mutation
        original = int(row["backend_source"].rsplit(":", 1)[1])
        row["backend_source"] = row["backend_source"].rsplit(":", 1)[0] + ":" + str(original + 7)
        with self.assertRaises(AssertionError) as caught:
            check_anchor(row)
        self.assertIn("is now declared at line " + str(original), str(caught.exception))

    def test_renamed_symbol_is_caught(self):
        row = self.row_for("result.compare")
        check_anchor(row)
        row["zarc_schema_api"] = "engineering.local_exchange.studio_recording.compare_renamed()"
        with self.assertRaises(AssertionError) as caught:
            check_anchor(row)
        self.assertIn("is not declared at module level", str(caught.exception))

    def test_missing_source_module_is_caught(self):
        row = self.row_for("replay.export")
        check_anchor(row)
        row["backend_source"] = "src/engineering/local_exchange/no_longer_here.py:114"
        with self.assertRaises(AssertionError):
            check_anchor(row)

    def test_malformed_path_is_caught(self):
        for bad in ("src/engineering/x.py", "src/engineering/x.py:seven",
                    "docs/governance/x.json:12"):
            row = self.row_for("run.launch")
            row["backend_source"] = bad
            with self.assertRaises(AssertionError, msg=bad):
                check_anchor(row)

    def test_status_divergence_between_matrix_and_registry_is_caught(self):
        """Repaired 2026-12-29: the old body compared a value the test assigned against the registry
        and never called the predicate, so it stayed green with `status_disagreements` deleted."""
        rows = matrix_document()["rows"]
        self.assertEqual(status_disagreements(rows), [],
                         "the unmutated matrix already disagrees, so the control below proves nothing")
        flipped = [dict(row, final_status="IMPLEMENTED") if row["operation"] == "run.progress" else row
                   for row in rows]
        found = status_disagreements(flipped)
        self.assertEqual(len(found), 1, f"divergence was not isolated to the mutated row: {found}")
        self.assertIn("run.progress", found[0])
        self.assertIn("registry 'UNSUPPORTED_EXPLICIT'", found[0],
                      "the finding must name the authority it disagrees with, not just the row")

    def test_studio_revision_substitution_is_caught(self):
        """Repaired 2026-12-29: this asserted `substituted != STUDIO_REVISION`, a comparison against a
        constant the test itself had just written. Now it calls the predicate the catalog test calls."""
        rows = matrix_document()["rows"]
        self.assertEqual(revision_disagreements(rows), [],
                         "the unmutated matrix already cites an off-basis revision")
        other = "f1ff007bb31354c398714768579092df163f0e46"
        single = [dict(row, studio_revision=other) if row["operation"] == "artifact.list" else row
                  for row in rows]
        self.assertEqual(len(revision_disagreements(single)), 1,
                         "one row re-anchored off the basis went unnoticed")
        # The realistic drift is the whole matrix re-anchored onto the pin instead of the basis. f1ff007bb
        # is the ZARC pin until 2026-12-29: measured 0 occurrences of `edition6/` in its
        # oaif5-zonal-lab.mjs, so every row would then compare against a tree with no Edition 6 workbench.
        whole = [dict(row, studio_revision=other) for row in rows]
        self.assertEqual(len(revision_disagreements(whole)), len(rows),
                         "re-anchoring every row onto the pin instead of the basis was not caught")

    def test_axis_vocabularies_are_distinct_objects(self):
        self.assertNotEqual(ops.AXIS_DISPLAY, ops.AXIS_TERMINAL)
        self.assertNotEqual(ops.AXIS_HEALTH, ops.AXIS_OPERATION)
        # removing a token until two axes match is the quiet collapse this guards
        self.assertEqual(len(set(ops.AXIS_TERMINAL) & set(ops.AXIS_DISPLAY)), 1,
                         "terminal and display now share more than the word FAILED")

    def test_matrix_round_trips_its_own_bytes(self):
        """A reformat is not a content change; this makes the two distinguishable in review."""
        raw = (ROOT / MATRIX_REL).read_bytes()
        document = json.loads(raw.decode("utf-8"))
        self.assertEqual(document["schema"], MATRIX_SCHEMA)
        self.assertTrue(len(raw) > 4096, "the matrix is implausibly small for a cross-repo ledger")
        # The content seal is pinned, so any row, anchor or status edited in the committed document
        # goes red here.
        self.assertEqual(canonical_seal(document), MATRIX_CANONICAL_SEAL)
        # A pure reformat — same content, every key re-inserted in the opposite order — must not
        # move that seal. Removing the canonical key sort from the seal makes this disagree.
        reformatted = json.loads(json.dumps(rekeyed(document)))
        self.assertEqual(canonical_seal(reformatted), MATRIX_CANONICAL_SEAL)
        self.assertEqual(reformatted, document)

    def test_matrix_is_committed_and_parses_from_git_too(self):
        """Following the parity instrument's discipline: a working-tree edit must not flatter the
        gate. The committed blob has to parse and carry the same row count."""
        done = subprocess.run(("git", "-C", str(ROOT), "show", "HEAD:" + MATRIX_REL),
                              stdin=subprocess.DEVNULL, capture_output=True)
        if done.returncode != 0:
            raise unittest.SkipTest(MATRIX_REL + " is not committed yet at HEAD; the committed-half "
                                    "assertion runs once the lane's commit lands")
        committed = json.loads(done.stdout.decode("utf-8"))
        current = matrix_document()["rows"]
        self.assertEqual([row["operation"] for row in committed["rows"]],
                         [row["operation"] for row in current])
        self.assertEqual(len(committed["rows"]), len(current))


class StudioBasisTests(unittest.TestCase):
    """The Studio half. Skips with a stated reason rather than passing vacuously."""

    @classmethod
    def setUpClass(cls):
        directory = os.environ.get("ZARC_STUDIO_BASIS_DIR")
        if not directory:
            raise unittest.SkipTest(
                "no ZARC_STUDIO_BASIS_DIR: the Studio-side assertions need a checkout at "
                + STUDIO_REVISION + ". CI supplies it. Skipping here means the Studio half was NOT "
                "verified, which is not the same as it having passed.")
        cls.root = Path(directory)
        done = subprocess.run(("git", "-C", str(cls.root), "rev-parse", "HEAD"),
                              stdin=subprocess.DEVNULL, capture_output=True)
        revision = done.stdout.decode("ascii", "replace").strip()
        if revision != STUDIO_REVISION:
            raise unittest.SkipTest("ZARC_STUDIO_BASIS_DIR is at " + revision + ", not the matrix "
                                    "basis; refusing to compare against a revision the record does "
                                    "not name")

    def read(self, relative: str) -> str:
        path = self.root / relative
        self.assertTrue(path.is_file(), relative + " is absent from the Studio basis tree")
        return path.read_text(encoding="utf-8")

    def test_action_vocabulary_reproduces(self):
        self.assertIn('p.add_argument("action", choices=("discover", "run"))',
                      self.read("runtime/bridge.py"))

    def test_profile_set_reproduces(self):
        bridge_mjs = self.read("runtime/bridge.mjs")
        for profile in ops.PROFILES:
            self.assertIn("'" + profile + "'", bridge_mjs,
                          "profile " + profile + " is no longer in the client's set")
        bridge_py = self.read("runtime/bridge.py")
        for profile, tools in ops.PROFILES.items():
            self.assertIn('"' + profile + '":', bridge_py,
                          "profile " + profile + " is no longer in the supervisor's table")
            for tool in tools:
                self.assertIn('"%s"' % tool, bridge_py,
                              profile + " no longer requires " + tool)
        self.assertEqual(len(ops.PROFILES), matrix_document()["basis"]["profile_count"])

    def test_interactive_refusal_literal_reproduces(self):
        self.assertIn("const refusal='" + ops.INTERACTIVE_REFUSAL + "'",
                      self.read("runtime/bridge.mjs"))

    def test_terminal_and_display_vocabularies_reproduce(self):
        bridge = self.read("runtime/bridge.mjs")
        for state in ("COMPLETED", "CANCELLED", "FAILED", "TIMED_OUT"):
            self.assertIn("'" + state + "'", bridge, "terminal state " + state + " is gone")
        self.assertIn("export const SESSION_STATES=Object.freeze(['DISCOVERED','CONFIGURED',"
                      "'DEPLOYED','RUNNING','STOPPED','FAILED']);",
                      self.read("services/runtime-session-manager.mjs"))

    def test_clock_and_artifact_conventions_reproduce(self):
        bridge = self.read("runtime/bridge.mjs")
        self.assertIn("last_ns:500000000", bridge)
        self.assertIn("observed_application_ms", bridge)
        self.assertIn("const LIMIT=8*1024*1024+4096;", bridge)
        self.assertIn("artifacts_sha256", bridge)
        self.assertIn("O_NOFOLLOW", bridge)
        self.assertIn("isolated-source", bridge)
        for key in ("clock", "combined", "native_app", "qemu_time_domain", "scope"):
            self.assertIn(key, bridge)

    def test_blocked_grant_reason_reproduces(self):
        self.assertIn("Arbitrary interactive grants require a separately admitted live session "
                      "contract.", self.read("runtime/bridge.py"))
        self.assertIn("{state:'not-requested',grantId:null}", self.read("runtime/bridge.mjs"))

    def test_vendored_protocol_pin_still_matches_zarc(self):
        integrity = json.loads(self.read("contracts/integrity.json"))
        pin = integrity["files"][PROTOCOL_REL]
        published = (ROOT / PROTOCOL_REL).read_bytes()
        self.assertEqual(pin["vendored_path"],
                         "contracts/zarc-interfaces/studio-bridge/provider-protocol.json")
        self.assertEqual(pin["bytes"], len(published))
        self.assertEqual(pin["sha256"], hashlib.sha256(published).hexdigest())
        self.assertEqual(pin["git_blob"],
                         hashlib.sha1(b"blob %d\0" % len(published) + published).hexdigest())

    def test_studio_states_the_range_as_a_literal_not_a_read(self):
        """Recorded, not repaired: Studio duplicates the supported range at runtime/bridge.mjs:349
        instead of reading the published document, so two sources of truth exist for one number. A
        future revision that stops doing that makes this assertion fail and the row gets updated."""
        self.assertIn("export const BRIDGE_PROTOCOL=Object.freeze({version:'1.0.0',"
                      "supported:Object.freeze(['1.0.0','1.0.0'])});",
                      self.read("runtime/bridge.mjs"))


if __name__ == "__main__":
    unittest.main()
