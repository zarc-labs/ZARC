# Local interactive Engineering Studio

IDC-13 / IDC-08 / WP48, virtual development candidate. The desktop uses
Python Tk on a trusted local machine and requires no browser server or hosted
account. On Linux, install the distribution's matching Python Tk package if
unavailable. The existing native lab requires its documented Linux, pinned
Renode and Zephyr environment.

From a committed checkout with PYTHONPATH set to src and the repository root:

```sh
python -m engineering.local_exchange.studio_desktop
python -m unittest tests.local_exchange.test_studio_project tests.local_exchange.test_studio_desktop -v
```

Project tab: edit the name and timeout, select the fixed native case catalog,
save a new revision-bound JSON project, reopen compatible projects, preview a
plan, explicitly invoke the native lab, or inspect a retained run. The desktop
orders cases by the catalog; use the existing CLI for arbitrary case order.
Native output directories must be new and outside the source checkout. Native
execution and verification run in a worker; closing while active is disabled.

Functional ECU lab: edit the JSON inventory and logical stimuli and execute
the existing FunctionalVehicleLab. Supports its bounded GPIO/ADC/DAC/PWM/timer
models and logical ticks only. A declared ISA or memory size is not a CPU
emulation or memory measurement. This configuration is NOT used to generate
native firmware or to modify the fixed native fixture.

Recorded diagnostics: select the capture directory, trusted capture digest
pins, trusted local authorization policy, principal, variant and role. Calls
the existing DiagnosticSessions API; no actual authentication is added by the
desktop. The export contains scoped historical records, not live health,
physical DTCs or write operations. Do not select real customer records.

Recorded digital twin: select a verified vehicle evidence bundle and expected
manifest digest obtained separately, variant and run. The existing verifier
checks the evidence, and the project revision must match. Export new-only
offline HTML, presentation JSON and an illustrative glTF scene. The HTML
shows recorded logical signals and does not provide live actuation or physical
correlation. The local browser opens only matching generated presentation HTML.

Supplier exchange: executes the existing authored H0-03 synthetic change-impact
and recipient reference campaign, with 1–10 repeats. Only the existing digest-
bound overview is displayed; internal recipient deliveries and benchmark data
are not exported by this tab. The synthetic and native results are not merged.

Evidence tab: displays and exports the latest successful operation's result,
including explicit failed native verdicts if supplied by the runner. A refused
operation leaves the last result visible with a refusal status; no new
passing evidence is generated. Each evidence domain keeps its own scope and
identity. No shared aggregate acceptance is calculated.

The service tests exercise deterministic functional stimuli, refusal, revision
binding, verifier delegation and new-only exports. Actual graphical interaction,
native execution, integrated diagnostic/twin end-to-end operation, installation
packaging, cross-platform qualification, independent verification, expanded
native configuration and physical work remain open. No frozen requirement or
acceptance change. Candidate contribution to ADOPT-052 only; C0.
