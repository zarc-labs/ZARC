# SPDX-License-Identifier: Apache-2.0
"""Selected software compatibility admission for integrated processor domains."""
from dataclasses import dataclass
from copy import deepcopy
from hashlib import sha256
import json
import re

KINDS=('device','reset','clock','memory','boot-image','dma')
MAX_DOMAINS=32
MAX_RESOURCES=512
MAX_EPOCH=(1<<63)-1


def identity(v):
    if type(v) is not str or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',v) is None:
        raise ValueError('allocated identity required')
    return v


def digest(v):
    if type(v) is not str or re.fullmatch(r'[0-9a-f]{64}',v) is None:
        raise ValueError('exact image digest required')
    return v


@dataclass(frozen=True)
class Domain:
    id: str
    firmware_version: str
    image_sha256: str
    dependencies: tuple[tuple[str,str],...]

    def __post_init__(self):
        identity(self.id)
        identity(self.firmware_version)
        digest(self.image_sha256)
        if type(self.dependencies) is not tuple or len(self.dependencies)>MAX_DOMAINS:
            raise ValueError('bounded dependency inventory required')
        seen=set()
        for edge in self.dependencies:
            if type(edge) is not tuple or len(edge)!=2:
                raise ValueError('versioned dependency required')
            peer,version=map(identity,edge)
            if peer==self.id or peer in seen:
                raise ValueError('duplicate or self dependency')
            seen.add(peer)


@dataclass(frozen=True)
class Resource:
    kind: str
    id: str
    owner: str

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError('unsupported ownership kind')
        identity(self.id)
        identity(self.owner)


class Composition:
    """Single serialized owner; observed initialization supplied by trusted boundary."""
    def __init__(self, revision, domains, resources, standbys=()):
        identity(revision)
        if type(domains) is not tuple or not 1<=len(domains)<=MAX_DOMAINS:
            raise ValueError('domain inventory required')
        if type(resources) is not tuple or not 1<=len(resources)<=MAX_RESOURCES:
            raise ValueError('ownership inventory required')
        self._domains={}
        self._resources={}
        for d in domains:
            if type(d) is not Domain or d.id in self._domains:
                raise ValueError('duplicate or invalid domain')
            self._domains[d.id]=d
        for d in domains:
            for peer,version in d.dependencies:
                if peer not in self._domains or self._domains[peer].firmware_version!=version:
                    raise ValueError('incompatible firmware dependency')
        def visit(key,stack,done):
            if key in stack:
                raise ValueError('cyclic initialization dependency')
            if key in done:
                return
            stack.add(key)
            for peer,_ in self._domains[key].dependencies:
                visit(peer,stack,done)
            stack.remove(key)
            done.add(key)
        done=set()
        for key in self._domains:
            visit(key,set(),done)
        for r in resources:
            if type(r) is not Resource or r.owner not in self._domains or (r.kind,r.id) in self._resources:
                raise ValueError('unresolved or competing resource ownership')
            self._resources[r.kind,r.id]=r.owner
        for d in domains:
            owned={kind for (kind,_),owner in self._resources.items() if owner==d.id}
            if owned!=set(KINDS):
                raise ValueError('incomplete selected domain ownership')
        self._states={key:dict(epoch=0,ready=False,evidence=None,dependency_epochs={}) for key in self._domains}
        self._standbys={}
        if type(standbys) is not tuple:
            raise ValueError('invalid failover allocation')
        for pair in standbys:
            if type(pair) is not tuple or len(pair)!=2:
                raise ValueError('invalid failover allocation')
            primary,standby=pair
            if primary not in self._domains or standby not in self._domains:
                raise ValueError('unresolved failover domain')
            if primary==standby:
                raise ValueError('self failover')
            if primary in self._standbys or standby in self._standbys.values():
                raise ValueError('duplicate failover authority')
            self._standbys[primary]=standby
        for start in self._standbys:
            seen,node=set(),start
            while node in self._standbys and node not in seen:
                seen.add(node)
                node=self._standbys[node]
            if node in seen:
                raise ValueError('cyclic failover authority')
        self._failovers=0
        self._manifest=dict(schema='zarc.processor-domain/1',revision=revision,
            domains=[dict(id=d.id,version=d.firmware_version,image_sha256=d.image_sha256,
                          dependencies=sorted(d.dependencies)) for d in sorted(domains,key=lambda x:x.id)],
            ownership=[dict(kind=k[0],id=k[1],owner=v) for k,v in sorted(self._resources.items())])
        self.manifest_sha256=sha256(json.dumps(self._manifest,sort_keys=True,separators=(',',':')).encode()).hexdigest()

    @property
    def manifest(self):
        return deepcopy(self._manifest)

    def _available(self, key, memo):
        if key not in memo:
            state=self._states[key]
            memo[key]=state['ready'] and all(
                state['dependency_epochs'].get(peer)==self._states[peer]['epoch']
                and self._available(peer,memo) for peer,_ in self._domains[key].dependencies)
        return memo[key]

    def initialize(self,domain,*,version,image_sha256,evidence_sha256,trusted):
        d=self._domains.get(identity(domain))
        if trusted is not True or d is None or (version,image_sha256)!=(d.firmware_version,d.image_sha256):
            raise ValueError('incompatible or untrusted initialization')
        digest(evidence_sha256)
        s=self._states[domain]
        if self._available(domain,{}) or s['epoch']==MAX_EPOCH or any(
                not self._available(p,{}) for p,_ in d.dependencies):
            raise ValueError('initialization prerequisites unavailable')
        s.update(epoch=s['epoch']+1,ready=True,evidence=evidence_sha256,
                 dependency_epochs={p:self._states[p]['epoch'] for p,_ in d.dependencies})
        return s['epoch']

    def lose(self,domain,epoch,*,trusted):
        s=self._states.get(identity(domain))
        if trusted is not True or s is None or type(epoch) is not int or epoch!=s['epoch'] or not s['ready']:
            return False
        s.update(ready=False,evidence=None,dependency_epochs={})
        return True

    def failover(self,primary,*,trusted):
        """Transfer a lost primary's resource ownership to its declared standby.

        The standby takes ownership in a non-actuating state: it is unavailable
        until it re-initializes against the trusted boundary. Failover authority
        is the declared allocation, not a runtime decision; redundant peer
        synchronization, partition handling and approved physical timing remain
        external obligations.
        """
        if trusted is not True:
            raise ValueError('untrusted failover')
        key=identity(primary)
        if key not in self._domains:
            raise ValueError('unknown failover domain')
        if key not in self._standbys:
            raise ValueError('no declared failover authority')
        if self._states[key]['ready']:
            raise ValueError('primary still authoritative')
        standby=self._standbys[key]
        owned=[resource for resource,owner in self._resources.items() if owner==key]
        if not owned:
            raise ValueError('no resources remain under the failed primary')
        for resource in owned:
            self._resources[resource]=standby
        self._states[standby].update(ready=False,evidence=None,dependency_epochs={})
        self._failovers+=1
        return {'schema':'zarc.domain-failover/1','primary':key,'standby':standby,
                'transferred_resources':len(owned),'standby_state':'NON_ACTUATING',
                'acceptance':'NOT RUN'}

    def available(self,domain,epoch):
        s=self._states.get(identity(domain))
        if s is None or type(epoch) is not int or s['epoch']!=epoch:
            return False
        return self._available(domain,{})

    def report(self):
        return dict(manifest_sha256=self.manifest_sha256,domains={k:{**deepcopy(v),'available':self._available(k,{})} for k,v in self._states.items()},
                    current_ownership=[dict(kind=k[0],id=k[1],owner=v) for k,v in sorted(self._resources.items())],
                    failovers=self._failovers,
                    acceptance='NOT RUN')
