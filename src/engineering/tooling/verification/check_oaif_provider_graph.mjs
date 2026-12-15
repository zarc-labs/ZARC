// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {compileProviderMapping,sha256} from './oaif_provider_mapping.mjs';
import {compileProviderGraph,compilePinnedProviderGraph} from './oaif_provider_graph.mjs';
const OAIF_COMMIT="3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01",RESOLVER_BLOB="e6b1d566ea4eeb650b9927ca114dd3875204da77";
function runCases(compile,factory,single,makeDigest){
 const check=(ok,id)=>{if(!ok)throw Error(id);},copy=x=>JSON.parse(JSON.stringify(x));
 const ids=["app","core","telemetry","spare"];
 const dep=(contract,features=[],when_feature=null)=>({contract,revisions:["1.0.0"],features,when_feature});
 const entries=ids.map((id,i)=>({mapping:{schema:"zarc.oaif-provider-mapping-review/1",scope:"SYNTHETIC_REVIEW_ONLY",contract:id,revision:"1.0.0",digest:makeDigest("contract:"+id),representation:{id:"synthetic-json",digest:makeDigest("representation:"+id)},feature_bits:[{id:i===0?"trace":"sample",bit:i===2?31:0}],local_profile:{peer:4,version:i+1,direction:2,role_mask:3,mandatory:i===2?2147483648:1,realized:i===2?2147483648:1,limit:16,semantics:i+1}},dependencies:id==="app"?[dep("core",["sample"]),dep("telemetry",["sample"],"trace")]:id==="telemetry"?[dep("core",["sample"])]:[]}));
 const graph={schema:"zarc.oaif-provider-graph-review/1",scope:"SYNTHETIC_REVIEW_ONLY",entries};
 const local=entries.map(e=>e.mapping.local_profile),requests=ids.map(contract=>({contract,roles:3,direction:2}));
 const remote={contracts:entries.map(({mapping:m})=>({id:m.contract,revisions:[{revision:m.revision,digest:m.digest,representations:[m.representation],offered:m.feature_bits.map(f=>f.id),required:[]}]}))};
 const roots=[{contract:"app",revisions:["1.0.0"],features:["trace"]}];
 const engine=compile(graph,factory,single);
 const before=JSON.stringify({graph,local,requests,remote,roots});
 let cases=0;
 // Every nonempty root subset, compared with independently specified closure.
 const closure={app:["app","core","telemetry"],core:["core"],telemetry:["core","telemetry"],spare:["spare"]};
 for(let subset=1;subset<16;subset++){
  const chosen=ids.filter((_,i)=>subset&(1<<i)),rs=chosen.map(contract=>({contract,revisions:["1.0.0"],features:[]}));
  const result=engine.preview(local,requests,remote,rs);
  const expected=[...new Set(chosen.flatMap(id=>closure[id]))].sort();
  check(result.status==="LOCAL_GRAPH_PREVIEW_INPUT"&&result.authorization==="NOT_GRANTED"&&result.normative_admission===false&&result.native_execution==="NOT_RUN","subset "+subset);
  check(JSON.stringify(result.plan.map(r=>r.contract).sort())===JSON.stringify(expected),"closure "+subset);
  check(result.plan.every((r,i)=>r.dependencies.every(d=>result.plan.slice(0,i).some(x=>x.contract===d))),"order "+subset);
  check(result.native_requests.every((n,i)=>n.contract===result.plan[i].contract&&n.request.expected.version===ids.indexOf(n.contract)+1),"native order");
  if(expected.includes("telemetry"))check(result.native_requests.find(n=>n.contract==="telemetry").feature_mask===2147483648,"high bit");
  cases++;
 }
 const negatives=[
 [r=>r.contracts=r.contracts.filter(c=>c.id!=="core"),"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts=r.contracts.filter(c=>c.id!=="telemetry"),"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts[1].revisions[0].digest="f".repeat(64),"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts[2].revisions[0].representations[0].digest="f".repeat(64),"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts[2].revisions[0].offered=[],"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts[0].revisions[0].offered=[],"NEGOTIATION_NO_SOLUTION"],
 [r=>r.contracts.push(r.contracts[0]),"NEGOTIATION_INVALID"],
 [r=>r.contracts[0].revisions[0].required=["missing"],"NEGOTIATION_INVALID"]
 ];
 for(const [fn,status] of negatives){const r=copy(remote);fn(r);const out=engine.preview(local,requests,r,roots);check(out.status===status&&!Object.hasOwn(out,"native_requests"),status);cases++;}
 const localBad=[
  [p=>p[1].semantics++,"LOCAL_IDENTITY_MISMATCH"],
  [p=>p.pop(),"LOCAL_IDENTITY_MISMATCH"],
  [p=>p[3]=p[0],"INVALID"]
 ];
 for(const [fn,status] of localBad){const p=copy(local);fn(p);check(engine.preview(p,requests,remote,roots).status===status,status);cases++;}
 const reqBad=[
  [r=>r[1].roles=4,"LOCAL_ROLE_REFUSED"],
  [r=>r[2].direction=1,"LOCAL_DIRECTION_REFUSED"],
  [r=>r[3].roles=0,"INVALID"],
  [r=>r[2]=r[0],"INVALID"],
  [r=>r.pop(),"INVALID"]
 ];
 for(const [fn,status] of reqBad){const r=copy(requests);fn(r);check(engine.preview(local,r,remote,roots).status===status,status);cases++;}
 for(const [rs,limit,status] of [[roots,1,"NEGOTIATION_LIMIT"],[roots,0,"NEGOTIATION_INVALID"],[[],4096,"NEGOTIATION_INVALID"],[[{contract:"missing",revisions:["1.0.0"],features:[]}],4096,"NEGOTIATION_NO_SOLUTION"],[[{contract:"app",revisions:["2.0.0"],features:[]}],4096,"NEGOTIATION_NO_SOLUTION"]]){
  check(engine.preview(local,requests,remote,rs,limit).status===status,status);cases++;
 }
 const cycle=copy(graph);cycle.entries[1].dependencies=[dep("app",["trace"])];
 check(compile(cycle,factory,single).preview(local,requests,remote,roots).status==="NEGOTIATION_NO_SOLUTION","cycle");cases++;
 const bad=[
  g=>g.scope="PRODUCTION",g=>g.entries=[],g=>g.entries.push(g.entries[0]),g=>g.entries[1].mapping.contract="app",
  g=>g.entries[1].mapping.local_profile.version=1,g=>g.entries[0].dependencies=[dep("missing")],
  g=>g.entries[0].dependencies=[dep("core",["missing"])],g=>g.entries[0].dependencies=[dep("core",[],"unknown")],
  g=>g.entries[0].dependencies.push(g.entries[0].dependencies[0]),g=>g.entries[0].mapping.feature_bits[0].bit=32
 ];
 for(const fn of bad){const g=copy(graph);fn(g);let refused=false;try{compile(g,factory,single);}catch(e){if(!(e instanceof TypeError))throw e;refused=true;}check(refused,"bad graph");cases++;}
 check(JSON.stringify({graph,local,requests,remote,roots})===before,"mutation");cases++;
 const g=copy(graph),isolated=compile(g,factory,single);g.entries[0].mapping.local_profile.limit=99;
 const success=isolated.preview(local,requests,remote,roots);success.native_requests[0].request.expected.limit=100;
 check(isolated.preview(local,requests,remote,roots).native_requests[0].request.expected.limit===16,"isolation");cases++;
 return {cases,graph,local,requests,remote,roots};
}
const [arg,...extra]=process.argv.slice(2);
if(!arg||extra.length)throw Error("usage: node check_oaif_provider_graph.mjs <trusted OAIF checkout>");
const root=resolve(arg),git=(...args)=>execFileSync("git",args,{cwd:root,encoding:"utf8"}).trim();
if(git("rev-parse","HEAD")!==OAIF_COMMIT||git("status","--porcelain","--untracked-files=all"))throw Error("exact clean OAIF checkout required");
const path=resolve(root,"conformance/dependency_negotiation.mjs"),source=readFileSync(path);
if(createHash("sha1").update("blob "+source.length+"\0").update(source).digest("hex")!==RESOLVER_BLOB)throw Error("resolver blob drift");
const {compileDependencyResolver:factory}=await import(pathToFileURL(path).href);
const bytes=s=>Buffer.from(s,"utf8");
const {cases,graph,local,requests,remote,roots}=runCases(compileProviderGraph,factory,compileProviderMapping,s=>sha256(bytes(s)));
const artifacts=graph.entries.map(({mapping:m})=>({contract:m.contract,contractBytes:bytes("contract:"+m.contract),representationBytes:bytes("representation:"+m.contract)}));
const raw=bytes(JSON.stringify(graph)),pin=sha256(raw);
const make=(r=raw,p=pin,a=artifacts)=>compilePinnedProviderGraph(r,p,a,factory);
assert.equal(make().preview(local,requests,remote,roots).status,"LOCAL_GRAPH_PREVIEW_INPUT");
assert.throws(()=>make(raw,"0".repeat(64)),TypeError);
assert.throws(()=>make(raw,pin,artifacts.slice(1)),TypeError);
assert.throws(()=>make(raw,pin,[artifacts[0],...artifacts.slice(0,3)]),TypeError);
assert.throws(()=>make(raw,pin,[{...artifacts[0],contractBytes:bytes("changed")},...artifacts.slice(1)]),TypeError);
assert.throws(()=>make(raw,pin,[{...artifacts[0],representationBytes:bytes("changed")},...artifacts.slice(1)]),TypeError);
const malformed=Buffer.from([255]);assert.throws(()=>make(malformed,sha256(malformed)),TypeError);
const pinnedEngine=make(),native_plans=[];
for(let root_mask=1;root_mask<16;root_mask++){
 const selected=graph.entries.filter((_,i)=>root_mask&(1<<i)).map(({mapping:m})=>({contract:m.contract,revisions:[m.revision],features:[]}));
 const result=pinnedEngine.preview(local,requests,remote,selected);
 assert.equal(result.status,"LOCAL_GRAPH_PREVIEW_INPUT");
 native_plans.push({root_mask,native_requests:result.native_requests});
}
console.log(JSON.stringify({status:"PASS",scope:"SYNTHETIC_REVIEW_ONLY",logic_cases:cases,byte_cases:7,native_plans,oaif_commit:OAIF_COMMIT,resolver_blob:RESOLVER_BLOB,graph_sha256:pin,native_execution:"NOT_RUN",authorization:"NOT_GRANTED",normative_admission:false}));
