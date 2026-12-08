# ZARC

ZARC 5.0.0 defines a vendor-neutral way for automotive suppliers and recipients to exchange engineering evidence using their existing tools. The project owner approved the current engineering deliverables on 2026-12-08. See the [maintainer decision](docs/architecture/5.0.0/baseline.json) and [review record](docs/architecture/5.0.0/review-record.md). Formal requirements signing and independent architecture approval remain outstanding; the previous signed release is a historical record.

| Start here | Source |
| --- | --- |
| Read or search the requirements | [Engineering portal](https://zarc-labs.github.io/ZARC/) |
| Inspect the controlled register and approval | [Requirements, clauses and trace](docs/requirements/5.0.0/README.md) |
| Review the 5.0.0 system architecture (maintainer approval recorded) | [Architecture package](docs/architecture/5.0.0/README.md) |
| Download the historical signed release publications | [Requirements 5.0.0 release](https://github.com/zarc-labs/ZARC/releases/tag/requirements-v5.0.0) |
| Review implementation and design | [Development plan](docs/overview/development-plan.md) · [Engineering work packages](docs/design/engineering-services/work-packages.md) · [H0 detailed design](docs/design/local-engineering/README.md) · [Contributing](CONTRIBUTING.md) |
| Run candidate virtual tests | [Renode verification](simulation/renode/README.md) |
| Operate the public portal | [Website operations](docs/guides/website-guide.md) |

This active tree contains the controlled requirements, architecture with maintainer approval recorded, H0 synthetic host prototype, engineering services, portable native runtime, and candidate Renode, QEMU and SIL Kit verification fixtures. Their integration into main is for development, not independent architecture approval, physical validation or requirement acceptance. Product acceptance remains `NOT RUN` and conformance C0. See the [integration status](docs/verification/integration-status.md).

## Engineering standards

All tracked content must follow the [terminology standard](docs/standards/terminology.md), [naming conventions](docs/standards/naming-conventions.md) and [glossary](docs/glossary.md). The repository-wide migration is in progress; the audit records unresolved review items.

## Verify the workspace

Use a full Git checkout with the published tags, Python 3.10+, OpenSSH and Poppler. From the repository root set the source path before running engineering workflows. In a POSIX shell use `export PYTHONPATH="$PWD/src:$PWD"`; in PowerShell use `$env:PYTHONPATH = "$PWD/src;$PWD"`. Standalone wheel installation is not supported because the candidate reads controlled schemas and fixtures from the checkout. The Python software version (0.1.0) is independent of the requirements revision (5.0.0). See [development environment](docs/design/local-engineering/DD-008-development-environment.md).

```sh
python docs/verify_requirements_5.py
python tools/gen_architecture_traceability.py --check
python tools/verify_architecture.py
python tools/check_terminology.py --enforce
python tools/verify_publications.py
python -m unittest discover -s tests -t . -v
python tools/verify_development_commands.py
python tools/build_requirements_site.py --output build/requirements-site
python tools/verify_site.py build/requirements-site
python -m http.server 8760 --bind 127.0.0.1 --directory build/requirements-site
```

Use an empty output directory for each portal build; if `build/requirements-site` already contains a generated site, choose a new output directory and use that same path for verification and serving. Open [the local engineering portal](http://127.0.0.1:8760/).

The terminology audit scans the active requirements, Word and PDF publications as well as all other tracked files. Install Poppler (`pdftotext`) locally before running the audit. No signed or unsigned file is exempt from terminology review.

ZARC is distributed under the [MIT license](LICENSE).
