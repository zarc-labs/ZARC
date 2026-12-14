# SPDX-License-Identifier: MIT
"""Gate the installed native SDK header surface against what CI actually compiles.

The audit finding was not a single missing header: the host test project compiles
and runs a C++ execution layer, a request/link session pair and several portable
measurement headers that the package install rules never mentioned. Rather than
patch one list, this script recomputes the difference from the tree on every run.

Method:
  1. Collect the translation units the host projects compile (src/, tests/,
     the package build's own fixtures, the CAN-FD receiver link).
  2. Walk their ``#include "zarc/..."`` references transitively, following
     headers into headers, to get the CI-exercised header set.
  3. Parse the install rules of the package to get the delivered header set.
  4. Fail if a CI-exercised header is delivered by neither.

Two kinds of failure are reported. "not installed" means a header a compiled
translation unit needs is absent from the install rules: fix the package.
"exclusion no longer applies" means a documented exclusion refers to a header
that is now installed or gone: fix this script.

With --prefix the check is repeated against a real installed tree, so a header
that is named in the install rules but lands in the wrong place also fails.
"""
import argparse
from pathlib import Path
import re
import sys

# Roots the host projects compile. applications/p01-hpc/main.c and
# bindings/canfd/src/main.c are deliberately absent: they are the Zephyr/P01
# target application mains, built by their own workflows against the target
# SDK, not by the host projects whose install surface is under gate here.
ROOT_GLOBS = (
    "src/*.c", "src/*.cpp",
    "tests/*.c", "tests/*.cpp",
    "applications/p01-hpc/test_*.c",
    "bindings/canfd/src/*.cpp",
)

# Headers a compiled root reaches that stay out of the package, each with the
# reason it is not product-facing. Keep this list short and specific: adding an
# entry here is the only way to pass this gate without installing a header, so
# every entry needs a justification a reviewer can disagree with.
EXCLUDED = {
    # POSIX advisory-locked file journal for the P01-HPC host fixture. Needs
    # fcntl.h, sys/file.h and unistd.h, so it cannot compile in the portable
    # C11 scope this package claims. The installed diagnostic_journal.h and
    # diagnostic_session.h carry the portable surface.
    "diagnostic_file.h":
        "POSIX-only host fixture (fcntl/sys/file/unistd); outside the portable C11 scope",
    # Fixed-capacity record staging buffer used only to drive the source-tree
    # host tests; package-scope.md records it as a fixture, not an API. The
    # installed native_records.h exposes the runtime record register.
    "record_buffer.h":
        "source-tree host test fixture; native_records.h is the delivered register",
}

# Names installed only when their option is enabled, so --prefix must not
# require them when the option was off.
OPTIONAL_HEADERS = {"native_trust.h"}

# Longest extension first: ordering "h|hpp" would match execution.h and strand
# the trailing pp of execution.hpp.
HEADER_NAMES = re.compile(r"[A-Za-z0-9_]+\.(?:hpp|h)")
LOCAL_INCLUDE = re.compile(r'#\s*include\s+"([^"]+)"')


def install_listed(core):
    """Header names the package install rules deliver, read from CMakeLists.txt."""
    text = (core / "CMakeLists.txt").read_text(encoding="utf-8")
    # set(<name> <header files...>) inventory lists.
    lists = {name: set(HEADER_NAMES.findall(body))
             for name, body in re.findall(r"set\(\s*(\w+)\b(.*?)\)\s*\n", text, re.S)}
    # foreach(<var> IN LISTS <list>...) ... install(FILES .../${var}) ...
    # endforeach(): resolve each loop back to the inventory lists it actually
    # installs, scoped to its own body so a shared variable name cannot let one
    # list stand in for another that is never installed.
    delivered = set()
    loop_vars = set()
    for var, names, body in re.findall(
            r"foreach\s*\(\s*(\w+)\s+IN\s+LISTS\s+([^)]*)\)(.*?)endforeach", text, re.S):
        if re.search(r"install\s*\(\s*FILES\b[^)]*\$\{" + re.escape(var) + r"\}", body):
            loop_vars.add(var)
            for list_name in names.split():
                delivered |= lists.get(list_name, set())
    # Literal install(FILES include/zarc/<name>) statements, e.g. the optional
    # trust header. Only statements expanded by a loop above are skipped, so an
    # unrelated ${VAR} in the DESTINATION does not hide a real entry.
    for stmt in re.findall(r"install\s*\(\s*FILES\b(.*?)\)", text, re.S):
        if any("${" + var + "}" in stmt for var in loop_vars):
            continue
        delivered |= set(HEADER_NAMES.findall(re.sub(r"\$\{[^}]*\}", "", stmt)))
    return delivered


def reachable_headers(core):
    """Headers transitively included by any translation unit CI compiles."""
    include = core / "include"
    header_dir = include / "zarc"

    def resolve(including, spec):
        for base in (including.parent, include, header_dir):
            candidate = (base / spec).resolve()
            if candidate.exists():
                return candidate
        return None

    reached = set()
    seen = set()
    queue = []
    for pattern in ROOT_GLOBS:
        queue.extend(sorted(core.glob(pattern)))
    while queue:
        current = queue.pop()
        if current in seen or not current.is_file():
            continue
        seen.add(current)
        for spec in LOCAL_INCLUDE.findall(current.read_text(encoding="utf-8", errors="ignore")):
            target = resolve(current, spec)
            if target is None:
                continue
            if header_dir in target.parents:
                reached.add(target.name)
            queue.append(target)
    return reached, len(seen)


def check(core, prefix=None, *, openssl_trust=False):
    core = core.resolve()
    delivered = install_listed(core)
    reachable, root_count = reachable_headers(core)
    missing = sorted(reachable - delivered - set(EXCLUDED))
    stale = sorted(
        name for name in EXCLUDED
        if not (core / "include" / "zarc" / name).exists() or name in delivered)

    print("native install surface gate")
    print("  compiled translation units scanned: %d" % root_count)
    print("  headers reached from them:          %d" % len(reachable))
    print("  headers in package install rules:   %d" % len(delivered))
    print("  documented non-product exclusions:  %d" % len(EXCLUDED))
    for name in sorted(EXCLUDED):
        print("      excluded %s: %s" % (name, EXCLUDED[name]))

    failed = False
    if missing:
        failed = True
        print("\nFAIL: CI compiles a translation unit that includes these headers,")
        print("      but the package install rules do not deliver them and they are not")
        print("      documented as excluded. Add them to the install set, or add a")
        print("      justified entry to EXCLUDED in this script:")
        for name in missing:
            print("      not installed: %s" % name)
    if stale:
        failed = True
        print("\nFAIL: documented exclusions that no longer describe the tree")
        print("      (header absent, or now installed):")
        for name in stale:
            print("      stale exclusion: %s" % name)

    if prefix is not None:
        prefix = Path(prefix).resolve()
        candidates = [candidate for candidate in prefix.rglob("zarc")
                      if candidate.is_dir() and not candidate.is_symlink()
                      and (candidate / "core.h").is_file()]
        if len(candidates) != 1:
            failed = True
            print("\nFAIL: expected exactly one installed include/zarc tree under %s" % prefix)
        else:
            installed_dir = candidates[0]
            present = {p.name for p in installed_dir.iterdir()}
            print("  headers physically present in prefix:   %d (%s)"
                  % (len(present), installed_dir))
            expected = delivered if openssl_trust else delivered - OPTIONAL_HEADERS
            absent = sorted(expected - present)
            unlisted = sorted(present - expected)
            nonregular = sorted(p.name for p in installed_dir.iterdir()
                                if p.is_symlink() or not p.is_file())
            if nonregular:
                failed = True
                print("\nFAIL: nonregular installed header entries: " + ", ".join(nonregular))
            changed = sorted(name for name in (expected & present) - set(nonregular)
                             if not (core / "include" / "zarc" / name).is_file()
                             or (installed_dir / name).read_bytes() !=
                             (core / "include" / "zarc" / name).read_bytes())
            if changed:
                failed = True
                print("\nFAIL: installed header bytes differ: " + ", ".join(changed))
            if absent:
                failed = True
                print("\nFAIL: required headers missing from the installed tree:")
                for name in absent:
                    print("      not installed: %s" % name)
            if unlisted:
                failed = True
                print("\nFAIL: headers in the installed tree that no install rule")
                print("      accounts for (installed by accident?):")
                for name in unlisted:
                    print("      unexpected: %s" % name)

    if not failed:
        print("\nPASS: every CI-exercised header is installed or documented as excluded")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--prefix", type=Path,
                        help="installed tree to verify, e.g. CMAKE_INSTALL_PREFIX")
    parser.add_argument("--openssl-trust", action="store_true",
                        help="require the selected optional trust install surface")
    args = parser.parse_args()
    raise SystemExit(check(args.core, args.prefix, openssl_trust=args.openssl_trust))
