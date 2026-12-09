"""Turn a clean, single-profile pip resolution report into a candidate wheel lock.

Generate with pip install --dry-run --ignore-installed --only-binary=:all:
--report report.json, using approved indexes and all roots in one invocation.
Review wheel provenance and replay in a clean environment with
--require-hashes --only-binary=:all, then pip check. No closure or approval
is inferred from an arbitrary input report.
"""
# SPDX-License-Identifier: MIT
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

# Explicitly admitted wheel download origins for resolving absent index hashes.
WHEEL_HOSTS = frozenset({"download.pytorch.org", "download-r2.pytorch.org", "files.pythonhosted.org"})


def materialize_missing(item, directory):
    """Download an exact resolver-selected wheel; record actual candidate bytes.

    This is not an independent publisher hash or a trust approval. The subsequent
    clean hash-locked replay remains mandatory. Never use this for direct or
    yanked entries, an unadmitted origin, or an invalid wheel filename.
    """
    download = item["download_info"]
    url = urlsplit(download["url"])
    name = unquote(url.path.rsplit("/", 1)[-1])
    if (item.get("is_direct") or item.get("is_yanked") or url.scheme != "https"
            or url.hostname not in WHEEL_HOSTS or url.username or url.password
            or url.port not in (None, 443) or url.fragment
            or not re.fullmatch(r"[A-Za-z0-9_.+!-]+\.whl", name)):
        raise ValueError("unapproved wheel materialization source")
    with tempfile.TemporaryDirectory(dir=directory, prefix="wheel-") as temp:
        subprocess.run([sys.executable, "-m", "pip", "--isolated", "download",
                        "--no-index", "--no-deps", "--only-binary=:all:",
                        "--dest", temp, download["url"]], check=True, timeout=300)
        files = list(Path(temp).iterdir())
        if len(files) != 1 or files[0].name != name or not files[0].is_file():
            raise ValueError("materialized wheel differs from resolver selection")
        with files[0].open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        dest = Path(directory) / name
        if dest.exists():
            raise ValueError("duplicate materialized wheel")
        files[0].replace(dest)
    return digest

def lock(report, *, materialize_dir=None):
    rows = {}
    if report.get("version") != "1" or not report.get("install"):
        raise ValueError("empty or unsupported pip report")
    for item in report["install"]:
        meta = item["metadata"]
        name = re.sub(r"[-_.]+", "-", meta["name"]).lower()
        version = meta["version"]
        download = item["download_info"]
        url = urlsplit(download["url"])
        digest = download.get("archive_info", {}).get("hashes", {}).get("sha256", "")
        if not digest and materialize_dir is not None:
            digest = materialize_missing(item, materialize_dir)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name)
                or not re.fullmatch(r"[A-Za-z0-9.!+_-]+", version)
                or url.scheme != "https" or not url.path.endswith(".whl")
                or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or item.get("is_yanked") or item.get("is_direct")):
            raise ValueError("unapproved report entry: " + name)
        row = f"{name}=={version} --hash=sha256:{digest}"
        if name in rows and rows[name] != row:
            raise ValueError("conflicting wheel selection: " + name)
        rows[name] = row
    return "# Candidate lock; review and replay before admission.\n" + "\n".join(rows[k] for k in sorted(rows)) + "\n"

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--materialize-missing", type=Path)
    a = p.parse_args()
    if a.materialize_missing is not None:
        a.materialize_missing.mkdir(parents=True, exist_ok=True)
    result = lock(json.loads(a.report.read_text(encoding="utf-8")),
                  materialize_dir=a.materialize_missing)
    a.out.write_text(result, encoding="utf-8")

if __name__ == "__main__":
    main()
