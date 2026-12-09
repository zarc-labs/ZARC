/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include "zarc/diagnostic_file.h"
#include <assert.h>
#include <stdlib.h>

int main(void)
{
    char path[]="/tmp/zarc-journal-XXXXXX";
    int fd=mkstemp(path);
    assert(fd>=0);
    uint8_t erased[ZARC_DIAG_SLOT_SIZE*2];
    memset(erased,0xff,sizeof erased);
    assert(write(fd,erased,sizeof erased)==(ssize_t)sizeof erased);
    assert(fsync(fd)==0 && close(fd)==0);
    struct zarc_diag_file file={.fd=-1}, other={.fd=-1};
    struct zarc_diag_backend backend, ignored;
    struct zarc_diag_journal journal={0};
    struct zarc_record record={.epoch=1,.tick=10,.service=1,.code=1,.value=0,
        .sequence=1,.kind=ZARC_RECORD_LOG}, out;
    assert(zarc_diag_file_open(&file,path,&backend));
    assert(!zarc_diag_file_open(&other,path,&ignored));
    assert(!zarc_diag_file_open(&file,path,&ignored));
    assert(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK);
    assert(zarc_diag_append(&journal,&record)==ZARC_DIAG_OK);
    zarc_diag_file_close(&file);
    assert(zarc_diag_file_open(&file,path,&backend));
    assert(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK && journal.next==1);
    assert(zarc_diag_read(&journal,0,&out)==ZARC_DIAG_OK && out.sequence==1);
    record.epoch=2; record.sequence=2; record.value=1;
    assert(zarc_diag_append(&journal,&record)==ZARC_DIAG_OK);
    assert(zarc_diag_append(&journal,&record)==ZARC_DIAG_FULL);
    zarc_diag_file_close(&file);
    assert(zarc_diag_file_open_readonly(&file,path,&backend));
    assert(zarc_diag_file_open_readonly(&other,path,&ignored));
    assert(!zarc_diag_file_open_readonly(&file,path,&ignored));
    assert(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK && journal.next==2);
    assert(zarc_diag_read(&journal,1,&out)==ZARC_DIAG_OK && out.sequence==2);
    assert(!backend.write(backend.context,0,erased));
    assert(!backend.sync(backend.context));
    zarc_diag_file_close(&file);
    zarc_diag_file_close(&other);
    fd=open(path,O_RDWR);
    assert(fd>=0 && pwrite(fd,"X",1,0)==1 && close(fd)==0);
    assert(zarc_diag_file_open(&file,path,&backend));
    assert(zarc_diag_open(&journal,&backend)==ZARC_DIAG_CORRUPT);
    zarc_diag_file_close(&file);
    assert(unlink(path)==0);
    assert(!zarc_diag_file_open(&file,path,&backend));
    return 0;
}
