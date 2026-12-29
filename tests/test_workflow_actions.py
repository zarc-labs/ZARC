"""Regression tests for workflow action pins."""
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess
import unittest

from engineering.tooling.verification.verify_workflow_actions import inspect, mutable_references


class WorkflowActionTests(unittest.TestCase):
    def test_pins_and_local_dependencies_are_allowed(self):
        commit = "1" * 40
        digest = "2" * 64
        source = f'''      - uses: actions/checkout@{commit} # release
        uses: "docker://registry.example/tool@sha256:{digest}"
        uses: ./.github/actions/local
'''
        self.assertEqual(list(mutable_references(source)), [])

    def test_tags_and_missing_references_are_reported(self):
        self.assertEqual(list(mutable_references("- uses: actions/checkout@v4\n  uses: docker://vendor/image")),
                         [(1, "actions/checkout@v4"), (2, "docker://vendor/image")])

    def test_flow_mapping_reference_is_inspected(self):
        self.assertEqual(list(mutable_references("- {uses: actions/checkout@v4}")),
                         [(1, "actions/checkout@v4")])

    def test_step_mapping_before_uses_is_still_inspected(self):
        source = ("      - name: Checkout\n"
                  "        uses: actions/checkout@v4\n"
                  "      - uses: actions/cache@" + "3" * 40 + "\n")
        self.assertEqual(list(mutable_references(source)), [(2, "actions/checkout@v4")])

    def test_empty_inventory_is_rejected(self):
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "empty workflow inventory"):
                inspect(Path(directory))

    def test_inventory_reports_the_files_it_examined(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pinned.yml").write_text("- uses: actions/checkout@" + "4" * 40 + "\n",
                                             encoding="utf-8")
            (root / "notes.txt").write_text("not a workflow", encoding="utf-8")
            workflows, findings = inspect(root)
            self.assertEqual([path.name for path in workflows], ["pinned.yml"])
            self.assertEqual(findings, [])


REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"
DEPENDENCY_DIR = REPO_ROOT / ".github" / "dependencies"
DOCKERFILE = REPO_ROOT / "docker" / "dockerfile"
SHARED_TOOL_LOCK = DEPENDENCY_DIR / "ci-python-tools-requirements.txt"
PIP_INSTALL = re.compile(r"\bpip3?(?:\s+-\S+)*\s+install\b|python3?\s+-m\s+pip\s+install\b")


def joined_commands(text):
    """Yield physical `run:` command lines with shell continuations merged.

    A `pip install` split over two physical lines by a backslash continuation is one
    command, and classifying it line by line would misread the flag set.
    """
    pending = ""
    for line in text.splitlines():
        stripped = line.strip()
        if pending:
            line = pending + " " + stripped
        if line.rstrip().endswith("\\"):
            pending = line.rstrip()[:-1].strip()
            continue
        pending = ""
        yield line


def split_jobs(text):
    """Split a workflow into (job id, body) blocks on two-space job keys."""
    jobs, current, body = {}, None, []
    in_jobs = False
    for line in text.splitlines():
        if re.match(r"^jobs\s*:\s*$", line):
            in_jobs = True
            continue
        if not in_jobs:
            continue
        key = re.match(r"^  ([A-Za-z0-9_-]+)\s*:\s*(?:#.*)?$", line)
        if key:
            if current:
                jobs[current] = "\n".join(body)
            current, body = key.group(1), []
            continue
        if re.match(r"^\S", line) and line.strip():
            break
        if current:
            body.append(line)
    if current:
        jobs[current] = "\n".join(body)
    return jobs


def exact_pin_lines(path):
    """Requirement lines of a lock file: unpinned or ranged entries are returned."""
    loose = []
    for line in path.read_text(encoding="utf-8").splitlines():
        entry = line.split("#", 1)[0].split(";", 1)[0].strip()
        if not entry or entry.startswith("-"):
            continue
        if not re.match(r"^[A-Za-z0-9._-]+(\[[A-Za-z0-9._,-]+\])?==[0-9][0-9A-Za-z.]*", entry):
            loose.append(entry)
    return loose


def lock_is_hashed(path):
    """True when a lock file carries hashes on a requirement line.

    Prose in the header may quote `--hash=` while explaining why a lock has none, so
    only requirement lines decide; a comment-based reading would misclassify
    ci-python-tools-requirements.txt, whose header explains the docopt sdist problem.
    """
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("#") or "--hash=" not in line:
            continue
        if line.split("#", 1)[0].strip():
            return True
    return False


def env_map(text):
    """Name -> literal value for plain `NAME: value` env entries in a workflow.

    Only values without `${{ ... }}` expressions are kept, because those are the ones
    a path can be resolved from statically; an expression-valued variable stays opaque
    and is reported by the classifier rather than guessed at.
    """
    out = {}
    for match in re.finditer(r"(?m)^\s+(?P<k>[A-Z][A-Z0-9_]*)\s*:\s*(?P<v>\S.*)$", text):
        value = match.group("v").strip().strip("'\"")
        # The workspace expression is the one `${{ ... }}` value whose expansion is
        # known without a runner, and lock paths are written relative to it.
        value = value.replace("${{ github.workspace }}", "$GITHUB_WORKSPACE")
        if "${{" in value or value.startswith("*") or value.startswith("&"):
            continue
        out[match.group("k")] = value
    return out


def resolve_path(target, env):
    for _ in range(4):
        replaced = re.sub(r"\$\{?([A-Z][A-Z0-9_]*)\}?",
                          lambda m: env.get(m.group(1), m.group(0)), target)
        if replaced == target:
            return target
        target = replaced
    return target


class SharedToolLockTests(unittest.TestCase):
    """Audit finding M-22: CI build tooling must have one named version authority."""

    def test_shared_lock_exists_and_carries_only_exact_pins(self):
        self.assertTrue(SHARED_TOOL_LOCK.is_file(), f"{SHARED_TOOL_LOCK} is missing")
        self.assertEqual(exact_pin_lines(SHARED_TOOL_LOCK), [])

    def test_shared_lock_names_the_tools_the_workflows_install(self):
        body = SHARED_TOOL_LOCK.read_text(encoding="utf-8").lower()
        for tool in ("cmake", "west", "pytest"):
            self.assertIn(f"\n{tool}==", body, f"{tool} is not pinned by the shared lock")

    def test_shared_lock_declares_its_authority_type(self):
        body = SHARED_TOOL_LOCK.read_text(encoding="utf-8")
        self.assertIn("EXACT VERSION PINS WITH A DOCUMENTED AUTHORITY", body)
        # A hash in this file would switch pip into hash-checking mode for docopt,
        # which publishes no wheel, so the absence is load-bearing and is asserted.
        self.assertFalse(lock_is_hashed(SHARED_TOOL_LOCK))

    def test_shared_lock_is_consumed_by_ci_and_the_image(self):
        consumers = [p.name for p in WORKFLOW_DIR.glob("*.yml")
                     if SHARED_TOOL_LOCK.name in p.read_text(encoding="utf-8")]
        self.assertTrue(consumers, "no workflow installs the shared tool lock")
        self.assertIn(SHARED_TOOL_LOCK.name, DOCKERFILE.read_text(encoding="utf-8"))

    def test_no_workflow_installs_these_tools_by_name(self):
        offenders = []
        for path in sorted(WORKFLOW_DIR.glob("*.yml")):
            for line in joined_commands(path.read_text(encoding="utf-8")):
                if PIP_INSTALL.search(line) and re.search(
                        r"\b(cmake|west|pytest)==[0-9]", line):
                    offenders.append(f"{path.name}: {line.strip()}")
        self.assertEqual(offenders, [])


def install_operands(command):
    """The install targets of a pip command, with flags and quotes removed."""
    tokens = command.split()
    if "install" not in tokens:
        return []
    return [t.strip("\"'") for t in tokens[tokens.index("install") + 1:]
            if not t.startswith("-")]


def installs_only_local_artifacts(command):
    """True when every target is a distribution file on disk, never a name.

    A bare requirement name is rejected even here: `--no-index` removes the index
    but pip still searches a directory for a name, which is a version source the
    classifier cannot see.
    """
    operands = install_operands(command)
    if not operands:
        return False
    for operand in operands:
        if re.fullmatch(r"[A-Za-z0-9._-]+(==\S+)?", operand):
            return False
        if not (re.search(r"\.(whl|tar\.gz|zip)$", operand)
                or re.fullmatch(r"\$\{?[A-Za-z_][A-Za-z0-9_]*\}?", operand)
                or "/" in operand):
            return False
    return True


class PipInstallAuthorityTests(unittest.TestCase):
    """Every pip install in a tracked workflow states a version authority (M-22)."""

    def classify(self, command, path, job, env=None):
        """Why `command` has no stated version authority, or None if it has one.

        Four classes count as authority-stated, and nothing else does:
          1. an upstream requirements file whose checkout the same job pins by SHA
             (`verify-dependency-source.sh` or `sha256sum -c` in the job body);
          2. a lock under `.github/dependencies/` that is fully exact-pinned, installed
             with `--require-hashes` if it carries hashes and with `--no-deps` if not,
             so the installed closure is the file's closure;
          3. explicit `name==version` operands, only when `--no-deps` (or a recorded
             `--report`) makes the closure equal to that line;
          4. an install of a repository-built distribution artifact: `--no-index` plus
             `--no-deps` plus targets that are all local files (a literal path under a
             build directory, or a shell variable such as `$wheel` that names one).
             This is the one class with no version pin, and it is deliberately the
             narrowest: `--no-index` means pip has no network version source at all,
             so the authority is the build step in the same job that produced the
             bytes, which the revision of the run determines. It covers exactly the
             artifact-under-test installs (`python-floor` in verify-distribution-
             packaging.yml); a bare name installed with `--no-index` is still reported.
        """
        env = env or {}
        command = resolve_path(command, env)
        if "-r " not in command:
            names = re.findall(r"[\"']?([A-Za-z0-9._-]+)==([^\"'\s]+)", command)
            if not names:
                if ("--no-index" in command and "--no-deps" in command
                        and installs_only_local_artifacts(command)):
                    return None  # class 4: the repository built these bytes in this job
                return "no requirement and no lock file"
            if "--no-deps" not in command and "--report" not in command:
                return "exact pin whose closure is neither excluded nor recorded"
            return None
        target = re.search(r"-r\s+\"?([^\s\"]+)", command).group(1)
        if "--no-index" in command:
            return None  # installs a local artifact; no network version source at all
        if "/.github/dependencies/" in target or target.startswith(".github/dependencies/"):
            lock = REPO_ROOT / target.split("$GITHUB_WORKSPACE/")[-1].lstrip("/")
            if not lock.is_file():
                return f"lock {target} does not exist"
            loose = exact_pin_lines(lock)
            if loose:
                return f"lock {lock.name} is not fully pinned: {loose}"
            hashed = lock_is_hashed(lock)
            if hashed and "--require-hashes" not in command:
                return f"hashed lock {lock.name} installed without --require-hashes"
            if not hashed and "--no-deps" not in command:
                return f"hash-free lock {lock.name} installed without --no-deps"
            return None
        if "verify-dependency-source.sh" not in job and "sha256sum -c" not in job:
            return f"upstream requirements {target} with no pinned-source check in the job"
        return None

    def test_every_workflow_pip_install_states_an_authority(self):
        problems = []
        for path in sorted(WORKFLOW_DIR.glob("*.yml")):
            text = path.read_text(encoding="utf-8")
            jobs = split_jobs(text)
            for job_id, job in jobs.items():
                for command in joined_commands(job):
                    if not PIP_INSTALL.search(command) or command.strip().startswith("#"):
                        continue
                    reason = self.classify(command, path, job, env_map(text))
                    if reason:
                        problems.append(f"{path.name} job {job_id}: {reason} :: {command.strip()}")
        self.assertEqual(problems, [])

    def test_the_classifier_rejects_an_unpinned_install(self):
        self.assertIsNotNone(self.classify("pip install requests", Path("x.yml"), ""))
        self.assertIsNone(self.classify(
            "python3 -m pip install --no-index --no-deps \"$wheel\"", Path("x.yml"), "",
            {"wheel": "build/certified/zarc-0.0.0-py3-none-any.whl"}))
        self.assertIsNotNone(self.classify("pip install requests==2.32.3", Path("x.yml"), ""))
        self.assertIsNotNone(self.classify(
            "pip install -r vendor/requirements.txt", Path("x.yml"), "run: pip install -r x"))
        # The artifact class must not become a way to install from the network: a name
        # is rejected even behind --no-index, and an artifact install without either
        # --no-index or --no-deps leaves a resolution source the classifier cannot see.
        self.assertIsNotNone(self.classify(
            "pip install --no-index --no-deps requests", Path("x.yml"), ""))
        self.assertIsNotNone(self.classify(
            "pip install --no-deps \"$wheel\"", Path("x.yml"),
            {"wheel": "build/certified/zarc-0.0.0-py3-none-any.whl"}))
        self.assertIsNotNone(self.classify(
            "pip install --no-index \"$wheel\"", Path("x.yml"),
            {"wheel": "build/certified/zarc-0.0.0-py3-none-any.whl"}))
        self.assertIsNotNone(self.classify(
            "python3 -m pip install --no-index --no-deps .", Path("x.yml"), ""))

    def test_the_classifier_accepts_a_pinned_source_install(self):
        job = ('- run: bash .github/scripts/verify-dependency-source.sh zephyr ' + 'a' * 40 + '\n'
              '- run: pip install -r zephyr/scripts/requirements.txt\n')
        self.assertIsNone(self.classify("pip install -r zephyr/scripts/requirements.txt",
                                       Path("x.yml"), job))

    def test_every_dependency_lock_is_fully_pinned(self):
        for lock in sorted(DEPENDENCY_DIR.glob("*.txt")):
            text = lock.read_text(encoding="utf-8")
            if "--hash=" not in text and "-r " not in text and "==" not in text:
                continue  # inventory or digest manifest, not a pip lock
            self.assertEqual(exact_pin_lines(lock), [], lock.name)

    def test_the_host_tools_step_records_its_apt_authority(self):
        script = (REPO_ROOT / ".github" / "scripts" / "install-native-host-tools.sh").read_text(
            encoding="utf-8")
        self.assertIn("apt-cache policy", script)
        self.assertIn("ImageVersion", script)
        self.assertIn("dpkg-query", script)
        self.assertIn("GITHUB_STEP_SUMMARY", script)


class DispatchOnlyWorkflowDeclarationTests(unittest.TestCase):
    """Audit finding L-13: a workflow that can only be dispatched must say so."""

    MARKERS = ("ZARC-DISPATCH-ONLY:", "ZARC-DISPATCH-EXECUTES:")

    def triggers(self, text):
        found = set()
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not re.match(r"^on\s*:", line):
                continue
            inline = line.split(":", 1)[1].strip()
            if inline.startswith("["):
                found.update(part.strip().strip("'\"")
                             for part in inline.strip("[]").split(",") if part.strip())
            elif inline:
                found.add(inline.strip("'\""))
            else:
                for follow in lines[index + 1:]:
                    if not follow.strip() or re.match(r"^\S", follow):
                        break
                    entry = follow.strip()
                    if entry.startswith("- "):
                        found.add(entry[2:].strip().strip("'\""))
                    else:
                        found.add(entry.split(":", 1)[0].strip())
            break
        return found

    def called_workflows(self):
        called = set()
        for path in WORKFLOW_DIR.glob("*.yml"):
            for match in re.finditer(r"uses:\s*(?:'\")?\.github/workflows/([^\s'\"]+\.yml)",
                                     path.read_text(encoding="utf-8")):
                called.add(match.group(1))
        return called

    def isolated(self):
        called = self.called_workflows()
        out = []
        for path in sorted(WORKFLOW_DIR.glob("*.yml")):
            triggers = self.triggers(path.read_text(encoding="utf-8"))
            if not triggers or path.name in called:
                continue
            if triggers <= {"workflow_dispatch"}:
                out.append(path)
        return out

    def test_the_isolated_set_is_what_l_13_measured(self):
        # If a trigger or a caller is ever added, this list shrinks and the stale
        # declaration below fails; if a new dispatch-only file appears it must be
        # declared. Either way the inventory is not allowed to drift silently.
        # 2026-12-18: shared-free-quality-review.yml joined the set with the adoption of the
        # organisation-owned advisory review (PR #1493). It is dispatch-only and uncalled, so it
        # declares itself below instead of being reached from a verdict, and it is listed in
        # aggregate_verification.MANUAL_ONLY_WORKFLOWS, which is what keeps the consolidated
        # reusable-workflow graph from demanding a call site for it.
        # 2026-12-29: three more joined when the interoperability wave landed
        # verify-score-native.yml, verify-adaptive-native.yml and verify-xil-native.yml. Those two
        # sets already agreed — MANUAL_ONLY_WORKFLOWS carried all ten — but the files landed with
        # neither the in-file declaration nor the configuration-control.md row that this class
        # requires, so the list grew to the measured population instead of the declarations being
        # dropped to the recorded one. Recording an entry here buys it nothing: all three are
        # labelled "not a verdict — an unexecuted gate", and the EXECUTES paragraphs in the files
        # state which of their evidence no automatic run produces.
        self.assertEqual([p.name for p in self.isolated()],
                         ["publish-engineering-portal.yml", "shared-free-quality-review.yml",
                          "verify-adaptive-native.yml", "verify-free-quota-gate.yml",
                          "verify-hosting-capacity.yml", "verify-outreach-review.yml",
                          "verify-physical-readiness-inventory.yml",
                          "verify-profiling-capture-integration.yml",
                          "verify-score-native.yml", "verify-xil-native.yml"])

    def test_every_isolated_workflow_declares_itself(self):
        for path in self.isolated():
            text = path.read_text(encoding="utf-8")
            for marker in self.MARKERS:
                self.assertIn(marker, text, f"{path.name} does not declare {marker}")

    def test_the_documented_classification_covers_every_dispatch_only_file(self):
        # Audit finding Z4-005: the in-file markers say a file is dispatch-only, they do not say
        # whether its result counts. docs/verification/configuration-control.md carries that
        # label per file, so a new dispatch-only workflow must be classified there too instead
        # of joining the unmeasured surface silently.
        document = (REPO_ROOT / "docs" / "verification"
                    / "configuration-control.md").read_text(encoding="utf-8")
        rows = {}
        for line in document.splitlines():
            if not line.startswith("| `") or line.count("|") < 4:
                continue
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            name = cells[0].strip("`")
            if name.endswith(".yml"):
                rows.setdefault(name, []).append(cells)
        for path in self.isolated():
            with self.subTest(workflow=path.name):
                self.assertEqual(1, len(rows.get(path.name, [])),
                                 "configuration-control.md must classify this file exactly once")
                cells = rows[path.name][0]
                self.assertTrue(cells[2], "the classification column is empty")
                self.assertTrue(re.search(r"required|advisory|not a verdict", cells[2], re.I),
                                "the label must say whether the result counts: " + cells[2])
                self.assertTrue(cells[3], "the reason column is empty")
        callable_files = {path.name for path in WORKFLOW_DIR.glob("*.yml")
                          if "workflow_call" in self.triggers(path.read_text(encoding="utf-8"))}
        mislabelled = sorted(set(rows) & callable_files)
        self.assertEqual([], mislabelled,
                         "these files are reached gates and must not be listed as dispatch-only")

    def test_the_advisory_delegation_stays_inert_and_pinned(self):
        # 2026-12-18: of the isolated files, shared-free-quality-review.yml is the one whose job is
        # a delegation to the organisation-owned review, so the exemption granted to it is asserted
        # rather than assumed: it stays uncalled by the consolidated verdict, carries no capability
        # beyond reading this repository, and reaches exactly one reusable workflow pinned to a
        # full revision. ZARC-Studio enforces the same traded guarantees in
        # tests/ci-main-consolidation.test.mjs; the owner allowlist it needs is recorded in
        # tests/test_action_pin_consistency.py and in
        # docs/governance/ci-workflow-duplication-audit-2026-12-18.md.
        name = "shared-free-quality-review.yml"
        text = (WORKFLOW_DIR / name).read_text(encoding="utf-8")
        self.assertNotIn("workflow_call", text, name + " must not be callable by the verdict")
        self.assertIn("workflow_dispatch", text, name + " must stay operator-runnable")
        self.assertRegex(text, r"(?m)^permissions:\n  contents: read$",
                         name + " must stay read-only and grant nothing else")
        self.assertEqual(len(re.findall(r"(?m)^\s+permissions:", text)), 1,
                         name + " must declare permissions once, at workflow scope only")
        self.assertEqual(len(re.findall(r"^\s+uses:", text, re.M)), 1,
                         name + " must delegate exactly once")
        self.assertRegex(text, r"(?m)^    uses: zarc-labs/\.github/\.github/workflows/"
                         r"[A-Za-z0-9_.-]+\.yml@[0-9a-f]{40}$",
                         name + " must delegate to one pinned reusable workflow")
        for forbidden in ("secrets.", "id-token:", "contents: write", "pull-requests: write",
                          "deploy", "release"):
            self.assertNotIn(forbidden, text, name + " must grant nothing and publish nothing")

    def test_the_detector_notices_an_undeclared_wrapper(self):
        sample = "name: x\non:\n  workflow_dispatch:\njobs:\n  a:\n    runs-on: ubuntu-latest\n"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "undeclared.yml").write_text(sample, encoding="utf-8")
            path = root / "undeclared.yml"
            triggers = self.triggers(path.read_text(encoding="utf-8"))
            self.assertEqual(triggers, {"workflow_dispatch"})
            self.assertFalse(any(marker in sample for marker in self.MARKERS))

    def test_the_detector_notices_a_workflow_that_now_runs(self):
        sample = "name: x\non:\n  pull_request:\njobs:\n  a:\n    runs-on: ubuntu-latest\n"
        self.assertEqual(self.triggers(sample), {"pull_request"})
        sample_list = "name: x\non: [workflow_call, workflow_dispatch]\njobs:\n  a:\n"
        self.assertEqual(self.triggers(sample_list), {"workflow_call", "workflow_dispatch"})


class DependabotEnumerationTests(unittest.TestCase):
    """`.github/dependabot.yml` enumerates exactly the tracked dependency manifests (PRD-237).

    The config tells a reviewer that its list of dependency manifests comes from
    `git ls-files .github/dependencies`. Nothing ever re-ran that command against the
    prose, so the file claimed "(7 tracked files)" and named six pip locks while the
    directory held nine: ci-python-tools-requirements.txt (installed with
    `--no-deps --report` by 13 workflows) and container-build-requirements.txt (the
    lab-image tooling) sat outside every documented enumeration.
    """

    CONFIG = REPO_ROOT / ".github" / "dependabot.yml"
    DEPENDENCY_DIR = ".github/dependencies"
    MANIFEST = re.compile(r"[A-Za-z0-9._-]+-requirements\.txt|verification-poppler-lock\.txt")

    def tracked_manifests(self):
        """The manifest names `git ls-files .github/dependencies` reports."""
        completed = subprocess.run(
            ("git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", self.DEPENDENCY_DIR),
            capture_output=True, check=True)
        names = {Path(raw.decode("utf-8")).name for raw in completed.stdout.split(b"\0") if raw}
        self.assertTrue(names, "git ls-files listed no manifest under .github/dependencies")
        return names

    def prose(self):
        """The config's comment text with the leading `# ` stripped and lines joined."""
        parts = []
        for line in self.CONFIG.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            parts.append(stripped[2:] if stripped.startswith("#") else stripped)
        return " ".join(parts)

    def undeclared(self, tracked, text):
        """Tracked manifests the config never names."""
        return sorted(name for name in tracked if name not in text)

    def count_problem(self, text, tracked):
        """Why the stated tracked-file count disagrees with the directory, or None."""
        stated = re.search(r"`git ls-files \.github/dependencies` \((\d+) tracked files\)", text)
        if stated is None:
            return "the config states no reproducible tracked-file count"
        if int(stated.group(1)) != len(tracked):
            return f"states {stated.group(1)} tracked files, git ls-files reports {len(tracked)}"
        return None

    def test_every_tracked_manifest_is_named_in_the_config(self):
        self.assertEqual(self.undeclared(self.tracked_manifests(), self.prose()), [])

    def test_the_stated_tracked_count_matches_the_directory(self):
        self.assertIsNone(self.count_problem(self.prose(), self.tracked_manifests()))

    def test_the_config_names_no_manifest_that_is_not_tracked(self):
        tracked = self.tracked_manifests()
        stale = sorted(set(self.MANIFEST.findall(self.prose())) - tracked - {"requirements.txt"})
        self.assertEqual(stale, [], f"dependabot.yml names manifests the directory does not hold: {stale}")

    def test_the_check_detects_a_dropped_manifest_name(self):
        tracked, text = self.tracked_manifests(), self.prose()
        self.assertEqual(self.undeclared(tracked, text), [])
        victim = sorted(tracked)[0]
        thinned = text.replace(victim, victim.replace(".txt", "-withdrawn.txt"))
        self.assertIn(victim, self.undeclared(tracked, thinned))

    def test_the_check_detects_a_stale_count(self):
        tracked, text = self.tracked_manifests(), self.prose()
        self.assertIsNone(self.count_problem(text, tracked))
        stale = text.replace(f"({len(tracked)} tracked files)", "(7 tracked files)")
        self.assertIn("states 7 tracked files", self.count_problem(stale, tracked))


class RelativePythonPathAnchorTests(unittest.TestCase):
    """`PYTHONPATH: src` must resolve to this checkout's src, not a stale editable install (PRD-226).

    Measured at this revision: 20 workflow steps carry a `PYTHONPATH: src` block, 3 more use
    `PYTHONPATH=src` inline, and 45 use a `${{ ... }}` expression. A relative literal resolves
    against the step's own working directory, so `docs/governance/prog-e/e06-end-to-end-campaign.md`
    records that the runner "sets PYTHONPATH to <repo>/src:<repo> explicitly for every check
    subprocess, because a stale pip install -e elsewhere can otherwise hijack import engineering" —
    and nothing asserted the resolved copy. Replacing the literals with the workspace-qualified
    form is the durable repair, but `.github/workflows/**` is in the `hard_prohibitions` list of
    `docs/governance/prog-b/b02-ownership.json`, so no lane may edit them; what is enforced here is
    that each relative literal still lands on the checkout's `src`, and that the population cannot
    grow while the owner-level replacement is outstanding.

    Measured again at 13d08877362038751c19d36312524d0fb9ac77a5 for the wave-8 re-measure (finding
    LEAD-065): the population this ceiling ratchets is now **1 match, and that match is a prose
    comment** at `verify-architecture.yml:56` — 0 sites in a position the runner executes. That is
    what made the class's own anti-staleness guard vacuous, so the guard moved to a probe the test
    supplies. `CEILING` stays at 23 exactly as recorded and still counts every match including the
    prose ones; nothing here was widened, and the sweep it ratchets is complete.
    """

    RELATIVE_BLOCK = re.compile(r'^\s*(?:-\s+)?PYTHONPATH\s*:\s*"?src"?\s*$')
    RELATIVE_INLINE = re.compile(r"PYTHONPATH=src(?!\S*[\\/])")
    # Value-based second instrument: every `PYTHONPATH` assignment and what it is set to, so the
    # relative population is derived from the assignments the corpus makes rather than being a
    # number typed into this file.
    ASSIGNMENT = re.compile(r"PYTHONPATH\s*[:=]\s*(?P<value>\S[^\n]*)")
    CEILING = 23  # 20 block sites + 3 inline sites, measured at the revision this test landed
    RUN_KEY = re.compile(r"^(\s*)(?:-\s+)?run:\s*(\||->|-)?\s*(.*)$")

    # A corpus this test owns. Once the sweep finished, the tree holds no executable literal at all,
    # so a guard that asks the tree for a site can be satisfied by a comment; this probe states one
    # block site, one inline site, one prose mention and one qualified assignment, and the detector
    # must report exactly that.
    PROBE = "\n".join([
        "jobs:",                                                # 1
        '  - PYTHONPATH: "src"',                                # 2 block site
        "    run: make check",                                  # 3
        "    # PYTHONPATH=src make check",                      # 4 prose only
        "  - run: PYTHONPATH=src python3 -m foo",                # 5 inline site
        "  - run: PYTHONPATH=$GITHUB_WORKSPACE/src make check",  # 6 qualified: neither
    ])

    @staticmethod
    def is_prose(line, index):
        """Whether a match at `index` is comment text rather than a command the runner executes."""
        return line.lstrip().startswith("#") or "#" in line[:index]

    def scan(self, path, lines):
        """Classify every relative-literal match on these lines as `block`, `inline` or `prose`."""
        found = []
        for number, line in enumerate(lines, 1):
            if self.RELATIVE_BLOCK.match(line) and not self.is_prose(line, 0):
                found.append((path, number, "block"))
                continue
            inline = self.RELATIVE_INLINE.search(line)
            if inline:
                kind = "prose" if self.is_prose(line, inline.start()) else "inline"
                found.append((path, number, kind))
        return found

    def sites(self):
        """(workflow path, line number, kind) for every relative PYTHONPATH literal, run or prose."""
        found = []
        for path in sorted(WORKFLOW_DIR.glob("*.yml")):
            found.extend(self.scan(path, path.read_text(encoding="utf-8").splitlines()))
        return found

    def code_sites(self):
        """The matches sitting in a position the runner executes: the population the rule governs."""
        return [site for site in self.sites() if site[2] in ("block", "inline")]

    def prose_sites(self):
        """The matches that are only text mentioning the form."""
        return [site for site in self.sites() if site[2] == "prose"]

    def assignment_census(self):
        """(bare-src executable assignments, every executable assignment) by value, not line anchor.

        Independent of RELATIVE_BLOCK/RELATIVE_INLINE on purpose: an anchor regex that quietly stops
        matching still has to agree with the census of what each `PYTHONPATH` is actually set to.
        """
        relative, executed = [], []
        for path in sorted(WORKFLOW_DIR.glob("*.yml")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                match = self.ASSIGNMENT.search(line)
                if match is None or self.is_prose(line, match.start()):
                    continue
                executed.append((path, number))
                value = match.group("value").split()[0].strip().strip('"').strip("'")
                if value.split(":")[0].strip() == "src":
                    relative.append((path.name, number))
        return relative, executed

    def run_blocks(self, text):
        """(start_line, block_text) for each `run:` body in a workflow."""
        blocks = []
        lines = text.splitlines()
        for index, line in enumerate(lines):
            header = self.RUN_KEY.match(line)
            if header is None:
                continue
            indent, style, rest = len(header.group(1)), header.group(2), header.group(3)
            if style and style.strip():          # a literal block scalar
                body = []
                for following in lines[index + 1:]:
                    if following.strip() and len(following) - len(following.lstrip()) <= indent:
                        break
                    body.append(following)
                blocks.append((index + 1, "\n".join(body)))
            elif rest.strip():                    # a one-line run
                blocks.append((index + 1, rest))
        return blocks

    def test_the_imported_engineering_package_is_this_checkouts_src(self):
        """The acceptance's assertion: the resolved copy lives inside the checkout."""
        import engineering
        resolved = Path(engineering.__file__).resolve()
        expected = (REPO_ROOT / "src" / "engineering").resolve()
        self.assertEqual(resolved.parent, expected,
                         f"`import engineering` resolved to {resolved}, which is outside the "
                         f"checkout's src/ — an editable install elsewhere is shadowing the tree "
                         f"under review")

    def test_the_relative_literal_names_a_package_that_exists_in_the_checkout(self):
        self.assertTrue((REPO_ROOT / "src" / "engineering" / "__init__.py").is_file())
        self.assertTrue((REPO_ROOT / "src" / "website").is_dir(),
                        "both shipped roots must sit under the directory the literal names")

    def test_the_relative_literal_population_does_not_grow(self):
        found = self.sites()
        # Wave 8, finding LEAD-065. The next line used to be
        # `self.assertTrue(found, "the detector found no relative PYTHONPATH site; it stopped
        # measuring")`. Measured at 13d08877362038751c19d36312524d0fb9ac77a5 that guard passed on a
        # population of exactly one match, and that match is the comment at
        # `verify-architecture.yml:56` — so the assertion meant "a comment exists" rather than "the
        # detector measures". Its job moved to
        # `test_the_detector_still_measures_a_literal_the_tree_no_longer_has`, which no comment can
        # satisfy. The ceiling below is unchanged at 23 and still counts every match including the
        # prose ones, so this test cannot pass by seeing less than it saw before.
        self.assertEqual(len(found), len(self.code_sites()) + len(self.prose_sites()),
                         "the code/prose classification does not partition the matches it found")
        self.assertLessEqual(
            len(found), self.CEILING,
            "new relative `PYTHONPATH: src` sites beyond the recorded ceiling %d: %s — use the "
            "workspace-qualified form" % (self.CEILING,
                                           [f"{p.name}:{n}" for p, n, _ in found[self.CEILING:]]))

    def test_the_detector_still_measures_a_literal_the_tree_no_longer_has(self):
        """Anti-vacuity the corpus cannot satisfy: the probe states sites the detector must find.

        The executable population is 0 at this revision, so "found something in the tree" stopped
        being a proof of measurement. If either regex or the prose classifier is broken, this fails on
        the probe regardless of what the workflows say.
        """
        probe = self.scan("probe.yml", self.PROBE.splitlines())
        kinds = sorted((number, kind) for _path, number, kind in probe)
        self.assertEqual([(2, "block"), (4, "prose"), (5, "inline")], kinds,
                         "the detector does not measure both relative forms and classify comment "
                         "text separately; it cannot be trusted to report a zero population: %s"
                         % (kinds,))

    def test_no_workflow_sets_a_relative_pythonpath_the_runner_executes(self):
        """The sweep is finished, so the executable population is stated positively as zero.

        The expected value is derived rather than typed: the value-based census of every executable
        `PYTHONPATH` assignment in `.github/workflows` yields its own bare-`src` subset, and this
        module's anchor regexes must agree with it site for site. Measured at
        13d08877362038751c19d36312524d0fb9ac77a5: 59 workflow files, 78 executable assignments, 0 of
        them a bare `src`, and 1 prose assignment the old guard counted as its whole population. The
        `executed` assertion is what keeps the walk honest: a scanner pointed at nothing finds no
        relative literal for the wrong reason.
        """
        relative, executed = self.assignment_census()
        self.assertTrue(executed, "no executable PYTHONPATH assignment was found at all; the workflow "
                                  "walk stopped measuring and a zero relative count means nothing")
        code_sites = sorted(f"{path.name}:{number}" for path, number, _kind in self.code_sites())
        self.assertEqual(sorted(f"{name}:{number}" for name, number in relative), code_sites,
                         "the anchor-based detector and the value-based census disagree about which "
                         "relative literals sit in an executable position")
        self.assertEqual([], code_sites,
                          "a relative `PYTHONPATH: src` / `PYTHONPATH=src` site is back where the "
                          "runner executes it: PRD-226's sweep converted them all, so use the "
                          "workspace-qualified form")

    def test_no_workflow_holding_a_relative_literal_overrides_the_working_directory(self):
        problems = []
        for path, _, _ in self.sites():
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), 1):
                if re.match(r"^\s*working-directory\s*:", line):
                    problems.append(f"{path.name}:{number} sets working-directory while a "
                                    f"relative PYTHONPATH literal is in the same file")
        self.assertEqual(problems, [])

    def test_no_run_block_that_invokes_python_changes_directory_first(self):
        """A `cd` before the interpreter makes `src` mean something else, silently."""
        problems = []
        for path, _, _ in self.sites():
            text = path.read_text(encoding="utf-8")
            if not any(self.RELATIVE_BLOCK.match(l) or self.RELATIVE_INLINE.search(l)
                       for l in text.splitlines()):
                continue
            for start, body in self.run_blocks(text):
                moved = False
                for offset, line in enumerate(body.splitlines()):
                    command = line.strip()
                    if re.match(r"^cd\s+(\S|['\"])", command):
                        target = command.split(None, 1)[1].strip("\"'")
                        if target not in ("$GITHUB_WORKSPACE", str(path), "$HOME", "~"):
                            moved = True
                    elif re.search(r"\bpython3?\b", command) and moved:
                        problems.append(f"{path.name}:{start + offset} runs python after a `cd` "
                                        f"in a workflow relying on a relative PYTHONPATH literal")
        self.assertEqual(problems, [])

    def test_the_detector_notices_a_moved_run_block(self):
        sample = ("jobs:\n  a:\n    env:\n      PYTHONPATH: src\n    steps:\n      - run: |\n"
                  "          cd docker\n          python3 -m engineering\n")
        blocks = dict(self.run_blocks(sample))
        self.assertIn("cd docker", blocks[6])

    def test_the_detector_notices_a_working_directory_override(self):
        sample = "    steps:\n      - name: x\n        working-directory: docker\n        run: make\n"
        self.assertTrue(any(re.match(r"^\s*working-directory\s*:", line)
                            for line in sample.splitlines()))


if __name__ == "__main__":
    unittest.main()
