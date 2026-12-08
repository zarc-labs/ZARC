"""Turn a clean, single-profile pip resolution report into a candidate wheel lock.

Generate with pip install --dry-run --ignore-installed --only-binary=:all:
--report report.json, using approved indexes and all roots in one invocation.
Review wheel provenance and replay in a clean environment with
--require-hashes --only-binary=:all, then pip check. No closure or approval
is inferred from an arbitrary input report.
"""
# SPDX-License-Identifier: MIT
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

def lock(report):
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
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name)
                or not re.fullmatch(r"[A-Za-z0-9.!+_-]+", version)
                or url.scheme != "https" or not url.path.endswith(".whl")
                or url.hostname not in {"files.pythonhosted.org", "download.pytorch.org", "download-r2.pytorch.org"}
                or url.username is not None or url.password is not None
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
    a = p.parse_args()
    result = lock(json.loads(a.report.read_text(encoding="utf-8")))
    a.out.write_text(result, encoding="utf-8")

if __name__ == "__main__":
    main()
