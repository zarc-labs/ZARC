"""Exercise the browser-side project validation without a server."""
# SPDX-License-Identifier: MIT
import shutil
import subprocess
from pathlib import Path
import unittest

from simulation.renode.lab import CASES


class StudioPortalTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js not provisioned")
    def test_browser_project_contract(self):
        root = Path(__file__).resolve().parents[1]
        script = """
const assert = require('node:assert/strict');
const {validate} = require('./website/studio.js');
const sha='a'.repeat(40), cases=JSON.parse(process.argv[1]);
const p={schema:'zarc.local-studio-project/1',name:'Demo',source_commit:sha,cases:[cases[0]],timeout:1800};
assert.deepEqual(validate(p,sha,cases),p);
for(const v of [{...p,source_commit:'b'.repeat(40)}, {...p,cases:[cases[1],cases[0]]},
  {...p,cases:[cases[0],cases[0]]},{...p,cases:['../smoke']},{...p,timeout:true},
  {...p,timeout:0},{...p,command:'arbitrary'},{...p,name:'\\n'}]) {
  assert.throws(()=>validate(v,sha,cases));
}
let copy=validate(p,sha,cases);copy.cases.push(cases[1]);assert.deepEqual(p.cases,[cases[0]]);
"""
        import json
        result = subprocess.run(["node", "-e", script, json.dumps(CASES)], cwd=root,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
