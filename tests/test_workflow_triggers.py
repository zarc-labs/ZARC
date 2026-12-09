"""Check literal tracked path references against workflow trigger filters."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

# Only tracked source areas are matched. Host-provided inputs live under
# $RUNNER_TEMP or $GITHUB_WORKSPACE and carry a `$`, so they fall outside this.
REFERENCE = re.compile(
    r"(?<![\w/{.$-])((?:src|tests|simulation|docs|interfaces|website|\.github)/[\w./-]*[\w/])")


def path_filters(text):
    """All pull-request and push filters of a workflow; None when it filters nothing."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.rstrip() == "on:")
    except StopIteration:
        return None
    filters, in_paths = [], False
    for line in lines[start + 1:]:
        if line and not line.startswith(" "):
            break
        stripped = line.strip()
        if stripped.endswith("paths:"):
            in_paths = True
            continue
        if in_paths:
            match = re.fullmatch(r"-\s+'([^']+)'", stripped)
            if match:
                filters.append(match.group(1))
            else:
                in_paths = False
    return filters or None


def covered(path, patterns):
    for pattern in patterns:
        # `dir/**` also covers the directory itself, which is how commands tend
        # to name it (`python3 simulation/.../target-boot/run.py`).
        base = pattern[:-3] if pattern.endswith("/**") else pattern.rstrip("/")
        if path == base or path.startswith(base + "/"):
            return True
        regex = (re.escape(pattern).replace(r"\*\*/", "(?:.*/)?")
                 .replace(r"\*\*", ".*").replace(r"\*", "[^/]*"))
        if re.fullmatch(regex, path):
            return True
    return False


def referenced(text):
    """Repository paths named by the commands the workflow runs."""
    names = set()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("- '"):
            continue
        for match in REFERENCE.finditer(line):
            names.add(match.group(1).rstrip(".,:"))
    return names


class WorkflowTriggerTests(unittest.TestCase):
    def test_executed_paths_are_inside_the_workflows_own_filters(self):
        # A workflow that executes a file but does not trigger on it re-runs a
        # stale command after that file changes, and reports the earlier result.
        violations = []
        for workflow in sorted(WORKFLOWS.glob("*.yml")):
            text = workflow.read_text(encoding="utf-8")
            filters = path_filters(text)
            if filters is None:
                continue
            for path in sorted(referenced(text)):
                if (ROOT / path).exists() and not covered(path, filters):
                    violations.append(f"{workflow.name}: {path}")
        self.assertEqual(violations, [])

    def test_the_filter_scan_sees_the_workflows_it_protects(self):
        filtered = [w.name for w in sorted(WORKFLOWS.glob("*.yml"))
                    if path_filters(w.read_text(encoding="utf-8")) is not None]
        self.assertTrue(filtered, "no workflow declares path filters")
        boot = path_filters((WORKFLOWS / "verify-vhl-target-boot.yml").read_text(encoding="utf-8"))
        for path in (".github/scripts/install-native-host-tools.sh",
                     "simulation/virtual-lab/verification/test_p01_images.py"):
            self.assertTrue(covered(path, boot), path)
        self.assertFalse(covered("docs/glossary.md", boot))


if __name__ == "__main__":
    unittest.main()
