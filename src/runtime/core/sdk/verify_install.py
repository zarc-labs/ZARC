# SPDX-License-Identifier: MIT
"""Offline build/install/relocate/consume exercise for the selected native SDK."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def run(core, *, openssl_trust=False):
    core = Path(core).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="zarc-sdk-") as directory:
        root = Path(directory)
        build, prefix, relocated = root/"build", root/"prefix", root/"relocated"
        def execute(*args):
            subprocess.run(args, check=True, timeout=180)
        execute("cmake", "-S", str(core), "-B", str(build),
                "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_INSTALL_PREFIX="+str(prefix),
                "-DZARC_NATIVE_OPENSSL_TRUST="+("ON" if openssl_trust else "OFF"))
        execute("cmake", "--build", str(build), "--config", "Release")
        if openssl_trust:
            execute("ctest", "--test-dir", str(build), "-C", "Release", "--output-on-failure")
        execute("cmake", "--install", str(build), "--config", "Release")
        shutil.move(prefix, relocated)
        consumer = root/"consumer"
        shutil.copytree(core/"sdk/consumer", consumer)
        execute("cmake", "-S", str(consumer), "-B", str(root/"consumer-build"),
                "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_PREFIX_PATH="+str(relocated))
        execute("cmake", "--build", str(root/"consumer-build"), "--config", "Release")
        execute("ctest", "--test-dir", str(root/"consumer-build"), "-C", "Release",
                "--output-on-failure")
    return 0


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--openssl-trust", action="store_true")
    args = parser.parse_args()
    raise SystemExit(run(args.core, openssl_trust=args.openssl_trust))
