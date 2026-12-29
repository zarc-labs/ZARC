// SPDX-License-Identifier: Apache-2.0
import test from 'node:test';
import assert from 'node:assert/strict';
import {VehicleLab,ECU_IDS,TRANSPORTS,compatible} from './vehicle-lifecycle.mjs';
test('ignition, boot, drive, park, wake and shutdown',()=>{
  const lab=new VehicleLab();assert.equal(lab.mode,'OFF');
  lab.start();assert.ok(lab.snapshot().ecus.every(e=>e.state==='BOOTING'));
  lab.tick();assert.equal(lab.ecus.infotainment.state,'SUSPENDED');
  lab.drive(1);for(let i=0;i<10;i++)lab.tick();assert.ok(lab.speed>0);
  lab.park();assert.equal(lab.ecus.powertrain.state,'SUSPENDED');
  lab.wake('infotainment');assert.equal(lab.ecus.infotainment.state,'WAKING');
  lab.tick();assert.equal(lab.ecus.infotainment.state,'ACTIVE');
  assert.ok(lab.log.some(r=>r.kind==='frame'&&r.bus==='SOMEIP'&&r.action==='RECEIVE'));
  lab.stop();assert.ok(lab.snapshot().ecus.every(e=>e.state==='OFF'&&e.voltage===0));
});
test('all transports and electrical signals are observable; faults do not deliver',()=>{
  const lab=new VehicleLab();lab.start();lab.tick();lab.wake('infotainment');lab.tick();
  for(const bus of TRANSPORTS) {
    assert.ok(lab.log.some(r=>r.kind==='frame'&&r.bus===bus&&r.action==='RECEIVE'));
    lab.setFault(bus,true);const seq=lab.sequence;lab.tick();
    const rows=lab.log.filter(r=>r.seq>seq&&r.bus===bus);
    assert.ok(rows.some(r=>r.action==='DROP'));assert.ok(!rows.some(r=>r.action==='RECEIVE'||r.kind==='signal'));
    lab.setFault(bus,false);
  }
  for(const ecu of ECU_IDS)assert.ok(lab.log.some(r=>r.kind==='electrical'&&r.ecu===ecu&&r.voltageV>0&&r.currentA>0));
});
test('supplier replacement requires compatible interface and safe power state',()=>{
  const lab=new VehicleLab();assert.equal(compatible('gateway','limited'),false);
  lab.start();lab.tick();
  assert.throws(()=>lab.replace('gateway','alternate'),/Suspend/);
  assert.throws(()=>lab.replace('infotainment','limited'),/interfaces/);
  lab.replace('infotainment','alternate');lab.wake('infotainment');lab.tick();
  assert.equal(lab.ecus.infotainment.vendor,'alternate');
  assert.equal(lab.ecus.infotainment.power,5.5);
  assert.ok(lab.log.some(r=>r.kind==='replacement'));
});
test('bounded logs, deterministic replay and invalid commands',()=>{
  const run=()=>{const l=new VehicleLab({capacity:100});l.start();for(let i=0;i<20;i++)l.tick();return l;};
  const a=run(),b=run();assert.deepEqual(a.exportLog(),b.exportLog());
  assert.equal(a.log.length,100);assert.ok(a.dropped>0);
  assert.throws(()=>a.drive(2));assert.throws(()=>a.wake('missing'));assert.throws(()=>a.setFault('BAD',true));
});
