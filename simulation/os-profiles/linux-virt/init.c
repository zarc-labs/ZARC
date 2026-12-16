/* SPDX-License-Identifier: Apache-2.0 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <unistd.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>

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
    if (pread(fd, data, sizeof data, 0) != (ssize_t)sizeof data) return 0;
    for (size_t i = 0; i < sizeof data; ++i)
        if (data[i] != (unsigned char)(i ^ seed)) return 0;
    for (size_t i = 0; i < sizeof data; ++i) data[i] = (unsigned char)(i ^ output);
    if (pwrite(fd, data, sizeof data, 4096) != (ssize_t)sizeof data || fsync(fd)) return 0;
    memset(data, 0, sizeof data);
    if (pread(fd, data, sizeof data, 4096) != (ssize_t)sizeof data) return 0;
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

struct cpu_probe {
    int cpu, observed;
    uint32_t result;
};

static void *cpu_worker(void *arg)
{
    struct cpu_probe *probe=arg;
    cpu_set_t mask;
    CPU_ZERO(&mask);
    CPU_SET((size_t)probe->cpu,&mask);
    if (pthread_setaffinity_np(pthread_self(),sizeof mask,&mask)!=0) return NULL;
    if (sched_getcpu()!=probe->cpu) return NULL;
    /* Exercise the scheduled worker, not a compile-time constant sum.
     * This is still an affinity probe, not a measured throughput claim. */
    volatile uint32_t result=0;
    for (uint32_t i=0;i<4096u;++i) result+=i;
    if (sched_getcpu()!=probe->cpu) return NULL;
    probe->result=result;
    probe->observed=1;
    return NULL;
}

static int exercise_smp(void)
{
    cpu_set_t allowed;
    if (sched_getaffinity(0,sizeof allowed,&allowed)!=0) return 0;
    int ids[2]={-1,-1};
    size_t count=0;
    for (int i=0;i<CPU_SETSIZE && count<2u;++i) {
        if (CPU_ISSET((size_t)i,&allowed)) ids[count++]=i;
    }
    if (count!=2u) return 0;
    struct cpu_probe probes[2]={{.cpu=ids[0]},{.cpu=ids[1]}};
    pthread_t workers[2];
    if (pthread_create(&workers[0],NULL,cpu_worker,&probes[0])!=0) return 0;
    if (pthread_create(&workers[1],NULL,cpu_worker,&probes[1])!=0) {
        (void)pthread_join(workers[0],NULL);
        return 0;
    }
    const int first=pthread_join(workers[0],NULL);
    const int second=pthread_join(workers[1],NULL);
    if (first || second || !probes[0].observed || !probes[1].observed ||
        probes[0].result!=8386560u || probes[1].result!=8386560u) return 0;
    return 1;
}

int main(void)
{
    if (getpid() != 1) return 2; /* Only execute as the disposable guest init. */
    if (mount("sysfs", "/sys", "sysfs", 0, NULL) ||
        mount("devtmpfs", "/dev", "devtmpfs", 0, NULL)) finish(0);
    if (!exercise_smp()) finish(0);
    puts("ZARC-LINUX SMP TWO CPU AFFINITY");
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
