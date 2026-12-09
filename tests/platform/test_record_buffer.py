# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


def host_compiler():
    """Select a host C compiler without assuming a POSIX `cc`.

    ZARC_HOST_CC selects one explicitly; otherwise the common GCC/Clang names are
    tried and then MSVC. No compiler means no native evidence, which the test
    reports as a skip rather than a pass.
    """
    requested = os.environ.get("ZARC_HOST_CC")
    for candidate in ([requested] if requested else ["cc", "gcc", "clang"]):
        if candidate and shutil.which(candidate):
            return candidate
    return "cl" if shutil.which("cl") else None


class RecordBufferTests(unittest.TestCase):
    def test_native_static_partitions_and_accounting(self):
        compiler = host_compiler()
        if compiler is None:
            self.skipTest("no host C compiler available; set ZARC_HOST_CC to select one")
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / 'fixture.c'
            exe = Path(tmp) / 'fixture'
            src.write_text(r'''
#include "zarc/record_buffer.h"
#include "zarc/native_records.h"
#include <assert.h>
int main(void) {
    struct zarc_record_buffer b;
    const struct zarc_record_buffer_policy p[4]={{2,1,100},{2,1,10},{2,1,10},{2,2,10}}; /* by class code */
    uint8_t d=42;
    assert(zarc_record_init(&b,p));
    for(uint64_t t=1;t<=6;t++) {
        enum zarc_record_status expected=t<=2?ZARC_RECORD_OK:ZARC_RECORD_FULL;
        assert(zarc_record_offer(&b,ZARC_RECORD_TELEMETRY,&d,1,t)==expected);
    }
    assert(zarc_record_offer(&b,ZARC_RECORD_FAULT,&d,1,6)==ZARC_RECORD_OK);
    assert(zarc_record_offer(&b,ZARC_RECORD_TRACE,&d,1,6)==ZARC_RECORD_OK);
    assert(zarc_record_offer(&b,ZARC_RECORD_TRACE,&d,1,7)==ZARC_RECORD_SAMPLED);
    assert(zarc_record_offer(&b,ZARC_RECORD_LOG,&d,1,7)==ZARC_RECORD_OK);
    struct zarc_record_item out;
    enum zarc_record_class type;
    assert(zarc_record_take(&b,&out,&type,7)==ZARC_RECORD_OK);
    assert(type==ZARC_RECORD_FAULT && out.data[0]==42);
    assert(zarc_record_advance(&b,17));
    assert(zarc_record_take(&b,&out,&type,17)==ZARC_RECORD_EMPTY);
    assert(b.lane[ZARC_RECORD_TELEMETRY].full==4);
    assert(b.lane[ZARC_RECORD_TRACE].sampled==1);
    assert(b.lane[ZARC_RECORD_TELEMETRY].peak==2);
    for(unsigned i=0;i<4;i++) {
        const struct zarc_record_buffer_lane *l=&b.lane[i];
        assert(l->offered==l->accepted+l->full+l->sampled);
        assert(l->accepted==l->taken+l->expired+l->count);
    }
    /* Both record interfaces share the wire-visible class codes and coexist in
     * this translation unit; the static buffer keeps its own policy types. */
    struct zarc_records native={0};
    const struct zarc_record_policy np[4]={{1,1,false},{1,1,false},{1,1,false},{1,1,false}};
    assert(zarc_records_init(&native,np,4)==ZARC_OK);
    assert(zarc_records_offer(&native,ZARC_RECORD_TRACE,1,1,2,3,4)==ZARC_OK);
    struct zarc_record record;
    assert(zarc_records_take(&native,&record)==ZARC_OK);
    assert(record.kind==ZARC_RECORD_TRACE && record.value==4 && record.sequence==1);
    assert(zarc_record_offer(&b,ZARC_RECORD_FAULT,&d,1,16)==ZARC_RECORD_INVALID);
    assert(zarc_record_offer(&b,ZARC_RECORD_FAULT,&d,33,17)==ZARC_RECORD_INVALID);
    assert(zarc_record_offer(&b,ZARC_RECORD_FAULT,&d,1,17)==ZARC_RECORD_OK);
    assert(zarc_record_take(&b,&out,&type,17)==ZARC_RECORD_OK);
    assert(type==ZARC_RECORD_FAULT);
    return 0;
}
''', encoding='utf-8')
            include = str(root / 'src/runtime/core/include')
            msvc = compiler.lower().endswith(('cl', 'cl.exe'))
            binary = exe.with_suffix('.exe') if msvc else exe
            if msvc:
                command = [compiler, '/nologo', '/std:c11', '/W4', '/WX', f'/I{include}',
                           str(src), f'/Fe{binary}']
            else:
                command = [compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                           '-I', include, str(src), '-o', str(binary)]
            subprocess.run(command, check=True, timeout=30)
            subprocess.run([str(binary)], check=True, timeout=5)
