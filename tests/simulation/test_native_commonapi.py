# SPDX-License-Identifier: MIT
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest


def generator(kind):
    binary = Path(os.environ[f'ZARC_COMMONAPI_{kind}_GENERATOR']).resolve(strict=True)
    expected = os.environ[f'ZARC_COMMONAPI_{kind}_SHA256']
    if re.fullmatch(r'[0-9a-f]{64}', expected) is None:
        raise ValueError('owner-approved generator SHA-256 required')
    with binary.open('rb') as stream:
        from hashlib import file_digest
        if file_digest(stream, sha256).hexdigest() != expected:
            raise ValueError('generator digest mismatch')
    version = subprocess.run([str(binary), '-v'], capture_output=True, text=True,
                             check=True, timeout=30)
    if re.search(r'(?<![0-9.])3\.2\.15(?![0-9.])', version.stdout + version.stderr) is None:
        raise ValueError('selected generator version mismatch')
    return binary


@unittest.skipUnless(os.environ.get('ZARC_REQUIRE_COMMONAPI') == '1',
                     'owner-provisioned CommonAPI SDK and isolated fixture required')
class NativeCommonAPI(unittest.TestCase):
    def test_generated_native_provider_and_proxy(self):
        # The owner must use a dedicated Linux container/namespace with private
        # runtime directories. This test never chooses a live network interface.
        self.assertEqual(os.environ.get('ZARC_COMMONAPI_ISOLATED'), '1')
        root = Path(__file__).resolve().parents[2] / 'src/runtime/core/bindings/commonapi'
        prefix = Path(os.environ['ZARC_COMMONAPI_SDK_ROOT']).resolve(strict=True)
        core, someip = generator('CORE'), generator('SOMEIP')
        with TemporaryDirectory(prefix='zarc-commonapi-') as tmp:
            directory = Path(tmp)
            generated = directory / 'generated'
            env = dict(os.environ, COMMONAPI_CONFIG=str(root / 'commonapi.ini'),
                       VSOMEIP_CONFIGURATION=str(root / 'vsomeip.json'),
                       LD_LIBRARY_PATH=os.pathsep.join(str(prefix / path) for path in ('lib', 'lib64')))
            evidence = os.environ.get("ZARC_COMMONAPI_EVIDENCE_DIR")
            evidence_dir = Path(evidence) if evidence else None
            if evidence_dir:
                evidence_dir.mkdir(parents=True, exist_ok=True)
            commands = 0

            def run(args, **kwargs):
                nonlocal commands
                commands += 1
                result = subprocess.run([str(arg) for arg in args], cwd=directory, env=env,
                                        capture_output=True, text=True, check=False, **kwargs)
                if evidence_dir:
                    (evidence_dir / f"command-{commands}.log").write_text(
                        result.stdout + "\n" + result.stderr, encoding="utf-8")
                result.check_returncode()
                return result
            run([core, '-d', generated / 'core', '-sk', root / 'Fixture.fidl'], timeout=120)
            run([someip, '-d', generated / 'someip', root / 'Fixture.fdepl'], timeout=120)
            build = directory / 'build'
            run(['cmake', '-S', root, '-B', build, f'-DZARC_GENERATED={generated}',
                 f'-DCMAKE_PREFIX_PATH={prefix}', '-DCMAKE_BUILD_TYPE=Release'], timeout=60)
            run(['cmake', '--build', build, '--parallel', '2'], timeout=180)
            executable = build / 'zarc_commonapi_peer'
            if evidence_dir:
                import json
                from hashlib import file_digest
                files = {}
                for path in sorted(generated.rglob('*')) + [executable]:
                    if path.is_file():
                        with path.open('rb') as stream:
                            files[path.relative_to(directory).as_posix()] = file_digest(stream, sha256).hexdigest()
                (evidence_dir / 'generated-and-peer-hashes.json').write_text(json.dumps(files, indent=2), encoding='utf-8')
            with (directory / 'provider.log').open('w+') as log:
                provider = subprocess.Popen([str(executable), 'provider'], cwd=directory,
                    env=dict(env, VSOMEIP_APPLICATION_NAME='zarc-server'),
                    stdout=log, stderr=subprocess.STDOUT)
                try:
                    result = subprocess.run([str(executable), 'consumer'], cwd=directory,
                        env=dict(env, VSOMEIP_APPLICATION_NAME='zarc-client'),
                        capture_output=True, text=True, timeout=15, check=True)
                    if evidence_dir:
                        (evidence_dir / 'consumer.log').write_text(result.stdout + '\n' + result.stderr, encoding='utf-8')
                    self.assertIn('ZARC_COMMONAPI_CONSUMER_PASS', result.stdout)
                    self.assertEqual(provider.wait(timeout=8), 0)
                    log.seek(0)
                    provider_output = log.read()
                    if evidence_dir:
                        (evidence_dir / 'provider.log').write_text(provider_output, encoding='utf-8')
                    self.assertIn('ZARC_COMMONAPI_PROVIDER_PASS', provider_output)
                finally:
                    if provider.poll() is None:
                        provider.terminate()
                        try:
                            provider.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            provider.kill()
                            provider.wait(timeout=3)
