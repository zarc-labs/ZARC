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

Recorded digital twin: select a verified vehicle evidence package and expected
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

## Project persistence and portal

Functional workspaces can be saved as new revision-bound JSON files and reopened
only on the same checkout revision. The functional engine validates the inventory
and stimuli on admission; native configuration is still the fixed native catalog.
The public portal Engineering Studio route provides browser-local native project
editing, JSON import and export. It does not execute native software or transmit
local input. The public editor accepts printable ASCII names and catalog-order
cases; the local CLI supports the wider valid local project contract.

Install a local launcher with `python -m engineering.tooling.studio.install_studio PATH_OUTSIDE_CHECKOUT`
and start it with `python PATH_OUTSIDE_CHECKOUT/launch.py`. The destination must
be new; a tracked source change or revision change refuses launch. This is a
source-checkout launcher, not a standalone binary installer. Python/Tk, Git and
native dependencies must be provided separately. The portal and installer do
not establish independent acceptance or deployment.

The native project tab can inspect the repository reference topology and
capability matrix using the existing topology validator. The twin tab can
inspect static ELF load-range observations using the existing evidence-bound
resource measurement. These are configuration and static observations, not
runtime resource budgets, physical measurements, or additional native profiles.

## Expanded Studio workflow

The Architecture tab opens the validated fixed native topology and observation monitor. Functional workspaces can be prepared in the browser or desktop and configured in the step-wise provider facade. The local Scenario, Local tools, and Recorded digital twin tabs expose the selected host comparison, QEMU batch, dependency discovery, verified offline replay and glTF/GLB workflows. See `studio-session-workflow.md` for limits and regression selectors. `python PATH_OUTSIDE_CHECKOUT/launch.py --check` checks the recorded interpreter's Tk import; graphical display and native environment remain separate prerequisites.

## Local trace and declared change review

The Requirements trace tab uses the existing implementation register generator
and bidirectional trace builder against a clean tracked checkout matching the
project revision. Search by requirement, clause, verification or stakeholder
need ID; a parent requirement query includes its separately scoped clauses.
The resulting sealed JSON can be exported through Evidence. Candidate source,
test selectors and acceptance criteria are not observed execution or approval.
A complete checkout with the documented historical baseline tags is required
where the register generator needs them; a single-revision portable snapshot
is not sufficient for that review.

The Supplier exchange tab also accepts three explicitly selected local JSON
documents: baseline dependency snapshot, active dependency snapshot and check
inventory, in the existing evidence validity service format. See
[dependency evidence policy](dependency-evidence-policy.md). The comparison
identifies invalidated, held and candidate-unchanged evidence based on the
declared pins. All mandatory and full-reference checks remain required; no
recipient decision, actual evidence authentication, execution reduction or
reuse authorization is granted. Do not select private customer records.

Launcher installation requires the review source to be present in the
committed source inventory; untracked files cannot substitute for required
source. This remains a source launcher and portable source snapshot rather
than an independently qualified OS-native installer.

Regression selectors:
`python -m unittest tests.local_exchange.test_studio_review tests.test_studio_install tests.test_studio_portable -v`.
These tests cover local review boundaries; native execution, independent
supplier pilot, GUI qualification, packaging and product acceptance remain
open.

## Multi-recipient local comparison

The Supplier exchange tab accepts a `zarc.studio-recipient-campaign/1` JSON
document with the current `source_commit` and a `recipients` array. Each entry
contains exactly `supplier_id`, `recipient_id`, `configuration_id`, `baseline`,
`active` and `checks`. The latter three values use the existing
[dependency evidence policy](dependency-evidence-policy.md) snapshot and check
inventory formats. Each triple of identities must be unique. At most 32
recipient configurations and 10,000 total declared checks are admitted;
local input and output JSON limits also apply.

Select the campaign and assess all configurations. Each assessment is
sealed separately; the aggregate report binds the current project, source
revision and exact canonical input. Export the displayed report via Evidence.
To review it again, select the same campaign, retained report and independently
obtained `record_sha256` pin, then recompute. A match means local declared
inputs and calculations agree; it does not authenticate a supplier, authorize
reuse or establish a recipient decision. All full-reference and mandatory
checks remain required, and no data is sent to another party.

The source launcher also generates `launch.cmd` for Windows and `launch.sh`
for Linux/macOS, alongside the existing `launch.py`. Use Python 3 on PATH
for the convenience entry points; the launcher invokes the recorded
interpreter. For a revision change, retain the previous clean checkout and
its launcher, install the new revision into a new directory and choose the
desired launcher explicitly. No existing installation is overwritten.
This is not a self-contained native OS installer or clean-host qualification.
