# SPDX-License-Identifier: Apache-2.0
"""Run a selected I3C Linux driver fixture on an isolated QEMU AST2600."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import tarfile
import time

ASSET_SHA = '3c5b4d4ccf27b0d208a073f98426db54cd751b96143180cd15df1a83978f832c'
MEMBER = 'ast2600-default-image/image-bmc'
DEVICE = '/dev/bus/i3c/5-1234567890ab'
VECTORS = ('12 34 56 78 90 ab cd ef', '00 ff 55 aa 01 80 7f fe')
MARKERS = ('ZARC-I3C VECTOR-1', 'ZARC-I3C VECTOR-2', 'ZARC-I3C ABSENT-REFUSED', 'ZARC-I3C PASS')
LIMIT = 16 * 1024 * 1024


def digest(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def command(qemu, image):
    if ',' in str(image):
        raise ValueError('image path contains comma')
    return [str(qemu), '-machine', 'ast2600-evb', '-display', 'none',
            '-monitor', 'none', '-serial', 'stdio', '-nic', 'none', '-net', 'none',
            '-snapshot', '-drive', f'file={image},if=mtd,format=raw',
            '-device', 'mock-i3c-target,bus=dw.i3c.5,pid=0xab9078563412']


def extract_image(asset, destination):
    if digest(asset) != ASSET_SHA:
        raise ValueError('SDK archive digest mismatch')
    with tarfile.open(asset, 'r:gz') as archive:
        matches = [m for m in archive.getmembers() if m.name.removeprefix('./') == MEMBER]
        if len(matches) != 1 or not matches[0].isfile() or not 0 < matches[0].size <= 512 * 1024 * 1024:
            raise ValueError('unexpected SDK image member')
        with archive.extractfile(matches[0]) as src, destination.open('xb') as dst:
            shutil.copyfileobj(src, dst)


def guest_command():
    checks = []
    for i, vector in enumerate(VECTORS, 1):
        values = ['0x' + x for x in vector.split()]
        checks.append(f'i3ctransfer -d {DEVICE} -w {",".join(values)} >/tmp/zarc-write && '
                      f'i3ctransfer -d {DEVICE} -r 8 >/tmp/zarc-read && '
                      f'[ "$(grep 0x /tmp/zarc-read | xargs)" = "{" ".join(values)}" ] && '
                      f"printf '%s%s\\n' ZARC- I3C\\ VECTOR-{i}")
    checks.append("! i3ctransfer -d /dev/bus/i3c/zarc-absent -r 1 >/dev/null 2>&1")
    checks.append("printf '%s%s\\n' ZARC- 'I3C ABSENT-REFUSED'")
    checks.append("printf '%s%s\\n' ZARC- 'I3C PASS'")
    return ' && '.join(checks) + " || printf '%s%s\\n' ZARC- 'I3C FAIL'"


def observations(data):
    return [line.strip() for line in data.decode('utf-8', 'replace').split('\n')[:-1]
            if line.strip().startswith('ZARC-I3C ')]


def verify(data):
    if observations(data) != list(MARKERS):
        raise ValueError('I3C native oracle mismatch')


class Console:
    def __init__(self, process, log):
        self.process, self.log = process, log
        self.data = bytearray()
        self.cursor = 0
        self.selector = selectors.DefaultSelector()
        self.selector.register(process.stdout, selectors.EVENT_READ)

    def send(self, line):
        self.process.stdin.write(line.encode('ascii') + b'\n')
        self.process.stdin.flush()

    def receive(self, predicate, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if predicate(bytes(self.data)):
                return
            if not self.selector.select(timeout=.25):
                if self.process.poll() is not None:
                    break
                continue
            chunk = os.read(self.process.stdout.fileno(), 4096)
            if not chunk:
                break
            if len(self.data) + len(chunk) > LIMIT:
                raise ValueError('UART capture limit')
            self.log.write(chunk)
            self.log.flush()
            self.data.extend(chunk)
        raise ValueError('guest timeout or premature exit')

    def expect(self, marker, seconds):
        self.receive(lambda data: marker in data[self.cursor:], seconds)
        self.cursor = self.data.index(marker, self.cursor) + len(marker)


def run(qemu, asset, out):
    qemu, asset = (Path(p).resolve(strict=True) for p in (qemu, asset))
    out = Path(out).resolve()
    out.mkdir()
    version = subprocess.check_output([str(qemu), '--version'], text=True, timeout=10)
    if not version.startswith('QEMU emulator version 11.0.0'):
        raise ValueError('selected QEMU release is 11.0.0')
    image, log = out / 'image-bmc', out / 'uart.log'
    extract_image(asset, image)
    pins = {str(p): digest(p) for p in (qemu, asset, image)}
    argv = command(qemu, image)
    with log.open('xb') as stream, subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT) as proc:
        con = Console(proc, stream)
        try:
            con.expect(b'ast2600-default login:', 600)
            con.send('root')
            con.expect(b'Password:', 15)
            # Public upstream SDK fixture account only; never use a real credential.
            con.send('0penBmc')
            con.expect(b'root@ast2600-default:~#', 30)
            con.send(guest_command())
            con.receive(lambda data: any(x in observations(data) for x in ('ZARC-I3C PASS', 'ZARC-I3C FAIL')), 60)
            verify(bytes(con.data))
        finally:
            con.selector.close()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if any(digest(Path(p)) != pin for p, pin in pins.items()):
        raise ValueError('input changed during execution')
    (out / 'result.json').write_text(json.dumps({'status': 'PASS', 'scope': 'selected virtual I3C SDR private transfer',
        'acceptance': 'NOT RUN', 'inputs': pins, 'uart_sha256': digest(log), 'argv': argv, 'qemu_version': version}, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('qemu', 'asset', 'out'):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    run(args.qemu, args.asset, args.out)
