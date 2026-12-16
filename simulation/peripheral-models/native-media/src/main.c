/* SPDX-License-Identifier: Apache-2.0 */
#include <stdint.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/display.h>
#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/video/video.h>
#include <zephyr/ztest.h>

#define BLOCK 128
#define W 64
#define H 64

K_MEM_SLAB_DEFINE(tx_slab, BLOCK, 4, 4);
K_MEM_SLAB_DEFINE(rx_slab, BLOCK, 4, 4);
static uint8_t display_pixels[W * H * 4] __aligned(4);
static uint8_t read_pixels[W * H * 4] __aligned(4);

ZTEST(media, test_audio)
{
    const struct device *tx = DEVICE_DT_GET(DT_ALIAS(i2s_tx0));
    const struct device *rx = DEVICE_DT_GET(DT_ALIAS(i2s_rxtx0));
    struct i2s_config cfg = {
        .word_size = 16,
#ifdef ZARC_TDM
        .channels = 4,
        .format = I2S_FMT_DATA_FORMAT_PCM_SHORT,
#else
        .channels = 2,
        .format = I2S_FMT_DATA_FORMAT_I2S,
#endif
        .options = 0,
        .frame_clk_freq = 48000,
        .mem_slab = &tx_slab,
        .block_size = BLOCK,
        .timeout = 100,
    };
    zassert_true(device_is_ready(tx) && device_is_ready(rx));
    struct i2s_config invalid = cfg;
    invalid.channels = 0;
    zassert_true(i2s_configure(tx, I2S_DIR_TX, &invalid) < 0);
    zassert_ok(i2s_configure(tx, I2S_DIR_TX, &cfg));
    zassert_true(i2s_trigger(tx, I2S_DIR_TX, I2S_TRIGGER_START) < 0);
    for (unsigned int block = 0; block < 2; ++block) {
        void *mem;
        zassert_ok(k_mem_slab_alloc(&tx_slab, &mem, K_NO_WAIT));
        for (unsigned int i = 0; i < BLOCK; ++i) {
            ((uint8_t *)mem)[i] = (uint8_t)((i + block * BLOCK) ^ 0xa5);
        }
        zassert_ok(i2s_write(tx, mem, BLOCK));
    }
    /* Ensure START and DRAIN are issued before the lower priority worker runs. */
    k_sched_lock();
    int start = i2s_trigger(tx, I2S_DIR_TX, I2S_TRIGGER_START);
    int drain = start ? start : i2s_trigger(tx, I2S_DIR_TX, I2S_TRIGGER_DRAIN);
    k_sched_unlock();
    zassert_ok(start);
    zassert_ok(drain);
    /* Observe returned TX block ownership rather than assume completion
     * after a fixed delay. This is a slab-drain observation, not physical
     * audio transmission or independent wire-level completion evidence. */
    const int64_t deadline = k_uptime_get() + 100;
    while (k_mem_slab_num_used_get(&tx_slab) != 0 && k_uptime_get() < deadline)
        k_sleep(K_MSEC(1));
    zassert_equal(k_mem_slab_num_used_get(&tx_slab), 0);
    zassert_ok(i2s_trigger(tx, I2S_DIR_TX, I2S_TRIGGER_DROP));
    cfg.mem_slab = &rx_slab;
    zassert_ok(i2s_configure(rx, I2S_DIR_RX, &cfg));
    zassert_ok(i2s_trigger(rx, I2S_DIR_RX, I2S_TRIGGER_START));
    for (unsigned int block = 0; block < 2; ++block) {
        void *mem;
        size_t len;
        zassert_ok(i2s_read(rx, &mem, &len));
        zassert_equal(len, BLOCK);
        for (unsigned int i = 0; i < BLOCK; ++i) {
            zassert_equal(((uint8_t *)mem)[i], (uint8_t)((i + block * BLOCK) ^ 0x36));
        }
        k_mem_slab_free(&rx_slab, mem);
    }
    zassert_ok(i2s_trigger(rx, I2S_DIR_RX, I2S_TRIGGER_DROP));
#ifdef ZARC_TDM
    printk("ZARC-MEDIA AUDIO TDM4\n");
#else
    printk("ZARC-MEDIA AUDIO I2S\n");
#endif
}

ZTEST(media, test_vision)
{
    const struct device *camera = DEVICE_DT_GET(DT_NODELABEL(camera));
    const struct device *display = DEVICE_DT_GET(DT_CHOSEN(zephyr_display));
    static const uint8_t bars[8][3] = {
        {255,255,255}, {255,255,0}, {0,255,255}, {0,255,0},
        {255,0,255}, {255,0,0}, {0,0,255}, {0,0,0}
    };
    struct video_format fmt = {
        .type = VIDEO_BUF_TYPE_OUTPUT, .pixelformat = VIDEO_PIX_FMT_RGB24,
        .width = W, .height = H,
    };
    struct video_format bad = fmt;
    bad.width = 1;
    zassert_true(device_is_ready(camera) && device_is_ready(display));
    zassert_true(video_set_format(camera, &bad) < 0);
    zassert_ok(video_set_format(camera, &fmt));
    zassert_equal(fmt.pitch, W * 3);
    zassert_equal(fmt.size, W * H * 3);
    struct video_buffer *buf = video_buffer_alloc(fmt.size, K_NO_WAIT);
    zassert_not_null(buf);
    buf->type = VIDEO_BUF_TYPE_OUTPUT;
    zassert_ok(video_enqueue(camera, buf));
    zassert_ok(video_stream_start(camera, VIDEO_BUF_TYPE_OUTPUT));
    uint32_t previous = 0;
    for (unsigned int frame = 0; frame < 2; ++frame) {
        zassert_ok(video_dequeue(camera, &buf, K_MSEC(1000)));
        zassert_equal(buf->bytesused, W * H * 3);
        if (frame) {
            zassert_true(buf->timestamp > previous);
        }
        previous = buf->timestamp;
        for (unsigned int y = 0; y < H; ++y) {
            for (unsigned int x = 0; x < W; ++x) {
                unsigned int p = y * W + x;
                const uint8_t *rgb = bars[x / 8];
                zassert_mem_equal(buf->buffer + 3 * p, rgb, 3);
                display_pixels[4*p] = rgb[2];
                display_pixels[4*p+1] = rgb[1];
                display_pixels[4*p+2] = rgb[0];
                display_pixels[4*p+3] = 255;
            }
        }
        if (!frame) {
            zassert_ok(video_enqueue(camera, buf));
        }
    }
    zassert_ok(video_stream_stop(camera, VIDEO_BUF_TYPE_OUTPUT));
    zassert_ok(video_buffer_release(buf));
    struct display_buffer_descriptor desc = {
        .buf_size = sizeof display_pixels, .width = W, .height = H, .pitch = W,
    };
    zassert_ok(display_set_pixel_format(display, PIXEL_FORMAT_ARGB_8888));
    zassert_ok(display_blanking_off(display));
    zassert_ok(display_write(display, 0, 0, &desc, display_pixels));
    memset(read_pixels, 0, sizeof read_pixels);
    zassert_ok(display_read(display, 0, 0, &desc, read_pixels));
    zassert_mem_equal(display_pixels, read_pixels, sizeof display_pixels);
    printk("ZARC-MEDIA VISION\n");
}

ZTEST_SUITE(media, NULL, NULL, NULL, NULL, NULL);
