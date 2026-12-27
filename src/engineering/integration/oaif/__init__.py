# SPDX-License-Identifier: Apache-2.0
"""The single OAIF 5.0.0 contract consumer in this repository.

One package, one pinned release, one authority. It replaces four era-named surfaces that
previously read the same external contract family through separate hierarchies
(`engineering.oaif2`, `integration.oaif_consumer`, `integration.oaif_candidate` and
`integration.oaif4`), each carrying its own revision pin. There is no compatibility shim here and
no second pin to fall back on: `authority.json` is the only statement of what is consumed, and
`oaif5_vendor.py --check` is the only way it changes.

The edition identities are deliberately distinct and must not be unified: release `5.0.0`,
interface format `oaif/3.0.0`, canonicalisation profile `oaif-canonical-json/1` at profile version
`4.0.0`. `specification/core.md` declares the interface format literally as `oaif/3.0.0`.

Scope of what is offered here, stated because the absence of the rest is the point: this package
validates declarations, canonicalises documents and scores the published corpus offline. OAIF 5.0.0
is a contract review candidate whose own `governance/edition-scope.json` places runtimes, SDKs and
product qualification out of scope, so nothing in this package claims a transport, a runtime, a
cutover or a release.
"""
from __future__ import annotations

from engineering.integration.oaif.conformance import (
    CONTRACT,
    NORMALIZATION_RULES,
    PROFILE,
    CorpusError,
    authority,
    load_corpus,
    read_source,
    run_corpus,
    score_vector,
    verify_pinned_bytes,
)

__all__ = [
    "CONTRACT",
    "NORMALIZATION_RULES",
    "PROFILE",
    "CorpusError",
    "authority",
    "load_corpus",
    "read_source",
    "run_corpus",
    "score_vector",
    "verify_pinned_bytes",
]
