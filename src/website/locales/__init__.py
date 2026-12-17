"""Per-locale page resources for the portal generator.

Locale-specific strings live in the resource modules under this package, never
inline in the page builders: ``website/layout.py`` and ``website/project_pages.py``
carry no translated literals, so a locale is added by adding a resource module
guarded by ``tests/test_website_i18n.py``. English is the source locale: its
strings are the fallbacks written in the builders, and language endonyms
(English/Deutsch in the language switch) are locale-independent identifiers
that stay in the shell.
"""
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from . import de

DEFAULT_LOCALE = "en"

# Locales that have a resource module. English is the source locale and needs
# none of its strings resolved through here.
LOCALES = {"de": de}

# Site-relative routes that exist in a locale other than the source one.
# Derived from the resource modules so the registry and the pages cannot drift
# apart; the test suite checks every entry against the declared page routes and
# requires an English counterpart route for each.
GERMAN_PAGES = frozenset(route for module in LOCALES.values() for route in module.ROUTES)


def has(locale: str) -> bool:
    """True when `locale` has a resource module."""
    return locale in LOCALES


def nav_label(locale: str, key: str, fallback: str) -> str:
    """The navigation label for `key`; the source-locale `fallback` when the
    locale has no resource module or no label for the key."""
    module = LOCALES.get(locale)
    if module is None:
        return fallback
    return module.NAV.get(key, fallback)


def chrome(locale: str, key: str, fallback: str) -> str:
    """A page-chrome string (skip link, brand label, menu, aria labels) for
    `locale`; the source-locale `fallback` when the locale has no resource
    module. A known locale must declare the key; a missing key is a build
    error, not a silent English leak into a translated page."""
    module = LOCALES.get(locale)
    if module is None:
        return fallback
    return module.CHROME[key]