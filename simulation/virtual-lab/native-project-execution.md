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
