"""Check tracked Python, JavaScript and shell syntax for one Git revision."""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

LANGUAGES = {".py": "python", ".js": "javascript", ".sh": "shell"}


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def syntax_error(path, source, language):
    """Parse source without importing it or executing its commands."""
    if language == "python":
        try:
            compile(source, str(path), "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as exc:
            return str(exc)
        return None
    command = (["node", "--check", str(path)] if language == "javascript"
               else ["bash", "-n", "--", str(path)])
    try:
        result = subprocess.run(command, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    if result.returncode:
        return result.stderr.decode("utf-8", errors="replace").strip() or f"exit {result.returncode}"
    return None


def inspect(root):
    root = Path(root).resolve()
    revision = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("tracked checkout is not clean")
    files = []
    for entry in git(root, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, object_id = metadata.decode("ascii").split()
        name = raw_path.decode("utf-8")
        path = root / name
        language = LANGUAGES.get(path.suffix)
        if language is None:
            continue
        if mode not in ("100644", "100755") or kind != "blob" or path.is_symlink():
            raise ValueError(f"unsupported tracked source: {name}")
        source = path.read_bytes()
        digest = hashlib.sha1(f"blob {len(source)}\0".encode("ascii") + source,
                              usedforsecurity=False).hexdigest()
        if digest != object_id:
            raise ValueError(f"tracked source differs from Git object: {name}")
        error = syntax_error(path, source, language)
        files.append({"path": name, "git_object": object_id, "language": language,
                      "status": "FAIL" if error is not None else "PASS", "error": error})
    if not files:
        raise ValueError("empty syntax inventory")
    if (git(root, "rev-parse", "HEAD").decode("ascii").strip() != revision
            or git(root, "status", "--porcelain", "--untracked-files=no")):
        raise ValueError("tracked checkout changed during syntax inspection")
    return {"schema": "zarc.source-syntax/1", "source_commit": revision,
            "files": files, "checked": len(files),
            "development_verdict": "FAIL" if any(row["status"] == "FAIL" for row in files) else "PASS",
            "acceptance": "NOT RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = inspect(root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f'{report["development_verdict"]}: {report["checked"]} tracked syntax checks; acceptance NOT RUN')
    return int(report["development_verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
