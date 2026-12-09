"""Validate explicit native definition anchors; never infer functional closure."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re

NATIVE_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh", ".hxx"}


def validate_native_source_anchors(root, link):
    """Check selected simple C/C++ definition signatures, not arbitrary C++ syntax.

    This deliberately supports only explicit signatures followed by a function
    body. It is not a compiler, call graph, or semantic implementation review.
    """
    refs = link.get("native_source_anchors", [])
    if not isinstance(refs, list):
        raise ValueError("invalid native anchor list")
    seen = set()
    for ref in refs:
        if (not isinstance(ref, dict) or set(ref) != {"path", "symbol", "anchor", "scope"}
                or any(not isinstance(value, str) or not value.strip() for value in ref.values())):
            raise ValueError("invalid native anchor")
        path, symbol, anchor = ref["path"], ref["symbol"], ref["anchor"]
        if (path not in link["source_paths"] or Path(path).suffix not in NATIVE_SUFFIXES
                or not path.startswith("src/runtime/")):
            raise ValueError("native anchor outside linked runtime sources")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", symbol):
            raise ValueError("invalid native symbol")
        key = (path, symbol)
        if key in seen:
            raise ValueError("duplicate native symbol anchor")
        seen.add(key)
        source = (Path(root) / path).read_text(encoding="utf-8-sig")
        if source.count(anchor) != 1 or "\n" in anchor:
            raise ValueError("missing or ambiguous native anchor: " + symbol)
        start = source.index(anchor)
        if start and source[start - 1] != "\n":
            raise ValueError("native anchor must start at a source line")
        if not re.match(r"[A-Za-z_][A-Za-z0-9_ *]*\b" + re.escape(symbol) + r"\s*\(", anchor):
            raise ValueError("native anchor does not identify a function signature")
        tail = source[start:]
        if not re.match(r"[^{;]+\)\s*\{", tail):
            raise ValueError("native anchor does not identify a definition")
    return refs
