# SPDX-License-Identifier: MIT
"""Compatibility entry point; implementation lives in engineering.tooling.architecture.gen_architecture_traceability."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
for directory in (ROOT, ROOT / "src"):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))

if __name__ == "__main__":
    from runpy import run_module
    run_module("engineering.tooling.architecture.gen_architecture_traceability", run_name="__main__", alter_sys=True)
else:
    from importlib import import_module
    _implementation = import_module("engineering.tooling.architecture.gen_architecture_traceability")
    globals().update({key: value for key, value in vars(_implementation).items()
                      if not key.startswith("__")})
    sys.modules[__name__] = _implementation
