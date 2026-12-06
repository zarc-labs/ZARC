"""Public VDC Engineering Studio: local-only native project authoring."""
# SPDX-License-Identifier: MIT
from simulation.renode.lab import CASES, case_plan
from .data import REPO
from .layout import e, page, page_head, section, status_tags, table


def studio(site):
    body = page_head("Engineering Studio", "Virtual Development Centre — configure local native lab projects and inspect the development workflow.",
                     meta=status_tags(site), kicker="VDC / engineering")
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
                    '<p>Install a source-checkout launcher: <code>python tools/install_studio.py PATH_OUTSIDE_CHECKOUT</code>. '
                    'Then execute <code>python PATH_OUTSIDE_CHECKOUT/launch.py</code>.</p>'
                    f'<p><a href="{REPO}/blob/{e(site.checkout)}/docs/design/local-engineering/studio-desktop.md">Desktop instructions</a> · '
                    '<a href="engineering-evidence.html">Synthetic engineering evidence</a> · '
                    '<a href="prototype.html">Prototype and native lab plan</a> · '
                    '<a href="architecture.html">Architecture and traceability</a> · '
                    '<a href="requirements.html">Controlled requirements</a></p>'
                    '<p>No live vehicle access, independent conformance, product acceptance or deployment is asserted.</p>',
                    anchor="local")
    return page(site, title="Engineering Studio", description="Local-only VDC native project authoring and Engineering Studio workflow.",
                path="engineering-studio.html", body=body, nav="prototype",
                extra_head='<script defer src="studio.js"></script>')
