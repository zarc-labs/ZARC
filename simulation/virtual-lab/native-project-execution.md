# Native P01 project compilation and provisional observation

The supported topology remains the exact five-node project admitted by `p01_project.read`. The operator can compile its provisioned firmware inventory using the existing Zephyr and pinned Buildroot scripts:

```sh
PYTHONPATH=src python3 -m engineering.simulation.p01_project_build \
  --source "$ZARC" --commit "$ZARC_COMMIT" \
  --project "$PROJECT" --project-sha256 "$PROJECT_SHA256" \
  --buildroot "$BUILDROOT"
```

This command executes the existing role-specific build scripts, checks the exact project and source revision before and after compilation, and independently checks the generated artifact inventory. Use an isolated, provisioned Linux build checkout with no concurrent build or execution. Build execution and inventory agreement do not prove compiler provenance, native execution or product acceptance. Unsupported topology edits remain refused.

`p01_live.run_observed` follows the existing short native runner's cross-checked application grants and atomically publishes a bounded provisional snapshot in a trusted operation directory. No campaign digest is claimed for provisional frames; no control authority or physical timing is provided. Final retained evidence remains the authority. The sustained recorder uses `studio_native_soak.run(..., on_progress=callback)`. The optional callback reports the number of complete matched 19-scalar grants consumed, never a recording seal. The recorder still validates the completed campaign and compares the sealed recording with deterministic replay; the modern Studio sustained profile retains its own independent project pin. Native toolchain, emulator and browser qualification are not asserted by these source changes.

## Modern Studio integration

The corresponding local engineering workspace is described in the [Studio host documentation](https://github.com/zarc-labs/ZARC-Studio/blob/main/desktop/README.md), including dedicated pinned short and sustained profiles, explicitly enabled project switching and bounded progress. See [Source Workbench](https://github.com/zarc-labs/ZARC-Studio/blob/main/docs/source-workbench-candidate.md) for trusted local clangd, compiler and fixed GDB actions. Synthetic authoring, general topology generation and physical acceptance remain separate.

## Sustained native qualification run

The existing **Verify Renode virtual prototype** workflow can execute 3,600 matched grants using its provisioned five-node runner, with a sealed recording and independently reproduced recording digest. Manual dispatch defaults to 3,600 (zero disables the soak). An explicitly requested main merge commit containing `[native-soak]` also requests the full run; ordinary pushes do not incur that extra campaign. Its gate requires 68,400 scalar rows, exact grant/time population, recording agreement and acceptance `NOT RUN`. The report now records host supervisor and reaped-child CPU time and fault deltas, and separately labelled lifetime RSS high-water marks. These are Linux host measurements, not aggregate memory, ECU resource use, GPU utilization or physical timing. The workflow result and retained report must be inspected before any qualification claim.

## Portable logical topology build beyond P01

The Studio architecture editor can export `zarc.studio-portable-topology/1` for any of the five declared architecture families, with up to eight logical services and their declared ECU/network allocation. Use the exact source revision and independently hashed topology file:

```sh
PYTHONPATH=src python3 -m engineering.simulation.portable_topology_build \
  --source "$ZARC" --commit "$ZARC_COMMIT" \
  --project "$TOPOLOGY" --project-sha256 "$TOPOLOGY_SHA256" --output "$NEW_OUTPUT"
```

The builder independently validates graph identity and dependencies, computes numeric dependency and logical resource masks, generates a C composition driver, compiles the actual portable runtime, and checks observed start/stop/ownership against the plan. Unreachable declared dependencies are mapped to readiness refusal; there is no actual network execution. All services are mandatory in this bounded profile, each receives one logical resource bit, and disabled/unreachable hosts cause an unavailable start. This is a single host logical composition test, not ECU-specific firmware, physical resource placement, arbitrary deployment generation or product acceptance. Build inputs, generated source, executable, plan and native output are retained with SHA-256 identities.

## Per-ECU candidate generation beyond the global eight-service limit

Use `python3 -m engineering.simulation.distributed_topology_build` with the same exact source, revision, project digest and new output arguments as the portable builder. The distributed profile accepts up to 256 declared services and 128 nodes, with at most eight services per ECU (existing portable-core ABI). It generates a distinct composition, executes each against the actual host core and generates a Zephyr application for each declared ECU. With `--zephyr-workspace` pointing to the existing pinned Zephyr 4.2.0 workspace, it also compiles each for the supported `nucleo_h743zi` target. All cross-ECU dependency bindings remain explicitly UNBOUND, resulting in unavailable readiness, not simulated remote success. Empty ECUs report EMPTY. The retained per-node image and observation hashes are build evidence, not emulator deployment, hardware qualification or product acceptance. The native-core workflow exercises a twelve-service topology and retains artifacts. 

## Per-ECU target execution

The distributed build CLI admits `--renode` only together with `--zephyr-workspace`. It compiles each generated target, starts an independent instance of the existing Nucleo H743ZI Renode platform, loads the exact generated ELF and checks the expected composition result on USART3. The native-core workflow now requests this path for the twelve-service fixture. The per-node Robot result and log are retained and hashed. This is separate ECU target execution; remote dependency transport remains unbound, no physical ECU is flashed, and no system acceptance or distributed synchronization is asserted.

## Paired modern Studio native browser gate

The Renode workflow exposes manual input `studio_native_browser` for the real provisioned 32-grant browser journey. The test uses an explicit pinned Studio checkout and current upstream build artifacts. It checks the existing PID/network/TAP containment before attempting execution and refuses to bypass it. A passing run requires advancing provisional native grants, final completed native observations and actual viewport frame measurements. Physical GPU qualification remains separate. The sustained recording gate is still independently selectable, with 3600 grants by default for manual workflow dispatch.

## Paired structural repository inventory

The `verify-repository-inventory.yml` workflow retains both exact tracked Git trees, object identities, file sizes, selected Python/JSON/JavaScript syntax checks and probable local Markdown-link findings. Each entry declares its actual check scope; special, oversized or non-code files remain inventory-only/review items. Findings are not silently promoted to acceptance, and the structural inventory is not a full dependency security, semantic, legal or native execution audit. The workflow retains machine-readable JSON for each exact revision.

Per-ECU target compilation now retains `target-build.log` separately from the structured result, including logs on failed compilation. The builder records and rechecks the exact host compiler, west launcher and Renode executable/runner digests when applicable. These are selected executable identities, not an exhaustive toolchain dependency manifest or a deployment verdict.

### One-hour host observation window (WP-02)

The P01 producer records a separate `grant-host-timing.json` using host monotonic nanoseconds, starting after the ECU readiness markers and ending at the last committed grant. The campaign validates and hashes the entire ordered timing series and reports its maximum grant interval. The 3,600-grant qualification workflow now also requires at least 3,600 seconds in that producer window. Boot, final oracle evaluation and recorder cleanup cannot inflate it. Logical grant time and wall-clock time remain distinct; this is a scoped observation window, not a physical real-time or uninterrupted processor-execution guarantee. An accelerated logical-hour run remains useful evidence but does not close the approved wall-clock qualification.

### Per-ECU build progress and retained checkpoint

The existing distributed builder atomically publishes `build-progress.json` at actual generation, host validation, firmware compilation, target emulation and node-completion boundaries. It binds the sorted completed ECU prefix to the exact topology digest, upstream revision and build mode. The terminal build report pins the last progress bytes, but a progress file alone is provisional and cannot establish successful execution or cleanup. Interrupted builds retain their last stage for inspection; automatic reuse of partial artifacts or resumption of target state is not admitted.

Studio now independently validates the producer's final checkpoint against the retained native report and checks claimed checkpoint identities again during read-only recovery. See [Studio desktop setup](https://github.com/zarc-labs/ZARC-Studio/blob/main/desktop/README.md). The paired structural inventory workflow also compares the tracked scope and closure publications byte-for-byte at explicitly pinned revisions. This is a consistency check, not evidence that the ten work packages are complete.
