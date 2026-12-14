# ZARC | Automotive software engineering and verification

![ZARC — Open engineering for software-defined vehicles](website/assets/zarc-hero.webp)

*Concept artwork illustrating the project vision; not a product screenshot or acceptance claim.*

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

ZARC 5.0.0 defines a vendor-neutral way for automotive suppliers and recipients to exchange engineering evidence using their existing tools. The project owner recorded approval of the engineering deliverables at the reviewed source snapshot on 2026-12-08. See the [maintainer decision](docs/architecture/5.0.0/baseline.json) and [review record](docs/architecture/5.0.0/review-record.md). Formal requirements signing, independent review and formal freeze remain outstanding.

## Explore ZARC

ZARC is an open-source engineering project for software-defined vehicle (SDV) development, supplier interoperability, embedded software and requirements traceability. The project provides controlled engineering documentation, candidate portable runtime software and virtual verification fixtures for engineers evaluating automotive software architectures.

For visual vehicle engineering, synthetic vehicle simulation and signal exploration, see the separate [ZARC Studio project](https://github.com/zarc-labs/ZARC-Studio) and its [public information site](https://zarc-labs.github.io/ZARC-Studio/). Explore both projects at [ZARC Labs](https://github.com/zarc-labs).

| Start here | Source |
| --- | --- |
| Read or search the requirements | [Engineering portal](https://zarc-labs.github.io/ZARC/) |
| Inspect the controlled register and approval | [Requirements, clauses and trace](docs/requirements/5.0.0/README.md) |
| Review the 5.0.0 system architecture (maintainer decision recorded) | [Architecture package](docs/architecture/5.0.0/README.md) |
| Review confirmed strategic decisions and their boundaries | [Owner decision register](docs/architecture/5.0.0/owner-decisions.json) |
| Review implementation and design | [Development plan](docs/overview/development-plan.md) · [Engineering work packages](docs/design/engineering-services/work-packages.md) · [H0 detailed design](docs/design/local-engineering/README.md) · [Contributing](CONTRIBUTING.md) |
| Review paired virtual engineering verification | [Engineering closure snapshots](docs/governance/engineering-closure-status.md) |
| Run candidate virtual tests | [Renode verification](simulation/renode/README.md) |
| Operate the public portal | [Website operations](docs/guides/website-guide.md) |

This active tree contains the controlled requirements, draft architecture, H0 synthetic host prototype, engineering services, portable native runtime, and candidate Renode, QEMU and SIL Kit verification fixtures. Their integration into main is for development, not independent architecture approval, physical validation or requirement acceptance. Product acceptance remains `NOT RUN` and conformance C0. See the [integration status](docs/verification/integration-status.md).

## ZARC-Studio separation

[ZARC-Studio](https://github.com/zarc-labs/ZARC-Studio) is the intended home for the engineering UI, virtual vehicle and ECU orchestration, simulated environments, and integration campaigns. ZARC remains the source of product requirements, runtime, public interfaces, and product verification. The [migration boundary and retirement gates](docs/design/local-engineering/studio-separation.md) describe the staged cutover. Existing executable Studio-related paths remain available during migration until their replacement and regression evidence are established. No product acceptance status changes.

## Engineering standards

All tracked content must follow the [terminology standard](docs/standards/terminology.md), [naming conventions](docs/standards/naming-conventions.md) and [glossary](docs/glossary.md). The audit records unresolved terminology review items.

## Verify the workspace

Use a full Git checkout with the published tags, Python 3.10+, OpenSSH and Poppler. From the repository root set the source path before running engineering workflows. In a POSIX shell use `export PYTHONPATH="$PWD/src:$PWD"`; in PowerShell use `$env:PYTHONPATH = "$PWD/src;$PWD"`. Standalone wheel installation is not supported because the candidate reads controlled schemas and fixtures from the checkout. The Python software version (0.1.0) is independent of the requirements revision (5.0.0). See [development environment](docs/design/local-engineering/DD-008-development-environment.md).

```sh
python -m engineering requirements verify
python -m engineering architecture trace --check
python -m engineering architecture verify
python -m engineering publication check-terminology --enforce
python -m engineering publication verify-publications
python -m engineering publication build --output build/requirements-site
python -m engineering publication verify build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
```

### Full Python verification campaign

The commands above verify the controlled workspace and publication; they do not execute the full Python test inventory. The full discovery command below includes optional provider and browser tests and needs a provisioned Linux x86-64 runner (CPython 3.12, as used in the verification workflows), a full Git checkout, native build tools, working local TCP and Unix-domain sockets, and an actual Chromium installation, not merely a launcher on PATH. A restricted container that denies these socket operations cannot supply the corresponding execution results.

Use a dedicated Python environment and the same dependency inputs as [native review](.github/workflows/native-review.yml) and [requirement execution recording](.github/workflows/record-requirement-execution.yml). Keep installation reports with the test log:

```sh
python3.12 -m venv .venv-verification
. .venv-verification/bin/activate
export PYTHONPATH="$PWD/src:$PWD"
mkdir -p build
python -m pip install --require-hashes --only-binary=:all: --report build/protobuf-install.json -r .github/dependencies/native-verification-requirements.txt
python -m pip install --only-binary=:all: --report build/platform-install.json -r .github/dependencies/platform-verification-requirements.txt
python -m pip install --only-binary=:all: --report build/inference-install.json --index-url https://download.pytorch.org/whl/cpu 'torch==2.10.0+cpu'
python -m pip install --report build/playwright-install.json playwright
```

Install the host build tools using [the CI provisioning script](.github/scripts/install-native-host-tools.sh) on its supported host. Provision a working Chromium executable discoverable as `chromium` (the Python browser tests explicitly use that name); a Playwright-managed browser download alone does not satisfy this lookup. Record the browser and Python package versions. The platform and Playwright installation reports record resolved versions and hashes; they are not a fully locked dependency set.

Run this prerequisite check and full test command from the repository root in the activated environment:

```sh
set -e
python --version
chromium --version
python -m pip freeze > build/full-python-packages.txt
python - <<'PYTHON'
import shutil
import socket
import tempfile
from pathlib import Path

import torch
from playwright.sync_api import sync_playwright

if str(torch.__version__) != "2.10.0+cpu":
    raise RuntimeError("The full campaign requires the declared PyTorch CPU runtime")

with tempfile.TemporaryDirectory() as root:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(Path(root) / "stream"))
        listener.listen(1)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.connect(str(Path(root) / "stream"))
            connection, _ = listener.accept()
            connection.close()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(str(Path(root) / "datagram"))
    pair = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
    for endpoint in pair:
        endpoint.close()
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
    listener.bind(("127.0.0.1", 0))

executable = shutil.which("chromium")
if executable is None:
    raise RuntimeError("A working chromium executable is required")
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=executable, headless=True,
        args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader",
              "--enable-unsafe-swiftshader"])
    browser.close()
PYTHON
python -m unittest discover -s tests -t . -v > build/full-python-tests.log 2>&1 || {
    cat build/full-python-tests.log
    exit 1
}
cat build/full-python-tests.log
```

Retain the exact source revision, runner details, dependency reports, browser version, and complete test log. A prerequisite failure means the full campaign was not run; a skipped test is not a passed test. Additional native/provider campaigns use their dedicated verification workflows and toolchain provisioning. This command is not a substitute for those campaigns or for independent qualification.

Use an empty output directory for each portal build; if `build/requirements-site` already contains a generated site, choose a new output directory and use that same path for verification and serving. Open [the local engineering portal](http://127.0.0.1:8760/).

The terminology audit scans the active requirements, Word and PDF publications as well as all other tracked files. Install Poppler (`pdftotext`) locally before running the audit. No signed or unsigned file is exempt from terminology review.

ZARC is distributed under the [MIT license](LICENSE).

## Script retention

Standalone manual campaign launchers and report-generation scripts not required by the active CI workflows have been retired. The earlier commands remain available in the [pre-cleanup revision](https://github.com/zarc-labs/ZARC/tree/69bcacce7b4f9faa0a9d655793781e1e10d76ee9); historical review records may refer to them. Product source, test modules, CI support and portal tooling are retained.

## External collaboration

| Audience | Starting point |
| --- | --- |
| Decision-makers | [Executive summary](docs/overview/executive-summary.md) |
| OEM and supplier engineers | [Supplier adoption guide](docs/guides/supplier-adoption.md) |
| Developers | [Getting started](docs/guides/getting-started.md) |
| Quality and verification reviewers | [Source quality verification](docs/design/source-quality-verification.md) |
| AI-assisted development and provenance | [Candidate project disclosure](docs/verification/ai-development-provenance.md) |

See [governance](GOVERNANCE.md), [support](SUPPORT.md), [community standards](CODE_OF_CONDUCT.md), [change history](CHANGELOG.md), and [security reporting](SECURITY.md). The source package lives under `src/engineering/`, `src/runtime/` and `src/website/`; verification fixtures live under `simulation/` and `tests/`. The canonical engineering tooling is grouped under `src/engineering/tooling/`, with existing pipeline implementations under `src/engineering/pipeline/`. The standalone tools directory and compatibility entry points have been removed. CI provisioning scripts and dependency manifests are under `.github/scripts/` and `.github/dependencies/`. Run `python -m engineering --help` or `python -m engineering list`; see [Python tooling layout](docs/guides/python-tooling.md).

For the selected five-node native project, see [native project compilation and provisional observation](simulation/virtual-lab/native-project-execution.md). This is an engineering candidate, not product qualification.

The [approved paired engineering work-package scope](docs/governance/engineering-work-packages.md) records the ten user-approved targets. The [revision-bound engineering closure status](docs/governance/engineering-closure-status.md) records remaining integration and qualification work. Scope approval and a successful merge do not establish product acceptance.
