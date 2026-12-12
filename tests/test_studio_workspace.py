"""Functional browser workspace contract checks (not a WebGL/browser test)."""
# SPDX-License-Identifier: MIT
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StudioWorkspaceTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node.js not provisioned")
    def test_workspace_contract(self):
        script = """
const assert=require('node:assert/strict');
const api=require('./website/studio-workspace.js');
const {validate,fresh,addEcu,removeEcu,store,architecture,architectureRows,addEvent,removeEvent,addPeripheral,removePeripheral}=api;
const sha='a'.repeat(40), p=fresh(sha);
assert.deepEqual(validate(p,sha),p);
const withPort=addPeripheral(p,sha,'body','temperature','adc');
assert.equal(withPort.configuration[0].peripherals.temperature,'adc');
assert.equal(Object.hasOwn(p.configuration[0].peripherals,'temperature'),false);
assert.deepEqual(removePeripheral(withPort,sha,'body','temperature'),p);
assert.throws(()=>addPeripheral(p,sha,'body','lamp','gpio'));
assert.throws(()=>addPeripheral(p,sha,'missing','temperature','adc'));
assert.throws(()=>addPeripheral(p,sha,'body','temperature','unsupported'));
assert.throws(()=>removePeripheral(withPort,sha,'body','lamp'));
assert.throws(()=>removePeripheral({...p,events:[]},sha,'body','lamp'));
assert.throws(()=>removePeripheral(p,sha,'body','missing'));
const event={tick:2,ecu:'body',port:'lamp',value:0};
const edited=addEvent(p,sha,event);
assert.deepEqual(edited.events,[p.events[0],event]);
assert.equal(p.events.length,1);
assert.deepEqual(removeEvent(edited,sha,1),p);
assert.throws(()=>removeEvent(p,sha,1));
assert.throws(()=>removeEvent(p,sha,-1));
assert.throws(()=>addEvent(p,sha,{...event,value:2}));
assert.throws(()=>addEvent(p,sha,{...event,port:'missing'}));
assert.throws(()=>addEvent(p,sha,{...event,tick:0}));
assert.throws(()=>addEvent({...p,events:Array(1024).fill(event)},sha,event));
assert.throws(()=>validate(p,'b'.repeat(40)));
assert.throws(()=>validate({...p,events:[{tick:0,ecu:'body',port:'lamp',value:0}]},sha));
assert.throws(()=>validate({...p,events:[{tick:2**53,ecu:'body',port:'lamp',value:0}]},sha));
assert.throws(()=>validate({...p,events:[{tick:1,ecu:'body',port:'lamp',value:true}]},sha));
assert.throws(()=>validate({...p,events:[{tick:1,ecu:'body',port:'toString',value:0}]},sha));
assert.throws(()=>validate({...p,configuration:[{...p.configuration[0],peripherals:{p:'constructor'}}]},sha));
const added=addEcu(p,sha,'gateway','riscv',128);
assert.equal(added.configuration.length,2);
assert.equal(p.configuration.length,1);
assert.throws(()=>addEcu(added,sha,'gateway','arm',128));
assert.throws(()=>removeEcu(added,sha,'body'));
assert.deepEqual(removeEcu(added,sha,'gateway'),p);
assert.throws(()=>removeEcu(p,sha,'missing'));
const rows=new Map(),storage={getItem:k=>rows.get(k)??null,setItem:(k,v)=>rows.set(k,v),removeItem:k=>rows.delete(k)};
const s=store(storage,sha);
assert.equal(s.restore(),null);s.save(added);assert.deepEqual(s.restore(),added);
assert.equal(store(storage,'b'.repeat(40)).restore(),null);
s.clear();assert.equal(s.restore(),null);
assert.throws(()=>store({setItem(){throw Error('quota');}},sha).save(p));
const f=architecture(added,sha,null);
assert.equal(f.nodes.length,2);assert.equal(f.links.length,0);
const native={ecus:[{role:'sensor',target:'board'},{role:'body',target:'board'}],
networks:[{id:'can',protocol:'canfd',members:['sensor','body']}]};
const n=architecture(p,sha,native);
assert.equal(n.links.length,2);assert.equal(n.buses[0].id,'can');
assert.equal(n.nodes[0].id,'sensor');
assert.deepEqual(architectureRows(f).map(x=>x.connections),[[],[]]);
assert.deepEqual(architectureRows(n),[
  {key:'ecu:sensor',kind:'ECU',name:'sensor',label:'board',connections:['can']},
  {key:'ecu:body',kind:'ECU',name:'body',label:'board',connections:['can']},
  {key:'bus:can',kind:'Network',name:'can',label:'canfd',connections:['sensor','body']}
]);
"""
        result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
