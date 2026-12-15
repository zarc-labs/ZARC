/* SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE
#include "zarc/diagnostic_file.h"
#include "../../tests/test_check.h"
#include <stdlib.h>
#include <stdio.h>

int main(void)
{
    /* This fixture exercises the POSIX descriptor/locking backend only.
     * Honor the runner's temporary directory; no Windows/target claim. */
    const char *directory=getenv("TMPDIR");
    if (!directory || !*directory) directory="/tmp";
    char path[4096];
    const int length=snprintf(path,sizeof path,"%s/zarc-journal-XXXXXX",directory);
    ZARC_TEST_CHECK(length>0 && (size_t)length<sizeof path);
    int fd=mkstemp(path);
    ZARC_TEST_CHECK(fd>=0);
    uint8_t erased[ZARC_DIAG_SLOT_SIZE*2];
    memset(erased,0xff,sizeof erased);
    ZARC_TEST_CHECK(write(fd,erased,sizeof erased)==(ssize_t)sizeof erased);
    ZARC_TEST_CHECK(fsync(fd)==0 && close(fd)==0);
    struct zarc_diag_file file={.fd=-1}, other={.fd=-1};
    struct zarc_diag_backend backend, ignored;
    struct zarc_diag_journal journal={0};
    struct zarc_record record={.epoch=1,.tick=10,.service=1,.code=1,.value=0,
        .sequence=1,.kind=ZARC_RECORD_LOG}, out;
    ZARC_TEST_CHECK(zarc_diag_file_open(&file,path,&backend));
    ZARC_TEST_CHECK(!zarc_diag_file_open(&other,path,&ignored));
    ZARC_TEST_CHECK(!zarc_diag_file_open(&file,path,&ignored));
    ZARC_TEST_CHECK(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_append(&journal,&record)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&file));
    ZARC_TEST_CHECK(zarc_diag_file_open(&file,path,&backend));
    ZARC_TEST_CHECK(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK && journal.next==1);
    ZARC_TEST_CHECK(zarc_diag_read(&journal,0,&out)==ZARC_DIAG_OK && out.sequence==1);
    record.epoch=2; record.sequence=2; record.value=1;
    ZARC_TEST_CHECK(zarc_diag_append(&journal,&record)==ZARC_DIAG_OK);
    ZARC_TEST_CHECK(zarc_diag_append(&journal,&record)==ZARC_DIAG_FULL);
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&file));
    ZARC_TEST_CHECK(zarc_diag_file_open_readonly(&file,path,&backend));
    ZARC_TEST_CHECK(zarc_diag_file_open_readonly(&other,path,&ignored));
    ZARC_TEST_CHECK(!zarc_diag_file_open_readonly(&file,path,&ignored));
    ZARC_TEST_CHECK(zarc_diag_open(&journal,&backend)==ZARC_DIAG_OK && journal.next==2);
    ZARC_TEST_CHECK(zarc_diag_read(&journal,1,&out)==ZARC_DIAG_OK && out.sequence==2);
    ZARC_TEST_CHECK(!backend.write(backend.context,0,erased));
    ZARC_TEST_CHECK(!backend.sync(backend.context));
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&file));
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&other));
    fd=open(path,O_RDWR);
    ZARC_TEST_CHECK(fd>=0 && pwrite(fd,"X",1,0)==1 && close(fd)==0);
    ZARC_TEST_CHECK(zarc_diag_file_open(&file,path,&backend));
    ZARC_TEST_CHECK(zarc_diag_open(&journal,&backend)==ZARC_DIAG_CORRUPT);
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&file));
    ZARC_TEST_CHECK(zarc_diag_file_close_checked(&file));
    ZARC_TEST_CHECK(!zarc_diag_file_close_checked(NULL));
    ZARC_TEST_CHECK(unlink(path)==0);
    ZARC_TEST_CHECK(!zarc_diag_file_open(&file,path,&backend));
    return 0;
}
