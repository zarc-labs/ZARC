# Native harness placement: the `test_*.py` modules that live under `src/runtime`


Commit pin: 03b53865f7a3f02e953c05fcb1cdace5da99f598
Scope: the three `test_*.py` files tracked under `src/runtime` at that commit, found with
`git ls-files 'src/**test_*.py'` (seven paths in total; the four under `src/engineering` are
intentionally named product modules, not suites). This is the placement record required for
those three: they stay where the native build and the native CI jobs read them, and this
document states where and why, per file. The relocation limb of the finding was executed
against this base and refused on measured coupling, recorded below.

`pyproject.toml` excludes `runtime*` from packaging (`[tool.setuptools.packages.find]`) and
scopes coverage to `engineering` (`[tool.coverage.run] source`), so a file under `src/runtime`
is invisible to the Python discovery roots; that exclusion is deliberate — `src/runtime` is
native source built outside pip — and enforced by `tests/test_distribution_packaging.py`.
Invisibility to the Python discovery root is therefore the intended posture for native
harnesses, not an accident to undo by moving them.

## `src/runtime/core/bindings/canfd/test_verify_metrics.py`

- Executor (recorded in `docs/verification/test-command-map.json` as
  `.github/workflows/verify-native-binding.yml (unittest-discover)`):
  `python3 -m unittest discover -s src/runtime/core/bindings/canfd -p test_verify_metrics.py -v`
  at `.github/workflows/verify-native-binding.yml:19`.
- Coupling that fixes its location: it imports its subject with the top-level statement
  `from verify_metrics import report`; that resolves only because `unittest discover -s`
  roots `sys.path` at the sibling directory holding `verify_metrics.py`. Under `tests/` the
  import needs `src/runtime/core/bindings/canfd` on the path, which the packaging posture
  above refuses to provide. The workflow's `-s` argument is the move's second blocker, and
  `.github/**` is owned by the CI-pinning lane, not by the lane that writes here.

## `src/runtime/core/tests/test_native_observation_peer.py`

- Executor (recorded in the command map as `src/runtime/core/tests/CMakeLists.txt (ctest)`):
  CTest registration `add_test(NAME native_protobuf_peer COMMAND ${Python3_EXECUTABLE}
  ${CMAKE_CURRENT_SOURCE_DIR}/test_native_observation_peer.py $<TARGET_FILE:native_observation>)`
  at `src/runtime/core/tests/CMakeLists.txt:72`, gated by the cache option
  `ZARC_NATIVE_PROTOBUF_PEER` and `find_package(Python3)`.
- This is a native build harness, not a Python-suite module: it takes the freshly built
  shared library as `argv[1]`, loads it with `ctypes`, and imports `google.protobuf`
  (upstream peer, version-checked at runtime) at module scope. Placing it under the tests/
  discovery root would make `unittest discover -s tests -t .`
  (`.github/scripts/full-python-campaign.sh:101`) import it in an environment without the
  built target — an ImportError inside collection, i.e. the whole aggregate campaign, not
  just this peer, would go red. Its CMake registration is also how the map attributes the
  executor: the generator resolves the `${CMAKE_CURRENT_SOURCE_DIR}`-relative script path
  against the CMakeLists directory, so any destination outside that tree silently drops the
  ctest attribution from the published map.
- The CMake `foreach`/`add_test` scope of the native core is separately policed by
  `src/engineering/tooling/verification/check_ctest_scope.py`, which requires every
  registered CTest name to execute; a harness the registration cannot find is a red gate.

## `src/runtime/core/zephyr/test_verify_execution_dependencies.py`

- Executors (recorded in the command map): `python3 -m unittest discover -s
  src/runtime/core/zephyr -p test_verify_execution_dependencies.py -v` at
  `.github/workflows/verify-native-core.yml:47` and direct script execution
  `python3 src/runtime/core/zephyr/test_verify_execution_dependencies.py -v` at
  `.github/workflows/native-review.yml:133`.
- Coupling: top-level `from verify_execution_dependencies import APP_SOURCES, audit` — the
  same sibling-import posture as the canfd harness — plus two workflows that hard-path the
  file. Both workflow files are owned by the CI-pinning lane.

## Common blocker and what a move must touch together

All three paths are additionally listed by exact path inside the REUSE.toml Apache-2.0
header-migration annotation (lines 764, 1007 and 1094 at the pin above); `REUSE.toml` is not
in this lane's write set. A future relocation must therefore land, in one integrated change,
the file move, the `.github/workflows` references (verify-native-binding.yml,
verify-native-core.yml, native-review.yml), the CTest registration in
`src/runtime/core/tests/CMakeLists.txt` (peer only), the REUSE.toml path entries, and a
command-map regeneration — anything less trades a placement wart for a red gate or, worse,
for a native CI job that quietly collects zero tests. The finding stays open on that limb;
this document closes the recording limb.
