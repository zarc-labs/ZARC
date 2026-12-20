# ZARC-Studio candidate integration check


Commit pin: bad60f15cbd9df39f351572857e6abbe5b1628bf
The separate [ZARC-Studio repository](https://github.com/zarc-labs/ZARC-Studio) owns the actual-native host test orchestration. ZARC's workflow `verify-studio-paired-native.yml` runs the Studio gate against the exact ZARC pull-request merge candidate or main commit. The Studio checkout is pinned through `.github/zarc-studio-pin.json`, the single source of truth for the cross-repository ZARC-Studio commit pin; that file, not this document, names the current pinned commit. [Studio PR #123](https://github.com/zarc-labs/ZARC-Studio/pull/123) is retained as history: the Studio-side verification and Foundation/browser checks passed before that PR was merged.

The gate executes seven existing real native software scenarios and tests with the existing Studio bridge. It rejects missing/skipped tests, retains TAP and native evidence, and records the exact source pair and requirements manifest digest. A failure is an integration finding; do not silently select a different revision or substitute a synthetic model. This separate CI job does not add Studio as a dependency to ZARC's production build, core unit tests or packaging.

The workflow uses a read-only token and public, separately checked-out repositories. Do not execute untrusted external checkouts locally. No new required branch protection is set here. The gate is limited to the supported actual native host profiles; QEMU, Renode, synchronized/native target, hardware, and requirement acceptance checks retain their own statuses and evidence. No existing product verification workflow or executable Studio legacy path is removed by this increment.

Update the Studio pin only through a reviewed change after its applicable tests pass. See the [separation boundary](../design/local-engineering/studio-separation.md).
