# ZARC local virtual hardware lab (container)

One image that runs the repository's own virtual lab end to end on any Docker
host: pinned Zephyr, pinned Zephyr SDK, pinned Renode, the repository at the
built revision, and one driver that executes every lab campaign with a
retained log per step.

Nothing here re-implements a check. `docker/entrypoint.sh` only invokes
`simulation/renode/lab.py`, `simulation/renode/build-p01-network.sh` with
`simulation/renode/p01-network.robot`, `simulation/virtual-lab/target-boot/**`,
`simulation/virtual-lab/verification/p01_replay.py`,
`simulation/virtual-lab/visualization/**` and `python -m engineering ...` —
the same entry points the repository's gates use — then renders what those
tools wrote.

## Quick start

```bash
bash docker/build-lab-image.sh                # resolves the revision for any checkout
docker run --rm zarc-lab:local doctor         # toolchain identity first
docker run --rm zarc-lab:local quick          # fast campaign, ~10 min
docker run --rm zarc-lab:local all            # complete campaign, about an hour
```

`bash docker/build-lab-image.sh` is the same `docker build -f docker/dockerfile -t
zarc-lab:local .` with the revision and timestamp handed to the recipe as build
arguments; see [Source revision and worktrees](#source-revision-and-worktrees) for
why a plain `docker build` only works from a full clone.

Or with Compose:

```bash
docker compose -f docker/compose.yaml build
docker compose -f docker/compose.yaml run --rm lab quick
docker compose -f docker/compose.yaml run --rm --service-ports lab serve
```

Then open <http://localhost:8080/> for the run report. The retained trace is
`build/local-lab/vehicle-campaign/vehicle.jsonl`, line-delimited JSON; the browser
that renders it is a separate ZARC-Studio tool, not part of this image. Its
instructions live in that repository at a named file and an exact revision:
[`legacy/vehicle/README.md` at
`195e3fe263f76992ecc1c98d258b60f4154d7ea7`](https://github.com/zarc-labs/ZARC-Studio/blob/195e3fe263f76992ecc1c98d258b60f4154d7ea7/legacy/vehicle/README.md)
(the commit that merged [pull request
#141](https://github.com/zarc-labs/ZARC-Studio/pull/141), kept here only as
provenance — a pull request thread is a discussion artifact, not a documentation
target). Read that revision for the exact command; note that the same path is
**absent from Studio `main` and from the `studio_commit` this repository pins**
(`c738e7ca1e97a67ea90dc3f9d65e76531994be8d`), so the viewer is available at that
pinned revision only and no current-revision Studio instructions exist for it.
Everything in the container's own report stays available either way.

## What is inside the image

| Component | Pin | Provisioned by |
| --- | --- | --- |
| Zephyr | `v4.2.0` = `413b789deb391d3a37d06b463288a5fe765ee57e` | `west init/update`, verified by `.github/scripts/verify-dependency-source.sh` |
| Zephyr SDK | `0.17.2` (`arm-zephyr-eabi` + host tools, so the Xilinx R5 QEMU is SDK-provided) | `simulation/renode/install-sdk.sh` |
| Renode | `1.17.1` linux-portable, sha256 pinned | release tarball, digest checked in the Dockerfile |
| west / cmake | `1.4.0` / `3.27.7` | virtual environment at `/opt/lab-venv` |
| Source | the revision in the build context | `COPY . /lab/repo`, recorded by `docker/resolve-source-rev.sh` |

The repository is committed inside the image, so the lab's "clean tracked
tree" precondition is satisfied by the image itself rather than by the host
working directory — when the context really carries a repository.

**This image is a checkout distribution, not the installed wheel.** The recipe
copies the tree and sets `PYTHONPATH` to `<repo>/src:<repo>`
(`docker/dockerfile:226`), and every `python -m engineering ...` call the
entrypoint makes resolves against that tree. Nothing here builds or installs
this project: measured at this revision, `grep -n "pip install" docker/dockerfile`
returns one hit and it is inside a comment at `docker/dockerfile:102`, and
`grep -niE "zarc-engineering|wheel|pyproject" docker/dockerfile` names no install
step at all. That is the point of the image: the repository documents the wheel
does not ship are all present, so the full command surface is reachable here
even though it is not reachable from `pip install zarc-engineering`. Do not read
a green container run as evidence about the installed distribution, and do not
read the installed-distribution limits as limits of this image. The boundary is
in [Installation and supported surface](installation.md).

`serve` binds `0.0.0.0` *inside* the container — required, because Docker's
port proxy reaches the container's `eth0` rather than its loopback — and
`docker/compose.yaml` publishes it as `127.0.0.1:8080:8080`, so the report is
reachable from this host only. A bare `docker run -p 8080:8080` publishes on
every host interface instead; use `-p 127.0.0.1:8080:8080`.

## Source revision and worktrees

A linked git worktree is not such a context: `git worktree add` leaves a ~50-byte `.git`
*pointer file* whose `gitdir:` target stays in the parent clone, and BuildKit
copies the file without the directory it names. The copied tree is therefore not
a repository, `git -C /lab/repo rev-parse HEAD` fails, and the revision has to be
handed to the build. `bash docker/build-lab-image.sh` resolves it on the host and
passes `--build-arg SOURCE_REV=<revision>` (plus `SOURCE_DATE_EPOCH`) to
`docker/dockerfile`; building from a worktree-created context is what
`--worktree-context DIR` sets up, and `--print-command` shows the exact
invocation without contacting a daemon. Building from an exported tree
(`git archive`, no `.git` at all) needs the same `SOURCE_REV`.

In these cases the clean tracked tree precondition is checked on the host
checkout the context came from, not inside the image; the build layer says which
of the two it observed.

## Commands

| Command | Runs |
| --- | --- |
| `doctor` | toolchain identity, pinned revisions, required paths |
| `p01-host` | host regression suite from `verify-renode.yml` (C units + Python) |
| `vhl-host` | portable firmware/plant checks from `verify-vhl-target-boot.yml` |
| `trace` | requirement → scenario → clause trace |
| `smoke` | one Renode case (`nucleo_h743zi`) |
| `matrix` | all fifteen Renode peripheral cases |
| `vehicle` | both Renode vehicle variants plus the variant exchange |
| `p01-network` | four connected native ECUs: CAN FD segments, Ethernet peer signals, ADC/PWM thermal loop, logical replay |
| `target-boot` | three native ECU boot probes (Cortex-M3, M4, R5) in QEMU |
| `session` | three concurrent native role sessions over logical grants |
| `vehicle-campaign` | native role observations coupled to the vehicle model |
| `studio` | retained vehicle studio snapshot |
| `completion` | virtual lab completion dashboard (12 criteria) |
| `portal` | build and verify the public portal |
| `report` | render `index.html` from whatever the run retained |
| `quick` | fast campaign: no peripheral matrix, no Renode vehicle variants |
| `all` | complete campaign: every command above |
| `serve` | dashboard and logs on 8080; vehicle UI is a separate Studio tool |
| `shell` | interactive bash inside the image |

## Where the output goes

```
/lab/out/run/                  retained run
  steps.tsv                    one row per step: name, exit code, seconds, command
  logs/<step>.log              full stdout/stderr of that step
  doctor.json                  toolchain identity
  renode-smoke/                summary.json + per-case console.log, result.json
  renode-matrix/               fifteen cases
  renode-vehicle/              both variants + exchange
  p01-network/                 Robot reports, plant traces, replay compare
  target-boot/                 per-role result.json, uart.log, build.log, ELF
  session/                     session.json + per-role UART captures
  vehicle-campaign/            summary.json + vehicle.jsonl trace
  studio/studio.json           retained studio frame
  completion/                  completion dashboard JSON
  site/                        verified public portal
  index.html                   the rendered report
/lab/published/                copies of the reports and logs above
```

`/lab/published` is bind-mounted to `build/local-lab` by the Compose file, so
the host keeps the report, logs and summaries after the container is removed.
Source worktrees and ELF output stay in the named volume because they are
large and reproducible.

## The connected vehicle inside the lab

`lab p01-network` (part of `lab all`) is the repository's own connected
campaign, not a second implementation:

1. `simulation/renode/build-p01-network.sh` builds the four ZARC runtime
   applications from `src/runtime/core/applications/p01-network` once, plus
   the configuration and feedback variants, and records
   `build/p01-network-evidence/images.sha256`.
2. `renode-test --include embedded simulation/renode/p01-network.robot` runs
   the eight retained embedded scenarios with `front`+`body` on `frontbus`,
   `rear`+`power` on `rearbus`, and both segments bridged by the emulated
   Ethernet switch, so a demand on one segment is observable as a peer signal
   on the other.
3. The thermal scenario holds demand asserted while the plant moves the ADC
   voltage; the firmware produces inhibit/recover itself and the retained
   grant trace records every native ADC sample.
4. The thermal scenario is repeated in a fresh simulator and
   `p01_replay.py` requires the two logical traces to match. The image hashes
   are verified before and after every suite.

The report renders the per-case results, the seven-step thermal trace and the
replay verdict from the retained files. The five-node variant that adds the
ARM64 Linux HPC guest needs a Buildroot image and a TAP bridge; it runs only in
`verify-renode.yml` and is named as not run in the report.

## Reading the result

- The report lists every step with its exit code and a link to its log, so a
  red step cannot be hidden behind a green summary.
- `completion` is shown as `OBSERVED <n>` rather than `PASS`: the dashboard
  exits 1 while the VHL scope is incomplete (the honest baseline here, `0 of
  12`), so that exit is a measured verdict, not a failed run. Its JSON is
  retained in `completion/` and the raw code stays in `steps.tsv`. A dashboard
  that cannot measure at all (exit 2 or worse) still fails the campaign.
- `/lab/out/run/index.html` is self-contained and can be archived.
- `serve` publishes the product report on 8080. The viewer is no longer embedded in the ZARC container; the retained `build/local-lab/vehicle-campaign/vehicle.jsonl` can be opened by the separate Studio viewer named in [Quick start](#quick-start), using the exact built ZARC revision. The offline snapshot and all campaign outputs remain available.

## Scope: what a green run means

A passing run means the pinned toolchain for this revision builds the
repository's native firmware and models, and every retained log and summary
agrees with the exit status shown. It does **not** establish
binary-equivalent virtual hardware, physical or HIL acceptance, recipient
network isolation, or any production safety claim. The complete virtual lab
remains `BLOCKED` (0 of 12 criteria) until independent evidence is admitted;
the completion step in the report says so in its own words.

## Requirements

- Docker with BuildKit (any recent Docker Desktop or Engine).
- `linux/amd64`; the image downloads x86-64 toolchains by design. That statement
  is now enforced rather than assumed: `docker/build-lab-image.sh` passes
  `--platform linux/amd64` and `docker/compose.yaml` declares
  `platform: linux/amd64`, so an arm64 Docker host builds the amd64 image under
  emulation instead of resolving the pinned base digest for its own
  architecture and failing later in the Renode or Zephyr-SDK layer. Emulated
  x86-64 has **not** been run from this repository: the only host this lane has
  executed anything on is Windows 11 10.0.26300 AMD64 with no Docker daemon, so
  building on Apple Silicon or ARM Linux is *declared* and unverified, not
  supported. A plain `docker build -f docker/dockerfile .` from outside the
  wrapper — which is what CI runs on its amd64 runner — carries no platform flag
  and relies on the host architecture being amd64.
- About 20 GB of disk for the image (18.3 GB) and one complete campaign.
- 8 GB of RAM is enough; the campaigns run one emulator set at a time.
- Network access during `docker build` only (toolchain download). A built
  image runs offline.

## Configuration locations

There is no configuration file. Everything the container reads is either baked
in or set through these variables, measured over `docker/dockerfile` and
`docker/entrypoint.sh`:

| Variable | Default | Where read | Set by |
| --- | --- | --- | --- |
| `LAB_REPO` | `/lab/repo` | `docker/entrypoint.sh` top block, `PYTHONPATH` in the recipe | image build |
| `LAB_OUT` | `/lab/out` | `docker/entrypoint.sh` top block | image build; bind `lab-out` volume |
| `LAB_PUBLISH` | `/lab/published` | `docker/entrypoint.sh` top block | Compose bind to `build/local-lab` |
| `LAB_RUN` | `${LAB_OUT}/run` | `docker/entrypoint.sh` top block | override to relocate one run |
| `LAB_PORTAL_PORT` | `8080` | the `serve` command | override with `-e` |
| `ZEPHYR_WORKSPACE` | `/opt/zephyr-workspace` | `docker/entrypoint.sh` top block | image build |
| `ZEPHYR_SDK_INSTALL_DIR` | `/opt/zephyr-sdk` | `docker/entrypoint.sh` top block, SDK layer | image build |
| `RENODE_HOME` | `/opt/renode` | `docker/entrypoint.sh` top block, `PATH` | image build |
| `ZEPHYR_VERSION` / `ZEPHYR_COMMIT` | `v4.2.0` / `413b789de…` | `docker/dockerfile` `ARG` | `--build-arg` |
| `RENODE_VERSION` / `RENODE_SHA256` | `1.17.1` / pinned digest | `docker/dockerfile` `ARG` | `--build-arg` |
| `SOURCE_REV` / `SOURCE_DATE_EPOCH` | resolved by the wrapper | `docker/dockerfile` `ARG` | `docker/build-lab-image.sh` |

Host-side state lives in exactly two places: the Compose-managed `lab-out`
volume, and `build/local-lab` in the checkout (the `lab-published` bind). Nothing
is written to the user's home directory and no host path outside
`build/local-lab` is modified.

## Removing the image and its state

The image is self-contained, so removal is complete — there is no installer
record, no service, and no host-side config file left behind:

```bash
docker compose -f docker/compose.yaml down            # stop the running lab
docker compose -f docker/compose.yaml down -v         # also drop the lab-out volume
docker rmi zarc-lab:local                             # the image itself
rm -rf build/local-lab                                # retained reports and logs
docker builder prune -f                               # the cached toolchain layers
```

`down -v` and `rm -rf build/local-lab` destroy the retained run evidence, which
is the only record a campaign happened; archive `build/local-lab` first if the
run matters. A `--worktree-context DIR` build leaves a throwaway worktree only
if it was interrupted — the wrapper removes it on exit, and
`git worktree list` is the way to check. CI does the equivalent release
(`docker rmi -f "$IMAGE"`, `docker builder prune -af`) in its
`container-image` job.

`pip install`-based distribution is unrelated to this image and has its own
removal path: see [Installation and supported surface](installation.md).

## Rebuilding after a source change

The toolchain layers are cached above `COPY .`, so a source edit only
rebuilds the last layers:

```bash
docker build -f docker/dockerfile -t zarc-lab:local .
```

The image records its revision in `/opt/image-version` and the report shows
`source_commit`, read from `/opt/source-commit.txt` — the revision the resolver recorded
at build time, which is the host checkout's revision when the context carried a gitfile.

## What the local campaign does not run

These are boundaries of the local image, recorded rather than hidden:

1. **Five-node HPC variant.** `p01-network.robot` also defines a scenario in
   which the four native ECUs exchange Ethernet telemetry with an ARM64 Linux
   HPC guest. It needs a Buildroot image and a TAP bridge, so it runs in
   `verify-renode.yml`; the local report names it as not run. The three
   additional CPU-profile boots (Cortex-M3, M4, R5) still run here as isolated
   `target-boot` probes and sessions.
2. **Physical device testing.** No board, HIL rig or bus hardware is touched;
   every verdict above is SIL development evidence.
3. **Full acceptance.** `completion` stays at 0 of 12 criteria and exits 1 by
   design: independently admitted evidence has not been supplied. The step is
   reported as `OBSERVED`, with its code retained in `steps.tsv`.

## Troubleshooting

- `doctor` fails on a missing path: the image was built with
  `--no-cache` against a network without access to GitHub; rebuild.
- A Renode case fails: read `/lab/out/run/logs/<step>.log` and the per-case
  `console.log`; the report links both.
- `target-boot` reports `exactly one SDK-provided <qemu> required`: the SDK
  host tools did not unpack; rebuild the SDK layer.
- `p01-network` reports a Robot failure: read
  `/lab/out/run/logs/p01-network.log` for the full console, then
  `/lab/out/run/p01-network/console.log` for the retained Robot run.
- The separate viewer needs a retained `vehicle-campaign/vehicle.jsonl`. Run `lab vehicle-campaign`, `lab quick` or `lab all` first and inspect the published trace.

## Why the files are named this way

The repository enforces a file-naming convention that rejects a capitalised
`Dockerfile` at the root and a root `.dockerignore`. The image therefore uses
`docker/dockerfile` (passed with `-f`) and `docker/dockerfile.dockerignore`,
which Docker reads automatically for that file name. The names are checked by
`tests/test_repository_naming.py` conventions and pass it.
