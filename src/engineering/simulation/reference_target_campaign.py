"""Build bounded reference-vector firmware for ARM and RISC-V; not emulator evidence."""
# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from .reference_topology import fingerprint
from .reference_vehicle_demo import build_demo, run_demo
from engineering.output_policy import checkout_root

SOURCE = checkout_root(__file__) / "simulation/vehicle/reference_target_vectors.c"
ROLES = ("sensor", "brake", "steering", "adas", "vcu", "motor", "bms", "charger", "thermal",
         "zone_fl", "body", "zone_fr", "zone_rr", "zone_rl", "gateway", "diagnostic", "central",
         "infotainment", "cluster", "telematics", "observer")
STATE = {"motor": ("speed",), "bms": ("soc",)}
ARM_START = '''.syntax unified
.thumb
.section .vectors,"a",%progbits
.word __stack_top
.word _start
.text
.global _start
.thumb_func
_start:
 bl target_main
1: b 1b
'''
RV_START = '''.section .text.start,"ax",@progbits
.global _start
_start:
 la sp, __stack_top
 call target_main
1: j 1b
'''


def vector_header():
    _, _, campaign, _, models = build_demo()
    reference = run_demo()
    frames = reference["record"]["graph_run"]["record"]["frames"]
    components = campaign["graph"]["components"]
    prior = {role: models[role].initial for role in ROLES}
    rows = []
    for frame in frames:
        for number, role in enumerate(ROLES):
            c = components[role]
            args = [prior[role][k] for k in STATE.get(role, ())] + [frame["inputs"][role][k] for k in c["inputs"]]
            expected = [frame["outputs"][role][k] for k in c["outputs"]]
            if len(args) > 7 or len(expected) > 7 or any(type(v) is not int or abs(v) > 1000000 for v in args+expected):
                raise ValueError("unsupported fixture vector")
            rows.append("{" + str(number) + "," + str(len(expected)) + ",{" + ",".join(map(str,args)) + "},{" + ",".join(map(str,expected)) + "}},\n")
        prior = frame["outputs"]
    header = ("struct vector { unsigned role; int count; int input[7]; int expected[7]; };\n"
              "static const struct vector vectors[] = {\n" + "".join(rows) + "};\n"
              "#define ZARC_VECTOR_COUNT (sizeof(vectors)/sizeof(vectors[0]))\n")
    return header.encode(), len(rows), reference["record_sha256"]


def elf_identity(raw, machine):
    if len(raw)<52 or raw[:7]!=b"\x7fELF\x01\x01\x01":
        raise ValueError("expected 32-bit little-endian ELF")
    kind, actual, version, entry = struct.unpack_from("<HHII",raw,16)
    if kind!=2 or actual!=machine or version!=1 or not entry:
        raise ValueError("target ELF identity mismatch")
    return {"elf_machine":actual,"entry":entry,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def build_targets(output, *, qemu=False):
    """Produce inspectable ELF images and execute a host vector oracle, fail closed."""
    output=Path(output).resolve()
    if type(qemu) is not bool:
        raise ValueError("qemu build selection must be boolean")
    if output.exists():
        raise ValueError("output must be new")
    clang=shutil.which("clang")
    cc=shutil.which("cc")
    if not clang or not cc or not shutil.which("ld.lld"):
        raise RuntimeError("clang, ld.lld and host C compiler required")
    clang,cc=Path(clang).resolve(),Path(cc).resolve()
    output.mkdir(parents=True)
    header,count,reference=vector_header()
    source=SOURCE.read_bytes()
    if count!=504:
        raise ValueError("unexpected reference vector count")
    compiler_hash=sha256(clang.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="zarc-target-") as temp:
        root=Path(temp)
        (root/"reference_vectors.h").write_bytes(header)
        (root/"vectors.c").write_bytes(source)
        common=["-std=c11","-O2","-Wall","-Wextra","-Werror"]
        subprocess.run([str(cc),*common,"-DZARC_HOST",str(root/"vectors.c"),"-o",str(root/"host")],check=True,timeout=30)
        subprocess.run([str(root/"host")],check=True,timeout=10)
        result={}
        targets=(("arm-m3",["--target=arm-none-eabi","-mcpu=cortex-m3","-mthumb"],ARM_START,40,0,0x20000000),
                 ("arm-m4",["--target=arm-none-eabi","-mcpu=cortex-m4","-mthumb"],ARM_START,40,0,0x20000000),
                 ("riscv32",["--target=riscv32-none-elf","-march=rv32im","-mabi=ilp32","-msmall-data-limit=0"],RV_START,243,0x80000000,0x80010000))
        for name,flags,start,machine,text_addr,ram_addr in targets:
            (root/"start.S").write_text(start)
            (root/"target.ld").write_text(f'''ENTRY(_start)
SECTIONS {{
 . = {text_addr}; .vectors : {{ KEEP(*(.vectors)) }}
 .text : {{ *(.text.start) *(.text*) *(.rodata*) }}
 . = {ram_addr}; .data : {{ *(.data*) }}
 .bss : {{ *(.bss*) *(COMMON) }}
 __stack_top = {ram_addr+0x10000};
 /DISCARD/ : {{ *(.ARM.exidx*) *(.comment*) }}
}}\n''')
            target=output/(name+".elf")
            subprocess.run([str(clang),*flags,*common,*( ["-DZARC_QEMU"] if qemu else [] ),"-ffreestanding","-fno-builtin","-nostdlib","-fuse-ld=lld",
                            "-Wl,-T,"+str(root/"target.ld"),str(root/"start.S"),str(root/"vectors.c"),"-o",str(target)],check=True,timeout=30)
            result[name]=elf_identity(target.read_bytes(),machine)
    if sha256(clang.read_bytes()).hexdigest()!=compiler_hash:
        raise ValueError("compiler changed during build")
    record={"schema":"zarc.reference-target-build/1","source_sha256":sha256(source).hexdigest(),
            "vector_sha256":sha256(header).hexdigest(),"reference_sha256":reference,"vector_count":count,
            "compiler_sha256":compiler_hash,"compiler_version":subprocess.check_output([str(clang),"--version"],timeout=10).decode().splitlines()[0],
            "host_vector_execution":"PASS","qemu_semihosting":qemu,"targets":result,"target_execution":"NOT RUN",
            "physical_correlation":"NOT RUN","acceptance":"NOT RUN","conformance":"C0"}
    return {"record":record,"record_sha256":fingerprint(record)}


if __name__=="__main__":
    import argparse
    import json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    print(json.dumps(build_targets(args.output),indent=2,sort_keys=True))
