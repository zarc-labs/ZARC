# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

MARKERS = [b'ZARC-FREERTOS BOUNDED FIFO', b'ZARC-FREERTOS SCHEDULED FIFO',
           b'ZARC-FREERTOS TIMEOUT', b'ZARC-FREERTOS PASS']


def observations(data):
    return [s.strip() for s in data.split(b'\n')[:-1] if s.strip().startswith(b'ZARC-FREERTOS ')]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(qemu, elf, out):
    qemu, elf = (Path(p).resolve(strict=True) for p in (qemu, elf))
    out = Path(out).resolve()
    out.mkdir()
    log = out / 'uart.log'
    argv = [str(qemu), '-machine', 'mps2-an385', '-cpu', 'cortex-m3', '-kernel', str(elf),
            '-display', 'none', '-monitor', 'none', '-serial', 'stdio', '-nic', 'none']
    inputs = {str(p): digest(p) for p in (qemu, elf)}
    version = subprocess.check_output([str(qemu), '--version'], text=True, timeout=10)
    with log.open('wb') as stream, subprocess.Popen(argv, stdin=subprocess.DEVNULL,
            stdout=stream, stderr=subprocess.STDOUT) as proc:
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if log.stat().st_size > 1024 * 1024:
                    raise ValueError('capture limit exceeded')
                observed = observations(log.read_bytes())
                if observed == MARKERS and proc.poll() is None:
                    break
                if observed != MARKERS[:len(observed)] or proc.poll() is not None:
                    raise ValueError('native firmware failure or unexpected exit')
                time.sleep(0.05)
            else:
                raise ValueError('native completion timeout')
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if observations(log.read_bytes()) != MARKERS or any(digest(Path(p)) != pin for p, pin in inputs.items()):
        raise ValueError('final oracle or input identity mismatch')
    (out / 'result.json').write_text(json.dumps({'status': 'PASS', 'scope': 'FreeRTOS queue/tick/UART fixture',
        'inputs': inputs, 'qemu_version': version, 'uart_sha256': digest(log), 'argv': argv,
        'acceptance': 'NOT RUN'}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description='Run isolated FreeRTOS MPS2 firmware')
    for arg in ('qemu', 'elf', 'out'):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    run(args.qemu, args.elf, args.out)
