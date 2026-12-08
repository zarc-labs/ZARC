"""Render the CI entry point from the reviewed reusable suite definitions."""
# SPDX-License-Identifier: MIT
import argparse
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
INLINE = (
    "terminology-check.yml",
    "prepare-implementation-register.yml",
    "prepare-independent-review.yml",
    "verify-architecture.yml",
    "verify-clause-review.yml",
    "verify-requirement-review.yml",
    "verify-signed-records.yml",
    "verify-renode-host.yml",
    "verify-canopen-virtual.yml",
    "verify-canxl-virtual.yml",
    "verify-isobus-virtual.yml",
    "verify-isotp-virtual.yml",
    "verify-j1939-virtual.yml",
    "verify-tsn-taprio.yml",
)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("expected exactly one template occurrence: " + old)
    return text.replace(old, new)


def env_block(header):
    if "\nenv:\n" not in header:
        return ""
    env = header.split("\nenv:\n", 1)[1]
    if not all(line.startswith("  ") for line in env.split("\n")):
        raise ValueError("unexpected workflow environment block")
    return "    env:\n" + "\n".join("    " + line for line in env.split("\n")) + "\n"


def single_job(source):
    header, jobs = source.split("\njobs:\n")
    match = re.match(r"^  ([\w-]+):\n", jobs)
    if match is None or re.search(r"^  [\w-]+:", jobs[match.end():], re.M):
        raise ValueError("expected exactly one job")
    body = jobs[match.end():].rstrip("\n") + "\n"
    env = env_block(header)
    if env and re.search(r"^    env:", body, re.M):
        raise ValueError("workflow and job environment collision")
    if "\npermissions:\n  contents: read" not in header:
        raise ValueError("unexpected suite permissions")
    return env + body


def render(root=ROOT):
    directory = root / ".github/workflows"
    output = (root / ".github/ci/zarc-ci-template.yml").read_text(encoding="utf-8")
    for name in INLINE:
        source = (directory / name).read_text(encoding="utf-8")
        output = replace_once(output, f"    uses: ./.github/workflows/{name}\n",
                              f"    # Source: .github/workflows/{name}\n" + single_job(source))

    gate = single_job((directory / "aggregate-verification.yml").read_text(encoding="utf-8"))
    gate = gate.replace("${{ inputs.mode }}", "${{ needs.plan.outputs.mode }}")
    gate = gate.replace("${{ inputs.results }}", "${{ toJSON(needs) }}")
    old_gate = ("    uses: ./.github/workflows/aggregate-verification.yml\n"
                "    with:\n"
                "      mode: ${{ needs.plan.outputs.mode }}\n"
                "      results: ${{ toJSON(needs) }}\n")
    output = replace_once(output, old_gate,
                          "    # Source: .github/workflows/aggregate-verification.yml\n" + gate)

    header, jobs = (directory / "pages.yml").read_text(encoding="utf-8").split("\njobs:\n")
    build, deploy = jobs.split("\n  deploy:\n")
    if not build.startswith("  build:\n"):
        raise ValueError("unexpected publication build")
    build = build.removeprefix("  build:\n").rstrip("\n") + "\n"
    deploy = replace_once(deploy, "    needs: build\n", "    needs: publication-build\n")
    deploy = deploy.rstrip("\n") + "\n"
    prefix, publication = output.split("  publication:\n")
    publication = publication.split("    permissions:\n", 1)[0]
    return (prefix + "  publication-build:\n" + publication
            + "    # Source: .github/workflows/pages.yml (build)\n"
            + env_block(header) + build
            + "\n  publication-deploy:\n"
            + "    # Source: .github/workflows/pages.yml (deploy)\n"
            + env_block(header) + deploy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = render()
    path = ROOT / ".github/workflows/zarc-ci.yml"
    if args.check:
        if path.read_text(encoding="utf-8") != output:
            raise SystemExit("CI entry point differs from reviewed suite templates")
        return 0
    path.write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
