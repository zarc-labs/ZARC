/* SPDX-License-Identifier: MIT */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>

static _Noreturn void finish(int ok)
{
    puts(ok ? "ZARC-LINUX PASS" : "ZARC-LINUX FAIL");
    fflush(stdout);
    sync();
    reboot(RB_POWER_OFF);
    _exit(ok ? 0 : 1);
}

static int exercise(int fd, unsigned char seed, unsigned char output)
{
    unsigned char data[512];
    if (pread(fd, data, sizeof data, 0) != sizeof data) return 0;
    for (size_t i = 0; i < sizeof data; ++i)
        if (data[i] != (unsigned char)(i ^ seed)) return 0;
    for (size_t i = 0; i < sizeof data; ++i) data[i] = (unsigned char)(i ^ output);
    if (pwrite(fd, data, sizeof data, 4096) != sizeof data || fsync(fd)) return 0;
    memset(data, 0, sizeof data);
    if (pread(fd, data, sizeof data, 4096) != sizeof data) return 0;
    for (size_t i = 0; i < sizeof data; ++i)
        if (data[i] != (unsigned char)(i ^ output)) return 0;
    return 1;
}

static int wait_open(const char *path, int flags)
{
    for (int i = 0; i < 100; ++i) {
        int fd = open(path, flags | O_CLOEXEC);
        if (fd >= 0) return fd;
        usleep(100000);
    }
    return -1;
}

static int link_matches(const char *path, const char *name, const char *segment)
{
    char link[512];
    ssize_t n = readlink(path, link, sizeof link - 1);
    if (n <= 0 || (size_t)n >= sizeof link - 1) return 0;
    link[n] = '\0';
    const char *last = strrchr(link, '/');
    return (!name || (last && !strcmp(last + 1, name))) &&
           (!segment || strstr(link, segment));
}

int main(void)
{
    if (getpid() != 1) return 2; /* Only execute as the disposable guest init. */
    if (mount("sysfs", "/sys", "sysfs", 0, NULL) ||
        mount("devtmpfs", "/dev", "devtmpfs", 0, NULL)) finish(0);
    int fd = wait_open("/dev/vda", O_RDWR);
    if (fd < 0 || !link_matches("/sys/class/block/vda/device/driver", "virtio_blk", NULL) ||
        !link_matches("/sys/class/block/vda", NULL, "/pci")) finish(0);
    if (!exercise(fd, 0x5a, 0xa5) || close(fd)) finish(0);
    puts("ZARC-LINUX PCI VIRTIO-BLK");
    fd = wait_open("/dev/sda", O_RDWR);
    if (fd < 0 || !link_matches("/sys/class/block/sda/device/driver", "sd", NULL) ||
        !link_matches("/sys/class/block/sda", NULL, "/usb")) finish(0);
    if (!exercise(fd, 0x33, 0xcc) || close(fd)) finish(0);
    puts("ZARC-LINUX USB MASS-STORAGE");
    fd = wait_open("/dev/dri/card0", O_RDWR);
    if (fd < 0 || !link_matches("/sys/class/drm/card0/device/driver", "virtio_gpu", NULL) || close(fd)) finish(0);
    puts("ZARC-LINUX DRM VIRTIO-GPU");
    finish(1);
}
