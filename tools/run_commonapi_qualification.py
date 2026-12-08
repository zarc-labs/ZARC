"""Run the existing native CommonAPI fixture with mandatory evidence and no skips."""
# SPDX-License-Identifier: MIT
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import unittest

REQUIRED = ("SDK_ROOT", "SOURCE_ROOT", "CORE_GENERATOR", "SOMEIP_GENERATOR", "CORE_SHA256", "SOMEIP_SHA256")
SOURCES = {
    "capicxx-core-runtime": "0e1d97ef0264622194a42f20be1d6b4489b310b5",
    "capicxx-someip-runtime": "86dfd69802e673d00aed0062f41eddea4670b571",
    "vsomeip": "e89240c7d5d506505326987b6a2f848658230641",
    "capicxx-core-tools": "3ffd442877b2e3e248c3f90d396fd8691a2dcb82",
    "capicxx-someip-tools": "c867e4bb56e8a858f3135c8254f0153061790c01",
}

def source_identities(root):
    result = {}
    for name, expected in SOURCES.items():
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root):
            raise ValueError("source checkout outside approved root")
        actual = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        dirty = subprocess.check_output(["git", "-C", str(path), "status", "--porcelain"], text=True)
        if actual != expected or dirty:
            raise ValueError("source identity or clean checkout mismatch: " + name)
        result[name] = actual
    return result

def sdk_inventory(root):
    from hashlib import file_digest
    records = {}
    for directory in ("lib", "lib64", "include", "share"):
        for path in sorted((root / directory).rglob("*")):
            if not path.is_file():
                continue
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(root):
                raise ValueError("SDK file resolves outside selected root")
            with resolved.open("rb") as stream:
                records[path.relative_to(root).as_posix()] = file_digest(stream, sha256).hexdigest()
    if not records:
        raise ValueError("empty selected CommonAPI SDK inventory")
    return records

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    result = {"scope": "selected native local IPC fixture; no wire or production acceptance",
              "state": "HOLD", "acceptance": "NOT RUN"}
    try:
        if platform.system() != "Linux" or os.environ.get("ZARC_COMMONAPI_ISOLATED") != "1":
            raise ValueError("owner-provisioned isolated Linux environment required")
        for key in REQUIRED:
            if not os.environ.get("ZARC_COMMONAPI_" + key):
                raise ValueError("missing owner provision: " + key)
        result["commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        result["host"] = platform.platform()
        result["sources"] = source_identities(Path(os.environ["ZARC_COMMONAPI_SOURCE_ROOT"]).resolve(strict=True))
        result["sdk_files"] = sdk_inventory(Path(os.environ["ZARC_COMMONAPI_SDK_ROOT"]).resolve(strict=True))
        result["generator_hashes"] = {}
        for name in ("CORE", "SOMEIP"):
            file = Path(os.environ[f"ZARC_COMMONAPI_{name}_GENERATOR"])
            with file.open("rb") as stream:
                from hashlib import file_digest
                digest = file_digest(stream, sha256).hexdigest()
            if digest != os.environ[f"ZARC_COMMONAPI_{name}_SHA256"]:
                raise ValueError("generator hash mismatch: " + name)
            result["generator_hashes"][name] = digest
        os.environ["ZARC_REQUIRE_COMMONAPI"] = "1"
        os.environ["ZARC_COMMONAPI_EVIDENCE_DIR"] = str(args.out.resolve())
        suite = unittest.defaultTestLoader.loadTestsFromName("tests.simulation.test_native_commonapi")
        with (args.out / "test.log").open("w", encoding="utf-8") as log:
            execution = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        result.update(tests=execution.testsRun, skipped=len(execution.skipped),
                      failures=len(execution.failures), errors=len(execution.errors))
        if execution.testsRun and execution.wasSuccessful() and not execution.skipped:
            result["state"] = "FIXTURE_PASS_REVIEW_REQUIRED"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    (args.out / "qualification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0 if result["state"] == "FIXTURE_PASS_REVIEW_REQUIRED" else 1

if __name__ == "__main__":
    sys.exit(main())
