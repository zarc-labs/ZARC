# SPDX-License-Identifier: Apache-2.0
"""ZARC-RT-001: audit translation units of the candidate Zephyr core image.

A passing result is a scoped build-source gate, not architectural approval.
Only the explicitly selected application units and Zephyr-owned sources,
approved board HAL modules and generated build sources may enter this build.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

APP_SOURCES = frozenset({
    "src/runtime/core/src/core.c",
    "src/runtime/core/tests/test_core.c",
    "src/runtime/core/zephyr/src/main.c",
})
# The NUCLEO-H743ZI reference uses STM32 HAL and ARM CMSIS. Adding a
# module requires review against RT-001 and ADR-0002.
MODULES = frozenset({"hal_stm32", "cmsis", "cmsis_6"})
PARALLEL_OS = re.compile(
    r"(?:^|[/_.-])(?:freertos|threadx|azure[_-]rtos|rtthread|nuttx|"
    r"chibios|embos|micrium|ucos|rtems)(?:$|[/_.-])", re.I
)


def relative(path, root):
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return None


def audit(entries, *, repo, zephyr, build, modules):
    if not isinstance(entries, list) or not entries:
        raise ValueError("empty or invalid compilation database")
    roots = {name: Path(root).resolve() for name, root in modules.items()}
    if not roots.keys() <= MODULES:
        raise ValueError("unapproved module root")
    seen_app = set()
    rows = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("invalid compilation entry")
        filename, directory = entry.get("file"), entry.get("directory")
        if not isinstance(filename, str) or not filename or not isinstance(directory, str) or not directory:
            raise ValueError("invalid compilation path")
        path = (Path(directory) / filename).resolve()
        name = relative(path, repo)
        generated = relative(path, build)
        native = relative(path, zephyr)
        matches = [(key, relative(path, root)) for key, root in roots.items()]
        matches = [(key, rel) for key, rel in matches if rel is not None]
        if generated is not None:
            origin, source = "generated", generated
        elif name is not None:
            origin, source = "application", name
            if name in APP_SOURCES:
                seen_app.add(name)
        elif native is not None:
            origin, source = "zephyr", native
        elif len(matches) == 1:
            origin, source = matches[0]
        else:
            origin, source = "unreviewed", str(path)
        allowed = (origin in {"generated", "zephyr"} or origin in MODULES
                   or (origin == "application" and source in APP_SOURCES))
        if PARALLEL_OS.search(source):
            allowed = False
        rows.append({"origin": origin, "source": source, "allowed": allowed})
    missing = sorted(APP_SOURCES - seen_app)
    native_kernel = any(row["origin"] == "zephyr" and
                        row["source"].startswith("kernel/") for row in rows)
    passed = not missing and native_kernel and all(row["allowed"] for row in rows)
    return {"requirement": "ZARC-RT-001", "scope": "candidate Zephyr core compilation units",
            "gate": "PASS" if passed else "HOLD", "missing_application_sources": missing,
            "native_kernel_observed": native_kernel,
            "translation_units": sorted(rows, key=lambda row: (row["origin"], row["source"])),
            "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--zephyr", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--west-checkouts", type=Path, required=True)
    parser.add_argument("--west-projects", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    roots = {}
    for line in args.west_projects.read_text(encoding="utf-8").splitlines():
        name, path, _revision = line.split("|")
        if name in MODULES:
            if name in roots:
                raise ValueError("duplicate module")
            roots[name] = path
    raw = args.database.read_bytes()
    report = audit(json.loads(raw), repo=args.repo.resolve(),
                   zephyr=args.zephyr.resolve(), build=args.build.resolve(), modules=roots)
    report["compilation_database_sha256"] = hashlib.sha256(raw).hexdigest()
    report["west_checkouts_sha256"] = hashlib.sha256(args.west_checkouts.read_bytes()).hexdigest()
    report["west_projects_sha256"] = hashlib.sha256(args.west_projects.read_bytes()).hexdigest()
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if report["gate"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
