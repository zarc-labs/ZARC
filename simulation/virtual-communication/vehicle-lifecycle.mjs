// SPDX-License-Identifier: Apache-2.0
// Deterministic behavioural E/E fixture. No firmware or electrical solver is executed.
export const ECU_IDS = Object.freeze(['gateway','powertrain','body','infotainment']);
export const TRANSPORTS = Object.freeze(['UART','CAN','ETHERNET','SOMEIP']);
export const VENDORS = Object.freeze({
  'reference': Object.freeze({name:'Reference supplier', interfaces:TRANSPORTS, watts:4}),
  'alternate': Object.freeze({name:'Alternate supplier', interfaces:TRANSPORTS, watts:5.5}),
  'limited': Object.freeze({name:'CAN-only supplier', interfaces:Object.freeze(['CAN']), watts:3})
});
const required = {
  gateway:TRANSPORTS, powertrain:['CAN','SOMEIP'], body:['CAN','UART'], infotainment:['ETHERNET','SOMEIP']
};
const routes = [
  ['UART','body','gateway','body.status'],
  ['CAN','powertrain','gateway','vehicle.speed'],
  ['CAN','gateway','body','body.command'],
  ['ETHERNET','infotainment','gateway','network.link'],
  ['SOMEIP','gateway','infotainment','media.service']
];
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
function assert(ok,msg){if(!ok)throw Error(msg);}
export function compatible(ecu,vendor) {
  return ECU_IDS.includes(ecu)&&Object.hasOwn(VENDORS,vendor)&&required[ecu].every(b=>VENDORS[vendor].interfaces.includes(b));
}
export class VehicleLab {
  constructor({capacity=2000}={}) {
    assert(Number.isSafeInteger(capacity)&&capacity>=100&&capacity<=100000,'Invalid retention capacity');
    this.capacity=capacity;this.reset();
  }
  reset() {
    this.time=0;this.sequence=0;this.mode='OFF';this.speed=0;this.throttle=0;
    this.log=[];this.dropped=0;this.faults=new Set();this.media=false;
    this.ecus=Object.fromEntries(ECU_IDS.map(id=>[id,{id,vendor:'reference',state:'OFF',voltage:0,current:0,power:0,temperature:22}]));
    this.record('lifecycle',{message:'Vehicle lab reset'});return this.snapshot();
  }
  record(kind,data) {
    const row={seq:++this.sequence,timeMs:this.time,kind,...data};
    this.log.push(row);
    if(this.log.length>this.capacity){this.log.shift();this.dropped++;}
    return row;
  }
  transition(id,state,reason) {
    const ecu=this.ecus[id];if(ecu.state===state)return;
    const from=ecu.state;ecu.state=state;
    this.record('lifecycle',{ecu:id,from,to:state,reason});
  }
  start() {
    assert(this.mode==='OFF','Vehicle already started');
    this.mode='STARTING';
    for(const id of ECU_IDS)this.transition(id,'BOOTING','Ignition on');
    return this.snapshot();
  }
  drive(throttle=0.6) {
    assert(this.mode==='RUNNING'||this.mode==='PARKED','Start the vehicle first');
    assert(Number.isFinite(throttle)&&throttle>=0&&throttle<=1,'Throttle must be 0-1');
    this.mode='RUNNING';this.throttle=throttle;
    for(const id of ['gateway','powertrain','body'])this.transition(id,'ACTIVE','Driving demand');
    if(this.media)this.transition('infotainment','ACTIVE','Media demand');
  }
  park() {
    assert(this.mode==='RUNNING'||this.mode==='PARKED','Vehicle is not running');
    this.mode='PARKED';this.throttle=0;this.speed=0;this.media=false;
    for(const id of ['powertrain','body','infotainment'])this.transition(id,'SUSPENDED','Parked without demand');
  }
  wake(id) {
    assert(this.mode!=='OFF'&&this.mode!=='STARTING','Vehicle must finish booting');
    assert(ECU_IDS.includes(id),'Unknown ECU');
    if(id==='infotainment')this.media=true;
    this.transition(id,'WAKING','Service demand');
  }
  stop() {
    this.mode='OFF';this.throttle=0;this.speed=0;this.media=false;
    for(const id of ECU_IDS)this.transition(id,'OFF','Ignition off');
    this.updateElectrical();
  }
  replace(id,vendor) {
    assert(compatible(id,vendor),'Supplier does not satisfy required interfaces');
    assert(this.ecus[id].state==='OFF'||this.ecus[id].state==='SUSPENDED','Suspend or power off ECU before replacement');
    const from=this.ecus[id].vendor;this.ecus[id].vendor=vendor;
    this.record('replacement',{ecu:id,from,to:vendor,message:'Interface compatibility admitted'});
  }
  setFault(bus,enabled) {
    assert(TRANSPORTS.includes(bus)&&typeof enabled==='boolean','Invalid transport fault');
    if(enabled)this.faults.add(bus);else this.faults.delete(bus);
    this.record('fault',{bus,enabled});
  }
  updateElectrical() {
    for(const id of ECU_IDS) {
      const e=this.ecus[id],on=e.state!=='OFF',active=['ACTIVE','BOOTING','WAKING'].includes(e.state);
      e.voltage=on?12.4:0;e.power=on?+(VENDORS[e.vendor].watts*(active?1:0.12)).toFixed(2):0;
      e.current=on?+(e.power/e.voltage).toFixed(3):0;
      e.temperature=+(22+e.power*0.8).toFixed(1);
      this.record('electrical',{ecu:id,voltageV:e.voltage,currentA:e.current,powerW:e.power,temperatureC:e.temperature});
    }
  }
  tick() {
    this.time+=100;
    if(this.mode==='STARTING'){
      this.mode='RUNNING';
      for(const id of ECU_IDS)this.transition(id,'ACTIVE','Boot complete');
      if(!this.media)this.transition('infotainment','SUSPENDED','No media demand after boot');
    } else for(const id of ECU_IDS)if(this.ecus[id].state==='WAKING')this.transition(id,'ACTIVE','Wake complete');
    if(this.mode==='RUNNING')this.speed=+clamp(this.speed+this.throttle*0.5-0.05,0,45).toFixed(2);
    this.updateElectrical();
    for(const [bus,source,destination,signal] of routes){
      if(this.ecus[source].state!=='ACTIVE'||this.ecus[destination].state!=='ACTIVE')continue;
      const value=signal==='vehicle.speed'?this.speed:signal==='network.link'?1:signal==='body.status'?1:signal==='body.command'?0:1;
      const frame={bus,source,destination,signal,value};
      this.record('frame',{...frame,action:'SEND'});
      if(this.faults.has(bus))this.record('frame',{...frame,action:'DROP'});
      else {
        this.record('frame',{...frame,action:'RECEIVE'});
        this.record('signal',{ecu:destination,source,bus,signal,value});
      }
    }
    return this.snapshot();
  }
  snapshot() {
    return {timeMs:this.time,mode:this.mode,speed:this.speed,throttle:this.throttle,media:this.media,
      ecus:ECU_IDS.map(id=>({...this.ecus[id]})),faults:[...this.faults],dropped:this.dropped,sequence:this.sequence};
  }
  exportLog(){return {schema:'zarc.virtual-vehicle-log/1',source:'SYNTHETIC_BEHAVIOURAL',capacity:this.capacity,dropped:this.dropped,events:this.log.map(r=>({...r}))};}
}
