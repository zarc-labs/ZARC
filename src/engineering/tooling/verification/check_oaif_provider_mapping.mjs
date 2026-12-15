// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {compileProviderMapping,compilePinnedProviderMapping,sha256} from './oaif_provider_mapping.mjs';

const OAIF_COMMIT="3ccaa7a41f660ab4ba79da8fa35d23bc502d4b01";
const RESOLVER_BLOB="e6b1d566ea4eeb650b9927ca114dd3875204da77";
function runCases(compile, factory, contractDigest, representationDigest){
 const check=(ok,id)=>{if(!ok)throw Error(id);},clone=x=>JSON.parse(JSON.stringify(x));
 const p={peer:4,version:1,direction:2,role_mask:3,mandatory:2147483649,realized:2147483649,limit:16,semantics:7};
 const mapping={schema:"zarc.oaif-provider-mapping-review/1",scope:"SYNTHETIC_REVIEW_ONLY",contract:"synthetic-provider",revision:"1.0.0",digest:contractDigest,representation:{id:"synthetic-json",digest:representationDigest},feature_bits:[{id:"sample",bit:0},{id:"trace",bit:31}],local_profile:p};
 const remote={contracts:[{id:mapping.contract,revisions:[{revision:mapping.revision,digest:mapping.digest,representations:[mapping.representation],offered:["sample","trace"],required:["trace"]}]}]};
 const before=JSON.stringify({mapping,remote}),engine=compile(mapping,factory);
 let cases=0;
 for(let roles=0;roles<8;roles++)for(let direction=0;direction<4;direction++){
  const result=engine.preview([p],{roles,direction},remote);
  const expected=!roles||!direction?"INVALID":(roles&3)!==roles?"LOCAL_ROLE_REFUSED":direction!==2?"LOCAL_DIRECTION_REFUSED":"LOCAL_PREVIEW_INPUT";
  check(result.status===expected&&result.authorization==="NOT_GRANTED"&&result.normative_admission===false,"role/direction "+roles+"/"+direction);
  if(expected==="LOCAL_PREVIEW_INPUT")check(result.feature_mask===2147483649&&result.native_request.roles===roles&&result.native_execution==="NOT_RUN"&&result.negotiated.digest===contractDigest&&result.negotiated.representation.digest===representationDigest,"preview fields");
  else check(!Object.hasOwn(result,"native_request"),"refusal contains preview");
  cases++;
 }
 const negatives=[
  [r=>r.contracts[0].revisions[0].digest="0".repeat(64),"NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].revisions[0].representations[0].digest="0".repeat(64),"NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].revisions[0].representations[0].id="other","NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].revisions[0].revision="2.0.0","NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].id="other","NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].revisions[0].offered=["trace"],"NEGOTIATION_NO_SOLUTION"],
  [r=>r.contracts[0].revisions[0].required=["missing"],"NEGOTIATION_INVALID"],
  [r=>r.contracts[0].revisions.push(r.contracts[0].revisions[0]),"NEGOTIATION_INVALID"],
  [r=>r.contracts[0].revisions[0].offered.push("trace"),"NEGOTIATION_INVALID"],
  [r=>r.contracts[0].revisions[0].digest="bad","NEGOTIATION_INVALID"]
 ];
 for(const [mutate,status] of negatives){const r=clone(remote);mutate(r);const out=engine.preview([p],{roles:1,direction:2},r);check(out.status===status&&!Object.hasOwn(out,"native_request"),status);cases++;}
 for(const field of ["peer","version","role_mask","limit","semantics","direction"]){
  const q={...p,[field]:p[field]+1};
  check(engine.preview([q],{roles:1,direction:2},remote).status==="LOCAL_IDENTITY_MISMATCH",field);cases++;
 }
 const incomplete=clone(mapping);incomplete.local_profile.realized=1;
 check(compile(incomplete,factory).preview([incomplete.local_profile],{roles:1,direction:2},remote).status==="LOCAL_FEATURES_MISSING","incomplete");cases++;
 check(engine.preview([p,p],{roles:1,direction:2},remote).status==="INVALID","duplicate profile");cases++;
 const bad=[
  m=>m.scope="PRODUCTION",m=>m.feature_bits[0].bit=31,m=>m.feature_bits[0].id="trace",m=>m.feature_bits.pop(),m=>m.feature_bits[0].bit=32,
  m=>m.local_profile.realized=2,m=>m.local_profile.mandatory=0,m=>m.representation.digest="bad",m=>m.revision="01.0.0",m=>m.extra=true
 ];
 for(const mutate of bad){const m=clone(mapping);mutate(m);let refused=false;try{compile(m,factory);}catch(e){if(!(e instanceof TypeError))throw e;refused=true;}check(refused,"bad mapping");cases++;}
 check(JSON.stringify({mapping,remote})===before,"input mutation");cases++;
 const isolated=clone(mapping),isolatedEngine=compile(isolated,factory);isolated.local_profile.limit=99;
 const success=isolatedEngine.preview([p],{roles:1,direction:2},remote);success.native_request.expected.limit=100;
 check(isolatedEngine.preview([p],{roles:1,direction:2},remote).native_request.expected.limit===16,"snapshot isolation");cases++;
 return {cases,mapping,remote};
}
const [rootArg,...extra]=process.argv.slice(2);
if(!rootArg||extra.length)throw Error("usage: node check_oaif_provider_mapping.mjs <trusted OAIF checkout>");
const root=resolve(rootArg),git=(...args)=>execFileSync("git",args,{cwd:root,encoding:"utf8"}).trim();
if(git("rev-parse","HEAD")!==OAIF_COMMIT||git("status","--porcelain","--untracked-files=all"))throw Error("exact clean OAIF checkout required");
const path=resolve(root,"conformance/dependency_negotiation.mjs"),bytes=readFileSync(path);
if(createHash("sha1").update("blob "+bytes.length+"\0").update(bytes).digest("hex")!==RESOLVER_BLOB)throw Error("resolver blob drift");
const {compileDependencyResolver:factory}=await import(pathToFileURL(path).href);
// Literal synthetic content; no actual product interface or representation claim.
const contract=Buffer.from("Synthetic provider contract for offline review only.\n");
const representation=Buffer.from("Synthetic JSON representation for offline review only.\n");
const result=runCases(compileProviderMapping,factory,sha256(contract),sha256(representation));
const mappingBytes=Buffer.from(JSON.stringify(result.mapping)),pin=sha256(mappingBytes);
const make=(b=mappingBytes,p=pin,c=contract,r=representation)=>compilePinnedProviderMapping(b,p,c,r,factory);
const engine=make();
const handoff=engine.preview([result.mapping.local_profile],{roles:3,direction:2},result.remote);
assert.equal(handoff.status,"LOCAL_PREVIEW_INPUT");
assert.throws(()=>make(mappingBytes,"0".repeat(64)),TypeError);
assert.throws(()=>make(Buffer.concat([mappingBytes,Buffer.from(" ")])),TypeError);
assert.throws(()=>make(mappingBytes,pin,Buffer.from("changed")),TypeError);
assert.throws(()=>make(mappingBytes,pin,contract,Buffer.from("changed")),TypeError);
const malformed=Buffer.from([0xff]);assert.throws(()=>make(malformed,sha256(malformed)),TypeError);
assert.throws(()=>make(Buffer.alloc(1024*1024+1)),TypeError);
console.log(JSON.stringify({scope:"SYNTHETIC_REVIEW_ONLY",oaif_commit:OAIF_COMMIT,resolver_blob:RESOLVER_BLOB,cases:result.cases+7,mapping_sha256:pin,contract_sha256:sha256(contract),representation_sha256:sha256(representation),status:"PASS",authorization:"NOT_GRANTED",native_execution:"NOT_RUN",normative_admission:false,native_request:handoff.native_request}));
