# SPDX-License-Identifier: MIT
"""Compile selected runnable allocations into native declarations and retain build identities."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from engineering.platform.runnable_allocations import validate_runnables
from engineering.local_exchange.serialization import sha256_object, write_json

def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def compile_source(source):
    with source.open("rb") as stream:
        raw = stream.read(1024*1024+1)
    if not raw or len(raw)>1024*1024:
        raise ValueError("invalid allocation source size")

    def unique(pairs):
        result = {}
        for key,value in pairs:
            if key in result:
                raise ValueError("duplicate allocation source field")
            result[key] = value
        return result

    data=json.loads(raw,object_pairs_hook=unique)
    if type(data) is not dict or set(data)!={"schema","priority_min","priority_max","contexts"} or data["schema"]!="zarc.runnable-allocation-source/1":
        raise ValueError("invalid allocation source")
    source_hash=hashlib.sha256(raw).hexdigest()
    # Reuse the existing allocation validator. At generation time the source
    # digest identifies this validation input, not a future executable.
    manifest=dict(data,schema="zarc.runnable-allocations/1",build_sha256=source_hash)
    validate_runnables(manifest,expected_build_sha256=source_hash)
    out=["/* SPDX-License-Identifier: MIT */",
         "/* Generated from validated allocation source; do not edit. */",
         "#ifndef ZARC_RUNNABLE_ALLOCATIONS_H","#define ZARC_RUNNABLE_ALLOCATIONS_H",
         f'#define ZARC_ALLOC_SOURCE_SHA256 "{source_hash}"',
         f'#define ZARC_ALLOC_COUNT {len(data["contexts"])}',
         f'#define ZARC_ALLOC_PRIORITY_MIN ({data["priority_min"]})',
         f'#define ZARC_ALLOC_PRIORITY_MAX ({data["priority_max"]})']
    for i,row in enumerate(data["contexts"]):
        prefix=f"ZARC_ALLOC_{i}_"
        out.append(f'#define {prefix}ID "{row["id"]}"')
        quantities={k:row[k] for k in ("priority","period_ns","deadline_ns","blocking_ns")}
        quantities.update(row["limits"])
        for name,value in quantities.items():
            token=name.upper()
            present=type(value) is int
            number=value if present else 0
            literal=f"({number})" if name=="priority" else f"{number}ULL"
            out.extend((f"#define {prefix}HAS_{token} {int(present)}",
                        f"#define {prefix}{token} {literal}"))
    out.extend(("#endif",""))
    return data, source_hash, "\n".join(out)

def retain_results(source, results):
    data, source_hash, header = compile_source(source)
    matches=[p for p in results.rglob("zarc_runnable_allocations.h")
             if p.parent.name=="generated" and
             p.parent.parent.name=="zarc.runtime.rt_002.generated_allocations"]
    if len(matches)!=1:
        raise ValueError("expected exactly one native allocation build")
    generated=matches[0]
    if generated.read_text(encoding="utf-8")!=header:
        raise ValueError("generated declarations differ from selected source")
    build=generated.parent.parent
    elf=build/"zephyr/zephyr.exe"
    config=build/"zephyr/.config"
    if not elf.is_file() or elf.stat().st_size==0 or not config.is_file():
        raise ValueError("native executable or configuration absent")
    with elf.open("rb") as stream:
        if stream.read(4)!=b"\x7fELF":
            raise ValueError("native executable is not ELF")
    cfg=dict(line.split("=",1) for line in config.read_text().splitlines()
             if line.startswith("CONFIG_") and "=" in line)
    if (-int(cfg["CONFIG_NUM_COOP_PRIORITIES"])!=data["priority_min"] or
            int(cfg["CONFIG_NUM_PREEMPT_PRIORITIES"])-1!=data["priority_max"]):
        raise ValueError("native priority configuration differs from allocation")
    build_hash=sha(elf)
    manifest=dict(data,schema="zarc.runnable-allocations/1",build_sha256=build_hash)
    report=validate_runnables(manifest,expected_build_sha256=build_hash)
    record={"schema":"zarc.native-runnable-build-binding/1",
            "source_sha256":source_hash,"header_sha256":sha(generated),
            "executable_sha256":build_hash,"config_sha256":sha(config),
            "allocation_validation":report["validation"],
            "manifest_sha256":sha256_object(manifest),
            "approval_authenticity":"NOT ASSESSED","acceptance":"NOT RUN"}
    # Retain the full validated manifest for subsequent context reconciliation.
    write_json(results/"runnable-allocation-manifest.json",manifest)
    write_json(results/"runnable-allocation-binding.json",record)
    return record

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--header",type=Path)
    mode.add_argument("--results",type=Path)
    args=parser.parse_args()
    if args.header:
        _,_,header=compile_source(args.source)
        args.header.parent.mkdir(parents=True,exist_ok=True)
        args.header.write_text(header,encoding="utf-8")
    else:
        retain_results(args.source,args.results)
    return 0

if __name__=="__main__":
    raise SystemExit(main())
