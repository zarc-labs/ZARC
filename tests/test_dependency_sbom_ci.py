# SPDX-License-Identifier: Apache-2.0
"""Regression gate for CI-produced dependency inventories (SBOMs).

The exporters in `engineering.tooling.dependencies` had unit tests and were reached
indirectly by `simulation/renode/record-workspace.sh`, whose output landed inside
generic native-evidence artifacts. No workflow named an SBOM, invoked an exporter
directly, or retained one under its own name, so nothing failed if the coupling
disappeared and a release could be cut without an identifiable dependency inventory.
That is the silent direction this pins: the generators are only evidence if a build
runs them and keeps the result where it can be found.

The gate is deliberately about the workflow text rather than the exporter code, which
has its own suites. It requires that some job invokes both exporters, that the files
they write are handed to `actions/upload-artifact` by the same job, and that the
native exporter - which shells out to `dpkg-query` and cannot run on a Windows
runner - stays on a Linux image.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

PYTHON_EXPORTER = "engineering.tooling.dependencies.export_python_sbom"
NATIVE_EXPORTER = "engineering.tooling.dependencies.export_native_workspace_sbom"

JOB_KEY = re.compile(r"^  ([A-Za-z0-9_.-]+):\s*(?:#.*)?$")
RUNS_ON = re.compile(r"^\s+runs-on:\s*(\S.*?)\s*$", re.M)
UPLOAD_STEP = re.compile(r"^\s*(?:-\s+)?uses:\s*actions/upload-artifact@")
PATH_LIST_ITEM = re.compile(r"^\s+(?:-\s+)?(\S.*?)\s*$")


def jobs(text):
    """Yield (job id, job body) from a workflow, splitting on two-space-indented keys."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line == "jobs:")
    except StopIteration:
        return
    boundaries = [i for i in range(start + 1, len(lines)) if JOB_KEY.match(lines[i])]
    for index, line_number in enumerate(boundaries):
        end = boundaries[index + 1] if index + 1 < len(boundaries) else len(lines)
        yield JOB_KEY.match(lines[line_number]).group(1), "\n".join(lines[line_number:end])


def invoked_modules(body):
    """Modules run as `python -m <module>`, tolerant of line continuations and flags."""
    joined = re.sub(r"\\\s*\n\s*", " ", body)
    return {module for module in (PYTHON_EXPORTER, NATIVE_EXPORTER)
            if re.search(r"\bpython3?\b(?:\s+-\S+)*\s+-m\s+" + re.escape(module) + r"\b", joined)}


def written_paths(body):
    """Output paths handed to `--out` by the exporter invocations."""
    joined = re.sub(r"\\\s*\n\s*", " ", body)
    return [match.group(1) for match in re.finditer(r"--out[= ](\S+)", joined)]


def uploaded_paths(body):
    """Paths named by the `path:` input of every upload-artifact step in a job."""
    found = set()
    lines = body.splitlines()
    for index, line in enumerate(lines):
        if not UPLOAD_STEP.match(line):
            continue
        indent = len(line) - len(line.lstrip())
        in_path = False
        for following in lines[index + 1:]:
            if not following.strip():
                continue
            if (len(following) - len(following.lstrip())) <= indent:
                break
            named = re.match(r"^\s+path:\s*(.*)$", following)
            if named:
                in_path = True
                if named.group(1).strip():
                    found.add(named.group(1).strip())
                continue
            if in_path:
                item = PATH_LIST_ITEM.match(following)
                if item:
                    found.add(item.group(1))
                else:
                    in_path = False
    return found


def sbom_jobs():
    """Every workflow job that runs at least one of the two exporters."""
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        for job_id, body in jobs(workflow.read_text(encoding="utf-8")):
            modules = invoked_modules(body)
            if modules:
                yield workflow.name, job_id, body, modules


class DependencySbomCiTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(sbom_jobs())
        self.assertTrue(self.rows,
                        "no workflow runs a dependency SBOM exporter; the pipeline "
                        "produces no dependency inventory")

    def test_both_exporters_run_in_the_same_job(self):
        covering = [(w, j) for w, j, _, modules in self.rows
                    if modules == {PYTHON_EXPORTER, NATIVE_EXPORTER}]
        self.assertEqual(len(covering), 1,
                         f"expected exactly one job to run both exporters, found {covering}")

    def test_exporter_outputs_are_retained_by_the_same_job(self):
        for workflow, job_id, body, modules in self.rows:
            retained = uploaded_paths(body)
            self.assertTrue(retained, f"{workflow}:{job_id} writes SBOMs but uploads nothing")
            outputs = written_paths(body)
            self.assertEqual(len(outputs), len(modules),
                             f"{workflow}:{job_id} invokes {len(modules)} exporters but "
                             f"names {len(outputs)} --out targets")
            for path in outputs:
                self.assertTrue(
                    any(path.startswith(entry.rstrip("/") + "/") or path == entry.rstrip("/")
                        for entry in retained),
                    f"{workflow}:{job_id} writes {path} outside every uploaded path {sorted(retained)}")

    def test_upload_artifact_step_is_pinned_to_a_full_sha(self):
        for workflow, job_id, body, _ in self.rows:
            refs = [line for line in body.splitlines() if UPLOAD_STEP.match(line)]
            self.assertTrue(refs, f"{workflow}:{job_id} has no upload-artifact step")
            for ref in refs:
                self.assertRegex(ref, r"actions/upload-artifact@[0-9a-f]{40}")

    def test_native_exporter_runs_on_linux_only(self):
        # export_native_workspace_sbom shells out to dpkg-query; it cannot succeed on
        # a Windows runner, so the job that invokes it must name a Linux image.
        for workflow, job_id, body, modules in self.rows:
            if NATIVE_EXPORTER not in modules:
                continue
            images = RUNS_ON.findall(body)
            self.assertTrue(images, f"{workflow}:{job_id} declares no runs-on")
            for image in images:
                self.assertIn("ubuntu", image,
                              f"{workflow}:{job_id} runs the native SBOM exporter on {image!r}; "
                              "dpkg-query is unavailable there")

    def test_documented_module_call_shape_is_used(self):
        # The exporters must run as installed-tree modules under the job's PYTHONPATH,
        # not as a path to a vendored copy of the file.
        for _, _, body, modules in self.rows:
            joined = re.sub(r"\\\s*\n\s*", " ", body)
            for module in modules:
                self.assertNotIn(module.split(".")[-1] + ".py", joined)


if __name__ == "__main__":
    unittest.main()
