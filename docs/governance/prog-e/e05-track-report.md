# E05 track report — Five-architecture vehicle qualification (ZARC-side cross-reference record)

Programme E, track E05 (plan §7.5). This ZARC-side record was created
2026-12-17 to close the TR-23 DOC/GOV gap (TR-20 finding: "prog-e missing
e03/e05 ownership+track files entirely").

**Track location:** E05 is a ZARC-Studio-side track. Its canonical ownership
declaration, qualification matrix and full track report live in the
`zarc-labs/ZARC-Studio` repository under `docs/governance/prog-e/`
(`E05-ownership.json`, `E05-architecture-qualification.md`,
`E05-track-report.md`). This file is a pointer plus a verified summary — it
deliberately does not duplicate the Studio report.

## 1. Execution evidence (verified 2026-12-17)

- Studio commits: `a31e6251` ("Programme E (E05): declare track ownership
  before implementation"), `b8abce5` (campaign harness), `cb16f3c`
  (post-restore ECU report), `fd3fba3` (qualification matrix and track
  report), `91e2655` (final-tree gate re-run totals); integrated on Studio
  main via merge commit `d8b8c97`; presence on Studio main `1daf302`
  verified with `git merge-base --is-ancestor`.
- ZARC-Studio PR **#647** ("Programme E (E05): five-architecture vehicle
  qualification"), merged 2026-12-16T13:24:33Z (merge commit `d8b8c97`;
  verified via `gh`, 2026-12-17).
- Track branch `prog-e/e05-architecture-qualification`; deliverables:
  campaign harness `tools/e05-architecture-campaign.mjs`, bounded smoke
  `tests/e05-architecture-campaign.test.mjs`, regenerated
  `docs/architecture-boundaries.md`.

## 2. Honest state as recorded by the track (quoted from the Studio report)

- Full 5-architecture × 13-dimension campaign executed on the real tree:
  **65 cells recorded honestly — 20 PASS / 15 NOT RUN / 30 PENDING**
  (exit 0). NOT RUN cells name the missing binaries (Renode, QEMU system
  emulators, SIL Kit, Playwright/Chromium, ECU firmware toolchain);
  PENDING cells name the prerequisite PRs.
- Bounded smoke suite: 5 tests / 5 pass / 0 fail (exit 0). Licence gate
  `node tools/licence.mjs --check`: exit 0. Baseline GREEN expectation
  post-#631 held (0 failures).
- The Studio report states plainly that 45 of 65 matrix cells are NOT RUN
  or PENDING and that only the four dimensions executable on current
  Studio main in virtual scope are PASS — "the honest state of the tree,
  not a campaign shortfall". No physical vehicle claim is made anywhere.

## 3. Remaining / owner-pending

- Emulator-dependent dimensions (ECU compilation, debugging), browser
  visualization, and merged-increment-dependent dimensions (virtual
  deployment, synchronized simulation): PENDING with dependencies named in
  the Studio report.
- Re-run the campaign when the named increments merge to convert
  PENDING → executed.

## 4. Why no e05-ownership.json is duplicated here

As for E03 (see `e03-track-report.md` §4): the track's deliverables and
ownership declaration live in ZARC-Studio; a second unenforced copy in ZARC
would risk divergence. The cross-reference above is the sanctioned surface.