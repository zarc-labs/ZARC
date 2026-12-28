"""Unit tests for the Genesis virtual-lab launch generator (configuration only).

Loaded with ``importlib`` because ``simulation/renode`` is a script tree, not an
installed package. No Renode, QEMU, Zephyr, firmware, device, git object or
network action is performed: ``git`` is reached only through a recorded
``subprocess`` double and the artefact tree is a temporary directory. Passing
tests here certify acceptance/refusal of generated *text configuration* only.
"""
# SPDX-License-Identifier: Apache-2.0
from contextlib import contextmanager
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[1]
RENODE = ROOT / "simulation" / "renode"
POSIX_HOST = os.name == "posix"
REVISION = "ab" * 20


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, RENODE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


launch = load_script("genesis_network_launch")


@contextmanager
def posix_monitor_paths(module):
    """On a POSIX host this is a no-op and the production ``monitor_path`` runs.

    Elsewhere ``str(Path)`` yields a drive letter and backslashes, which can
    never satisfy the module's documented absolute-POSIX monitor path contract,
    so a POSIX-shaped rendering is substituted for path *rendering* only; the
    contract of ``monitor_path`` itself is asserted separately in this file.
    """
    if POSIX_HOST:
        yield
        return
    real = module.monitor_path

    def shim(path):
        return "@" + re.sub(r"^[A-Za-z]:", "", str(path).replace("\\", "/"))

    module.monitor_path = shim
    try:
        yield
    finally:
        module.monitor_path = real


class GitDouble:
    """Records invocations; returns canned repository answers. Runs nothing."""

    def __init__(self, revision=REVISION, dirty=False):
        self.revision = revision
        self.dirty = dirty
        self.calls = []

    def check_output(self, argv, **kwargs):
        self.calls.append([str(x) for x in argv])
        if "rev-parse" in argv:
            return self.revision + "\n"
        if "status" in argv:
            return " M src/runtime/core/src/core.c\n" if self.dirty else ""
        raise AssertionError("unexpected command in unit test: %r" % (argv,))

    SubprocessError = subprocess.SubprocessError


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build_tree(base, revision=REVISION, kernel_name="Image", drop=(), bad_digest=(),
               extra_line=None, duplicate_line=False, junk=False, dirty=False):
    """Lay out a source + artifacts tree; returns (source, artifacts, digests)."""
    source = base / "repo"
    (source / "simulation" / "renode").mkdir(parents=True, exist_ok=True)
    board = b"platform\n"
    (source / "simulation" / "renode" / "nucleo_h743zi.repl").write_bytes(board)
    artifacts = base / "artifacts"
    digests = {}
    names = [role + "/zephyr/zephyr.elf" for role in launch.ROLES] + [
        "overlay/genesis-hpc", "buildroot/images/" + kernel_name,
        "buildroot/images/rootfs.ext4"]
    for name in names:
        path = artifacts / name
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = ("artifact bytes for " + name).encode("ascii")
        path.write_bytes(raw)
        digests[name] = sha(raw)
    for name in bad_digest:
        (artifacts / name).write_bytes(b"tampered bytes\n")
    for name in drop:
        if name != "images.sha256":
            (artifacts / name).unlink()
    (artifacts / "source-commit.txt").write_text(revision + "\n", encoding="ascii")
    lines = ["%s  %s" % (digests[name], name) for name in names if name not in drop]
    if extra_line is not None:
        lines.append(extra_line)
    if duplicate_line:
        lines.append(lines[0])
    if junk:
        lines.append("# " + ("x" * 5000))
    (artifacts / "images.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if "images.sha256" in drop:
        (artifacts / "images.sha256").unlink()
    return source, artifacts, digests


class LaunchHelperTests(unittest.TestCase):
    def test_need_raises_value_error_carrying_the_refusal_reason(self):
        with self.assertRaises(ValueError) as ctx:
            launch.need(False, "reason text")
        self.assertEqual("reason text", str(ctx.exception))
        self.assertIsNone(launch.need(True, "reason text"))

    def test_digest_matches_a_directly_computed_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "blob"
            payload = bytes(range(256)) * 9000
            path.write_bytes(payload)
            self.assertEqual(sha(payload), launch.digest(path))

    def test_digest_refuses_missing_paths_and_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            with self.assertRaises(ValueError):
                launch.digest(base / "nope.bin")
            with self.assertRaises(ValueError):
                launch.digest(base)

    def test_digest_refuses_a_symbolic_link_even_with_correct_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            real = base / "real.bin"
            real.write_bytes(b"payload\n")
            link = base / "link.bin"
            try:
                link.symlink_to(real)
            except (OSError, NotImplementedError):
                self.skipTest("host does not allow creating symlinks")
            with self.assertRaises(ValueError) as ctx:
                launch.digest(link)
            self.assertIn("regular artifact required", str(ctx.exception))

    def test_monitor_path_admits_only_absolute_unquoted_posix_paths(self):
        self.assertEqual("@/a-b_c.d/e", launch.monitor_path("/a-b_c.d/e"))
        self.assertEqual("@/srv/lab/genesis.resc",
                         launch.monitor_path("/srv/lab/genesis.resc"))
        if POSIX_HOST:
            self.assertEqual("@/srv/lab/genesis.resc",
                             launch.monitor_path(Path("/srv/lab/genesis.resc")))
        for unsafe in ("srv/lab.resc", "", "/", "/srv/lab file.resc", "/srv/;rm -rf /",
                       "/srv/lab'\".resc", "/srv/$(id).resc", "C:/srv/lab.resc",
                       "/srv/lab\nresc", "/srv/lab`x`.resc", "/srv/lab|cat.resc"):
            with self.subTest(unsafe=unsafe):
                with self.assertRaises(ValueError) as ctx:
                    launch.monitor_path(unsafe)
                self.assertEqual("unsafe monitor path", str(ctx.exception))

    def test_required_artifact_inventory_covers_every_zone_and_the_host_kernel(self):
        """Contract: the six-node lab needs one zone ELF per role plus the HPC
        rootfs artefacts. Asserted against ROLES, the module's own declared
        zone list, so the two constants cannot drift apart silently."""
        zones = tuple(role + "/zephyr/zephyr.elf" for role in launch.ROLES)
        self.assertTrue(all(name in launch.REQUIRED for name in zones))
        self.assertEqual(len(zones), 5)
        self.assertEqual(len(set(launch.ROLES)), len(launch.ROLES))
        for image in ("overlay/genesis-hpc", "buildroot/images/Image",
                      "buildroot/images/rootfs.ext4"):
            self.assertIn(image, launch.REQUIRED)

class GenerateRefusalTests(unittest.TestCase):
    def generate(self, base, *, output=None, renode_tap="gntap0", qemu_tap="gqtap0",
                 git=None, **tree):
        source, artifacts, digests = build_tree(base, **tree)
        out = output if output is not None else base / "launch"
        double = git if git is not None else GitDouble()
        with unittest.mock.patch.object(launch, "subprocess", double):
            with posix_monitor_paths(launch):
                launch.generate(Path(source), Path(artifacts), Path(out),
                                renode_tap, qemu_tap)
        return source, artifacts, digests, double

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def expect_refusal(self, message, **kwargs):
        with self.assertRaises(ValueError) as ctx:
            self.generate(self.base, **kwargs)
        self.assertIn(message, str(ctx.exception))

    def test_refuses_a_relative_output_directory(self):
        with self.assertRaises(ValueError) as ctx:
            self.generate(self.base, output=Path("launch-out"))
        self.assertIn("new absolute output directory required", str(ctx.exception))

    def test_refuses_an_existing_output_directory_instead_of_overwriting(self):
        target = self.base / "launch"
        target.mkdir()
        (target / "genesis.resc").write_text("stale\n", encoding="ascii")
        with self.assertRaises(ValueError) as ctx:
            self.generate(self.base, output=target)
        self.assertIn("new absolute output directory required", str(ctx.exception))
        self.assertEqual("stale\n", (target / "genesis.resc").read_text(encoding="ascii"))

    def test_refuses_output_inside_the_source_tree(self):
        source, artifacts, _ = build_tree(self.base)
        (source / "build").mkdir()
        with self.assertRaises(ValueError) as ctx:
            launch.generate(source, artifacts, source / "build" / "launch", "a0", "b0")
        self.assertIn("launch output must be outside source", str(ctx.exception))
        self.assertFalse((source / "build" / "launch").exists())

    def test_refuses_output_that_is_the_source_directory_itself(self):
        source, artifacts, _ = build_tree(self.base)
        with self.assertRaises(ValueError) as ctx:
            launch.generate(source, artifacts, source, "a0", "b0")
        self.assertIn("new absolute output directory required", str(ctx.exception))

    def test_refuses_malformed_or_duplicated_tap_names(self):
        for renode_tap, qemu_tap in (("gn tap", "gq tap"), ("gntap0", "gntap0"),
                                     ("x" * 16, "gqtap0"), ("gn;tap", "gqtap0"),
                                     ("", "gqtap0"), ("gn.tap", "gqtap0")):
            with self.subTest(renode_tap=renode_tap, qemu_tap=qemu_tap):
                self.expect_refusal("distinct operator-provisioned TAP names required",
                                    renode_tap=renode_tap, qemu_tap=qemu_tap)

    def test_refuses_artifact_commit_label_disagreeing_with_the_repository(self):
        self.expect_refusal("artifact source revision mismatch",
                            git=GitDouble(revision="cd" * 20))

    def test_refuses_dirty_tracked_source(self):
        self.expect_refusal("clean tracked source required", git=GitDouble(dirty=True))

    def test_refuses_missing_or_oversized_manifest(self):
        self.expect_refusal("bounded build manifest required", drop=("images.sha256",))
        self.expect_refusal("bounded build manifest required", junk=True)

    def test_refuses_manifest_symlink(self):
        self.generate(self.base)
        manifest = self.base / "artifacts" / "images.sha256"
        self.assertTrue(manifest.is_file())
        real = self.base / "real.sha256"
        real.write_text(manifest.read_text(encoding="ascii"), encoding="ascii")
        manifest.unlink()
        target = self.base / "launch2"
        try:
            manifest.symlink_to(real)
        except (OSError, NotImplementedError):
            self.skipTest("host does not allow creating symlinks")
        with self.assertRaises(ValueError) as ctx:
            self.generate(self.base, output=target)
        self.assertIn("bounded build manifest required", str(ctx.exception))

    def test_refuses_manifest_line_that_is_not_lowercase_hex_digest(self):
        self.expect_refusal("invalid manifest line",
                            extra_line="z" * 64 + "  " + "overlay/genesis-hpc")

    def test_refuses_artifact_name_outside_the_inventory_including_traversal(self):
        self.expect_refusal("unexpected artifact",
                            extra_line=sha(b"x") + "  extra/thing.bin")
        self.expect_refusal("unexpected artifact",
                            extra_line=sha(b"x") + "  overlay/../../etc/passwd")

    def test_the_pinned_buildroot_kernel_name_parses_in_the_manifest(self):
        """DEFECT GEN-A-1 regression guard. ``REQUIRED`` names the arm64 kernel as
        ``buildroot/images/Image``; before the fix the manifest line grammar
        rejected capital letters, so *every* consistent artifact set was refused
        with "invalid manifest line" and generate() could never succeed."""
        source, artifacts, digests = build_tree(self.base)
        lines = (artifacts / "images.sha256").read_text(encoding="ascii").splitlines()
        self.assertEqual(1, len([l for l in lines
                                 if l.endswith("buildroot/images/Image")]))
        self.generate(self.base, output=self.base / "launch")
        self.assertTrue((self.base / "launch" / "launch-manifest.json").is_file())

    def test_the_required_kernel_artifact_name_is_manifest_encodable(self):
        """DEFECT GEN-A-1 guard: the Buildroot arm64 kernel artifact is named
        ``Image`` (capitalised) and ``REQUIRED`` lists exactly that name. A
        manifest that satisfies every documented requirement must therefore not
        be rejected by the module's own line grammar."""
        with self.assertRaises(ValueError) as ctx:
            self.generate(self.base, kernel_name="image")
        self.assertIn("unexpected artifact", str(ctx.exception))
        source, artifacts, digests = build_tree(self.base)
        lines = (artifacts / "images.sha256").read_text(encoding="ascii").splitlines()
        self.assertTrue(any(line.endswith("buildroot/images/Image") for line in lines))
        self.assertIn("buildroot/images/Image", digests)
        del source, artifacts

    def test_refuses_artifact_not_in_the_required_inventory(self):
        self.expect_refusal("unexpected artifact",
                            extra_line=sha(b"x") + "  extra/thing.bin")

    def test_refuses_duplicated_manifest_entry(self):
        self.expect_refusal("unexpected artifact", duplicate_line=True)

    def test_refuses_incomplete_image_inventory(self):
        self.expect_refusal("incomplete image inventory",
                            drop=("front-left/zephyr/zephyr.elf",))

    def test_refuses_image_bytes_that_do_not_match_the_pinned_digest(self):
        self.expect_refusal("image digest mismatch: cabin/zephyr/zephyr.elf",
                            bad_digest=("cabin/zephyr/zephyr.elf",))

    def test_refuses_artifact_path_containing_the_option_separator(self):
        source, artifacts, _ = build_tree(self.base)
        odd = self.base / "art,ifacts"
        artifacts.rename(odd)
        with self.assertRaises(ValueError) as ctx:
            with unittest.mock.patch.object(launch, "subprocess", GitDouble()):
                with posix_monitor_paths(launch):
                    launch.generate(source, odd, self.base / "launch",
                                    "gntap0", "gqtap0")
        self.assertIn("QEMU artifact path contains option separator", str(ctx.exception))
        self.assertFalse((self.base / "launch").exists())

    def test_refusal_happens_before_any_output_directory_is_created(self):
        self.expect_refusal("incomplete image inventory",
                            drop=("overlay/genesis-hpc",))
        self.assertFalse((self.base / "launch").exists())


class GenerateSuccessTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.git = GitDouble()
        source, artifacts, digests = build_tree(self.base)
        self.source, self.artifacts, self.digests = source, artifacts, digests
        self.out = self.base / "launch"
        with unittest.mock.patch.object(launch, "subprocess", self.git):
            with posix_monitor_paths(launch):
                launch.generate(self.source, self.artifacts, self.out,
                                "gntap0", "gqtap0")
        self.script = (self.out / "genesis.resc").read_text(encoding="ascii").splitlines()
        self.argv = json.loads((self.out / "qemu-argv.json").read_text(encoding="utf-8"))
        self.manifest = json.loads((self.out / "launch-manifest.json")
                                   .read_text(encoding="utf-8"))

    def test_generated_script_creates_exactly_one_machine_per_declared_role(self):
        created = [line for line in self.script if line.startswith("mach create")]
        self.assertEqual(['mach create "%s"' % role for role in launch.ROLES], created)

    def test_each_role_loads_its_own_firmware_and_no_other_roles(self):
        """A mislabelled ELF would silently run the wrong zone image, so the ELF
        line inside a role block must name that role's artefact path only."""
        blocks, current = {}, None
        for line in self.script:
            if line.startswith("mach create"):
                current = line.split('"')[1]
                blocks[current] = []
            elif current:
                blocks[current].append(line)
        self.assertEqual(set(launch.ROLES), set(blocks))
        for role, lines in blocks.items():
            elf = [l for l in lines if "LoadELF" in l]
            self.assertEqual(1, len(elf))
            self.assertIn((self.artifacts / role / "zephyr" / "zephyr.elf").name, elf[0])
            for other in launch.ROLES:
                if other != role:
                    self.assertNotIn("/" + other + "/", elf[0].replace("\\", "/"))

    def test_generated_script_never_starts_the_simulation(self):
        """Docstring: "No device, process, network or firmware execution is
        started by this tool" and the script "intentionally leaves machines
        paused for operator inspection"."""
        joined = "\n".join(self.script)
        for command in ("start", "continue", "run "):
            self.assertNotIn(command, joined)
        self.assertEqual("NOT RUN", self.manifest["execution"])
        self.assertEqual("NOT RUN", self.manifest["acceptance"])

    def test_every_monitor_path_is_prefixed_and_absolute(self):
        for line in self.script:
            for token in re.findall(r"(\"[^\"]*\"|@\S+)", line):
                value = token.strip('"')
                if value.startswith("@"):
                    self.assertRegex(value[1:], r"^/")

    def test_manifest_records_the_digests_computed_independently_in_this_test(self):
        self.assertEqual(self.digests, self.manifest["artifact_sha256"])
        board = (self.source / "simulation" / "renode" / "nucleo_h743zi.repl")
        self.assertEqual(sha(board.read_bytes()), self.manifest["model_sha256"])
        self.assertEqual(REVISION, self.manifest["source_commit"])
        self.assertEqual("gntap0", self.manifest["renode_tap"])
        self.assertEqual("gqtap0", self.manifest["qemu_tap"])

    def test_qemu_argv_points_at_pinned_images_and_only_the_given_tap(self):
        self.assertEqual("qemu-system-aarch64", self.argv[0])
        self.assertEqual(str(self.artifacts / "buildroot" / "images" / "Image"),
                         self.argv[self.argv.index("-kernel") + 1])
        blob = json.dumps(self.argv)
        self.assertIn("ifname=gqtap0", blob)
        self.assertNotIn("gntap0", blob)
        self.assertNotIn("gn.tap", blob)

    def test_launch_output_is_created_private_and_is_not_reusable(self):
        if not POSIX_HOST:
            self.skipTest("POSIX permission bits are not meaningful on this host")
        self.assertEqual(0o700, self.out.stat().st_mode & 0o777)
        with self.assertRaises(ValueError):
            with unittest.mock.patch.object(launch, "subprocess", GitDouble()):
                launch.generate(self.source, self.artifacts, self.out,
                                "gntap0", "gqtap0")

    def test_regenerating_the_same_output_path_is_deterministic(self):
        """Same inputs -> byte-identical script and argv. The UART capture paths
        embed the output directory, so the comparison must reuse that path."""
        import shutil
        shutil.rmtree(self.out)
        with unittest.mock.patch.object(launch, "subprocess", GitDouble()):
            with posix_monitor_paths(launch):
                launch.generate(self.source, self.artifacts, self.out,
                                "gntap0", "gqtap0")
        self.assertEqual(self.script,
                         (self.out / "genesis.resc").read_text(encoding="ascii").splitlines())
        self.assertEqual(self.argv,
                         json.loads((self.out / "qemu-argv.json").read_text(encoding="utf-8")))
        self.assertEqual(self.manifest["artifact_sha256"],
                         json.loads((self.out / "launch-manifest.json")
                                    .read_text(encoding="utf-8"))["artifact_sha256"])

    def test_main_maps_a_refusal_to_exit_code_two_without_traceback(self):
        argv = ["--source", str(self.source), "--artifacts", str(self.artifacts),
                "--output", str(self.base / "launch"), "--renode-tap", "gntap0",
                "--qemu-tap", "gqtap0"]
        saved = list(sys.argv)
        sys.argv = ["genesis_network_launch", *argv]
        err = io.StringIO()
        try:
            with unittest.mock.patch.object(launch, "subprocess", GitDouble()):
                with unittest.mock.patch.object(sys, "stderr", err):
                    code = launch.main()
        finally:
            sys.argv = saved
        self.assertEqual(2, code)
        self.assertTrue(err.getvalue().startswith("Genesis launch configuration refused: "))


if __name__ == "__main__":
    unittest.main()
