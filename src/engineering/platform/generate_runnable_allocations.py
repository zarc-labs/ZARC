# SPDX-License-Identifier: MIT
"""Generate candidate native allocation constants; bind evidence after build.

The source declaration has no ELF identity yet. The internal schema-check
identity is only a digest of the source declaration; it is not published as
a build identity. The post-build path hashes the actual ELF and Kconfig.
"""
import argparse
import hashlib
import json
from pathlib import Path

try:
    from .runnable_allocations import validate_runnables
except ImportError:
    from runnable_allocations import validate_runnables


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_source(path):
    raw = path.read_bytes()
    source = json.loads(raw)
    if not isinstance(source, dict) or set(source) != {
        "schema", "priority_min", "priority_max", "contexts"
    }:
        raise ValueError("invalid candidate allocation source fields")
    if source["schema"] != "zarc.runnable-allocation-source/1":
        raise ValueError("invalid candidate allocation source schema")
    return source, hashlib.sha256(raw).hexdigest()


def manifest(source, identity):
    result = {**source, "schema": "zarc.runnable-allocations/1",
              "build_sha256": identity}
    validate_runnables(result, expected_build_sha256=identity)
    return result


def emit_header(source, source_sha):
    validated = manifest(source, source_sha)
    lines = ["/* Generated candidate allocation constants; not approval. */",
             "#ifndef ZARC_GENERATED_RUNNABLE_ALLOCATIONS_H",
             "#define ZARC_GENERATED_RUNNABLE_ALLOCATIONS_H", "#include <stdint.h>",
             f'#define ZARC_ALLOC_SOURCE_SHA256 "{source_sha}"',
             f'#define ZARC_ALLOC_COUNT {len(validated["contexts"])}',
             f'#define ZARC_ALLOC_PRIORITY_MIN ({source["priority_min"]})',
             f'#define ZARC_ALLOC_PRIORITY_MAX ({source["priority_max"]})']
    for index, row in enumerate(validated["contexts"]):
        prefix = f"ZARC_ALLOC_{index}_"
        for field in ("id", "kind", "owner", "trigger", "trigger_ref"):
            lines.append(f"#define {prefix}{field.upper()} {json.dumps(row[field])}")
        quantities = {k: row[k] for k in ("period_ns", "deadline_ns", "priority", "blocking_ns")}
        quantities.update(row["limits"])
        for field, value in sorted(quantities.items()):
            applicable = type(value) is int
            lines.append(f"#define {prefix}HAS_{field.upper()} {int(applicable)}")
            literal = f"({value})" if applicable and field == "priority" else (
                f"UINT64_C({value})" if applicable else "UINT64_C(0)")
            lines.append(f"#define {prefix}{field.upper()} {literal}")
    return "\n".join(lines + ["#endif", ""])


def bind_results(source, source_sha, results):
    matches = sorted(results.rglob("zarc_runnable_allocations.h"))
    if not matches:
        raise ValueError("no actual generated allocation header in build results")
    expected = emit_header(source, source_sha)
    for header in matches:
        if header.read_text(encoding="utf-8") != expected:
            raise ValueError("generated allocation header mismatch")
        build = header.parent.parent
        elf, config = build / "zephyr/zephyr.exe", build / "zephyr/.config"
        if not elf.is_file() or not config.is_file():
            raise ValueError("missing executed native simulator ELF or generated Kconfig")
        options = dict(line.split("=", 1) for line in config.read_text().splitlines()
                       if line.startswith("CONFIG_") and "=" in line)
        lo = -int(options["CONFIG_NUM_COOP_PRIORITIES"])
        hi = int(options["CONFIG_NUM_PREEMPT_PRIORITIES"]) - 1
        if (lo, hi) != (source["priority_min"], source["priority_max"]):
            raise ValueError("declared priority domain differs from generated Kconfig")
        identity = digest(elf)
        bound = manifest(source, identity)
        report = validate_runnables(bound, expected_build_sha256=identity)
        output = {"executed_image": "zephyr/zephyr.exe", "source_sha256": source_sha, "generated_header_sha256": digest(header),
                  "generated_kconfig_sha256": digest(config), "manifest": bound,
                  "validation": report, "acceptance": "NOT RUN"}
        (build / "zarc-runnable-allocations-evidence.json").write_text(
            json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--header", type=Path)
    mode.add_argument("--results", type=Path)
    args = parser.parse_args()
    source, source_sha = read_source(args.source)
    if args.header:
        args.header.parent.mkdir(parents=True, exist_ok=True)
        args.header.write_text(emit_header(source, source_sha), encoding="utf-8")
    else:
        bind_results(source, source_sha, args.results)


if __name__ == "__main__":
    main()
