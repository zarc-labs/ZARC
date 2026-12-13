# VDC interactive diagnostic replay and scene association

Status: 33 isolated host unit tests PASS (6 new, 27 existing); no retained artifact of
that run is recorded in-tree, so the count is a narration of the authoring session
rather than evidence. Uses the exact repository coverage matrix and topology fixture.
Two Chromium HTML smoke cases
PASS (baseline and revised); generated capture text, no native simulator run.
Full repository CI, independent protocol peers and acceptance NOT RUN.

This increment adds a local interactive Engineering Studio candidate: role
selection, three logical replay positions, device uptime, button and body PWM
command observations, historical event display, unknown current health, and a
SHA-256-bound report export. Every displayed observation reconciles with the
existing role-authorized session export and bounded read sequence. The static
four-role layout is illustrative, not 3D geometry. Unselected role data are not
exported. The view has no network connection, server, or vehicle command path.

An optional scene association checks the existing zarc.vehicle-scene/1 glTF
metadata against authorized diagnostic observations, including scenario,
variant, role, capture digest, local device time, signal type, units and value.
It requires an externally supplied canonical JSON SHA-256 pin for the scene,
rejects mismatches and emits a separate scene-link.json. It neither renders nor
copies the glTF, nor independently verifies source/build identity or geometry.
The scene metadata tests use authored contract-shaped fixtures, not a native
scene export. No new live twin integration or reverse authority is claimed.

Run from the repository root:

    PYTHONPATH=src python -m unittest tests.simulation.test_diagnostic_dashboard tests.simulation.test_diagnostic_workflow tests.simulation.test_diagnostic_session tests.simulation.test_diagnostic_events tests.simulation.test_diagnostic_console -v
    PYTHONPATH=src python -m engineering.simulation.diagnostic_dashboard --help

Use --capture, --topology, --coverage, --pins, --local-policy, --variant,
--principal, --roles and --out to generate a new local report directory. The
capture digests and local principal authority must come from the trusted caller;
CLI arguments alone are not production authentication. For scene association
also supply --scene and --scene-sha256 (canonical object SHA-256, not raw file
SHA-256). Open index.html locally; report.json is the scoped evidence envelope.
No existing output directory is overwritten. Browser smoke checks used direct
HTML rendering because local-file navigation was blocked in the test environment;
file navigation and download behavior were not verified.

Candidate links: ZARC-SVC-008/016, ZARC-ADOPT-017/018/046/047, ZARC-ENG-011,
WP17/27/39/48, IDC-12/13/16. No frozen requirement or acceptance status changed.
Actual selected protocol implementations and independent peers, native
Renode/Zephyr diagnostic execution, live 3D twin/Studio integration, approved
production authority and full CI remain open.
