# Native P01 project compilation and provisional observation

The supported topology remains the exact five-node project admitted by `p01_project.read`. The operator can compile its provisioned firmware inventory using the existing Zephyr and pinned Buildroot scripts:

```sh
PYTHONPATH=src python3 -m engineering.simulation.p01_project_build \
  --source "$ZARC" --commit "$ZARC_COMMIT" \
  --project "$PROJECT" --project-sha256 "$PROJECT_SHA256" \
  --buildroot "$BUILDROOT"
```

This command executes the existing role-specific build scripts, checks the exact project and source revision before and after compilation, and independently checks the generated artifact inventory. Use an isolated, provisioned Linux build checkout with no concurrent build or execution. Build execution and inventory agreement do not prove compiler provenance, native execution or product acceptance. Unsupported topology edits remain refused.

`p01_live.run_observed` follows the existing short native runner's cross-checked application grants and atomically publishes a bounded provisional snapshot in a trusted operation directory. No campaign digest is claimed for provisional frames; no control authority or physical timing is provided. Final retained evidence remains the authority. The sustained recorder remains a separate path. Native toolchain, emulator and browser qualification are not asserted by these source changes.
