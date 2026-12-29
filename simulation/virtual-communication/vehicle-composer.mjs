// SPDX-License-Identifier: Apache-2.0
// Closed, synthetic engineering catalog. Plans contain data only.
export const ROLES=Object.freeze(['gateway','powertrain','body','infotainment']);
export const PORTS=Object.freeze(['UART','CAN','ETHERNET','SOMEIP','ADC','GPIO','PWM']);
export const SUPPLIERS=Object.freeze({
  reference:{name:'Reference controller',ports:PORTS},
  alternate:{name:'Alternate controller',ports:PORTS},
  limited:{name:'CAN-only controller',ports:['CAN']}
});
export const DEVICES=Object.freeze({
  speed:{name:'Speed sensor',role:'powertrain',port:'ADC',direction:'input',signal:'vehicle.speed',unit:'m/s'},
  motor:{name:'Traction motor',role:'powertrain',port:'PWM',direction:'output',signal:'drive.command',unit:'ratio'},
  switch:{name:'Light switch',role:'body',port:'GPIO',direction:'input',signal:'light.request',unit:'bit'},
  lamp:{name:'Vehicle lamp',role:'body',port:'GPIO',direction:'output',signal:'light.command',unit:'bit'},
  temperature:{name:'Temperature sensor',role:'body',port:'ADC',direction:'input',signal:'climate.temperature',unit:'°C'},
  fan:{name:'Cabin fan',role:'body',port:'PWM',direction:'output',signal:'climate.fan',unit:'ratio'},
  voltage:{name:'Supply monitor',role:'body',port:'ADC',direction:'input',signal:'supply.voltage',unit:'V'},
  display:{name:'Media display',role:'infotainment',port:'UART',direction:'output',signal:'media.display',unit:'bit'}
});
export const INPUT_RANGES=Object.freeze({speed:[0,45],switch:[0,1],temperature:[-40,85],voltage:[0,16]});
export function validateDeviceInput(id,value) {
  const range=INPUT_RANGES[id];
  check(range&&Number.isFinite(value)&&value>=range[0]&&value<=range[1]&&(id!=='switch'||Number.isInteger(value)),
    'Invalid sensor input');
  return value;
}
export const USE_CASES=Object.freeze({
  driving:{name:'Vehicle driving',devices:['speed','motor'],links:[['powertrain','gateway','CAN','vehicle.speed','m/s']]},
  lighting:{name:'Exterior lighting',devices:['switch','lamp'],links:[['body','gateway','UART','light.request','bit']]},
  climate:{name:'Cabin climate',devices:['temperature','fan'],links:[['body','gateway','CAN','climate.temperature','°C']]},
  media:{name:'Media service',devices:['display'],links:[['gateway','infotainment','SOMEIP','media.service','bit'],['infotainment','gateway','ETHERNET','network.link','bit']]},
  supply:{name:'Supply monitoring',devices:['voltage'],links:[['body','gateway','CAN','supply.voltage','V']]}
});
const check=(ok,message)=>{if(!ok)throw Error(message);};
const unique=a=>[...new Set(a)];
const list=(value,allowed,label)=>{
  check(Array.isArray(value)&&value.every(x=>typeof x==='string'&&allowed.includes(x)),'Unknown '+label);
  return unique(value).sort();
};
export function composeArchitecture({useCases=[],devices=[],ecus=[],suppliers={},tuning={},deviceRoles={}}={}) {
  const selected=list(useCases,Object.keys(USE_CASES),'use case');
  const requested=list(devices,Object.keys(DEVICES),'device');
  const chosen=list(ecus,ROLES,'ECU');
  const installed=unique([...requested,...selected.flatMap(k=>USE_CASES[k].devices)]).sort();
  const assignments=Object.fromEntries(installed.map(id=>{
    const role=deviceRoles[id]??DEVICES[id].role;check(ROLES.includes(role),'Unknown device ECU for '+id);return [id,role];
  }));
  const roles=ROLES.filter(r=>r==='gateway'||chosen.includes(r)||installed.some(d=>assignments[d]===r||DEVICES[d].role===r));
  const links=selected.flatMap(k=>USE_CASES[k].links.map(([source,destination,bus,signal,unit])=>
    ({source,destination,bus,signal,unit})));
  for(const id of installed){
    const d=DEVICES[id],assigned=assignments[id];
    if(assigned!==d.role)links.push({source:d.direction==='input'?assigned:d.role,
      destination:d.direction==='input'?d.role:assigned,bus:'CAN',signal:d.signal,unit:d.unit});
  }
  // Connect independently selected controllers to the gateway management network.
  const connected=new Set(['gateway']);
  for(let i=0;i<roles.length;i++)for(const l of links){
    if(connected.has(l.source))connected.add(l.destination);
    if(connected.has(l.destination))connected.add(l.source);
  }
  for(const id of roles)if(!connected.has(id)){
    links.push({source:id,destination:'gateway',bus:'CAN',signal:'network.management',unit:'bit'});
    connected.add(id);
  }
  const peripherals=installed.map(id=>{
    const d=DEVICES[id],role=assignments[id];return {source:d.direction==='input'?id:role,
      destination:d.direction==='input'?role:id,bus:d.port,signal:d.signal,unit:d.unit,role};
  });
  const nodes=roles.map(id=>{
    const supplier=suppliers[id]??'reference';
    check(Object.hasOwn(SUPPLIERS,supplier),'Unknown supplier for '+id);
    const t=tuning[id]??{},gain=t.gain??1,offset=t.offset??0;
    check(Number.isFinite(gain)&&gain>=0&&gain<=2&&Number.isFinite(offset)&&offset>=-10&&offset<=10,'Invalid tuning for '+id);
    const ports=unique([...links.filter(l=>l.source===id||l.destination===id),...peripherals.filter(l=>l.role===id)].map(l=>l.bus)).sort();
    check(ports.every(p=>SUPPLIERS[supplier].ports.includes(p)),'Supplier lacks required ports for '+id);
    return {id,supplier,ports,tuning:{gain,offset}};
  });
  for(const l of links)check(roles.includes(l.source)&&roles.includes(l.destination),'Missing link endpoint');
  return {schema:'zarc.vehicle-assembly/1',selection:{useCases:selected,devices:requested,ecus:chosen,deviceRoles:assignments,
    suppliers:Object.fromEntries(nodes.map(n=>[n.id,n.supplier])),
    tuning:Object.fromEntries(nodes.map(n=>[n.id,n.tuning]))},nodes,devices:installed,links,peripherals,
    scope:'SYNTHETIC_BEHAVIOURAL'};
}
export function validateAssembly(plan) {
  check(plan?.schema==='zarc.vehicle-assembly/1','Unsupported assembly');
  const canonical=composeArchitecture(plan.selection);
  check(JSON.stringify(canonical)===JSON.stringify(plan),'Assembly differs from validated catalog');
  return canonical;
}
export function replaceAssemblyEcu(plan,role,supplier,tuning) {
  const p=validateAssembly(plan);check(p.nodes.some(n=>n.id===role),'ECU is not installed');
  return composeArchitecture({...p.selection,suppliers:{...p.selection.suppliers,[role]:supplier},
    tuning:{...p.selection.tuning,[role]:tuning??p.selection.tuning[role]}});
}
export function evaluateAssembly(plan,{speed=0,throttle=0,timeMs=0,active=[],deviceValues={}}={}) {
  const enabled=new Set(active),nodes=new Map(plan.nodes.map(n=>[n.id,n]));
  const raw={speed, motor:throttle,switch:1,lamp:1,temperature:22+2*Math.sin(timeMs/5000),
    fan:0.4,voltage:12.4,display:1};
  for(const [id,value] of Object.entries(deviceValues)){
    raw[id]=validateDeviceInput(id,value);
  }
  const transform=(role,v)=>{const t=nodes.get(role).tuning;return +(v*t.gain+t.offset).toFixed(3);};
  const result=[];
  for(const p of plan.peripherals)if(enabled.has(p.role)){
    const input=DEVICES[p.source];
    const output=p.destination==='lamp'?raw.switch:p.destination==='fan'?Math.max(0,Math.min(1,(raw.temperature-20)/10)):
      p.destination==='motor'?throttle:raw[p.destination];
    const value=input?transform(p.role,raw[p.source]):Math.max(0,Math.min(1,transform(p.role,output)));
    result.push({...p,value,kind:'peripheral'});
  }
  const values=new Map(result.filter(r=>DEVICES[r.source]).map(r=>[r.signal,r.value]));
  const signals={'vehicle.speed':speed,'light.request':1,'climate.temperature':raw.temperature,
    'supply.voltage':raw.voltage,'media.service':1,'network.link':1,
    'light.command':raw.switch,'drive.command':throttle,'climate.fan':Math.max(0,Math.min(1,(raw.temperature-20)/10)),
    'media.display':1,'network.management':1};
  for(const l of plan.links)if(enabled.has(l.source)&&enabled.has(l.destination)){
    const value=transform(l.source,values.get(l.signal)??signals[l.signal]??0);
    result.push({...l,value,kind:'frame'});
  }
  return result;
}
// Projection for the existing ZARC native topology runner. The companion
// assembly retains peripheral, transport and tuning details absent from v1.
export function exportPortableTopology(plan,sourceCommit,kind='EV') {
  const p=validateAssembly(plan);
  check(typeof sourceCommit==='string'&&/^[a-f0-9]{40}$/.test(sourceCommit),'Enter the exact 40-character ZARC commit');
  check(['EV','ICE','Hybrid','Commercial'].includes(kind),'Unknown vehicle kind');
  check(p.nodes.length>=2,'Native topology requires at least two ECUs');
  const pairs=new Set(),links=[];
  for(const l of p.links){
    const key=[l.source,l.destination].sort().join('/');
    if(!pairs.has(key)){pairs.add(key);links.push({from:l.source,to:l.destination,kind:'network'});}
  }
  return {schema:'zarc.studio-portable-topology/1',source_commit:sourceCommit,architecture:'domain',kind,
    nodes:p.nodes.map(n=>({id:n.id,enabled:true})),
    services:p.nodes.map(n=>({id:n.id+'-service',ecu:n.id,requires:[]})),links};
}
