"""Locale-resource regression checks for the portal generator."""
# SPDX-License-Identifier: Apache-2.0
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEBSITE = ROOT / "src" / "website"

from website import build as portal
from website import layout
from website import locales

# German prose carries these characters; English source text does not.
GERMAN_CHARS = re.compile(r"[äöüÄÖÜß]")

# The page builders that must stay free of locale literals. English remains
# the source locale, so only translated strings are prohibited here.
BUILDER_MODULES = ("layout.py", "project_pages.py")


class LocaleResourceTests(unittest.TestCase):
    def test_page_builders_carry_no_german_literals(self):
        # The German strings live in the per-locale resource modules; a builder
        # that grows an inline literal silently escapes the locale registry.
        # Language endonyms (English/Deutsch) are identifiers, not translations.
        for name in BUILDER_MODULES:
            with self.subTest(module=name):
                text = (WEBSITE / name).read_text(encoding="utf-8")
                self.assertIsNone(
                    GERMAN_CHARS.search(text),
                    f"{name} carries an inline German literal; move it into src/website/locales/",
                )
                for value in self._german_strings():
                    if value in self.COGNATES:
                        continue
                    self.assertNotIn(
                        value, text,
                        f"{name} carries the inline German string {value!r}",
                    )

    # Single-word strings spelled identically in English and German (cognates)
    # cannot leak as German-only literals: their presence in a builder is the
    # English usage. Everything else must live in the resource modules.
    COGNATES = frozenset({"Partner", "Prototyp", "Status"})

    def _german_strings(self):
        module = locales.de
        yield from module.NAV.values()
        yield from module.CHROME.values()
        yield from module.APPROVAL.values()
        yield from module.FOOTER.values()
        for value in module.LANDING.values():
            if isinstance(value, str):
                yield value
            elif isinstance(value, tuple):
                for item in value:
                    if isinstance(item, str):
                        yield item
                    elif isinstance(item, tuple):
                        yield from item

    def test_german_routes_have_declared_english_counterparts(self):
        declared = {route for route, _ in portal.MAIN_PAGES}
        for route in sorted(locales.GERMAN_PAGES):
            with self.subTest(route=route):
                self.assertTrue(route.startswith("de/"), "a German route must live under de/")
                self.assertIn(route, declared, "the German route is not a declared page route")
                counterpart = route[len("de/"):]
                self.assertIn(counterpart, declared, f"{route} has no English counterpart route")

    def test_german_pages_registry_matches_the_locale_resources(self):
        expected = {route for route in locales.de.ROUTES}
        self.assertEqual(set(locales.GERMAN_PAGES), expected)
        self.assertEqual(locales.DEFAULT_LOCALE, "en")

    def test_nav_labels_cover_every_navigation_key(self):
        for _, _, key in layout.NAV:
            with self.subTest(key=key):
                self.assertIn(key, locales.de.NAV)
                self.assertEqual(locales.nav_label("de", key, key), locales.de.NAV[key])
                self.assertEqual(locales.nav_label("en", key, key), key)

    def test_chrome_resolves_per_locale_and_falls_back_for_the_source_locale(self):
        for key in ("skip-to-content", "home", "menu", "primary-navigation",
                    "colour-theme", "theme"):
            with self.subTest(key=key):
                self.assertIn(key, locales.de.CHROME)
                # English has no resource module; it must fall back, never raise.
                self.assertEqual(locales.chrome("en", key, "fallback"), "fallback")
                self.assertEqual(locales.chrome("de", key, "fallback"), locales.de.CHROME[key])


class _StubSite:
    """The minimum site surface ``layout.page`` and ``_footer`` read."""

    publication_metadata = {"zarc-source-revision": "test-revision"}
    approval = {"decision": {"status": "PENDING", "acceptance_evidence": "NOT RUN"}}
    maintainer_status = "OWNER_DIRECTION_CONFIRMED"
    maintainer_decision_class = "OWNER_DIRECTION"
    architecture_baseline = {"architecture_baseline": "5.0.0-draft.1"}
    licence_url = "https://example.invalid/LICENSE"
    # Both footers name the previous signed baseline by immutable commit, so the
    # surface they read includes it. Deliberately not a real revision: a synthetic
    # value proves the footer interpolates the field rather than a live object.
    tag_commit = "0123456789abcdef0123456789abcdef01234567"


class FooterBaselineLinkTests(unittest.TestCase):
    """The retired pre-1.0.0 tag namespace must not reappear in the portal chrome.

    The footer is locale-independent, so this asserts against both shells rather
    than only the translated one.
    """

    def render(self, lang):
        return layout.page(
            _StubSite(),
            title="Test",
            description="A rendered shell.",
            path="de/index.html" if lang == "de" else "index.html",
            body="<p>body</p>",
            lang=lang,
        )

    def test_the_historical_baseline_is_addressed_by_commit(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                rendered = self.render(lang)
                self.assertIn(
                    f"/commit/{_StubSite.tag_commit}", rendered,
                    "the footer no longer links the recorded baseline commit, so the "
                    "stub stopped covering the surface _footer reads")

    def test_no_footer_link_addresses_a_tag(self):
        for lang in ("de", "en"):
            with self.subTest(lang=lang):
                # A reintroduced tag URL resolves to nothing: every pre-1.0.0 tag was
                # deleted on 2026-12-18, and the portal is a published surface.
                self.assertNotIn("releases/tag/", self.render(lang))


class HtmlLangTests(unittest.TestCase):
    def render(self, lang):
        return layout.page(
            _StubSite(),
            title="Test",
            description="A rendered shell.",
            path="de/index.html" if lang == "de" else "index.html",
            body="<p>body</p>",
            lang=lang,
        )

    def test_the_html_lang_attribute_follows_the_page_locale(self):
        self.assertIn('<html lang="de">', self.render("de"))
        self.assertIn('<html lang="en">', self.render("en"))
        self.assertNotIn('<html lang="en">', self.render("de"))

    def test_the_german_shell_carries_the_resource_chrome(self):
        rendered = self.render("de")
        self.assertIn(locales.de.CHROME["skip-to-content"], rendered)
        self.assertIn(locales.de.CHROME["menu"], rendered)
        self.assertIn(locales.de.FOOTER["base-claim"], rendered)

    def test_automotive_home_sets_the_lang_attribute_from_the_locale(self):
        # The executive landing page hardcodes no locale: the attribute comes
        # from the ``lang`` parameter so a routed de variant cannot drift.
        text = (WEBSITE / "overview.py").read_text(encoding="utf-8")
        self.assertIn('<html lang="{lang}">', text)
        self.assertNotIn('<html lang="en">', text)


if __name__ == "__main__":
    unittest.main()