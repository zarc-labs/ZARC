# SPDX-License-Identifier: MIT
"""Audit the candidate application's actual archive and generated heap config.

This conservative symbol gate is not proof of transitive provider closure,
all stack reservations, or third-party critical-path reachability.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

UNBOUNDED = {"malloc", "calloc", "realloc", "aligned_alloc", "memalign",
             "posix_memalign", "strdup", "strndup", "k_malloc", "k_calloc",
             "k_realloc", "k_aligned_alloc", "k_heap_alloc", "k_heap_aligned_alloc",
             "k_heap_realloc", "k_heap_calloc", "sys_heap_alloc",
             "sys_heap_aligned_alloc", "sys_heap_realloc", "sys_heap_aligned_realloc",
             "k_thread_stack_alloc", "_Znwm", "_Znam", "_Znwj", "_Znaj"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--nm", required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    output = subprocess.run([args.nm, "-u", str(args.archive)], check=True,
                            capture_output=True, text=True).stdout
    references = sorted({line.split()[-1].split("@")[0]
                         for line in output.splitlines()
                         if len(line.split()) >= 2 and line.split()[-2] in {"U", "w", "v"}})
    forbidden = []
    for symbol in references:
        normalized = symbol
        for prefix in ("__wrap_", "__real_", "z_impl_", "z_vrfy_"):
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
        if normalized in UNBOUNDED:
            forbidden.append(symbol)
    options = dict(line.split("=", 1) for line in args.config.read_text().splitlines()
                   if line.startswith("CONFIG_") and "=" in line)
    heap = int(options["CONFIG_HEAP_MEM_POOL_SIZE"])
    passed = not forbidden and heap == 0
    report = {"requirement": "ZARC-RT-005",
              "scope": "candidate application archive and native heap configuration",
              "archive_sha256": hashlib.sha256(args.archive.read_bytes()).hexdigest(),
              "config_sha256": hashlib.sha256(args.config.read_bytes()).hexdigest(),
              "undefined_symbol_references": references, "forbidden_references": forbidden,
              "native_system_heap_bytes": heap, "gate": "PASS" if passed else "HOLD",
              "transitive_provider_allocation_audit": "NOT RUN",
              "stack_and_linker_reservation_reconciliation": "NOT RUN",
              "acceptance": "NOT RUN"}
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
