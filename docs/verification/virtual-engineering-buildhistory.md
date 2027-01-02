# Offline build-history and portable host reference

## Scope and versions

The adapter admits three documented Yocto Project 5.1 buildhistory text files:
image-info.txt, sdk-info.txt and installed-package-names.txt. See
https://docs.yoctoproject.org/5.1/dev-manual/build-quality.html section 31.2.
AGL may be declared as source for the same subset; this does not establish
native AGL evidence. The existing IMAGE_MANIFEST adapter is unchanged.

ASCII metadata keys are uppercase identifier names. Values are preserved as
opaque single-line strings, including empty values and original numeric
spelling. IMAGESIZE and SDKSIZE are decimal text (no conversion of size units).
Package names are unique tokens. Canonical output sorts keys/names, normalizes
line endings to LF and omits blank lines; input record order is not semantic.
Unsupported syntax, duplicate rows, invalid sizes, versions and claims of
qualification are rejected. No variable expansion or command execution occurs.
Comparison distinguishes absent values from present empty strings and reports
added, removed and changed keys. Different artifact kinds cannot be compared.
The legacy comparison report remains version 1. The separate
`compare_buildhistory_with_provenance` version-2 report also retains the two
declared source families and explicitly indicates whether they differ, even
when every metadata value is identical. Neither establishes platform equivalence.

The separate media-library reference specimen performs a deterministic sum of
fictional track durations in integer milliseconds. It distinguishes zero and
missing data. Expected 165500 ms from 120000 + 0 + 45500; one missing entry.
Run from the root with src on PYTHONPATH:
- python -m unittest discover -s tests -p test_virtual_engineering_buildhistory.py
- python examples/virtual-sdv-lab/observe_host_reference.py

## Evidence

Local execution on Windows 11, CPython 3.14.10: 57 focused virtual engineering
tests passed, including six new tests. The standalone host observation returned
PASS with the expected 165500 milliseconds, four records, three known durations
and one missing duration. The fixture is synthetic; it is not an AAOS application,
a simulator, or independent qualification. Ubuntu and Debian not executed
(WSL returned access denied); no AAOS, Zephyr, QEMU or Renode tooling was found
on the inspected command path. Native AGL and Yocto build and full Windows host
qualification remain unestablished. Existing OAIF contract is unchanged.
