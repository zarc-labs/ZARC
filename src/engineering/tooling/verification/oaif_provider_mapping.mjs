// SPDX-License-Identifier: MIT
// Offline synthetic review only; never authorizes or invokes a provider.
import {createHash} from 'node:crypto';

export function compileProviderMapping(mapping, compileDependencyResolver){
 const require=ok=>{if(!ok)throw new TypeError("invalid local provider review mapping");};
 const plain=o=>o!==null&&typeof o==="object"&&!Array.isArray(o)&&Object.getPrototypeOf(o)===Object.prototype;
 const keys=(o,k)=>plain(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
 const token=x=>typeof x==="string"&&x.length<=96&&/^[A-Za-z][A-Za-z0-9._/-]*$/.test(x)&&!/\s/.test(x);
 const digest=x=>typeof x==="string"&&x.length===64&&/^[a-f0-9]{64}$/.test(x);
 const uint=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
 const rev=x=>typeof x==="string"&&/^(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})$/.test(x)&&!/\s/.test(x)&&x.split(".").every(n=>Number(n)<=65535);
 const fields=["peer","version","direction","role_mask","mandatory","realized","limit","semantics"];
 const mask=(a,b)=>(BigInt(a)&BigInt(b))===BigInt(b);
 const profile=p=>keys(p,fields)&&uint(p.peer,0,5)&&uint(p.version,1,65535)&&uint(p.direction,1,3)&&["role_mask","mandatory","limit","semantics"].every(k=>uint(p[k],1,4294967295))&&uint(p.realized,0,4294967295)&&mask(p.mandatory,p.realized);
 const copy=x=>JSON.parse(JSON.stringify(x));
 require(keys(mapping,["schema","scope","contract","revision","digest","representation","feature_bits","local_profile"])&&mapping.schema==="zarc.oaif-provider-mapping-review/1"&&mapping.scope==="SYNTHETIC_REVIEW_ONLY"&&token(mapping.contract)&&rev(mapping.revision)&&digest(mapping.digest)&&keys(mapping.representation,["id","digest"])&&token(mapping.representation.id)&&digest(mapping.representation.digest)&&profile(mapping.local_profile)&&Array.isArray(mapping.feature_bits)&&mapping.feature_bits.length>=1&&mapping.feature_bits.length<=32&&typeof compileDependencyResolver==="function");
 const m=copy(mapping),p=m.local_profile;
 const names=new Set(),bits=new Set();let combined=0n;
 for(const f of m.feature_bits){
  require(keys(f,["id","bit"])&&token(f.id)&&uint(f.bit,0,31)&&!names.has(f.id)&&!bits.has(f.bit));
  names.add(f.id);bits.add(f.bit);combined|=1n<<BigInt(f.bit);
 }
 require(combined===BigInt(p.mandatory));
 const features=[...names].sort(),offered=m.feature_bits.filter(f=>(BigInt(p.realized)&(1n<<BigInt(f.bit)))!==0n).map(f=>f.id).sort();
 const resolver=compileDependencyResolver({format:"oaif.dependency-review/1",status:"REVIEW_ONLY",normative_admission:false,contracts:[{id:m.contract,revisions:[{revision:m.revision,digest:m.digest,representations:[m.representation],features,dependencies:[]}]}]});
 function refuse(status){return {status,scope:"SYNTHETIC_REVIEW_ONLY",normative_admission:false,authorization:"NOT_GRANTED"};}
 function preview(localProfiles,request,remote){
  if(!Array.isArray(localProfiles)||localProfiles.length<1||localProfiles.length>4||!Array.from(localProfiles).every(profile)||new Set(localProfiles.map(x=>x.peer+":"+x.version)).size!==localProfiles.length||!keys(request,["roles","direction"])||!uint(request.roles,1,4294967295)||!uint(request.direction,1,3))return refuse("INVALID");
  const actual=localProfiles.find(x=>x.peer===p.peer&&x.version===p.version);
  if(!actual||!fields.every(k=>actual[k]===p[k]))return refuse("LOCAL_IDENTITY_MISMATCH");
  if(p.realized!==p.mandatory)return refuse("LOCAL_FEATURES_MISSING");
  if(!mask(p.role_mask,request.roles))return refuse("LOCAL_ROLE_REFUSED");
  if(p.direction!==3&&p.direction!==request.direction)return refuse("LOCAL_DIRECTION_REFUSED");
  // The left endpoint is derived from the exact selected native profile;
  // the other endpoint is independently supplied. No I/O is performed.
  const left={contracts:[{id:m.contract,revisions:[{revision:m.revision,digest:m.digest,representations:[m.representation],offered,required:features}]}]};
  const result=resolver.resolve(left,remote,[{contract:m.contract,revisions:[m.revision],features}]);
  if(result.status!=="OK")return refuse("NEGOTIATION_"+result.status);
  const plan=result.plan;
  if(!Array.isArray(plan)||plan.length!==1)return refuse("PLAN_MISMATCH");
  const row=plan[0];
  if(row.contract!==m.contract||row.revision!==m.revision||row.digest!==m.digest||row.representation?.id!==m.representation.id||row.representation?.digest!==m.representation.digest||JSON.stringify(row.features)!==JSON.stringify(features)||!Array.isArray(row.dependencies)||row.dependencies.length!==0)return refuse("PLAN_MISMATCH");
  return {...refuse("LOCAL_PREVIEW_INPUT"),negotiated:copy(row),feature_mask:p.mandatory,native_request:{expected:copy(p),roles:request.roles,direction:request.direction},native_execution:"NOT_RUN"};
 }
 return Object.freeze({preview});
}

export const sha256=bytes=>createHash("sha256").update(bytes).digest("hex");

// Exact-byte verification before parsing; expected pin is supplied separately.
// This checks consistency, not authenticity or clearance of a mapping.
export function compilePinnedProviderMapping(mappingBytes,expectedMappingSha256,contractBytes,representationBytes,factory){
 const inputs=[mappingBytes,contractBytes,representationBytes];
 if(inputs.some(b=>!(b instanceof Uint8Array)||b.byteLength===0||b.byteLength>1024*1024)||
    typeof expectedMappingSha256!=="string"||! /^[a-f0-9]{64}$/.test(expectedMappingSha256))
  throw new TypeError("invalid review artifact input");
 const [raw,contract,representation]=inputs.map(b=>Buffer.from(b));
 if(sha256(raw)!==expectedMappingSha256)throw new TypeError("mapping digest mismatch");
 let mapping;
 try{mapping=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));}
 catch{throw new TypeError("invalid mapping JSON");}
 if(mapping?.digest!==sha256(contract)||mapping?.representation?.digest!==sha256(representation))
  throw new TypeError("contract or representation digest mismatch");
 return compileProviderMapping(mapping,factory);
}
