"""Public VDC Engineering Studio: local-only native project authoring."""
# SPDX-License-Identifier: MIT
import json
from simulation.renode.lab import CASES, case_plan
from engineering.simulation.topology import validate_topology
from .data import REPO, ROOT
from .layout import e, page, page_head, section, status_tags, table


def studio(site):
    body = page_head("Engineering Studio", "Virtual Development Centre — configure local native lab projects and inspect the development workflow.",
                     meta=status_tags(site), kicker="VDC / engineering")
    body += ('<nav class="studio-jump" aria-label="Studio workflow">'
             '<a href="#workspace">1 · Architecture and stimuli</a>'
             '<a href="#project">2 · Native project</a>'
             '<a href="#catalog">3 · Native cases</a>'
             '<a href="#local">4 · Local execution and evidence</a></nav>')
    checks = "".join(
        f'<p><label for="studio-case-{e(case)}"><input id="studio-case-{e(case)}" type="checkbox" data-studio-case value="{e(case)}"'
        + (' checked' if case == CASES[0] else '') + f'> {e(case)}</label></p>'
        for case in CASES)
    editor = (
        '<p>This browser editor prepares a revision-bound local project. No file is uploaded; '
        'native builds and tests require the local desktop or CLI. Acceptance NOT RUN.</p>'
        f'<p>Source revision: <code>{e(site.checkout)}</code></p>'
        f'<form id="studio-project" data-revision="{e(site.checkout)}">'
        '<p><label for="studio-name">Project name</label> '
        '<input id="studio-name" value="Vehicle lab" maxlength="80"></p>'
        '<p><label for="studio-timeout">Timeout per native command (seconds)</label> '
        '<input id="studio-timeout" type="number" min="1" max="3600" value="1800"></p>'
        '<fieldset><legend>Native case catalog — execution order follows this list</legend>'
        + checks + '</fieldset>'
        '<p><label for="studio-import">Open local project JSON</label> '
        '<input id="studio-import" type="file" accept=".json,application/json"></p>'
        '<p id="studio-status" role="status" aria-live="polite">JavaScript required for project authoring.</p>'
        '<button class="tool" id="studio-download" type="button" disabled>Download project JSON</button>'
        '<fieldset><legend>Local browser draft</legend>'
        '<p>Save explicitly in this browser for the exact source revision. Shared computers may expose saved drafts; '
        'download JSON for a portable backup. Browser storage may be cleared or unavailable.</p>'
        '<button class="tool" id="studio-new" type="button">New project</button> '
        '<button class="tool" id="studio-save" type="button">Save draft (replace saved draft)</button> '
        '<button class="tool" id="studio-restore" type="button">Restore saved draft</button> '
        '<button class="tool" id="studio-clear" type="button">Clear saved draft</button>'
        '<p id="studio-storage-status" role="status" aria-live="polite"></p></fieldset>'
        '<pre id="studio-output" aria-label="Project JSON preview"></pre></form>')
    topology = json.loads((ROOT / "simulation/vehicle/topology-reference.json").read_text(encoding="utf-8"))
    coverage = json.loads((ROOT / "simulation/vehicle/coverage-matrix.json").read_text(encoding="utf-8"))
    validate_topology(topology, coverage)
    workspace = (
        '<p>Edit functional ECU allocations and stimuli for the existing local Studio workspace schema. '
        'This page does not run firmware. Native topology is a fixed, validated reference; arbitrary native networks are not admitted.</p>'
        f'<form id="workspace-editor" data-revision="{e(site.checkout)}" data-native-topology="{e(json.dumps(topology))}">'
        '<fieldset><legend>Architecture</legend><p><label for="workspace-view-mode">View</label> '
        '<select id="workspace-view-mode"><option value="functional">Functional ECU architecture</option>'
        '<option value="native">Fixed native CAN FD fixture</option></select></p>'
        '<p id="workspace-view-status" role="status" aria-live="polite">Loading 3D architecture when JavaScript is available.</p>'
        '<canvas id="workspace-canvas" class="studio-canvas" width="800" height="424" hidden role="img" '
        'aria-label="Interactive ECU architecture. Use component selection and camera controls below."></canvas>'
        '<p><label for="workspace-yaw">Rotation</label> <input id="workspace-yaw" type="range" min="-180" max="180" value="35"> '
        '<label for="workspace-zoom">Zoom</label> <input id="workspace-zoom" type="range" min=".6" max="1.5" step=".1" value="1"></p>'
        '<p><label for="workspace-selection">Select component</label> <select id="workspace-selection"></select></p>'
        '<pre id="workspace-details" aria-label="Selected component details"></pre>'
        '<h3>Topology inventory</h3>'
        '<p>Inspect declared ECU and network memberships without relying on 3D graphics. '
        'A declared connection is not proof of traffic, timing or physical wiring.</p>'
        '<p id="workspace-inventory-status" role="status" aria-live="polite">Validate the workspace to display its inventory.</p>'
        '<div id="workspace-inventory" hidden><table>'
        '<caption>Declared architecture components and connections</caption><thead><tr>'
        '<th scope="col">Type</th><th scope="col">Component</th><th scope="col">Target / protocol</th>'
        '<th scope="col">Declared connections</th><th scope="col">Details</th></tr></thead>'
        '<tbody id="workspace-inventory-rows"></tbody></table></div></fieldset>'
        '<p><label for="workspace-ecus">ECU allocation JSON</label></p>'
        '<textarea id="workspace-ecus" rows="10" cols="60" class="studio-json"></textarea>'
        '<fieldset><legend>Guided functional stimuli</legend>'
        '<p>Add or remove logical input events without editing JSON. These are authored inputs, not executed observations. '
        'The fixed native CAN FD view is not editable here.</p>'
        '<p><label for="workspace-event-ecu">ECU</label> <select id="workspace-event-ecu"></select> '
        '<label for="workspace-event-port">Peripheral</label> <select id="workspace-event-port"></select></p>'
        '<fieldset><legend>Manage allocated peripherals</legend>'
        '<p><label for="workspace-port-name">New peripheral name</label> '
        '<input id="workspace-port-name" maxlength="64" value="signal"> '
        '<label for="workspace-port-kind">Type</label> <select id="workspace-port-kind">'
        '<option>gpio</option><option>adc</option><option>dac</option><option>pwm</option><option>timer</option></select> '
        '<button class="tool" id="workspace-port-add" type="button" disabled>Add peripheral</button> '
        '<button class="tool" id="workspace-port-remove" type="button" disabled>Remove selected peripheral</button></p>'
        '<p>Remove dependent stimuli before removing a peripheral. At least one peripheral is required per ECU.</p></fieldset>'
        '<p><label for="workspace-event-tick">Logical tick</label> '
        '<input id="workspace-event-tick" type="number" min="1" max="9007199254740991" step="1" value="1"> '
        '<label for="workspace-event-value">Raw value</label> '
        '<input id="workspace-event-value" type="number" min="0" step="1" value="0"> '
        '<button class="tool" id="workspace-event-add" type="button" disabled>Add stimulus</button></p>'
        '<p id="workspace-event-range" role="status" aria-live="polite"></p>'
        '<div id="workspace-event-list" hidden><table><caption>Authored logical stimuli in input order</caption>'
        '<thead><tr><th scope="col">Tick</th><th scope="col">ECU</th><th scope="col">Peripheral</th>'
        '<th scope="col">Raw value</th><th scope="col">Action</th></tr></thead>'
        '<tbody id="workspace-event-rows"></tbody></table></div></fieldset>'
        '<p><label for="workspace-events">Stimulus JSON (advanced)</label></p>'
        '<textarea id="workspace-events" rows="8" cols="60" class="studio-json"></textarea>'
        '<fieldset><legend>Add functional ECU</legend>'
        '<label for="workspace-id">ECU ID</label> <input id="workspace-id" maxlength="64" value="gateway"> '
        '<label for="workspace-isa">ISA label</label> <select id="workspace-isa"><option>arm</option><option>riscv</option></select> '
        '<label for="workspace-memory">Memory bytes</label> <input id="workspace-memory" type="number" min="1" max="1099511627776" value="65536"> '
        '<button class="tool" id="workspace-add" type="button">Add ECU</button> '
        '<button class="tool" id="workspace-remove" type="button">Remove selected functional ECU</button></fieldset>'
        '<p><button class="tool" id="workspace-update" type="button">Validate and update architecture</button> '
        '<button class="tool" id="workspace-new" type="button">New workspace</button></p>'
        '<p id="workspace-status" role="status" aria-live="polite">JavaScript required for workspace editing.</p>'
        '<p><label for="workspace-import">Import workspace JSON</label> <input id="workspace-import" type="file" accept=".json,application/json"> '
        '<button class="tool" id="workspace-export" type="button" disabled>Download workspace JSON</button></p>'
        '<fieldset><legend>Revision-bound local draft</legend>'
        '<button class="tool" id="workspace-save" type="button">Save draft (replace saved draft)</button> '
        '<button class="tool" id="workspace-restore" type="button">Restore draft</button> '
        '<button class="tool" id="workspace-clear" type="button">Clear draft</button>'
        '<p id="workspace-storage-status" role="status" aria-live="polite"></p></fieldset>'
        '</form>')
    body += section("Architecture and functional ECU workspace", workspace, anchor="workspace")
    body += section("Project configuration", editor, anchor="project")
    rows = []
    for case in CASES:
        _, suite, _, images, _ = case_plan(case)
        rows.append([e(case), e(suite), e(len(images)), "NOT RUN"])
    body += section("Native case catalog", table(["Case", "Robot suite", "ELFs", "Editor execution"],
                     rows, caption="Native fixtures available to the provisioned local runner"), anchor="catalog")
    body += section("Local Studio and evidence",
                    '<p>The desktop runs functional ECU stimuli, native fixtures and synthetic supplier exchange, '
                    'and inspects scoped recorded diagnostic and digital twin evidence. The browser does not run firmware.</p>'
                    '<p>Install a source-checkout launcher: <code>python src/engineering/tooling/studio/install_studio.py PATH_OUTSIDE_CHECKOUT</code>. '
                    'Check the interpreter with <code>python PATH_OUTSIDE_CHECKOUT/launch.py --check</code>; '
                    'then execute <code>python PATH_OUTSIDE_CHECKOUT/launch.py</code>.</p>'
                    f'<p><a href="{REPO}/blob/{e(site.checkout)}/docs/design/local-engineering/studio-desktop.md">Desktop instructions</a> · '
                    '<a href="engineering-evidence.html">Synthetic engineering evidence</a> · '
                    '<a href="prototype.html">Prototype and native lab plan</a> · '
                    '<a href="architecture.html">Architecture and traceability</a> · '
                    '<a href="requirements.html">Controlled requirements</a> · '
                    '<a href="requirements.html#ZARC-ADOPT-052">ZARC-ADOPT-052 (candidate contribution; not acceptance)</a></p>'
                    '<p>No live vehicle access, independent conformance, product acceptance or deployment is asserted.</p>',
                    anchor="local")
    return page(site, title="Engineering Studio", description="Local-only VDC native project authoring and Engineering Studio workflow.",
                path="engineering-studio.html", body=body, nav="prototype",
                extra_head='<script defer src="studio.js"></script><script defer src="vendor/three.min.js"></script>'
                           '<script defer src="studio-workspace.js"></script>')
