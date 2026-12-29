// SPDX-License-Identifier: Apache-2.0
import test from 'node:test';
import assert from 'node:assert/strict';
import {composeArchitecture,validateAssembly,replaceAssemblyEcu,evaluateAssembly,validateDeviceInput,exportPortableTopology} from './vehicle-composer.mjs';
import {VehicleLab} from './vehicle-lifecycle.mjs';
test('use cases synthesize required ECUs, ports and peripheral wiring',()=>{
  const p=composeArchitecture({useCases:['driving','lighting','climate','media','supply']});
  assert.equal(p.nodes.length,4);assert.equal(p.devices.length,8);
  assert.ok(p.links.some(l=>l.bus==='SOMEIP'));assert.ok(p.peripherals.some(l=>l.bus==='ADC'));
  assert.deepEqual(validateAssembly(p),p);
  const corrupted=structuredClone(p);corrupted.links.pop();assert.throws(()=>validateAssembly(corrupted));
  assert.throws(()=>composeArchitecture({useCases:['driving'],suppliers:{powertrain:'limited'}}),/ports/);
  assert.throws(()=>composeArchitecture({devices:['unknown']}),/device/);
});
test('ECU workbench tuning and compatible plug-in affect live signals',()=>{
  const p=composeArchitecture({useCases:['lighting','climate']});
  const next=replaceAssemblyEcu(p,'body','alternate',{gain:0.5,offset:0});
  const rows=evaluateAssembly(next,{active:['body','gateway'],deviceValues:{temperature:30,switch:0}});
  assert.equal(rows.find(r=>r.signal==='climate.temperature'&&r.kind==='peripheral').value,15);
  assert.equal(rows.find(r=>r.signal==='light.command').value,0);
  assert.throws(()=>replaceAssemblyEcu(p,'body','limited'),/ports/);
  assert.throws(()=>replaceAssemblyEcu(p,'powertrain','alternate'),/installed/);
  assert.throws(()=>validateDeviceInput('switch',0.5));
});
test('peripheral reassignment creates a validated bridge to the functional ECU',()=>{
  const p=composeArchitecture({useCases:['driving'],deviceRoles:{speed:'body'}});
  assert.ok(p.nodes.some(n=>n.id==='body'));
  assert.ok(p.peripherals.some(l=>l.source==='speed'&&l.destination==='body'));
  assert.ok(p.links.some(l=>l.source==='body'&&l.destination==='powertrain'&&l.signal==='vehicle.speed'));
  assert.throws(()=>composeArchitecture({devices:['speed'],deviceRoles:{speed:'unknown'}}),/Unknown device ECU/);
});
test('native projection requires an exact revision and connected multi-ECU plan',()=>{
  const p=composeArchitecture({devices:['speed','lamp']});
  const t=exportPortableTopology(p,'a'.repeat(40));
  assert.equal(t.nodes.length,3);assert.equal(t.links.length,2);
  assert.equal(t.services.length,3);assert.equal(t.source_commit,'a'.repeat(40));
  assert.throws(()=>exportPortableTopology(p,'main'),/40-character/);
  assert.throws(()=>exportPortableTopology(composeArchitecture(),'a'.repeat(40)),/two ECUs/);
});
test('installed architecture executes, responds to sensors and respects bus faults',()=>{
  const lab=new VehicleLab(),p=composeArchitecture({useCases:['lighting','climate']});
  lab.configure(p);lab.start();lab.tick();lab.setDeviceInput('switch',0);lab.tick();
  assert.equal(lab.snapshot().ecus.length,2);
  assert.ok(lab.log.some(r=>r.kind==='peripheral'&&r.signal==='light.command'&&r.value===0));
  lab.setFault('CAN',true);lab.tick();
  assert.ok(lab.log.some(r=>r.kind==='frame'&&r.bus==='CAN'&&r.action==='DROP'));
  assert.throws(()=>lab.configure(p),/off/);assert.throws(()=>lab.setDeviceInput('speed',5),/installed/);
  lab.park();lab.replace('body','alternate');lab.setFault('CAN',false);lab.wake('body');lab.tick();
  assert.equal(lab.snapshot().ecus.find(e=>e.id==='body').vendor,'alternate');
  lab.stop();lab.clearAssembly();assert.equal(lab.snapshot().ecus.length,4);
});
