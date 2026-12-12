"""Public portal entry point for the separately maintained Studio application."""
# SPDX-License-Identifier: MIT
from .layout import page, page_head, section, status_tags


def studio(site):
    body = page_head("Engineering Studio", "Engineering authoring and virtual integration are maintained in ZARC-Studio.",
                     meta=status_tags(site), kicker="Engineering tools")
    body += section(
        "Open ZARC-Studio",
        '<p>The ZARC publication retains the product requirements, reference architecture, and verification records. '
        'The engineering workspace is maintained separately.</p>'
        '<p><a class="tool" href="https://github.com/zarc-labs/ZARC-Studio">ZARC-Studio repository and local setup</a></p>'
        '<p>For projects using the previous browser editor schemas, see the '
        '<a href="https://github.com/zarc-labs/ZARC-Studio/tree/9ba97ed85997a7c002fce5f4be40e25dc737a5fb/legacy/portal">legacy authoring compatibility editor</a>. '
        'Native project execution requires a provisioned local runner. No hardware or product acceptance is asserted.</p>',
        anchor="studio")
    body += section(
        "Selected native engineering candidates",
        '<p>The trusted local Studio workspace supports source-level integration of provisional P01 native grants in a 3D viewport, '
        'dedicated pinned project switching, and sustained recording progress with retained evidence. '
        'An additional candidate builder generates per-ECU compositions from editable architectures, reports actual provisional build checkpoints and offers independent target emulation. '
        'Pinned-source clangd, compiler and opt-in fixed GDB actions are available through the separate trusted host.</p>'
        '<p><a class="tool" href="https://github.com/zarc-labs/ZARC-Studio/blob/main/desktop/README.md">Local workspace setup</a> '
        '<a class="tool" href="https://github.com/zarc-labs/ZARC/blob/main/simulation/virtual-lab/native-project-execution.md">Native build and observation setup</a></p>'
        '<p>These are development candidates, not independently qualified execution, physical validation or product acceptance. '
        'The public portal does not execute local engineering tools.</p>'
        '<p><a href="https://github.com/zarc-labs/ZARC/blob/main/docs/governance/engineering-work-packages.md">Approved engineering scope</a> · '
        '<a href="https://github.com/zarc-labs/ZARC/blob/main/docs/governance/engineering-closure-status.md">Revision-bound closure status</a></p>',
        anchor="native-candidates")
    return page(site, title="Engineering Studio",
                description="Entry point for the separate ZARC-Studio engineering workspace.",
                path="engineering-studio.html", body=body, nav="prototype")
