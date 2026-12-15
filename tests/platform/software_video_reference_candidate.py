# SPDX-License-Identifier: Apache-2.0
"""Fixed original software-only media reference. No device or external input."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

WIDTH = HEIGHT = 32
FRAMES = 12
FPS = 12

def run():
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is required; no synthetic result substitute")
    tool = Path(ffmpeg).resolve(strict=True)
    identity = hashlib.sha256(tool.read_bytes()).hexdigest()
    version = subprocess.run([str(tool), "-version"], check=True, capture_output=True,
                             text=True, timeout=5).stdout.splitlines()[0]
    # Original deterministic grayscale motion; YUV420p neutral chroma.
    raw = b"".join(bytes((x + y + t * 7) % 220 + 16
                         for y in range(HEIGHT) for x in range(WIDTH)) +
                   bytes([128]) * (WIDTH * HEIGHT // 2) for t in range(FRAMES))
    digest = lambda data: hashlib.sha256(data).hexdigest()
    results = []
    with tempfile.TemporaryDirectory(prefix="zarc-software-video-") as temp:
        root = Path(temp)
        source = root / "source.yuv"
        source.write_bytes(raw)
        for codec in ("ffv1", "libx264", "libx265", "libvpx-vp9", "libaom-av1"):
            # This increment executes only the lossless reference codec. Other
            # encoders require separate profile and license admission.
            if codec != "ffv1":
                results.append({"encoder": codec, "status": "NOT RUN"})
                continue
            clip = root / "reference.mkv"
            subprocess.run([str(tool), "-nostdin", "-v", "error", "-f", "rawvideo",
                "-pix_fmt", "yuv420p", "-s", "32x32", "-r", str(FPS), "-i", str(source),
                "-c:v", "ffv1", "-threads", "1", str(clip)],
                check=True, capture_output=True, timeout=20)
            samples = []
            for _ in range(3):
                start = time.perf_counter_ns()
                decoded = subprocess.run([str(tool), "-nostdin", "-v", "error",
                    "-hwaccel", "none", "-threads", "1", "-i", str(clip),
                    "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"],
                    check=True, capture_output=True, timeout=20).stdout
                elapsed = time.perf_counter_ns() - start
                if decoded != raw or elapsed <= 0:
                    raise ValueError("software reference mismatch or invalid timing")
                samples.append({"elapsed_ns": elapsed, "decoded_frames": FRAMES,
                                "decoded_sha256": digest(decoded)})
            results.append({"encoder": codec, "decoder": "ffv1", "status": "PASS_SCOPED",
                            "encoded_sha256": digest(clip.read_bytes()), "runs": samples})
    if digest(tool.read_bytes()) != identity:
        raise ValueError("tool identity changed")
    return {"schema": "zarc.software-video-reference/1", "ffmpeg_version": version,
            "ffmpeg_sha256": identity, "source_sha256": digest(raw),
            "width": WIDTH, "height": HEIGHT, "fps": FPS, "frames": FRAMES,
            "pixel_format": "yuv420p", "results": results, "scope": "SOFTWARE_LOSSLESS_HOST_ONLY",
            "rk3588": "NOT RUN", "gpu": "NOT RUN", "hardware_decode": "NOT RUN",
            "target_deadline": "NOT ALLOCATED", "acceptance": "NOT RUN"}

if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
