# SPDX-License-Identifier: Apache-2.0
"""Verify native_sim audio bytes and camera/display fixture observations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

MODES = ('I2S', 'TDM4')
INPUT = bytes(i ^ 0x36 for i in range(256))
OUTPUT = bytes(i ^ 0xa5 for i in range(256))


def verify(mode, log, pcm):
    if mode not in MODES:
        raise ValueError('unknown media profile')
    lines = [line.strip() for line in log.decode('utf-8', 'replace').splitlines()]
    actual = sorted(line for line in lines if line.startswith('ZARC-MEDIA '))
    expected = sorted([f'ZARC-MEDIA AUDIO {mode}', 'ZARC-MEDIA VISION'])
    if actual != expected or 'PROJECT EXECUTION SUCCESSFUL' not in lines or pcm != OUTPUT:
        raise ValueError('media fixture oracle mismatch')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(mode, binary, out):
    if mode not in MODES:
        raise ValueError('unknown media profile')
    binary = Path(binary).resolve(strict=True)
    out = Path(out).resolve()
    out.mkdir()
    source, sink, log = out / 'i2s_in.pcm', out / 'i2s_out.pcm', out / 'console.log'
    source.write_bytes(INPUT)
    pin = digest(binary)
    with log.open('xb') as f:
        subprocess.run([str(binary)], cwd=out, env={**os.environ, 'SDL_VIDEODRIVER': 'dummy',
                       'SDL_AUDIODRIVER': 'dummy'}, stdin=subprocess.DEVNULL, stdout=f,
                       stderr=subprocess.STDOUT, timeout=60, check=True)
    if log.stat().st_size > 1024 * 1024 or sink.stat().st_size != len(OUTPUT):
        raise ValueError('unexpected media artifact size')
    verify(mode, log.read_bytes(), sink.read_bytes())
    if digest(binary) != pin or source.read_bytes() != INPUT:
        raise ValueError('fixture input changed')
    (out / 'result.json').write_text(json.dumps({'status': 'PASS', 'mode': mode,
        'binary_sha256': pin, 'input_sha256': digest(source), 'output_sha256': digest(sink),
        'console_sha256': digest(log), 'acceptance': 'NOT RUN'}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=MODES)
    p.add_argument('binary', type=Path)
    p.add_argument('out', type=Path)
    a = p.parse_args()
    run(a.mode, a.binary, a.out)
