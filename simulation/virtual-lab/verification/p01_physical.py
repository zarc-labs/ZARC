# SPDX-License-Identifier: Apache-2.0
"""Offline physical correlation candidate. Never flashes hardware or grants acceptance."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import ntpath
import posixpath
import re

ROLES=("front","rear","body","power","hpc")
def digest(p):
    sha = hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()
def local(root,name):
    # Reject absolute and traversal forms on every host: a POSIX-looking path is
    # not absolute under Windows ntpath rules but still escapes the evidence root.
    if not isinstance(name,str) or not name or posixpath.isabs(name) or ntpath.isabs(name) \
            or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
        raise ValueError("relative evidence path required")
    p=(root/name).resolve(strict=True)
    if not p.is_relative_to(root.resolve()) or not p.is_file() or not p.stat().st_size:
        raise ValueError("invalid evidence path")
    return p
def correlate(root, gate, manifest):
    if gate.get("selected_verdict")!="PASS_SCOPED" or gate.get("schema")!="zarc.p01-selected-evidence/1":
        raise ValueError("selected virtual evidence not passed")
    commit=gate.get("commit","")
    if not re.fullmatch(r"[0-9a-f]{40}",commit) or manifest.get("commit")!=commit:
        raise ValueError("source revision mismatch")
    rows=manifest.get("devices",[])
    if len(rows)!=5 or {r.get("role") for r in rows}!=set(ROLES):
        raise ValueError("all five distinct roles required")
    serials=set(); results=[]
    for r in rows:
        role=r["role"]; serial=r.get("serial")
        if not isinstance(serial,str) or not serial.strip() or serial in serials:
            raise ValueError("unique actual hardware identity required")
        serials.add(serial)
        path=("build/p01-hpc/overlay/p01-hpc" if role=="hpc"
              else f"build/p01-network/{role}/zephyr/zephyr.bin")
        expected=gate["artifacts"][path]
        if role!="hpc":
            image=gate.get("embedded_image_equivalence",{}).get(role,{})
            if (image.get("flash_base")!="0x8000000" or
                image.get("normalized_image_sha256")!=expected or
                type(image.get("bin_bytes")) is not int or image["bin_bytes"]<=0):
                raise ValueError(f"{role}: no retained ELF/HEX/BIN equivalence")
        if not re.fullmatch(r"[0-9a-f]{64}",expected): raise ValueError("invalid retained digest")
        build=local(root,path); observed=local(root,r["readback"])
        if role!="hpc" and image["bin_bytes"]!=build.stat().st_size:
            raise ValueError(f"{role}: retained image size mismatch")
        if digest(build)!=expected or digest(observed)!=expected or observed.stat().st_size!=build.stat().st_size:
            raise ValueError(f"{role}: readback does not match retained image")
        # A lab operator must retain a real physical capture and the independent
        # instrument configuration. Byte matching alone is not functional correlation.
        capture=local(root,r["capture"]); instruments=local(root,r["instrument_record"])
        if digest(capture)!=r.get("capture_sha256") or digest(instruments)!=r.get("instrument_sha256"):
            raise ValueError("physical capture identity mismatch")
        if role!="hpc" and r.get("flash_base")!="0x08000000":
            raise ValueError("selected MCU readback base is not the documented candidate")
        results.append({"role":role,"serial":serial,"matched_sha256":expected,
                        "capture_sha256":digest(capture),"instrument_sha256":digest(instruments)})
    return {"schema":"zarc.p01-physical-correlation/1","commit":commit,
            "readback_consistency":"MATCHED","devices":results,
            "functional_correlation":"NOT VERIFIED","physical_acceptance":"BLOCKED",
            "product_acceptance":"NOT RUN",
            "blockers":["independent device/model admission and readback provenance",
                         "physical waveform, timing, power and scenario correlation",
                         "independent signed acceptance"]}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--virtual-report",type=Path,required=True)
    p.add_argument("--physical-manifest",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        result=correlate(a.root.resolve(),json.loads(a.virtual_report.read_text()),json.loads(a.physical_manifest.read_text()))
        code=2 # Readback matches do not establish functional or physical acceptance.
    except (OSError,ValueError,KeyError,TypeError) as e:
        result={"readback_consistency":"NOT ESTABLISHED","physical_acceptance":"BLOCKED","error":str(e)}
        code=1
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    return code
if __name__=="__main__": raise SystemExit(main())
