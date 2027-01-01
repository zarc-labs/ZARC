# SPDX-License-Identifier: Apache-2.0
"""Digest-bound editorial retentions for exact upstream identifiers."""
import ast
import hashlib
import json
import zlib

# This exact release case mandates a protocol refusal identifier whose words
# also match the local editorial policy. Keep it as a wire identifier, not prose.
NATIVE_PACKAGE = "src/engineering/integration/oaif_engineering_package.py"
NATIVE_CORPUS = "src/engineering/integration/oaif_corpus_bundle.py"
NATIVE_CASES_DIGEST = "d384c6eebc62bb47206e0ff7d8f8bdbf0dc936f174667d79edcea4ad879b3f0c"
NATIVE_CASE = "EP-030"


def native_refusal_reference(source):
    """Recover one released refusal from revision-bound data, without executing Python."""
    try:
        blob, raw = source.read(NATIVE_CORPUS)
        tree = ast.parse(raw)
        assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "CORPUS_BYTES"
                                  for target in node.targets))
        mapping = assignment.value
        entry = next(value for key, value in zip(mapping.keys, mapping.values)
                     if ast.literal_eval(key) == "engineering-package.cases.json")
        # This generated entry is decompress(bytes.fromhex(<literal>)). Do not
        # evaluate the program; extract its literal only and bound decompression.
        encoded = ast.literal_eval(entry.args[0].args[0])
        stream = zlib.decompressobj()
        cases = stream.decompress(bytes.fromhex(encoded), 1_000_000)
        if not stream.eof or hashlib.sha256(cases).hexdigest() != NATIVE_CASES_DIGEST:
            return None
        code = next(row["expect"] for row in json.loads(cases) if row["id"] == NATIVE_CASE)
        return code, blob
    except (OSError, ValueError, SyntaxError, StopIteration, KeyError, AttributeError,
            TypeError, IndexError, zlib.error):
        return None


def native_refusal_occurrence(rel, line, pattern, reference, normalized):
    """Retain the exact refusal argument only; adjacent prose must still gate."""
    if rel != NATIVE_PACKAGE or reference is None:
        return None
    code, blob = reference
    if line.strip() != f'_fail("{code}")':
        return None
    if not pattern.search(normalized(code, preserve_commas=True)):
        return None
    return blob


def citation_blob(line, pattern, citations, normalized):
    """The pinned vendor path whose own text accounts for every match of this term on this line.

    Each live citation is cut out of the raw line and the term is matched again against what is
    left. The retention applies only when nothing survives that cut, so a line that also uses the
    discouraged phrase as prose next to a pinned path keeps gating. A cut can only ever remove
    words the pinned upstream path itself carries, which is what makes this narrower than ignoring
    path-derived matches: the phrase stays in the report either way, with the path and blob named.
    """
    covered = sorted({(raw, blob) for raw, blob in citations if raw in line},
                     key=lambda row: (-len(row[0]), row[0], row[1]))
    if not covered:
        return None
    cut = line
    for raw, _blob in covered:
        cut = cut.replace(raw, "\x00")
    if pattern.search(normalized(cut, preserve_commas=True)):
        return None
    for raw, blob in covered:
        # Name the pinned path whose own text carries the phrase, not merely one that happens
        # to share the line; longest first, so a full tracked path is named over its tail.
        if pattern.search(normalized(raw, preserve_commas=True)):
            return raw, blob
    return None
