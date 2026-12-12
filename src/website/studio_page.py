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
        '<a href="https://github.com/zarc-labs/ZARC-Studio/tree/03bda14fbb2f0e8e0d19e0199b41e6ed8c8ab777/legacy/portal">legacy authoring compatibility editor</a>. '
        'Native project execution requires a provisioned local runner. No hardware or product acceptance is asserted.</p>',
        anchor="studio")
    return page(site, title="Engineering Studio",
                description="Entry point for the separate ZARC-Studio engineering workspace.",
                path="engineering-studio.html", body=body, nav="prototype")
