# SPDX-License-Identifier: Apache-2.0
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
  5. Fail if a header in the tree is accounted for by none of the dispositions
     (delivered, EXCLUDED, ZEPHYR_TARGET_ONLY), if a disposition no longer
     describes the tree, or if the delivered C++ surface drifts from
     ``CXX_SURFACE`` (MD-D1-F4: the reachable-vs-delivered check was
     one-directional and the 24 target-only Zephyr headers had no disposition).

Two kinds of failure were reported historically. "not installed" means a header
a compiled translation unit needs is absent from the install rules: fix the
package. "exclusion no longer applies" means a documented exclusion refers to a
header that is now installed or gone: fix this script. The tree-disposition
pass adds the symmetric failures: "unaccounted" (new header with no decision)
and "stale disposition" (a target-only header that became host-reachable, was
installed, or disappeared).

With --prefix the check is repeated against a real installed tree, so a header
that is named in the install rules but lands in the wrong place also fails.
"""
import argparse
from pathlib import Path
import re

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
    # sys/file.h flock() (a BSD/glibc extension exposed under _DEFAULT_SOURCE
    # or _GNU_SOURCE; POSIX.1-2008 declares fcntl() locks, not flock()) plus
    # fcntl.h and unistd.h, so it cannot compile in the portable C11 scope
    # this package claims. The installed diagnostic_journal.h and
    # diagnostic_session.h carry the portable surface (MD-D1-F11 correction).
    "diagnostic_file.h":
        "POSIX-only host fixture (flock via sys/file.h under _DEFAULT_SOURCE,"
        " plus fcntl/unistd); outside the portable C11 scope",
    # Fixed-capacity record staging buffer used only to drive the source-tree
    # host tests; package-scope.md records it as a fixture, not an API. The
    # installed native_records.h exposes the runtime record register.
    "record_buffer.h":
        "source-tree host test fixture; native_records.h is the delivered register",
}

# Target-only surface: headers outside the host package by design. Each needs
# a Zephyr kernel/driver header and is exercised only by the west/twister
# zephyr-tests applications, never by a host translation unit. Listed header
# by header (MD-D1-F4) so a new file under include/zarc cannot pick this
# disposition silently: adding an entry is a reviewable act, exactly as for
# EXCLUDED. A Zephyr-side header that becomes host-reachable or installed
# fails the stale-disposition pass and must move to EXCLUDED or the install
# set with a real decision.
_ZEPHYR_REASON = ("Zephyr target-only surface (direct or transitively includes a"
                  " zephyr/kernel or driver header; tested by zephyr-tests via"
                  " twister, never by a host translation unit)")
ZEPHYR_TARGET_ONLY = {name: _ZEPHYR_REASON for name in (
    "zephyr_bounded_ingress.h", "zephyr_bounded_isr.h",
    "zephyr_context_inventory.h", "zephyr_device_ownership.h",
    "zephyr_diagnostic_flash.h", "zephyr_dma_boundary.h", "zephyr_event_work.h",
    "zephyr_gpio_provider.h", "zephyr_health.h", "zephyr_host_outbox.h",
    "zephyr_indicator_probes.h", "zephyr_interference_probe.h",
    "zephyr_measured_ingress.h", "zephyr_periodic.h", "zephyr_pm_guard.h",
    "zephyr_progress_watchdog.h", "zephyr_ranked_lock.h",
    "zephyr_reserved_dispatch.h", "zephyr_resource_measurement.h",
    "zephyr_smp_channel.h", "zephyr_timing_marker.h",
    "zephyr_trigger_capture.h", "zephyr_work_buffer.h",
    "zephyr_zbus_observation.h",
)}

# The delivered C++ surface, pinned by name (MD-D1-F12): these are the package's
# public host-only C++17 API (std::mutex-guarded, compiled by the host test
# project), delivered through native_execution_headers. A new .hpp, a removed
# .hpp or a .hpp that stops being delivered fails the gate.
CXX_SURFACE = {"execution.hpp", "execution_wire.hpp", "link_session.hpp",
               "request_link.hpp"}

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


def tree_headers(core):
    """Every header file physically present under include/zarc."""
    header_dir = core / "include" / "zarc"
    return {p.name for p in header_dir.iterdir()
            if p.is_file() and not p.is_symlink() and p.suffix in (".h", ".hpp")}


def check(core, prefix=None, *, openssl_trust=False):
    core = core.resolve()
    delivered = install_listed(core)
    reachable, root_count = reachable_headers(core)
    tree = tree_headers(core)
    missing = sorted(reachable - delivered - set(EXCLUDED))
    stale = sorted(
        name for name in EXCLUDED
        if not (core / "include" / "zarc" / name).exists() or name in delivered)
    unaccounted = sorted(
        name for name in tree
        if name not in delivered and name not in EXCLUDED
        and name not in ZEPHYR_TARGET_ONLY)
    stale_target = sorted(
        name for name in ZEPHYR_TARGET_ONLY
        if name not in tree or name in delivered or name in reachable)
    delivered_cxx = {name for name in delivered if name.endswith(".hpp")}
    tree_cxx = {name for name in tree if name.endswith(".hpp")}
    cxx_drift = sorted(delivered_cxx - CXX_SURFACE) + sorted(CXX_SURFACE - delivered)
    undocumented_cxx = sorted(tree_cxx - delivered_cxx - CXX_SURFACE)

    print("native install surface gate")
    print("  compiled translation units scanned: %d" % root_count)
    print("  headers reached from them:          %d" % len(reachable))
    print("  headers in package install rules:   %d" % len(delivered))
    print("  headers under include/zarc:         %d" % len(tree))
    print("  documented non-product exclusions:  %d" % len(EXCLUDED))
    for name in sorted(EXCLUDED):
        print("      excluded %s: %s" % (name, EXCLUDED[name]))
    print("  target-only zephyr dispositions:    %d" % len(ZEPHYR_TARGET_ONLY))
    print("  delivered C++ surface (pinned):     %d" % len(delivered_cxx))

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
    if unaccounted:
        failed = True
        print("\nFAIL: headers under include/zarc with no disposition: not delivered")
        print("      by the install rules, not in EXCLUDED, and not target-only")
        print("      ZEPHYR_TARGET_ONLY. Decide what the header is (MD-D1-F4):")
        for name in unaccounted:
            print("      unaccounted: %s" % name)
    if stale_target:
        failed = True
        print("\nFAIL: ZEPHYR_TARGET_ONLY entries that no longer describe the tree")
        print("      (absent, installed, or reachable from a host translation unit):")
        for name in stale_target:
            print("      stale disposition: %s" % name)
    if cxx_drift:
        failed = True
        print("\nFAIL: delivered C++ surface drifted from the pinned CXX_SURFACE")
        print("      (host-only public C++11/17 API; update CXX_SURFACE only with a")
        print("      recorded decision, package-scope.md documents the scope):")
        for name in cxx_drift:
            print("      c++ surface mismatch: %s" % name)
    if undocumented_cxx:
        failed = True
        print("\nFAIL: .hpp headers in the tree that the package neither delivers")
        print("      nor names in CXX_SURFACE:")
        for name in undocumented_cxx:
            print("      undocumented C++ header: %s" % name)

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
        print("\nPASS: every CI-exercised header is installed or excluded, and every"
              "\n      header in the tree carries an explicit disposition")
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
