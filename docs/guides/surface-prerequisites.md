# Surface prerequisites and platform reach

Which advertised ZARC surface runs on which host, what it needs, and where that
requirement is enforced in code. README.md links here from the Quickstart and from
[Verify the workspace](../../README.md#verify-the-workspace); the short prerequisite
list in [Getting started](getting-started.md) is the same information for a first read.

The table distinguishes three things the project has repeatedly conflated: a surface
that is *documented*, a surface that is *runnable* on a given host, and a surface whose
results are *evidenced* with retained artifacts. A row being runnable is not a claim that
it has been demonstrated; product acceptance remains `NOT RUN`.

| Surface | Command entry point | Operating system | Toolchain and privilege | Enforced in code |
| --- | --- | --- | --- | --- |
| Workspace gates | `python -m engineering requirements verify` · `architecture trace --check` · `architecture verify` | Windows, Linux, macOS | Git with a full history checkout (not a shallow clone), Python 3.10+ | `src/engineering/cli.py` root resolution; `docs/verify_requirements.py` |
| Publication gates | `python -m engineering publication verify-publications` | Windows, Linux, macOS | Python 3.10+, Poppler (`pdftotext`) for PDF extraction | `src/engineering/tooling/publication/check_terminology.py` (`pdftotext` lookup) |
| Terminology audit | `python -m engineering publication check-terminology --enforce --out build/terminology-audit-<revision>.json` | Windows, Linux, macOS | Python 3.10+, Poppler (`pdftotext`), a writable `build/` directory | `src/engineering/tooling/publication/check_terminology.py` |
| Portal build and local serving | `python -m engineering publication build --output build/requirements-site` · `verify` · `python -m http.server` | Windows, Linux, macOS | Python 3.10+, Node.js for website development, an empty output directory per build | `src/website/build.py` |
| Governance and baseline gates | `python -m engineering governance ...` | Windows, Linux, macOS | Git, OpenSSH (`ssh-keygen`) | `src/engineering/tooling/governance/baseline_approval.py` |
| Full Python campaign | `bash .github/scripts/full-python-campaign.sh` | **Linux x86-64 only** | CPython 3.12, a full Git checkout, native build tools, working local TCP and Unix-domain sockets, an actual Chromium executable named `chromium` | provisioned in [native-review.yml](../../.github/workflows/native-review.yml); a restricted container that denies sockets cannot supply these results |
| Native host runtime suite | `ctest` over the five-node native project | Linux host with named `ctest` configuration; native build tools required | CMake, a compiler toolchain, `chromium` for browser legs | `simulation/virtual-lab/native-project-execution.md` |
| Renode and P01 campaign | [simulation/renode/README.md](../../simulation/renode/README.md) | **Linux only** | `bash`, `git`, `ip`, `sudo`, `sha256sum`, `renode`, `renode-test`, `qemu-system-aarch64`, `python3`, SIL Kit 5.0.8, Buildroot, `west` on `PATH`, Zephyr workspace tag `v4.2.0`, Zephyr SDK 0.17.2, a clean tracked tree | `src/engineering/simulation/p01_demo.py` `TOOLS` and `preflight()`; `src/engineering/simulation/host_resources.py` returns no counters off Linux |
| Studio native soak | `src/engineering/simulation/studio_native_soak.py` | **Linux only** | Native soak harness inputs; the module branches on `sys.platform` and reports no Linux counters elsewhere | `src/engineering/simulation/studio_native_soak.py` |
| Container lab self-check | `docker/entrypoint.sh` | Container | Docker; writes `run/doctor.json` inside the container | `docker/entrypoint.sh` |
| WP14 register binder | `python -m engineering evidence wp14-register-binding` | Windows, Linux, macOS | Python 3.10+ and nothing else: it reads source text and repository documents, opens no process and writes no file | `src/engineering/tooling/evidence/wp14_register_binding.py`; registered at `src/engineering/tooling/catalog.py:187` |
| Virtual-lab claim report | `python simulation/virtual-lab/surface_report.py` with `PYTHONPATH=src` | Windows, Linux, macOS | A source checkout only — the script lives under the repository-root `simulation/` tree, which `pyproject.toml:125` does not install, so it is absent from a wheel and has no console-script or catalog entry | `simulation/virtual-lab/surface_report.py`; loaded by file path in `tests/test_scenario_snapshot.py:29-35` |
| **Installed console dispatcher** | `zarc --version` · `zarc --help` · `zarc list` (from `pip install zarc-engineering`, no checkout) | Windows, Linux, macOS | Python 3.10+ and nothing else: the wheel declares no runtime dependency, so `pip install` pulls the wheel alone | `pyproject.toml` `[project.scripts]` → `engineering.cli:main` |
| **Installed offline OAIF authority read** | `zarc oaif authority` · `zarc oaif contract` | Windows, Linux, macOS | Python 3.10+ only; the frozen contract schema and corpus bytes travel inside the wheel as native modules | `engineering/integration/oaif_schema_bundle.py` and `oaif_corpus_bundle.py`, verified by per-file digest |
| **Every other `zarc` command** | the remaining 137 entries `zarc list` prints (2026-12-31 census; see the dated correction below the table) | **A checkout, whatever the host** | Measured 2026-12-31 on Windows 11 AMD64 / CPython 3.14.10: none completed from an installed wheel outside a repository — 40 raised a traceback, 73 asked for repository-file arguments, the rest failed against a site-packages path. **Experimental as an installed capability**; supported from a checkout per the rows above | census in `docs/verification/clean-install-2026-12-31.json` |

> **Dated correction, 2027-01-01** (`Provenance: DELEGATED_AGENT_REMEDIATION_2027-01-01`). The 137 in the
> last row is 139 − 2, and 139 is that record's own dated count for 2026-12-31. Re-measured on
> 2027-01-01 on Linux x86-64 / CPython 3.14.4 at the current `release/7.0.0-rc` tip, `zarc list` prints
> **140** entries across the same 12 domains; the extra row is `oaif native-admit`, added by commit
> `ad5b74c9` on 2027-01-01. By the same arithmetic this row would then cover 138 entries. That arithmetic
> is not a new measurement: the outcome census — which entries complete, crash, or refuse from an
> installed wheel outside a repository — was not re-run on the Linux host, so the 40 / 73 / rest split
> and the two commands that completed stay the 2026-12-31 figures. Count reconciliation (148 catalogued
> rows, 23 non-executable, 14 aliases, 1 hardcoded command) is in
> [Installation and supported surface](installation.md) under "What an installed wheel can actually do"
> and in `docs/traceability/demo-scope-matrix-7.0.0-2027-01-01.md` section F.4.

The three rows above are the installed product; every row above them is the checkout. They are not
the same surface and a host reaching one does not thereby reach the other. Installation, removal,
the operating systems and architectures actually measured, and the limits are in
[Installation and supported surface](installation.md).

## The Linux guards, measured

- `src/engineering/simulation/p01_demo.py` `preflight()` requires
  `sys.platform.startswith("linux")` with the message
  "P01 native demo requires a provisioned Linux runner".
- `src/engineering/simulation/host_resources.py` returns `None` for the process-accounted
  storage counters and the resident-set peak on any non-Linux host, so those measurements
  are unavailable rather than zero.
- [simulation/renode/README.md](../../simulation/renode/README.md) records that none of the
  campaign tools were present on the audit host, which is Windows, and that no local
  campaign has been executed or evidenced from this checkout.

## Runnable is not measured (2026-12-28)

The two surfaces added above are runnable everywhere and prove nothing about performance.
`wp14_register_binding` answers one question — do the Z-WP14 registers still describe this
checkout — and its own report states `sources_executed: 0`, `benchmarks_run: 0`,
`figures_produced: 0`, `budget_verdict: NOT ASSESSED` and `measurement: NOT RUN`
(`src/engineering/tooling/evidence/wp14_register_binding.py:540-549`). `surface_report.py` prints a
claim map whose terminal-result, provider-health and frontend-display axes stay `NOT RUN` /
`NOT RENDERED` because no run happened; only its own operation axis can be filled
(`simulation/virtual-lab/surface_report.py:43-51`). No number in either output is a measurement of a
vehicle, an emulator or a target, and neither has a hosted invocation as of this revision.

## Running a surface this host cannot reach

A prerequisite failure is a result, not a pass. The campaign documents state their own
limits: a skipped test is not a passed test, and a prerequisite failure means the full
campaign was not run. See [Status and claims](../../README.md#status-and-claims).
