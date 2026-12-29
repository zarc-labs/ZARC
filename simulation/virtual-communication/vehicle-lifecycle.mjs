// SPDX-License-Identifier: Apache-2.0
// Deterministic behavioural E/E fixture. No firmware or electrical solver is executed.
import {validateAssembly,evaluateAssembly,validateDeviceInput,replaceAssemblyEcu} from './vehicle-composer.mjs';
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
// Illustrative policies. PNC numbers are fixture identifiers, not OEM CAN IDs.
export const NETWORK_POLICIES = Object.freeze({
  domain:Object.freeze({name:'Functional domains',groups:{0x01:['powertrain'],0x02:['body'],0x04:['infotainment']}}),
  zonal:Object.freeze({name:'Shared zonal power groups',groups:{0x01:['powertrain'],0x06:['body','infotainment']}}),
  baseline:Object.freeze({name:'Always-on comparison',groups:{0x01:['powertrain'],0x02:['body'],0x04:['infotainment']}})
});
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
  constructor({capacity=2000,policy='domain'}={}) {
    assert(Number.isSafeInteger(capacity)&&capacity>=100&&capacity<=100000,'Invalid retention capacity');
    assert(Object.hasOwn(NETWORK_POLICIES,policy),'Unknown network policy');
    this.capacity=capacity;this.policy=policy;this.assembly=null;this.reset();
  }
  reset() {
    this.time=0;this.sequence=0;this.mode='OFF';this.speed=0;this.throttle=0;
    this.log=[];this.dropped=0;this.faults=new Set();this.media=false;
    this.demands=new Set();this.idleSince=new Map();this.sleepSince=new Map();this.energyWh=0;this.baselineWh=0;this.deviceInputs={};
    this.ecus=Object.fromEntries(ECU_IDS.map(id=>[id,{id,vendor:'reference',state:'OFF',voltage:0,current:0,power:0,temperature:22}]));
    for(const n of this.assembly?.nodes??[])this.ecus[n.id].vendor=n.supplier;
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
    this.mode='STARTING';this.demands=new Set(['powertrain','body'].filter(id=>this.installed(id)));
    for(const id of ECU_IDS.filter(id=>this.installed(id)))this.transition(id,'BOOTING','Ignition on');
    return this.snapshot();
  }
  drive(throttle=0.6) {
    assert(this.mode==='RUNNING'||this.mode==='PARKED','Start the vehicle first');
    assert(Number.isFinite(throttle)&&throttle>=0&&throttle<=1,'Throttle must be 0–1');
    assert(this.installed('powertrain'),'Driving requires a powertrain ECU');
    this.mode='RUNNING';this.throttle=throttle;
    this.demands.add('powertrain');if(this.installed('body'))this.demands.add('body');
    this.reconcile();
  }
  park() {
    assert(this.mode==='RUNNING'||this.mode==='PARKED','Vehicle is not running');
    this.mode='PARKED';this.throttle=0;this.speed=0;this.media=false;
    this.demands.clear();this.reconcile(true);
  }
  setPolicy(policy) {
    assert(this.mode==='OFF'&&Object.hasOwn(NETWORK_POLICIES,policy),'Select a valid policy while ignition is off');
    this.policy=policy;this.record('network',{message:'Policy selected',policy});
  }
  installed(id){return !this.assembly||this.assembly.nodes.some(n=>n.id===id);}
  configure(plan) {
    assert(this.mode==='OFF','Power off before changing the architecture');
    this.assembly=validateAssembly(plan);this.reset();
    this.record('assembly',{message:'Validated virtual architecture installed',nodes:this.assembly.nodes.map(n=>n.id)});
  }
  clearAssembly() {
    assert(this.mode==='OFF','Power off before changing the architecture');
    this.assembly=null;this.reset();
  }
  setDeviceInput(id,value) {
    assert(this.assembly?.devices.includes(id),'Sensor is not installed');
    this.deviceInputs[id]=validateDeviceInput(id,value);
    this.record('peripheral',{device:id,message:'Sensor input changed',value});
  }
  desired() {
    const active=new Set(['gateway']);
    if(this.policy==='baseline')for(const id of ECU_IDS)if(this.installed(id))active.add(id);
    for(const group of Object.values(NETWORK_POLICIES[this.policy].groups))
      if(group.some(id=>this.demands.has(id)))for(const id of group)if(this.installed(id))active.add(id);
    return active;
  }
  reconcile(immediate=false) {
    const active=this.desired();
    for(const id of ECU_IDS){
      if(!this.installed(id))continue;
      const e=this.ecus[id];
      if(active.has(id)){
        this.idleSince.delete(id);this.sleepSince.delete(id);
        if(e.state==='SUSPENDED'||e.state==='POWERED_OFF'||e.state==='OFF')this.transition(id,'WAKING','Partial networking demand');
      } else if(e.state==='ACTIVE'||e.state==='WAKING'){
        if(!this.idleSince.has(id))this.idleSince.set(id,this.time);
        if(immediate||this.time-this.idleSince.get(id)>=500){
          this.transition(id,'SUSPENDED','Partial networking idle timeout');this.idleSince.delete(id);this.sleepSince.set(id,this.time);
        }
      } else if(e.state==='SUSPENDED'){
        if(!this.sleepSince.has(id))this.sleepSince.set(id,this.time);
        if(this.time-this.sleepSince.get(id)>=2000){
          this.transition(id,'POWERED_OFF','Virtual power domain gated');this.sleepSince.delete(id);
        }
      }
    }
  }
  wakeFrame(pnc,requested=null) {
    assert(this.mode!=='OFF'&&this.mode!=='STARTING','Vehicle must finish booting');
    assert(Number.isSafeInteger(pnc)&&pnc>0,'Invalid partial network cluster');
    const group=NETWORK_POLICIES[this.policy].groups[pnc];
    const accepted=!!group&&group.some(id=>this.installed(id))&&(!requested||group.includes(requested)&&this.installed(requested))&&!this.faults.has('CAN');
    this.record('network',{bus:'CAN',pnc,accepted,message:accepted?'Selective wake accepted':'Wake ignored'});
    if(!accepted)return false;
    for(const id of requested?[requested]:group.filter(id=>this.installed(id)))this.demands.add(id);
    this.media=this.demands.has('infotainment');this.reconcile();return true;
  }
  release(id) {
    assert(this.mode!=='OFF'&&this.mode!=='STARTING'&&ECU_IDS.includes(id)&&this.installed(id)&&id!=='gateway','Invalid release');
    assert(this.mode!=='RUNNING'||!['powertrain','body'].includes(id),'Driving demand must remain active');
    this.demands.delete(id);this.media=this.demands.has('infotainment');this.reconcile();
    this.record('network',{ecu:id,message:'Demand released'});
  }
  wake(id) {
    assert(this.mode!=='OFF'&&this.mode!=='STARTING','Vehicle must finish booting');
    assert(ECU_IDS.includes(id)&&this.installed(id),'Unknown ECU');
    if(id==='gateway')return;
    const entry=Object.entries(NETWORK_POLICIES[this.policy].groups).find(([,group])=>group.includes(id));
    assert(entry,'No wake cluster for ECU');
    assert(this.wakeFrame(Number(entry[0]),id),'CAN wake request blocked');
  }
  stop() {
    this.mode='OFF';this.throttle=0;this.speed=0;this.media=false;this.demands.clear();this.idleSince.clear();this.sleepSince.clear();
    for(const id of ECU_IDS)this.transition(id,'OFF','Ignition off');
    this.updateElectrical();
  }
  replace(id,vendor) {
    assert(ECU_IDS.includes(id)&&this.installed(id),'Unknown ECU');
    if(!this.assembly)assert(compatible(id,vendor),'Supplier does not satisfy required interfaces');
    assert(['OFF','SUSPENDED','POWERED_OFF'].includes(this.ecus[id].state),'Suspend or power off ECU before replacement');
    if(this.assembly)this.assembly=replaceAssemblyEcu(this.assembly,id,vendor);
    const from=this.ecus[id].vendor;this.ecus[id].vendor=vendor;
    this.record('replacement',{ecu:id,from,to:vendor,message:'Interface compatibility admitted'});
  }
  setFault(bus,enabled) {
    assert(TRANSPORTS.includes(bus)&&typeof enabled==='boolean','Invalid transport fault');
    if(enabled)this.faults.add(bus);else this.faults.delete(bus);
    this.record('fault',{bus,enabled});
  }
  updateElectrical() {
    for(const id of ECU_IDS.filter(id=>this.installed(id))) {
      const e=this.ecus[id],on=!['OFF','POWERED_OFF'].includes(e.state),active=['ACTIVE','BOOTING','WAKING'].includes(e.state);
      e.voltage=on?12.4:0;e.power=on?+(VENDORS[e.vendor].watts*(active?1:0.12)).toFixed(2):e.state==='POWERED_OFF'?0.05:0;
      e.current=e.power?+(e.power/12.4).toFixed(3):0;
      e.temperature=+(22+e.power*0.8).toFixed(1);
      this.record('electrical',{ecu:id,voltageV:e.voltage,currentA:e.current,powerW:e.power,temperatureC:e.temperature});
    }
  }
  tick() {
    this.time+=100;
    if(this.mode==='STARTING'){
      this.mode='RUNNING';
      for(const id of ECU_IDS.filter(id=>this.installed(id)))this.transition(id,'ACTIVE','Boot complete');
      this.reconcile(true);
    } else for(const id of ECU_IDS)if(this.ecus[id].state==='WAKING')this.transition(id,'ACTIVE','Wake complete');
    if(this.mode!=='OFF')this.reconcile();
    if(this.mode==='RUNNING')this.speed=+clamp(this.speed+this.throttle*0.5-0.05,0,45).toFixed(2);
    this.updateElectrical();
    const watts=Object.values(this.ecus).reduce((sum,e)=>sum+e.power,0);
    const baseline=this.mode==='OFF'?0:Object.values(this.ecus).filter(e=>this.installed(e.id)).reduce((sum,e)=>sum+VENDORS[e.vendor].watts,0);
    this.energyWh+=watts*0.1/3600;this.baselineWh+=baseline*0.1/3600;
    this.record('energy',{powerW:watts,baselineW:baseline,energyWh:this.energyWh,baselineWh:this.baselineWh});
    if(this.assembly){
      const active=ECU_IDS.filter(id=>this.ecus[id].state==='ACTIVE');
      for(const row of evaluateAssembly(this.assembly,{speed:this.speed,throttle:this.throttle,timeMs:this.time,active,deviceValues:this.deviceInputs})){
        const {kind,...data}=row;
        if(kind==='peripheral'){this.record('peripheral',data);this.record('signal',{...data,ecu:data.role});continue;}
        this.record('frame',{...data,action:'SEND'});
        if(this.faults.has(data.bus))this.record('frame',{...data,action:'DROP'});
        else {this.record('frame',{...data,action:'RECEIVE'});this.record('signal',{...data,ecu:data.destination});}
      }
    } else for(const [bus,source,destination,signal] of routes){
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
      ecus:ECU_IDS.filter(id=>this.installed(id)).map(id=>({...this.ecus[id]})),faults:[...this.faults],dropped:this.dropped,sequence:this.sequence,
      policy:this.policy,demands:[...this.demands],energyWh:this.energyWh,baselineWh:this.baselineWh,
      savedWh:this.baselineWh-this.energyWh};
  }
  exportLog(){return {schema:'zarc.virtual-vehicle-log/1',source:'SYNTHETIC_BEHAVIOURAL',capacity:this.capacity,dropped:this.dropped,events:this.log.map(r=>({...r}))};}
}
