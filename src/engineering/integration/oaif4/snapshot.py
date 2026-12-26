# SPDX-License-Identifier: Apache-2.0
"""Reproduce the two generated Studio release-snapshot modules, without writing
to either consumer or executing any source from the requested checkout."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from . import Refusal, authority, verify_source_tree

_HEADER = "// SPDX-License-Identifier: Apache-2.0\n// SPDX-FileCopyrightText: © 2024-2026 ZARC Labs\n"
_PREFIX = "collection/dialect4/"


def expected_studio_modules(oaif_root: Path) -> dict[str, bytes]:
    verify_source_tree(oaif_root)
    pin = authority()
    data = json.dumps(pin, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    def source(name):
        path = _PREFIX + name
        row = pin["files"][path]
        with (oaif_root / path).open("rb") as stream:
            data = stream.read(row["bytes"] + 1)
        if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise Refusal("OAIF snapshot source drift: " + path)
        return data.decode("utf-8", errors="strict")
    def js(text):
        return json.dumps(text, ensure_ascii=True)
    release = (_HEADER + "// Generated from the immutable OAIF release; do not hand-edit.\n"
               "// Source paths and raw SHA-256 pins are in the release authority.\n"
               f"export const authorityText = {js(data)};\n"
               f"export const schemaText = {js(source('schema.json'))};\n"
               f"export const syntaxText = {js(source('syntax-classes.json'))};\n")
    sdk = source("sdk-js-runtime.mjs").replace("export function ", "function ")
    values = (_HEADER + "// Adapted mechanically from the pinned OAIF collection/dialect4/sdk-js-runtime.mjs.\n"
              "// Each instance binds a validated declaration and pinned syntax vocabulary; no runtime binding.\n"
              "export function createValueChecker(declaration, syntaxClasses) {\n"
              "  const interaction = name => { if (!Object.hasOwn(declaration.interactions, name)) throw Error(\"unknown interaction\"); return declaration.interactions[name]; };\n"
              + sdk + "\nreturn Object.freeze({validateValue,validateObservation,validateRequest,validateResult,validateActionValue,validateSeriesSample,syntaxMatches});\n}\n")
    return {"studio/oaif4-authority.mjs": release.encode("utf-8"),
            "studio/oaif4-values.mjs": values.encode("utf-8")}


def check_studio_snapshot(oaif_root: Path, studio_root: Path) -> int:
    modules = expected_studio_modules(oaif_root)
    for path, data in modules.items():
        with (studio_root / path).open("rb") as stream:
            observed = stream.read(len(data) + 1)
        if observed != data:
            raise Refusal("Studio generated source drift: " + path)
    return len(modules)
