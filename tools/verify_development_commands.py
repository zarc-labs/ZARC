"""Execute the documented H0 commands with checkout resources and temporary output."""
# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 300


def main():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT)))

    def run(*args, expected=0):
        try:
            result = subprocess.run([sys.executable, "-m", "engineering.local_exchange", *args],
                                    cwd=ROOT, env=env, text=True, capture_output=True,
                                    timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            # Without a bound, a stalled command would hang the verifier instead of
            # failing it, and no exit status would ever be produced.
            raise RuntimeError(f"{' '.join(args)}: exceeded {TIMEOUT}s") from None
        if result.returncode != expected:
            raise RuntimeError(f"{args}: expected {expected}, got {result.returncode}\n{result.stderr}\n{result.stdout}")
        print(f"PASS: {' '.join(args)} (exit {expected})")
        return result.stdout.strip()

    version = re.search(r'^version = "([^"]+)"$', (ROOT / "pyproject.toml").read_text(),
                        re.M).group(1)
    if run("--version") != version:
        raise ValueError("CLI and package candidate versions differ")
    run("--help")
    run("validate")
    run("inspect")
    run("trace")
    run("trace", "--strict", expected=1)
    run("impact", "--case", "tests/fixtures/local-engineering/cases/H0-03.json")
    with tempfile.TemporaryDirectory(prefix="zarc-command-check-") as directory:
        out = Path(directory)
        run("view", "--role", "internal-review", "--role", "supplier-export",
            "--out-dir", str(out / "views"))
        run("mutate", "--out-dir", str(out / "mutations"))
        run("package", "--out", str(out / "package"), "--created", "2026-01-01T00:00:00Z")
        run("verify-package", "--package", str(out / "package"))
        run("demo", "--out", str(out / "demo"), "--created", "2026-01-01T00:00:00Z")
    run("does-not-exist", expected=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
