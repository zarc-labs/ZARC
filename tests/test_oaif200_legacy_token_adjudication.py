# SPDX-License-Identifier: Apache-2.0
"""Gate for RI-13: no pre-2.0.0 OAIF format token may be left unadjudicated.

Background. The stale-reference inventory and matrix row D-16 recorded the legacy
format-token residue as aggregate counts ("18 in ZARC and 17 in Studio") with no
per-token disposition, and the counts did not reproduce.  This test replaces the
hand sweep with a measured baseline: the census in src/engineering/tooling/verification/oaif200_token_census.py
enumerates every format token outside the vendored 2.0.0 band, and every one of
them must appear in docs/governance/oaif-200-legacy-format-tokens-2026-12-19.json
with a disposition, an owner and - where the disposition is HISTORICAL_AUTHORIZED -
a quotation of the site that says it is historical.

It also pins the agreement between that register, the compatibility matrix JSON,
the compatibility matrix prose and the migration register, because prose drift in
those four files was itself one of the defects.

Deterministic, reads tracked files only, no network, no build.
"""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from engineering.tooling.verification import oaif200_token_census as census  # noqa: E402

REGISTER = REPO / "docs/governance/oaif-200-legacy-format-tokens-2026-12-19.json"
MATRIX_JSON = REPO / "docs/governance/oaif-200-compatibility-matrix-2026-12-19.json"
MATRIX_MD = REPO / "docs/governance/oaif-200-compatibility-matrix-2026-12-19.md"
REGISTER_MD = REPO / "docs/governance/oaif-200-candidate-migration-register-2026-12-19.md"
IMMUTABLE = [
    "tests/fixtures/oaif-200/vectors.json",
    "docs/upstream/oaif-2.0.0",
    "docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json",
]


class LegacyTokenAdjudication(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = census.census(REPO)
        cls.adj = json.loads(REGISTER.read_text(encoding="utf-8"))
        cls.tokens = {t["token"]: t for t in cls.adj["tokens"]}

    def test_census_actually_read_the_repository(self) -> None:
        """An empty census is a measurement failure, never a clean verdict."""
        self.assertGreater(self.result["tracked_files_read"], 1000)
        self.assertGreater(self.result["token_count"], 0)

    def test_no_token_is_left_unadjudicated(self) -> None:
        unadjudicated = sorted(set(self.result["tokens"]) - set(self.tokens))
        self.assertEqual(
            unadjudicated,
            [],
            "pre-2.0.0 format token(s) with no disposition in the adjudication "
            f"register: {unadjudicated}. Add a row with a disposition, an owner and "
            "evidence, or retire the token.",
        )

    def test_recorded_zarc_counts_reproduce(self) -> None:
        recorded = self.adj["measured_baseline"]["repositories"]["zarc-labs/ZARC"]
        self.assertEqual(recorded["pre_2_0_0_distinct_tokens"], self.result["pre_2_0_0_count"])
        self.assertEqual(recorded["out_of_band_distinct_tokens"], self.result["token_count"])

    def test_vendored_band_size_reproduces(self) -> None:
        """The band is read from the vendored bytes, not from a remembered number."""
        self.assertEqual(
            self.adj["measured_baseline"]["vendored_2_0_0_band_size"],
            self.result["vendored_2_0_0_band_size"],
        )
        self.assertEqual(
            sorted(self.adj["measured_baseline"]["vendored_2_0_0_band"]),
            sorted(self.result["vendored_2_0_0_band"]),
        )

    def test_every_disposition_is_in_the_declared_vocabulary(self) -> None:
        vocab = set(self.adj["disposition_vocabulary"]) - {"note"}
        for token, entry in self.tokens.items():
            self.assertIn(entry["disposition"], vocab, token)

    def test_historical_dispositions_quote_their_marker(self) -> None:
        """"It is in a governance file" is not evidence that it is historical."""
        for token, entry in self.tokens.items():
            if entry["disposition"] == "HISTORICAL_AUTHORIZED":
                self.assertTrue(entry.get("historical_marker"), token)
                for site in entry["repositories"].get("zarc-labs/ZARC", {}).get("sites", []):
                    self.assertTrue((REPO / site.split(":")[0]).exists(), site)

    def test_retirement_list_carries_an_owner_and_no_site_was_edited(self) -> None:
        retired = [t for t in self.adj["tokens"]
                   if t["disposition"] == "RETIRE_AFTER_AUTHORIZATION"]
        self.assertTrue(retired)
        for entry in retired:
            self.assertTrue(entry.get("owner"), entry["token"])
            self.assertTrue(entry.get("reason"), entry["token"])
        # The register claims these sites are untouched; check the tree agrees
        # with the sites it recorded rather than trusting the count.
        for entry in self.adj["tokens"]:
            for label, block in entry["repositories"].items():
                if label != "zarc-labs/ZARC":
                    continue
                for site in block["sites"]:
                    path, _, line = site.partition(":")
                    self.assertTrue((REPO / path).exists(), f"{entry['token']} site vanished: {site}")
                    if path.startswith("docs/upstream/"):
                        self.fail(f"{entry['token']} recorded inside the vendored subset: {site}")

    def test_current_tokens_are_not_pre_2_0_0(self) -> None:
        for token, entry in self.tokens.items():
            if entry["disposition"] == "CURRENT_2_0_0":
                version = token.rsplit("/", 1)[-1]
                self.assertGreaterEqual(int(version.split(".")[0]), 2, token)

    def test_immutability_boundaries_are_declared(self) -> None:
        """The register must name the byte-verified inputs it deliberately did not touch."""
        declared = self.adj["do_not_edit"]["paths"]
        joined = "\n".join(declared)
        for guard in ("tests/fixtures/oaif-200/vectors.json", "docs/upstream/oaif-2.0.0",
                      "docs/governance/audit-snapshots/2026-12-18-exact-revision-review-register.json"):
            self.assertIn(guard, joined)
        # and none of them may be listed as a site it edited
        self.assertNotIn("STALE_FIX", [t["disposition"] for t in self.adj["tokens"]])

    def test_matrix_and_register_agree_with_the_measurement(self) -> None:
        matrix = json.loads(MATRIX_JSON.read_text(encoding="utf-8"))
        row = next(r for r in matrix["dimensions"] if r["id"] == "D-16")
        measured = self.result["pre_2_0_0_count"]
        self.assertIn(f"17 distinct pre-2.0.0 format tokens in ZARC", row["evidence"])
        # The measured number must appear in the row's *current* claim, not merely
        # anywhere in its evidence. Measured 2026-12-23: the previous form of this
        # test was `assertIn(str(measured), evidence)`, which passed on the
        # second-pass text alone because the digits "40" occur there in unrelated
        # prose - a row whose newest sentence still said 39 would have gone green.
        # So the assertion pins the claim *shape* and takes the LAST occurrence,
        # which is the most recent pass the row records. Wrapping is normalised
        # first because the markdown record hard-wraps mid-claim.
        claims = re.findall(r"(\d+) distinct pre-2\.0\.0 format tokens in ZARC",
                            re.sub(r"\s+", " ", row["evidence"]))
        self.assertTrue(claims, "row D-16 states no pre-2.0.0 census claim at all")
        self.assertEqual(
            claims[-1], str(measured),
            f"the newest pass recorded in row D-16 claims {claims[-1]} distinct pre-2.0.0 tokens while "
            f"oaif200_token_census measures {measured}; re-measure the row, do not re-read it",
        )
        d16_md = next(
            block for block in re.split(r"\n(?=- \*\*)", MATRIX_MD.read_text(encoding="utf-8"))
            if block.startswith("- **D-16")
        )
        md_claims = re.findall(r"(\d+)[* ]{0,3}(?:distinct |are |of them )?pre-2\.0\.0",
                               re.sub(r"\s+", " ", d16_md))
        self.assertTrue(md_claims, "matrix markdown states no pre-2.0.0 count for D-16")
        self.assertEqual(
            md_claims[-1], str(measured),
            f"the newest D-16 sentence in the markdown claims {md_claims[-1]} pre-2.0.0 tokens while the "
            f"census measures {measured}; the two forms of this record must move together",
        )
        d15 = next(r for r in matrix["dimensions"] if r["id"] == "D-15")
        self.assertIn("13", d15["observable"])
        self.assertNotIn("the 10 format tokens", d15["observable"])
        self.assertNotIn("is therefore 30%", d15.get("known_limitation", ""))
        # The prose may still *quote* the superseded numbers - a governance record
        # that rewrote its own past would be worse than one that is wrong - but no
        # passage may assert them as current. Checked per bullet block rather than
        # per line, because these records wrap and the marker lands on a
        # neighbouring line.
        md = MATRIX_MD.read_text(encoding="utf-8")
        blocks = re.split(r"\n(?=- \*\*)", md)
        for bad in ("18 distinct non-2.0.0", "17 in Studio", "3 of 10", "the 10 format tokens"):
            for block in blocks:
                if bad in block:
                    self.assertRegex(
                        block,
                        r"(?i)(correct|previously|said|neither number|not the|superseded|carried)",
                        f"matrix prose asserts superseded figure {bad!r} without marking it corrected",
                    )

    def test_migration_register_no_longer_claims_the_residue_is_unadjudicated(self) -> None:
        register = json.loads(
            (REPO / "docs/governance/oaif-200-candidate-migration-register-2026-12-19.json")
            .read_text(encoding="utf-8")
        )
        ri13 = next(r for r in register["residual_issues"] if r["id"] == "RI-13")
        self.assertNotEqual(ri13["disposition"], "PRESERVED_AUTHORIZED_PATH")
        self.assertIn("oaif-200-legacy-format-tokens-2026-12-19.json", json.dumps(ri13))
        self.assertNotIn(
            "was not adjudicated token by token for this matrix",
            json.dumps(ri13),
        )
        md = REGISTER_MD.read_text(encoding="utf-8")
        self.assertIn("oaif-200-legacy-format-tokens-2026-12-19.json", md)
        rblocks = re.split(r"\n(?=- \*\*|`RI-)", md)
        for bad in ("18 (ZARC) and 17 (Studio)", "3 of 10 on both sides"):
            for block in rblocks:
                if bad in block:
                    self.assertRegex(
                        block,
                        r"(?i)(correct|not the|now|measured|superseded|carried)",
                        f"register prose asserts superseded figure {bad!r}",
                    )

    def test_token_pattern_captures_the_namespace_prefix(self) -> None:
        """A pattern anchored on 'oaif' reports a draft.* token with its namespace
        stripped, inventing a token that exists nowhere. Guard the regex itself,
        not only its output. The bare name is built by concatenation so this file
        does not itself introduce an unadjudicated token into the census."""
        stripped = "oaif" + ".observation/1"
        sample = 'id: "draft.oaif.observation/1" and "oaif/2.0.0"'
        found = [m.group(0) for m in census.TOKEN_RE.finditer(sample)]
        self.assertIn("draft.oaif.observation/1", found)
        self.assertNotIn(stripped, found)
        self.assertIn("oaif/2.0.0", found)


if __name__ == "__main__":
    unittest.main()
