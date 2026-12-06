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
const {validate, projectStore} = require('./website/studio.js');
const sha='a'.repeat(40), cases=JSON.parse(process.argv[1]);
const p={schema:'zarc.local-studio-project/1',name:'Demo',source_commit:sha,cases:[cases[0]],timeout:1800};
assert.deepEqual(validate(p,sha,cases),p);
for(const v of [{...p,source_commit:'b'.repeat(40)}, {...p,cases:[cases[1],cases[0]]},
  {...p,cases:[cases[0],cases[0]]},{...p,cases:['../smoke']},{...p,timeout:true},
  {...p,timeout:0},{...p,command:'arbitrary'},{...p,name:'\\n'}]) {
  assert.throws(()=>validate(v,sha,cases));
}
let copy=validate(p,sha,cases);copy.cases.push(cases[1]);assert.deepEqual(p.cases,[cases[0]]);
const rows = new Map();
const storage = {setItem:(k,v)=>rows.set(k,v),getItem:k=>rows.get(k)??null,removeItem:k=>rows.delete(k)};
const store=projectStore(storage,sha,cases), other=projectStore(storage,'b'.repeat(40),cases);
assert.equal(store.restore(),null);
store.save(p); assert.deepEqual(store.restore(),p); assert.equal(other.restore(),null);
assert.throws(()=>store.save({...p,timeout:0})); assert.deepEqual(store.restore(),p);
const restored=store.restore(); restored.cases.push(cases[1]); assert.deepEqual(store.restore(),p);
const updated={...p,name:'Updated'};store.save(updated);assert.deepEqual(store.restore(),updated);
const key=[...rows.keys()][0];
for(const raw of ['{',JSON.stringify({...p,source_commit:'b'.repeat(40)}),'x'.repeat(16385)]) {
  rows.set(key,raw); assert.throws(()=>store.restore());
}
store.clear(); assert.equal(store.restore(),null);
assert.throws(()=>projectStore({setItem(){throw Error('quota');}},sha,cases).save(p));
assert.throws(()=>projectStore({getItem(){throw Error('blocked');}},sha,cases).restore());
assert.throws(()=>projectStore({removeItem(){throw Error('blocked');}},sha,cases).clear());
assert.throws(()=>projectStore(storage,'invalid',cases));
"""
        import json
        result = subprocess.run(["node", "-e", script, json.dumps(CASES)], cwd=root,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
