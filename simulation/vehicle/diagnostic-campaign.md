# VDC four-run diagnostic evidence campaign

Status: 39 isolated host unit tests PASS; no retained artifact of that run is recorded
in-tree, so the count narrates the authoring session rather than evidencing a campaign.
One full-repository synthetic envelope
integration test authored but SKIPPED in the partial checkout. Native execution,
independent protocol peers, full CI and acceptance NOT RUN.

The campaign entry point uses the existing vehicle presentation and full
verification-package verifier, then rechecks each raw capture against the pinned
manifest. It creates a separate role-scoped diagnostic replay dashboard and glTF
metadata association for baseline/revised, runs A/B. It re-verifies the envelope
before returning. A fixed logical audit clock provides repeatable batch output;
it does not exercise live session timeout behavior. The full glTF is not exported,
and the original bundle is not modified. No vehicle command path is provided.

Use a trusted manifest SHA-256, expected source commit, and canonical SHA-256
of the object containing topology and coverage. Supply the trusted local policy
and explicitly selected roles. Policy and principal are local inputs, not
production identity authentication. The CLI rejects output inside the input
bundle and creates a new output directory only. Open its index.html to select
one of four replays. The campaign.json binds the four reports and scene links.

    PYTHONPATH=src:. python -m engineering.simulation.diagnostic_campaign --help
    PYTHONPATH=src:. python -m unittest tests.simulation.test_diagnostic_campaign -v

Six new unit cases use actual validated UART readers and diagnostic sessions
with generated captures and mocked upstream envelope/scene functions. A seventh
case exercises the real verifier and scene generator with a full synthetic
engineering bundle when the complete repository is available. The existing
vehicle demonstrator host test discovery will pick up these tests automatically.
The coordinator may run the campaign CLI after the existing exchange job has
produced a verified envelope; do not generate or publish privileged diagnostic
reports without an approved local disclosure policy. No workflow changed here.

Candidate links: ZARC-SVC-008/016, ZARC-ADOPT-017/018/046/047, ZARC-ENG-011,
IDC-12/13/16, WP27/39/48/49. No requirement acceptance is changed. Complete
standard protocol bindings, live native diagnosis, live 3D visualization and
independent conformance remain open.
