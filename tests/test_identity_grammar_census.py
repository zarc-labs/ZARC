# SPDX-License-Identifier: Apache-2.0
"""Census of the identity grammars used as validators under src/engineering.

The audit measured identity-pattern validators that drift between a 64-character
and a 128-character bound while carrying the same function name. Re-measured on
this base with an AST sweep over every ``re.fullmatch`` literal that is nothing
but character classes and a length bound, the census is 23 distinct grammars over
64 sites, and two validator names (``identity`` and ``_identifier``) accept both
bounds in the same tree.

"Pick one grammar and import it everywhere" is not reachable from this lane: the
sites live in local_exchange, platform, services, simulation, pipeline and tooling,
so a single shared module would add new edges to the import graph whose
restructuring is coordinated separately. What this gate locks instead is the
recorded divergence: every identity grammar is listed with its bound, the
packages that use it and whether anything in the repository justifies it. A new
grammar, a removed one, or a silently changed bound fails here.

Rationale vocabulary:
  * ``documented`` - the bound or class follows from an external format this
    repository states elsewhere (interface names, Python identifiers, wheel names);
  * ``measured`` - the bound is a round number this codebase uses consistently in
    one family, but no written record states why that number;
  * ``unreviewed`` - no record found; the divergence is a decision someone still
    has to make.
"""
import ast
from collections import defaultdict
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/engineering"
GRAMMAR = re.compile(r"(?:\[[^\]]+\]|\{[\d,]+\}|[*+?])+")
SHORT = "[A-Za-z0-9][A-Za-z0-9_.-]{0,63}"
LONG = "[A-Za-z0-9][A-Za-z0-9_.-]{0,127}"

# grammar -> (sites, packages, rationale, note)
DOCUMENTED = {
    LONG: (18, "local_exchange,platform,services,simulation", "measured",
           "128-char reference label; the widest identity bound in the tree"),
    SHORT: (11, "platform,services,simulation,tooling", "measured",
            "64-char short identity; the family the audit names as the drift partner"),
    "[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}": (5, "local_exchange,platform", "measured",
                                           "128-char path form that also accepts ':'"),
    "[A-Za-z0-9][A-Za-z0-9_.-]{0,79}": (4, "platform,services,simulation", "unreviewed",
                                        "80-char bound; no record states why 79"),
    "[A-Za-z0-9][A-Za-z0-9_.-]{0,14}": (4, "simulation", "documented",
                                        "15-char cap for Linux interface names"),
    "[A-Za-z_][A-Za-z0-9_]*": (2, "pipeline,simulation", "documented", "Python identifier"),
    "[A-Za-z0-9_-]{1,64}": (2, "services", "unreviewed", "64-char token, no leading-class rule"),
    "[A-Za-z][A-Za-z0-9._-]{0,63}": (2, "simulation,tooling", "unreviewed",
                                     "64-char form that must start with a letter"),
    "[A-Za-z0-9_.-]{1,64}": (2, "simulation,tooling", "unreviewed",
                             "64-char form that may start with a separator"),
    "[A-Za-z][A-Za-z0-9_]{0,127}": (2, "platform", "documented",
                                    "AUTOSAR identifier, 128-char"),
    "[A-Za-z0-9][A-Za-z0-9._+/-]{0,119}": (1, "platform", "unreviewed",
                                           "120-char capability path carrying '+'"),
    "[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}": (1, "platform", "unreviewed",
                                          "128-char path with ':' but no '/'"),
    "[A-Za-z_][A-Za-z0-9_]{0,127}": (1, "platform", "unreviewed",
                                     "128-char C-style identifier"),
    "[A-Za-z0-9][A-Za-z0-9_,.\\-]{0,127}": (1, "platform", "unreviewed",
                                            "128-char list token that also accepts ','"),
    "[A-Za-z0-9][A-Za-z0-9._+/-]{0,63}": (1, "platform", "unreviewed",
                                          "64-char port path carrying '+'"),
    "[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}": (1, "services", "unreviewed",
                                         "80-char scope path with ':'"),
    "[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}": (1, "simulation", "unreviewed", "15-char domain token"),
    "[A-Za-z0-9_.-]{1,80}": (1, "simulation", "unreviewed", "80-char processor handle"),
    "[A-Za-z0-9_-]{1,32}": (1, "simulation", "unreviewed", "32-char receiver id"),
    "[A-Za-z0-9_.:-]{1,100}": (1, "simulation", "unreviewed", "100-char view context"),
    "[A-Za-z0-9_%./-]{1,32}": (1, "simulation", "unreviewed", "32-char signal name with '%'"),
    "[A-Za-z0-9.!+_-]+": (1, "tooling", "documented", "PEP 503 style distribution name"),
    "[A-Za-z0-9_-]{1,80}": (1, "tooling", "unreviewed", "80-char recipient id"),
}
RATIONALES = ("documented", "measured", "unreviewed")


def census():
    """grammar -> [(module:line, enclosing validator name)] for identity validators only."""
    found = defaultdict(list)
    for path in sorted(SOURCE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            for node in ast.walk(function):
                if not isinstance(node, ast.Call):
                    continue
                if getattr(node.func, "attr", None) != "fullmatch" or not node.args:
                    continue
                literal = node.args[0]
                if not isinstance(literal, ast.Constant) or not isinstance(literal.value, str):
                    continue
                pattern = literal.value
                if "A-Za-z" not in pattern or GRAMMAR.fullmatch(pattern) is None:
                    continue
                found[pattern].append((f"{path.relative_to(SOURCE)}:{node.lineno}", function.name))
    return found


class IdentityGrammarCensusTests(unittest.TestCase):
    def setUp(self):
        self.census = census()

    def test_every_identity_grammar_is_attributed(self):
        undocumented = {g: s for g, s in self.census.items() if g not in DOCUMENTED}
        self.assertEqual(undocumented, {},
                         f"identity grammar without a census entry: {undocumented}")

    def test_the_census_carries_no_vanished_grammar(self):
        stale = sorted(set(DOCUMENTED) - set(self.census))
        self.assertEqual(stale, [], f"grammars recorded but no longer used: {stale}")

    def test_the_recorded_population_cannot_regrow_silently(self):
        self.assertEqual(len(self.census), 23, f"distinct identity grammars: {sorted(self.census)}")
        self.assertEqual(sum(len(s) for s in self.census.values()), 65,
                         "identity validator sites moved without a census update")
        for grammar, (sites, _packages, rationale, note) in DOCUMENTED.items():
            self.assertIn(rationale, RATIONALES, grammar)
            self.assertTrue(note, grammar)
            self.assertEqual(len(self.census.get(grammar, [])), sites,
                             f"{grammar} is used {len(self.census.get(grammar, []))} times, "
                             f"recorded as {sites}")

    def test_two_names_accept_both_the_short_and_the_long_bound(self):
        # This is the drift the finding is about, stated as a measured fact.
        self.assertIn(SHORT, self.census)
        self.assertIn(LONG, self.census)
        per_name = defaultdict(set)
        for grammar, sites in self.census.items():
            for _where, name in sites:
                per_name[name].add(grammar)
        both = sorted(n for n, grammars in per_name.items() if {SHORT, LONG} <= grammars)
        self.assertEqual(both, ["_identifier", "identity"])
        unreviewed = sorted(g for g, v in DOCUMENTED.items() if v[2] == "unreviewed")
        self.assertEqual(len(unreviewed), 16,
                         f"identity grammars still without a written rationale changed: {unreviewed}")


if __name__ == "__main__":
    unittest.main()
