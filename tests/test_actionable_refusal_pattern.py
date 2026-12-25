# SPDX-License-Identifier: Apache-2.0
"""Pin the actionable-refusal pattern, the converted subset, and the counted remainder [Z2-004].

The register row (PRD-191) measured 1,522 raises in `src/engineering` whose whole message was a
short noun phrase with no field, no value and no next step. Two things about that number matter
here. It is a *family*, so the deliverable is one shared pattern plus a named subset converted plus
a count of what is left -- not a sweep. And the row's own "worst instances" list has already been
repaired on this estate: `tests/test_raise_message_census.py::RetiredMessageTests` pins those six
call sites, so this file does not re-prove them.

What this gate holds:

1. `engineering.output_policy.Refusal` / `require` render the location, the reason, the expectation
   and (optionally) a rule id, and stay `ValueError`s so existing handlers keep working.
2. The pattern lives in a root module, which `tests/test_package_layering.py`'s census ignores, so
   a package adopting it moves no pinned edge count. If that ever stops being true the conversions
   here become census work and must be re-planned rather than committed blind.
3. The converted subset actually refuses with field paths and expectations when driven with bad
   input -- behaviour, not a text grep.
4. The remaining population is measured and can only shrink: the reachable count is checked against
   the ceiling `raise-message-census.json` records (not duplicated here), the tree-wide count against
   `TREE_CEILING`, and the population the raise-statement rule cannot see at all -- short refusal
   texts routed through a `require(cond, "...")`/`fail(cond, "...")` guard helper instead of a
   `raise` -- against `GUARD_REACHABLE_CEILING` / `GUARD_TREE_CEILING`.
"""
from pathlib import Path
import ast
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from engineering.output_policy import Refusal, require  # noqa: E402
from engineering.tooling.quality import raise_message_census as census  # noqa: E402

CENSUS_PIN = ROOT / "src" / "engineering" / "tooling" / "quality" / "raise-message-census.json"

# Measured at this revision, after two modules were converted: 43 counted sites left them
# (333 -> 290 reachable, 1433 -> 1390 tree-wide: 26 in `simulation/interchange.py`, 17 in
# `simulation/service_ipc.py`). Ceiling: a conversion re-records it downward, nothing raises it. The
# reachable figure is pinned by raise-message-census.json and is checked against that pin rather than
# duplicated here.
TREE_CEILING = 1390

# The population the raise-statement census cannot see, measured at this revision over the same tree:
# refusal texts of three words or fewer routed through a guard helper instead of a `raise`.
GUARD_REACHABLE_CEILING = 290
GUARD_TREE_CEILING = 938

# Guard-helper names this repository uses for "refuse unless", measured over src/engineering.
GUARDS = frozenset(("require", "_require", "fail", "_fail", "check", "_check", "deny", "refuse",
                    "_assert", "verify", "_verify", "guard", "_guard", "need", "_need",
                    "assert_true"))

# Measured at this revision: a call site that passes a location plus a reason (the shared pattern) is
# not counted, so converting a guard cannot silently lower the number by changing its shape.
CONVERTED = {"src/engineering/simulation/interchange.py": 26,
             "src/engineering/simulation/service_ipc.py": 17}


def scan_guard_style(path):
    """Short refusal texts handed to a guard helper in one file (no `raise` statement involved)."""
    tree = census.parse(path)
    if tree is None:
        return []
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if getattr(node.func, "id", getattr(node.func, "attr", None)) not in GUARDS:
            continue
        if len(node.args) != 2 or not isinstance(node.args[1], ast.Constant):
            continue
        message = node.args[1].value
        if not isinstance(message, str) or not message.strip():
            continue
        lowered = message.lower()
        if len(message.split()) > 3 or any(c in lowered for c in census.CUES) \
                or ":" in message or "'" in message:
            continue
        if any(k.arg in ("expected", "rule") for k in node.keywords):
            continue
        found.append((str(path), node.lineno, message))
    return found


def guard_style_refusals():
    """(reachable count, tree-wide count) of guard-routed short refusal texts under src/engineering."""
    reachable = {census._display(p) for p in census.reachable_modules()}
    total = 0
    reach = 0
    for path in census.tracked_python("src/engineering"):
        hits = scan_guard_style(path)
        total += len(hits)
        if census._display(path) in reachable:
            reach += len(hits)
    return reach, total


CONVERTED_MODULES = ("engineering.simulation.interchange", "engineering.simulation.service_ipc")


def counted(rel):
    return census.unactionable(ROOT / rel)


class RefusalPatternTests(unittest.TestCase):
    def test_it_renders_location_reason_expectation_and_rule(self):
        error = Refusal("buffers[0].byteLength", "invalid buffer length",
                        expected="an integer of at least 1, got None", rule="GLTF-2.0/5.11")
        text = str(error)
        self.assertEqual(text, "buffers[0].byteLength: invalid buffer length; expected an integer "
                               "of at least 1, got None [GLTF-2.0/5.11]")
        self.assertEqual((error.where, error.reason, error.expected, error.rule),
                         ("buffers[0].byteLength", "invalid buffer length",
                          "an integer of at least 1, got None", "GLTF-2.0/5.11"))

    def test_the_rule_id_is_optional_and_a_missing_location_still_reads(self):
        self.assertNotIn("[", str(Refusal("input", "not a bounded byte string")))
        self.assertTrue(str(Refusal("", "no location given")).startswith("$: "))

    def test_it_stays_a_value_error_for_existing_handlers(self):
        self.assertIsInstance(Refusal("x", "y"), ValueError)
        with self.assertRaises(ValueError):
            require(False, "x", "y")

    def test_require_is_the_guard_form(self):
        self.assertIsNone(require(True, "x", "y"))
        with self.assertRaises(Refusal) as caught:
            require(False, "road '7'@length", "zero-length road", expected="a length above zero")
        self.assertIn("road '7'@length: zero-length road; expected a length above zero",
                      str(caught.exception))


class PatternPlacementTests(unittest.TestCase):
    def test_the_root_module_home_creates_no_layering_edge(self):
        """Adopting the pattern must stay census-free, which is why it lives at the root."""
        from engineering.tooling.architecture import package_layering as layering
        src = ROOT / "src" / "engineering"
        self.assertNotIn("output_policy", layering.package_names(src))
        edges = layering.package_census(src)
        self.assertFalse([key for key in edges if "output_policy" in key],
                         "a package edge through the refusal helper appeared: "
                         + ", ".join(k for k in edges if "output_policy" in k))

    def test_the_converted_modules_import_it_from_there(self):
        for rel in CONVERTED:
            with self.subTest(module=rel):
                text = (ROOT / rel).read_text(encoding="utf-8")
                self.assertIn("from engineering.output_policy import", text)
                self.assertIn("Refusal", text)

    def test_the_converted_modules_share_one_helper_definition(self):
        """A local copy of the pattern would satisfy the census and defeat the row."""
        from importlib import import_module
        for name in CONVERTED_MODULES:
            with self.subTest(module=name):
                module = import_module(name)
                self.assertIs(module.Refusal, Refusal, name + " redefined the refusal type")
                self.assertIs(module.require, require, name + " redefined the guard")


class ConvertedSubsetTests(unittest.TestCase):
    """The conversions must behave, not merely read differently."""

    def assert_refusal(self, function, payload, *fragments):
        with self.assertRaises(ValueError) as caught:
            function(payload)
        text = str(caught.exception)
        for fragment in fragments:
            self.assertIn(fragment, text, "message did not name " + repr(fragment) + ": " + text)
        self.assertIn("expected", text, "refusal still omits the condition: " + text)
        self.assertIn(":", text.split("expected")[0], "refusal still omits a location: " + text)
        return text

    def test_gltf_refusals_name_the_member_and_the_offending_value(self):
        from engineering.simulation import interchange
        self.assert_refusal(interchange.inspect_gltf, b'{"asset": {"version": "1.0"}}',
                            "asset@version", "'1.0'")
        self.assert_refusal(interchange.inspect_gltf,
                            b'{"asset": {"version": "2.0"}, "buffers": [{"byteLength": 0}]}',
                            "buffers[0].byteLength", "at least 1")
        self.assert_refusal(interchange.inspect_gltf,
                            b'{"asset": {"version": "2.0"}, "meshes": {}}',
                            "/meshes", "array of objects")
        self.assert_refusal(interchange.inspect_gltf, b'{"a": 1, "a": 2}',
                            "duplicate JSON key", "'a'")

    def test_archive_and_bound_refusals_name_the_member_and_the_reader(self):
        from engineering.simulation import interchange
        self.assert_refusal(interchange.inspect_fmu, b"not a zip file at all", "archive", "ZIP")
        self.assert_refusal(interchange.inspect_ssp, b'{"no": "archive"}', "archive", "ZIP")
        text = self.assert_refusal(interchange._xml, b"<a><b></a>", "XML document",
                                   "not well-formed")
        self.assertNotEqual(text, "malformed XML",
                            "the parser's own report must survive into the message")

    def test_numeric_refusal_quotes_the_value_it_was_given(self):
        from engineering.simulation import interchange
        self.assert_refusal(interchange._number, "abc", "numeric field", "'abc'")

    def test_the_three_ipc_frame_bounds_no_longer_read_alike(self):
        """PRD-191's own worked example: three identical "frame size" messages, one per check."""
        from engineering.simulation import service_ipc

        class Peer:
            """A socket that hands back a canned buffer, so `receive` reads a whole prefix."""

            def __init__(self, payload):
                self.payload = payload

            def settimeout(self, _timeout):
                pass

            def recv(self, count):
                out, self.payload = self.payload[:count], self.payload[count:]
                return out

        texts = [
            self.assert_refusal(service_ipc.encode, "x" * 9000, "outgoing IPC frame", "8192"),
            self.assert_refusal(service_ipc.receive, Peer(struct.pack("!I", 0)),
                                "IPC frame length prefix", "declared 0"),
            self.assert_refusal(service_ipc.decode, b"", "IPC frame payload", "got 0"),
        ]
        self.assertEqual(3, len(set(texts)), "the frame checks still share one bare message")
        for text in texts:
            self.assertNotIn(": frame size", text, "the bare message is back: " + text)

    def test_the_ipc_parser_names_the_constant_and_the_key_it_rejected(self):
        from engineering.simulation import service_ipc
        self.assert_refusal(service_ipc.decode, b'{"a": NaN}', "non-finite", "NaN")
        # The retained strings below are what the peer-facing handlers match on; the census rule is
        # satisfied because each message now also carries a location and an expectation.
        self.assert_refusal(service_ipc.decode, b'{"a": 1, "a": 2}', "duplicate key", "'a'")
        self.assert_refusal(service_ipc.decode, b'[1, 2]', "not an object", "got list")

    def test_the_converted_module_contributes_no_counted_message(self):
        for rel, before in sorted(CONVERTED.items()):
            with self.subTest(module=rel):
                left = counted(rel)
                self.assertEqual(left, [], "this module raised a bare short message again: "
                               + ", ".join("%d:%s" % (h["line"], h["message"]) for h in left))
                self.assertGreater(before, 0)


class RemainderPopulationTests(unittest.TestCase):
    """The debt left after this increment, measured rather than asserted.

    Two populations are counted, because the acceptance's rule (a single-argument, <=3-word raise
    message) is blind to the second one: a refusal routed through a `require(cond, "bad state")` /
    `fail(cond, "invalid HEAD")` guard helper is not an `ast.Raise` at all, so a module can drive the
    census to zero while an engineer still meets a bare three-word message. Counting it here is what
    keeps that from becoming the fix of record.
    """

    @classmethod
    def setUpClass(cls):
        cls.measured = census.census()
        cls.guard_reachable, cls.guard_tree = guard_style_refusals()

    def test_the_reachable_population_matches_the_recorded_pin(self):
        import json
        recorded = json.loads(CENSUS_PIN.read_text(encoding="utf-8"))
        self.assertEqual(recorded["recorded_ceiling"], self.measured["unactionable_reachable"],
                         "raise-message-census.json no longer equals the tree: re-record it with "
                         "the tool's --record, never by editing the number")

    def test_the_tree_wide_raise_population_is_counted_and_can_only_shrink(self):
        self.assertLessEqual(self.measured["unactionable_tree"], TREE_CEILING,
                             "non-actionable raise messages were added outside the command surface; "
                             "name the field and the expectation instead of raising the ceiling")

    def test_the_guard_style_population_is_counted_and_can_only_shrink(self):
        self.assertGreater(self.guard_tree, 0, "the guard-helper counter measured nothing")
        self.assertLessEqual(self.guard_reachable, GUARD_REACHABLE_CEILING,
                             "short refusal texts routed through a guard helper rose above the "
                             "recorded figure; carry the field path and the expectation in the call")
        self.assertLessEqual(self.guard_tree, GUARD_TREE_CEILING,
                             "short refusal texts routed through a guard helper rose tree-wide")

    def test_the_counter_is_live(self):
        """A gate that measures nothing proves nothing; feed it one known short message."""
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "probe.py"
            source.write_text('def f():\n    raise ValueError("dependency cycle")\n',
                              encoding="utf-8")
            hits = census.unactionable(source)
            self.assertEqual([h["message"] for h in hits], ["dependency cycle"])
            source.write_text('def f():\n    raise Refusal("in.field", "bad", expected="x")\n',
                              encoding="utf-8")
            self.assertEqual(census.unactionable(source), [],
                             "a two-argument structured refusal was counted as unactionable")
            source.write_text('def f(x):\n    require(x > 0, "bare state")\n', encoding="utf-8")
            self.assertEqual(len(scan_guard_style(source)), 1,
                             "the guard-helper counter stopped seeing routed refusals")
            source.write_text('def f(x):\n    require(x > 0, "field.path", "bad value", '
                              'expected="a number")\n', encoding="utf-8")
            self.assertEqual(scan_guard_style(source), [],
                             "the counter flagged a refusal that carries a location and an "
                             "expectation")
            self.assertIsNotNone(ast.parse(source.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
