# Native-sim audio and vision reference fixture

WP22, IDC14. Separate provisioned Zephyr workspace at exact upstream commit
fd3e8135dc0a70df86397f514b91455da911a3c2; the older ZARC v4.2.0 workspace
does not provide this file-backed I2S driver. This candidate does not change
the existing pinned baseline. Review upstream dependencies and licenses before
admission. Requires host compiler, SDL development libraries and west.

Build both candidate profiles using the separate workspace:

    west build -b native_sim/native/64 -d /tmp/zarc-media-i2s "$ZARC_ROOT/simulation/peripheral-models/native-media" -- -DZARC_TDM=OFF
    west build -b native_sim/native/64 -d /tmp/zarc-media-tdm "$ZARC_ROOT/simulation/peripheral-models/native-media" -- -DZARC_TDM=ON

From this fixture directory:

    python -m unittest -v test_native_media_run
    python run.py I2S /tmp/zarc-media-i2s/zephyr/zephyr.exe /tmp/zarc-media-i2s-run
    python run.py TDM4 /tmp/zarc-media-tdm/zephyr/zephyr.exe /tmp/zarc-media-tdm-run

The actual Zephyr I2S API and file-backed simulator driver exchange two blocks
of distinct deterministic PCM data in both directions. Stereo I2S and
four-channel PCM-short (logical TDM sample path) are separate builds.
Invalid configuration and start-with-empty-queue are refused. Host compares
all output bytes. No host audio device, real network or physical target.
The software camera test-pattern generator supplies two complete RGB frames
with increasing timestamps; firmware checks every pixel and writes/reads the
frame through the SDL display driver. Invalid resolution is refused.

Preserve exact ZARC commit, Zephyr manifest, toolchain/configuration, ELF,
console and result digests. Native build and execution NOT RUN at authoring.
Host oracle tests do not establish firmware execution. No physical I2S/TDM
wire/clock, camera CSI-2, display DSI-2, serializer link, scanout timing or
production qualification claim. Synthetic vision only; no optics/sensor model.
