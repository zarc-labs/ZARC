# SPDX-License-Identifier: Apache-2.0
"""Offline review of selected native numeric functions against pinned OAIF vectors.

``OAIF_COMMIT`` below is a historical attestation of the OAIF revision this
review measured, not the current authority. It is deliberately not repointed to
a newer candidate, because that would falsify what this review measured. The
single authority record a future re-pin lands on, and the register of every
such site, is ``engineering.tooling.verification.oaif_revision_authority``.
"""
import argparse
import itertools
import json
import math
from pathlib import Path
import random
import struct
import subprocess
from tempfile import TemporaryDirectory
from engineering.local_exchange.serialization import git_blob_sha1

OAIF_COMMIT = "0741c52b534628dc2db5bd291031c0db177e5a1f"
ZARC_BASE = "3cad0ff986021a4b5589db3f9db37ba283847c04"
HEADERS = {
    "numeric.h": "4b7f02a72ae8ceb1dba344d1ab15bb6d15f2b05a",
    "core.h": "b248e50dd4d07c3bb3611d62ef2af9543e98682e",
}
FIXTURES = {
    "draft-numeric-v1.json": "1493653859346bf128245f5c1f962d4698a4195f",
    "draft-binary32-v1.json": "f3d4b030bf4c2211f7322f6cad7f9c7fb2d4dbcf",
}
LOW, HIGH = -(2**31), 2**31 - 1
SENTINEL = 123456789
PROBE = r'''
#include "zarc/numeric.h"
#include <inttypes.h>
#include <stdio.h>
int main(void) {
    unsigned op;
    int64_t a,b,d;
    while (scanf("%u %" SCNd64 " %" SCNd64 " %" SCNd64, &op,&a,&b,&d)==4) {
        int32_t out=INT32_C(123456789);
        enum zarc_result result=ZARC_INVALID;
        if(op==0 && a>=INT32_MIN && a<=INT32_MAX && b>=INT32_MIN && b<=INT32_MAX && d>=INT32_MIN && d<=INT32_MAX)
            result=zarc_scale_i32((int32_t)a,(int32_t)b,(int32_t)d,&out);
        else if(op==1 && a>=INT32_MIN && a<=INT32_MAX && b>=INT32_MIN && b<=INT32_MAX)
            result=zarc_q16_multiply((int32_t)a,(int32_t)b,&out);
        else if(op==2 && a>=0 && a<=UINT32_MAX)
            result=zarc_binary32_to_i32((uint32_t)a,&out);
        const char *status=result==ZARC_OK?"OK":result==ZARC_FULL?"OVERFLOW":result==ZARC_INVALID?"INVALID":"UNEXPECTED";
        printf("%s %" PRId32 "\n",status,out);
    }
    if (zarc_scale_i32(1,1,1,NULL)!=ZARC_INVALID || zarc_q16_multiply(1,1,NULL)!=ZARC_INVALID || zarc_binary32_to_i32(0,NULL)!=ZARC_INVALID) return 2;
    return ferror(stdin)?1:0;
}
'''


def verify_blob(path, expected):
    data = path.read_bytes()
    actual = git_blob_sha1(data)
    if actual != expected:
        raise ValueError(f"review blob mismatch: {path}")
    return data


def oracle(op, a, b, d):
    if op in (0, 1):
        if not (LOW <= a <= HIGH and LOW <= b <= HIGH and LOW <= d <= HIGH) or d <= 0:
            return "INVALID", SENTINEL
        n = a * b
    else:
        if not 0 <= a < 2**32:
            return "INVALID", SENTINEL
        value = struct.unpack(">f", a.to_bytes(4, "big"))[0]
        if not math.isfinite(value):
            return "INVALID", SENTINEL
        n, d = value.as_integer_ratio()
    q, remainder = divmod(abs(n), d)
    q += 2 * remainder >= d
    q = -q if n < 0 else q
    return ("OK", q) if LOW <= q <= HIGH else ("OVERFLOW", SENTINEL)


def golden_rows(oaif):
    rows = []
    for name, blob in FIXTURES.items():
        fixture = json.loads(verify_blob(oaif / "test-vectors" / name, blob))
        if fixture["status"] != "REVIEW_ONLY" or fixture["revision"] != "1.0.0":
            raise ValueError("unexpected review fixture identity")
        for v in fixture["vectors"]:
            if name == "draft-binary32-v1.json":
                row = (2, v["bits"], 0, 1)
            elif v["operation"] == "scale":
                row = (0, *v["args"])
            elif v["operation"] == "q16":
                row = (1, *v["args"], 65536)
            else:
                raise ValueError("unexpected numeric operation")
            expected = (v["status"], v["value"] if v["status"] == "OK" else SENTINEL)
            if oracle(*row) != expected:
                raise ValueError(f"review oracle mismatch: {name}:{v['id']}")
            rows.append(row)
    if len(rows) != 45:
        raise ValueError("unexpected golden vector count")
    return rows


def generated_rows():
    edge = [LOW, LOW+1, -65536, -1, 0, 1, 32768, 65536, HIGH-1, HIGH]
    rows = [(0,a,b,d) for a,b,d in itertools.product(edge,edge,[-1,0,1,2,3,65536,HIGH])]
    rows += [(1,a,b,65536) for a,b in itertools.product(edge,repeat=2)]
    rows += [(2,(s<<31)|(e<<23)|f,0,1) for s,e,f in itertools.product(
        range(2), range(256), [0,1,0x3fffff,0x400000,0x7ffffe,0x7fffff])]
    rng = random.Random(20261215)
    for _ in range(4096):
        a,b,d = (rng.randint(LOW,HIGH) for _ in range(3))
        rows += [(0,a,b,d),(1,a,b,65536),(2,rng.getrandbits(32),0,1)]
    return rows


def run(zarc, oaif, cc, cxx):
    include = zarc / "src/runtime/core/include"
    for name, blob in HEADERS.items():
        verify_blob(include / "zarc" / name, blob)
    golden = golden_rows(oaif)
    rows = golden + generated_rows()
    expected = [oracle(*r) for r in rows]
    payload = "".join(" ".join(map(str, r)) + "\n" for r in rows)
    compilers = []
    with TemporaryDirectory(prefix="zarc-oaif-numeric-") as directory:
        work = Path(directory)
        probe = work / "probe.c"
        probe.write_text(PROBE, encoding="utf-8")
        for index, (compiler, standard, lang) in enumerate(((cc,"c11","c"),(cxx,"c++17","c++"))):
            output = work / f"probe-{index}"
            subprocess.run([compiler,"-x",lang,"-std="+standard,"-O2","-Wall","-Wextra",
                            "-Wpedantic","-Werror","-fsanitize=undefined",
                            "-fno-sanitize-recover=all","-I"+str(include),str(probe),
                            "-o",str(output)], check=True, timeout=60)
            result = subprocess.run([str(output)],input=payload,text=True,capture_output=True,
                                    check=True,timeout=60)
            actual = [(s,int(v)) for s,v in map(str.split,result.stdout.splitlines())]
            if result.stderr or len(actual) != len(expected):
                raise ValueError("unexpected probe output")
            for i, (a,e) in enumerate(zip(actual,expected)):
                if a != e:
                    raise ValueError(f"{standard} vector {i}: {rows[i]}: {a} != {e}")
            version = subprocess.check_output([compiler,"--version"],text=True,timeout=10).splitlines()[0]
            compilers.append({"compiler":version,"standard":standard,"cases":len(rows),
                              "null_destination_refusals":3,"undefined_behavior_sanitizer":"PASS"})
    return {"scope":"HOST_REVIEW_ONLY","oaif_reference":OAIF_COMMIT,"zarc_reference":ZARC_BASE,
            "header_blobs":HEADERS,"fixture_blobs":FIXTURES,
            "golden_vectors":len(golden),"native_golden_vectors":42,"adapter_range_refusals":3,
            "generated_vectors":len(rows)-len(golden),"compilers":compilers,
            "status":"PASS","acceptance":"NOT RUN","normative_admission":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zarc-root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--oaif-root", type=Path, required=True)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    print(json.dumps(run(args.zarc_root.resolve(),args.oaif_root.resolve(),args.cc,args.cxx),indent=2))


if __name__ == "__main__":
    main()
