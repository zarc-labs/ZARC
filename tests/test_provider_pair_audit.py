# SPDX-License-Identifier: Apache-2.0
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from engineering.tooling.dependencies.audit_provider_pair import audit_build, compare_pair, dependencies


class ProviderPairTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / 'repo'
        self.generic = self.repo / 'generic'
        self.generic.mkdir(parents=True)
        self.source = self.generic / 'core.c'
        self.source.write_text('int core(void) { return 1; }\n')
        self.header = self.generic / 'common.h'
        self.header.write_text('#define VALUE 1\n')
        self.vendor = self.repo / 'private.h'
        self.vendor.write_text('#define VALUE 2\n')
        self.depfile = self.root / 'core.d'

    def audit(self, profile='a', kind='PHYSICAL', paths=None):
        if paths is not None:
            # A depfile names inputs relative to the compiler invocation, and the
            # format reserves both backslash and a second colon, so an absolute
            # Windows path cannot be expressed. Resolving happens in the audit.
            recorded = [p.relative_to(self.root).as_posix() for p in paths]
            self.depfile.write_text('core.o: ' + ' '.join(recorded) + '\n')
        return audit_build(repo=self.repo, profile=profile, kind=kind,
                           units={'generic/core.c': {'directory': self.root, 'depfile': self.depfile}},
                           generic_roots=('generic',), system_roots=())

    def test_pair_and_changed_generic_bytes(self):
        left = self.audit(paths=[self.source, self.header])
        right = self.audit('b', 'SIMULATED', [self.source, self.header])
        self.assertEqual(compare_pair(left, right)['gate'], 'PASS')
        self.header.write_text('#define VALUE 3\n')
        changed = self.audit('b', 'SIMULATED', [self.source, self.header])
        self.assertEqual(compare_pair(left, changed)['gate'], 'HOLD')
        self.assertEqual(compare_pair(left, right)['acceptance'], 'NOT RUN')

    def test_vendor_and_missing_source(self):
        report = self.audit(paths=[self.source, self.vendor])
        self.assertEqual(report['gate'], 'HOLD')
        self.assertEqual(report['units'][0]['denied'], [str(self.vendor)])
        with self.assertRaises(ValueError):
            self.audit(paths=[self.header])

    def test_depfile_syntax(self):
        self.assertEqual(dependencies(b'x.o: a.c \\\n b.h\n'), ['a.c', 'b.h'])
        for raw in (b'', b'x.o: a.c\nb.h:\n', b'x.o: a\\ b.c', b'x.o: $X'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                dependencies(raw)

    @unittest.skipUnless(shutil.which('cc'), 'C compiler unavailable')
    def test_actual_compiler_transitive_header(self):
        self.source.write_text('#include "common.h"\nint core(void) { return VALUE; }\n')
        self.header.write_text('#include "../private.h"\n')
        # The depfile format reserves backslash and a second colon, so the source
        # is named relative to cwd and the strict parser can accept the record.
        subprocess.run(['cc', '-M', '-ffreestanding', '-MF', str(self.depfile),
                        self.source.relative_to(self.root).as_posix()],
                       check=True, cwd=self.root, timeout=10)
        result = self.audit()
        self.assertEqual(result['gate'], 'HOLD')
        self.assertIn(str(self.vendor), result['units'][0]['denied'])

    @unittest.skipUnless(shutil.which('cc'), 'C compiler unavailable')
    def test_actual_provider_builds_without_generic_edits(self):
        self.source.write_text('extern int provider(void);\nint core(void) { return provider(); }\n')
        reports = []
        for profile, value in (('a', 1), ('b', 2)):
            provider = self.repo / (profile + '.c')
            provider.write_text(f'int provider(void) {{ return {value}; }}\n'
                                f'int core(void); int main(void) {{ return core() != {value}; }}\n')
            executable = self.root / profile
            subprocess.run(['cc', str(self.source), str(provider), '-o', str(executable)],
                           check=True, timeout=10)
            subprocess.run([str(executable)], check=True, timeout=10)
            subprocess.run(['cc', '-M', '-ffreestanding', '-MF', str(self.depfile),
                            self.source.relative_to(self.root).as_posix()],
                           check=True, cwd=self.root, timeout=10)
            reports.append(self.audit(profile, 'HOST'))
        self.assertEqual(compare_pair(*reports)['gate'], 'PASS')
        self.assertEqual(compare_pair(*reports)['provider_substitution'], 'NOT RUN')


if __name__ == '__main__':
    unittest.main()
