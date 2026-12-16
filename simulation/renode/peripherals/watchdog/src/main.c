/* SPDX-License-Identifier: Apache-2.0 */
#include <zephyr/kernel.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/sys/printk.h>

#include <zephyr/sys/atomic.h>

static struct k_thread progress_thread;
K_THREAD_STACK_DEFINE(progress_stack,1024);
K_SEM_DEFINE(progress_ready,0,1);
K_SEM_DEFINE(progress_ack,0,1);
static atomic_t progress_count;

static void progress_task(void *a,void *b,void *c)
{
    ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
    for (int i=0;i<5;++i) {
        k_msleep(50);
        /* Benign fixture logical progress; no physical operation or
         * application qualification. Never publish progress on failure. */
        if (!atomic_cas(&progress_count,i,i+1)) return;
        k_sem_give(&progress_ready);
        if (k_sem_take(&progress_ack,K_MSEC(500))) return;
    }
}

int main(void)
{
    const struct device *dev = DEVICE_DT_GET(DT_ALIAS(watchdog0));
    const struct wdt_timeout_cfg config = {
        .window = {.min = 0, .max = 1000},
        .callback = NULL,
        .flags = WDT_FLAG_RESET_SOC,
    };
    printk("ZARC-WDT BOOT\n");
    if (!device_is_ready(dev)) { printk("ZARC-WDT FAIL device\n"); return 1; }
    int channel = wdt_install_timeout(dev, &config);
    if (channel < 0) { printk("ZARC-WDT FAIL install %d\n", channel); return 1; }
    int err = wdt_setup(dev, 0);
    if (err) { printk("ZARC-WDT FAIL setup %d\n", err); return 1; }
    /* This main thread is the independent watchdog owner. Every feed
     * consumes fresh progress from the designated benign native task.
     * A failed or missing observation withholds the feed. */
    k_thread_create(&progress_thread,progress_stack,K_THREAD_STACK_SIZEOF(progress_stack),
                    progress_task,NULL,NULL,NULL,K_PRIO_PREEMPT(1),0,K_NO_WAIT);
    uint64_t previous_tick=(uint64_t)k_uptime_ticks();
    for (int i = 0; i < 5; i++) {
        if (k_sem_take(&progress_ready,K_MSEC(250)) ||
            atomic_get(&progress_count)!=i+1) {
            printk("ZARC-WDT FAIL progress\n"); return 1;
        }
        const uint64_t now=(uint64_t)k_uptime_ticks();
        if (now<previous_tick || now-previous_tick>k_ms_to_ticks_ceil32(250)) {
            printk("ZARC-WDT FAIL deadline\n"); return 1;
        }
        err = wdt_feed(dev, channel);
        if (err) { printk("ZARC-WDT FAIL feed %d\n", err); return 1; }
        previous_tick=now;
        printk("ZARC-WDT FED %d\n", i);
        k_sem_give(&progress_ack);
    }
    if (k_thread_join(&progress_thread,K_MSEC(500))) {
        printk("ZARC-WDT FAIL worker\n"); return 1;
    }
    printk("ZARC-WDT STARVING\n");
    for (;;) { k_msleep(100); }
}
