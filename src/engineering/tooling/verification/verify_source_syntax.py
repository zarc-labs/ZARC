"""Check tracked Python, JavaScript and shell syntax for one Git revision.

A shell file is parsed by the interpreter it declares, because a Bash script
using arrays is not POSIX shell and `sh -n` would reject it. When that
interpreter cannot be used on this host the file is reported as skipped, not as
passing: an unchecked file must not read as a checked one.
"""
# SPDX-License-Identifier: MIT
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

LANGUAGES = {".py": "python", ".js": "javascript", ".sh": "shell"}
SHELLS = {"sh": "sh", "dash": "sh", "bash": "bash", "zsh": "zsh", "ksh": "ksh"}

# A host that relays a missing interpreter through a helper names a per-invocation
# handle in its stderr. That number is process chatter rather than an observation,
# and recording it makes two runs of the same revision disagree byte for byte.
RELAY_HANDLE = re.compile(r"\(\d+\s*-\s*Relay\)")


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def declared_shell(source):
    """Shell named by the shebang line, or None when the shebang names something else."""
    first = source.split(b"\n", 1)[0].decode("utf-8", errors="replace").strip()
    if not first.startswith("#!"):
        return "sh"
    words = first[2:].split()
    if words and os.path.basename(words[0]) == "env":
        words = [word for word in words[1:] if not word.startswith("-")]
    name = os.path.basename(words[0]) if words else ""
    return SHELLS.get(name)


def stable_detail(parser, message):
    """Environment diagnostic with per-process handles removed."""
    first = message.splitlines()[0] if message else "no diagnostic"
    return f"{parser} is not usable on this host: {RELAY_HANDLE.sub('(Relay)', first)}"


def parse(path, source, language):
    """(status, parser, detail): PASS, FAIL or SKIP, without importing or executing."""
    if language == "python":
        try:
            compile(source, str(path), "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as exc:
            return "FAIL", "python", str(exc)
        return "PASS", "python", None
    if language == "javascript":
        command, parser = ["node", "--check", str(path)], "node"
    else:
        parser = declared_shell(source)
        if parser is None:
            return "FAIL", "shell", "declared interpreter is not a shell that can be parsed here"
        command = [parser, "-n", "--", str(path)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "SKIP", parser, f"{parser} could not be run on this host: {exc}"
    if not result.returncode:
        return "PASS", parser, None
    message = result.stderr.decode("utf-8", errors="replace").strip()
    # A parser that fails without naming the file is reporting its own environment,
    # so the file is unverified rather than invalid.
    if str(path) not in message and Path(path).name not in message:
        return "SKIP", parser, stable_detail(parser, message)
    return "FAIL", parser, message or f"exit {result.returncode}"


def inspect(root):
    root = Path(root).resolve()
    revision = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("tracked checkout is not clean")
    files = []
    tracked = Counter()
    for entry in git(root, "ls-tree", "-r", "-z", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, kind, object_id = metadata.decode("ascii").split()
        name = raw_path.decode("utf-8")
        path = root / name
        tracked[path.suffix] += 1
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
        status, parser, detail = parse(path, source, language)
        files.append({"path": name, "git_object": object_id, "language": language,
                      "parser": parser, "status": status, "error": detail})
    if not files:
        raise ValueError("empty syntax inventory")
    if (git(root, "rev-parse", "HEAD").decode("ascii").strip() != revision
            or git(root, "status", "--porcelain", "--untracked-files=no")):
        raise ValueError("tracked checkout changed during syntax inspection")
    statuses = Counter(row["status"] for row in files)
    verdict = ("FAIL" if statuses["FAIL"] else
               "INCOMPLETE" if statuses["SKIP"] else "PASS")
    return {"schema": "zarc.source-syntax/2", "source_commit": revision,
            "files": files, "checked": len(files), "statuses": dict(statuses),
            "checked_extensions": sorted(LANGUAGES),
            "unchecked_extensions": {suffix: count for suffix, count in sorted(tracked.items())
                                     if suffix and suffix not in LANGUAGES},
            "development_verdict": verdict, "acceptance": "NOT RUN"}


def write_report(path, report):
    """Publish the report once; re-running the same revision is not a new observation."""
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if path.exists():
        # Recorded evidence is never replaced. Repeating the identical check on the same
        # revision returns normally so the documented command can be re-run; a different
        # result at the same path is refused instead of silently overwriting history.
        if path.read_text(encoding="utf-8") != payload:
            raise ValueError(f"{path} already records a different syntax result")
        return "ALREADY_RECORDED"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(payload)
    return "RECORDED"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/syntax-audit.json"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[4]
    if not args.output.resolve().is_relative_to((root / "build").resolve()):
        parser.error("output must be under build/")
    report = inspect(root)
    try:
        recorded = write_report(args.output, report)
    except ValueError as exc:
        parser.error(str(exc))
    skipped = report["statuses"].get("SKIP", 0)
    print(f'{report["development_verdict"]}: {report["checked"]} tracked syntax checks'
          + (f", {skipped} skipped for want of a usable parser" if skipped else "")
          + ("; report already recorded" if recorded == "ALREADY_RECORDED" else "")
          + "; acceptance NOT RUN")
    return int(report["development_verdict"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
