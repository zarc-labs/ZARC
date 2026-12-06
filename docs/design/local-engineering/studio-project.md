# Local Engineering Studio project candidate

IDC-13 / IDC-08 / WP48, virtual development only. This local CLI adds versioned
project configuration and orchestrates the existing revision-bound Renode lab.
It is separate from the synthetic supplier-exchange Engineering Studio and
does not transfer supplier packages into native evidence or public Pages.

From a committed checkout (Linux with the pinned native environment described
in simulation/renode/virtual-lab.md), set PYTHONPATH to src and the repository
root, then use:

```sh
python -m engineering.local_exchange.studio_project init project.json --name "Vehicle lab" --case vehicle-baseline --case vehicle-revised
python -m engineering.local_exchange.studio_project plan project.json
python -m engineering.local_exchange.studio_project run project.json --workspace /opt/zephyr-workspace --renode /opt/renode --sdk /opt/zephyr-sdk --output /tmp/studio-run
python -m engineering.local_exchange.studio_project inspect project.json --output /tmp/studio-run
python -m unittest tests.local_exchange.test_studio_project -v
```

Open the generated studio/index.html in the native output directory.
Project files are new-only on creation. Cases are selected from the existing
runner catalog; the plan is explicitly NOT RUN. The run command delegates to
the actual lab CLI with fixed arguments, not a configurable command executor.
The output must be new and outside the checkout. The evidence projection checks
source identity, selected case order, per-case records, declared suite and
Robot test inventory, ELF file digests and native aggregate consistency.
A failed or incomplete native run is never represented as passing.
Raw outputs remain local. The offline report is not a hosted GUI or an
independent trust channel.

Candidate contribution to ZARC-ADOPT-052: version-bound selected local SIL
orchestration only. The project and evidence format are candidate local
interfaces, not new frozen requirements. Fixture tests use fabricated local
files to test admission; they are not native execution results. No physical
bench, independent peer, source authentication, HIL portability, mandatory
test waiver, qualification, or product acceptance is established.
Calibration, actual native execution, project editing UI, unified diagnostic
and twin views, broader configuration selection, lifecycle packaging and
independent verification remain open. Acceptance NOT RUN, C0.
