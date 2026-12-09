# Engineering Studio offline source distribution

The portable package is a single-revision Git object snapshot, not an
OS-specific executable or bundled native SDK. It preserves the exact source
commit and committed tree for the existing revision-bound project and
launcher. It does not include historical branches, tags, untracked working
files or a configured remote. The commit itself retains its normal Git metadata.

After integrating the Studio source and launcher, from a clean checkout:

```sh
python -m engineering.tooling.studio.studio_portable build /tmp/studio-source.zip
python -m engineering.tooling.studio.studio_portable restore /tmp/studio-source.zip --expected-sha256 EXPECTED_ARCHIVE_SHA256 --destination /tmp/studio-checkout
python /tmp/studio-checkout/src/engineering/tooling/studio/install_studio.py /tmp/studio-launcher
python /tmp/studio-launcher/launch.py
```

The recipient needs a trusted copy of this restore tool and the independently
communicated archive SHA-256, Git, Python and Tk. The package uses local Git
fetch and pack operations only. Restore verifies the archive and pack digest,
fixed archive member inventory, Git object integrity, exact commit and
single-revision clean checkout. Symlinks and submodules are refused. The
archive contains the complete committed tree, not a redacted distribution;
review that tree before packaging. Use trusted local input and source only.
The digest does not establish source authenticity or independent acceptance.

Renode, QEMU, Zephyr workspaces, SDKs and other native dependencies are
separately provisioned according to their respective runner instructions.
No physical or arbitrary native configuration claim is made. The snapshot
is limited to 512 MiB of compressed Git pack data. This is not a self-contained
binary installer. Acceptance NOT RUN.

Test with:
```sh
python -m unittest tests.test_studio_portable -v
```

The snapshot and launcher check the expanded Studio source inventory, including the capture projection, provider facade, viewer and reference topology. After installation, run `python PATH_OUTSIDE_CHECKOUT/launch.py --check` to inspect the recorded interpreter's Tk import and Python version. This does not open a window or validate a native toolchain. The ordinary launcher still checks the exact clean tracked revision before launch.
