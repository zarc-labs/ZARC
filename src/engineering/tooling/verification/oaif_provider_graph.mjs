// SPDX-License-Identifier: Apache-2.0
import {compileProviderMapping,sha256} from './oaif_provider_mapping.mjs';

export function compileProviderGraph(graph,factory,single){
 const require=ok=>{if(!ok)throw new TypeError("invalid provider graph review");};
 const plain=o=>o!==null&&typeof o==="object"&&!Array.isArray(o)&&Object.getPrototypeOf(o)===Object.prototype;
 const keys=(o,k)=>plain(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
 const copy=x=>JSON.parse(JSON.stringify(x));
 const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const unique=a=>new Set(a).size===a.length;
 const profileKey=p=>p.peer+":"+p.version;
 require(keys(graph,["schema","scope","entries"])&&graph.schema==="zarc.oaif-provider-graph-review/1"&&graph.scope==="SYNTHETIC_REVIEW_ONLY"&&Array.isArray(graph.entries)&&graph.entries.length>=1&&graph.entries.length<=4&&typeof factory==="function"&&typeof single==="function");
 const entries=new Map(),catalogue=[],nativeKeys=[];
 for(const raw of graph.entries){
  require(keys(raw,["mapping","dependencies"])&&Array.isArray(raw.dependencies)&&raw.dependencies.length<=32);
  const localGate=single(raw.mapping,factory),m=copy(raw.mapping);
  require(!entries.has(m.contract));
  nativeKeys.push(profileKey(m.local_profile));
  const features=m.feature_bits.map(f=>f.id).sort();
  const dependencies=copy(raw.dependencies);
  const contract={id:m.contract,revisions:[{revision:m.revision,digest:m.digest,representations:[m.representation],features,dependencies}]};
  const endpoint={id:m.contract,revisions:[{revision:m.revision,digest:m.digest,representations:[m.representation],offered:features,required:features}]};
  catalogue.push(contract);
  entries.set(m.contract,{m,features,dependencies,endpoint,localGate});
 }
 require(unique(nativeKeys));
 const resolver=factory({format:"oaif.dependency-review/1",status:"REVIEW_ONLY",normative_admission:false,contracts:catalogue});
 const refuse=status=>({status,scope:"SYNTHETIC_REVIEW_ONLY",authorization:"NOT_GRANTED",normative_admission:false,native_execution:"NOT_RUN"});
 function preview(localProfiles,requests,remote,roots,maxStates=4096){
  if(!Array.isArray(requests)||requests.length!==entries.size||
     !Array.from(requests).every(r=>keys(r,["contract","roles","direction"])&&entries.has(r.contract))||
     !unique(requests.map(r=>r.contract)))return refuse("INVALID");
  // Deliberately strict: all declared mappings must match the supplied
  // local inventory and request policy, even if not selected by the roots.
  const gates=new Map();
  for(const [id,e] of entries){
   const r=requests.find(x=>x.contract===id);
   const gate=e.localGate.preview(localProfiles,{roles:r.roles,direction:r.direction},{contracts:[copy(e.endpoint)]});
   if(gate.status!=="LOCAL_PREVIEW_INPUT")return {...refuse(gate.status),refused_contract:id};
   gates.set(id,gate);
  }
  const left={contracts:[...entries.values()].map(e=>copy(e.endpoint))};
  const result=resolver.resolve(left,remote,roots,maxStates);
  if(result.status!=="OK")return refuse("NEGOTIATION_"+result.status);
  const plan=result.plan;
  if(!Array.isArray(plan)||plan.length<1||plan.length>entries.size)return refuse("PLAN_MISMATCH");
  const seen=new Set(),rows=new Map();
  for(const row of plan){
   if(!plain(row)||!entries.has(row.contract)||seen.has(row.contract))return refuse("PLAN_MISMATCH");
   const e=entries.get(row.contract),gate=gates.get(row.contract);
   const deps=[...new Set(e.dependencies.filter(d=>d.when_feature===null||e.features.includes(d.when_feature)).map(d=>d.contract))].sort();
   if(row.revision!==e.m.revision||row.digest!==e.m.digest||
      !equal(row.representation,e.m.representation)||!equal(row.features,e.features)||
      !equal(row.dependencies,deps)||!deps.every(d=>seen.has(d)))return refuse("PLAN_MISMATCH");
   // Recheck every active constraint against the already-selected dependency.
   for(const d of e.dependencies.filter(d=>d.when_feature===null||e.features.includes(d.when_feature))){
    const target=rows.get(d.contract);
    if(!target||!d.revisions.includes(target.revision)||!d.features.every(f=>target.features.includes(f)))return refuse("PLAN_MISMATCH");
   }
   rows.set(row.contract,copy(row));seen.add(row.contract);
  }
  if(!Array.isArray(roots)||!roots.every(r=>rows.has(r.contract)&&r.revisions.includes(rows.get(r.contract).revision)&&r.features.every(f=>rows.get(r.contract).features.includes(f))))return refuse("PLAN_MISMATCH");
  const reachable=new Set();
  function visit(id){if(reachable.has(id))return;reachable.add(id);for(const d of rows.get(id).dependencies)visit(d);}
  for(const r of roots)visit(r.contract);
  if(reachable.size!==rows.size)return refuse("PLAN_MISMATCH");
  return {...refuse("LOCAL_GRAPH_PREVIEW_INPUT"),plan:copy(plan),native_requests:plan.map(row=>({contract:row.contract,feature_mask:gates.get(row.contract).feature_mask,request:copy(gates.get(row.contract).native_request)}))};
 }
 return Object.freeze({preview});
}

// Independently supplied graph pin and exact synthetic artifact bytes.
export function compilePinnedProviderGraph(raw,pin,artifacts,factory){
 if(!(raw instanceof Uint8Array)||raw.length===0||raw.length>1024*1024||typeof pin!=="string"||!/^[a-f0-9]{64}$/.test(pin)||!Array.isArray(artifacts)||artifacts.length>4)throw new TypeError("invalid graph input");
 const bytes=Buffer.from(raw);
 if(sha256(bytes)!==pin)throw new TypeError("graph digest mismatch");
 let graph;
 try{graph=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));}catch{throw new TypeError("invalid graph JSON");}
 const engine=compileProviderGraph(graph,factory,compileProviderMapping);
 if(artifacts.length!==graph.entries.length)throw new TypeError("artifact inventory mismatch");
 for(const {mapping:m} of graph.entries){
  const found=artifacts.filter(a=>a&&a.contract===m.contract);
  if(found.length!==1)throw new TypeError("artifact inventory mismatch");
  const a=found[0];
  for(const [b,d] of [[a.contractBytes,m.digest],[a.representationBytes,m.representation.digest]]){
   if(!(b instanceof Uint8Array)||!b.length||b.length>1024*1024||sha256(Buffer.from(b))!==d)throw new TypeError("artifact digest mismatch");
  }
 }
 return engine;
}
