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

REQUIRED = ("SDK_ROOT", "CORE_GENERATOR", "SOMEIP_GENERATOR", "CORE_SHA256", "SOMEIP_SHA256")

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
        suite = unittest.defaultTestLoader.loadTestsFromName("tests.simulation.test_native_commonapi")
        with (args.out / "test.log").open("w", encoding="utf-8") as log:
            execution = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        result.update(tests=execution.testsRun, skipped=len(execution.skipped),
                      failures=len(execution.failures), errors=len(execution.errors))
        if execution.testsRun and execution.wasSuccessful() and not execution.skipped:
            result["state"] = "FIXTURE_PASS_REVIEW_REQUIRED"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error)
    (args.out / "qualification.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if result["state"] == "FIXTURE_PASS_REVIEW_REQUIRED" else 1

if __name__ == "__main__":
    sys.exit(main())
