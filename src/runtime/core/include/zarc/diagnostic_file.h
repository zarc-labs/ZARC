/* SPDX-License-Identifier: Apache-2.0 */
#ifndef ZARC_DIAGNOSTIC_FILE_H
#define ZARC_DIAGNOSTIC_FILE_H
/* Host provider for glibc/BSD systems. Compile with _GNU_SOURCE or
 * _DEFAULT_SOURCE enabled: the advisory lock below is flock() from
 * <sys/file.h>, a BSD/glibc extension that is NOT declared under strict
 * POSIX.1-2008 (that standard specifies fcntl() struct flock locks, which
 * POSIX.1-2008 does declare). fcntl() locks are deliberately not used:
 * they attach to the (process, inode) pair instead of the open file
 * description, so applications/p01-hpc/test_diagnostic_file.c would stop
 * observing its own second open as a conflict on the same descriptor
 * table. Consumers define the feature macro before including this header.
 * One exclusive owner; caller closes after use. This is not MCU flash
 * qualification and assumes a local filesystem honoring fdatasync.
 */
#include "zarc/diagnostic_journal.h"
#include <errno.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

struct zarc_diag_file { int fd; uint32_t slots; bool read_only; };
static inline bool zarc_diag_file_transfer(struct zarc_diag_file *f,uint32_t index,
    uint8_t *read_data,const uint8_t *write_data)
{
    if (!f || f->fd<0 || index>=f->slots || (!read_data&&!write_data) || (write_data&&f->read_only)) return false;
    size_t done=0;
    while (done<ZARC_DIAG_SLOT_SIZE) {
        off_t offset=(off_t)index*ZARC_DIAG_SLOT_SIZE+(off_t)done;
        ssize_t n=read_data?pread(f->fd,read_data+done,ZARC_DIAG_SLOT_SIZE-done,offset):
            pwrite(f->fd,write_data+done,ZARC_DIAG_SLOT_SIZE-done,offset);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        done+=(size_t)n;
    }
    return true;
}
static inline bool zarc_diag_file_read(void *ctx,uint32_t index,uint8_t *data)
{
    return zarc_diag_file_transfer(ctx,index,data,NULL);
}
static inline bool zarc_diag_file_write(void *ctx,uint32_t index,const uint8_t *data)
{
    return zarc_diag_file_transfer(ctx,index,NULL,data);
}
static inline bool zarc_diag_file_sync(void *ctx)
{
    struct zarc_diag_file *f=ctx;
    if (!f || f->fd<0 || f->read_only) return false;
    int status;
    do { status=fdatasync(f->fd); } while (status<0&&errno==EINTR);
    return status==0;
}
/* Initialize the file descriptor to -1 before first open. Do not create,
 * truncate, follow symlinks, or silently repair existing media. */
static inline bool zarc_diag_file_open_mode(struct zarc_diag_file *f,const char *path,
    struct zarc_diag_backend *backend,bool read_only)
{
    if (!f || f->fd!=-1 || !path || !backend) return false;
    int fd=open(path,(read_only?O_RDONLY:O_RDWR)|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if (fd<0) return false;
    struct stat s;
    if (flock(fd,(read_only?LOCK_SH:LOCK_EX)|LOCK_NB)||fstat(fd,&s)||!S_ISREG(s.st_mode)||
        s.st_size<=0||s.st_size%(off_t)ZARC_DIAG_SLOT_SIZE||
        s.st_size>(off_t)ZARC_DIAG_SLOT_SIZE*ZARC_DIAG_MAX_SLOTS) {
        close(fd); return false;
    }
    f->read_only=read_only; f->fd=fd; f->slots=(uint32_t)(s.st_size/ZARC_DIAG_SLOT_SIZE);
    *backend=(struct zarc_diag_backend){f,zarc_diag_file_read,zarc_diag_file_write,
        zarc_diag_file_sync,f->slots};
    return true;
}
static inline bool zarc_diag_file_open(struct zarc_diag_file *f,const char *path,
    struct zarc_diag_backend *backend)
{
    return zarc_diag_file_open_mode(f,path,backend,false);
}
static inline bool zarc_diag_file_open_readonly(struct zarc_diag_file *f,const char *path,
    struct zarc_diag_backend *backend)
{
    return zarc_diag_file_open_mode(f,path,backend,true);
}
/* Close releases the owned descriptor. Report failure without retrying a
 * potentially already released descriptor; the owner retains the error. */
static inline bool zarc_diag_file_close_checked(struct zarc_diag_file *f)
{
    if (!f) return false;
    if (f->fd<0) return true;
    const int fd=f->fd;
    f->fd=-1; f->slots=0; f->read_only=false;
    return close(fd)==0;
}
static inline void zarc_diag_file_close(struct zarc_diag_file *f)
{
    (void)zarc_diag_file_close_checked(f);
}
#endif
