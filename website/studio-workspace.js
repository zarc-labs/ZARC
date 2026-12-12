/* SPDX-License-Identifier: MIT */
(function () {
  'use strict';
  const schema = 'zarc.studio-functional-workspace/1';
  const limits = Object.freeze({gpio:1, adc:65535, dac:65535, pwm:10000, timer:2147483647});
  const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
  const fields = (x, expected) => object(x) && Object.keys(x).sort().join(',') === expected;
  const integer = (x, min, max) => Number.isSafeInteger(x) && x >= min && x <= max;
  const name = x => typeof x === 'string' && Array.from(x).length >= 1 && Array.from(x).length <= 64;
  const copy = x => JSON.parse(JSON.stringify(x));
  function require(ok, message) { if (!ok) throw new Error(message); }
  function validate(value, revision) {
    require(fields(value,'configuration,events,schema,source_commit') &&
      value.schema === schema && /^[0-9a-f]{40}$/.test(revision) &&
      value.source_commit === revision, 'Workspace schema or revision mismatch');
    require(Array.isArray(value.configuration) && value.configuration.length >= 1 &&
      value.configuration.length <= 64, 'Configure 1–64 ECUs');
    const ecus = new Map();
    for (const ecu of value.configuration) {
      require(fields(ecu,'id,isa,memory_bytes,peripherals') && name(ecu.id) &&
        !ecus.has(ecu.id), 'Invalid or duplicate ECU ID');
      require(['arm','riscv'].includes(ecu.isa) && integer(ecu.memory_bytes,1,2**40),
        'Unsupported ISA or memory allocation');
      require(object(ecu.peripherals) && Object.keys(ecu.peripherals).length >= 1 &&
        Object.keys(ecu.peripherals).length <= 128, 'Configure 1–128 peripherals per ECU');
      for (const [port,kind] of Object.entries(ecu.peripherals)) {
        require(name(port) && typeof kind === 'string' && Object.hasOwn(limits,kind),
          'Unsupported peripheral allocation');
      }
      ecus.set(ecu.id,ecu);
    }
    require(Array.isArray(value.events) && value.events.length <= 1024, 'Configure at most 1024 events');
    for (const event of value.events) {
      require(fields(event,'ecu,port,tick,value') && integer(event.tick,1,Number.MAX_SAFE_INTEGER),
        'Event tick must be a positive JavaScript-safe integer');
      const ecu = ecus.get(event.ecu);
      require(ecu && name(event.port) && Object.hasOwn(ecu.peripherals,event.port),
        'Event refers to an unallocated ECU or port');
      require(integer(event.value,0,limits[ecu.peripherals[event.port]]),'Invalid stimulus value');
    }
    return copy(value);
  }
  function fresh(revision) {
    return validate({schema, source_commit:revision, configuration:[
      {id:'body',isa:'arm',memory_bytes:65536,peripherals:{lamp:'gpio'}}
    ], events:[{tick:1,ecu:'body',port:'lamp',value:1}]},revision);
  }
  function addEcu(value, revision, id, isa, memory) {
    const next = validate(value, revision);
    next.configuration.push({id,isa,memory_bytes:memory,peripherals:{signal:'gpio'}});
    return validate(next,revision);
  }
  function removeEcu(value, revision, id) {
    const next = validate(value, revision);
    require(next.configuration.some(x => x.id === id),'Unknown ECU');
    require(!next.events.some(x => x.ecu === id),'Remove dependent stimuli before deleting ECU');
    next.configuration = next.configuration.filter(x => x.id !== id);
    return validate(next,revision);
  }
  function store(storage, revision) {
    require(/^[0-9a-f]{40}$/.test(revision),'Invalid source revision');
    const key='zarc.studio.functional/1:'+revision;
    return {
      save(value) {
        const raw=JSON.stringify(validate(value,revision));
        require(raw.length<=2000000,'Workspace exceeds local draft limit');
        storage.setItem(key,raw);
      },
      restore() {
        const raw=storage.getItem(key);
        if(raw===null)return null;
        require(raw.length<=2000000,'Workspace exceeds local draft limit');
        return validate(JSON.parse(raw),revision);
      },
      clear(){storage.removeItem(key);}
    };
  }
  function architecture(value, revision, nativeTopology) {
    if (nativeTopology) {
      // The exact fixture is validated by the controlled Python site generator.
      return {nodes:nativeTopology.ecus.map(x=>({id:x.role,label:x.target,detail:x})),
        links:nativeTopology.networks.flatMap(bus=>bus.members.map(id=>({id:bus.id,member:id}))),
        buses:nativeTopology.networks.map(x=>({id:x.id,label:x.protocol,detail:x}))};
    }
    const p=validate(value,revision);
    return {nodes:p.configuration.map(x=>({id:x.id,label:x.isa,detail:x})),links:[],buses:[]};
  }
  function addPeripheral(value,revision,id,port,kind){
    const next=validate(value,revision);
    const ecu=next.configuration.find(x=>x.id===id);
    require(ecu&&name(port)&&typeof kind==='string'&&Object.hasOwn(limits,kind),'Unknown ECU or invalid peripheral');
    require(!Object.hasOwn(ecu.peripherals,port),'Duplicate peripheral name');
    Object.defineProperty(ecu.peripherals,port,{value:kind,enumerable:true,writable:true,configurable:true});
    return validate(next,revision);
  }
  function removePeripheral(value,revision,id,port){
    const next=validate(value,revision);
    const ecu=next.configuration.find(x=>x.id===id);
    require(ecu&&Object.hasOwn(ecu.peripherals,port),'Unknown allocated peripheral');
    require(!next.events.some(x=>x.ecu===id&&x.port===port),'Remove dependent stimuli first');
    delete ecu.peripherals[port];
    return validate(next,revision);
  }
  function addEvent(value,revision,event){
    const next=validate(value,revision);
    next.events.push(event);
    return validate(next,revision);
  }
  function removeEvent(value,revision,index){
    const next=validate(value,revision);
    require(integer(index,0,next.events.length-1),'Unknown stimulus index');
    next.events.splice(index,1);
    return validate(next,revision);
  }
  // Derive the accessible topology inventory from exactly the same model as 3D.
  function architectureRows(layout) {
    const rows=[];
    for(const node of layout.nodes) {
      rows.push({key:'ecu:'+node.id,kind:'ECU',name:node.id,label:node.label,
        connections:layout.links.filter(x=>x.member===node.id).map(x=>x.id)});
    }
    for(const bus of layout.buses) {
      rows.push({key:'bus:'+bus.id,kind:'Network',name:bus.id,label:bus.label,
        connections:layout.links.filter(x=>x.id===bus.id).map(x=>x.member)});
    }
    return rows;
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={validate,fresh,addEcu,removeEcu,store,architecture,architectureRows,addEvent,removeEvent,addPeripheral,removePeripheral};
  if(typeof document==='undefined')return;
  const $=id=>document.getElementById(id);
  const root=$('workspace-editor');
  if(!root)return;
  const revision=root.dataset.revision;
  const nativeTopology=JSON.parse(root.dataset.nativeTopology);
  const configuration=$('workspace-ecus'), events=$('workspace-events');
  const status=$('workspace-status'), viewStatus=$('workspace-view-status'), storageStatus=$('workspace-storage-status');
  const mode=$('workspace-view-mode'), selection=$('workspace-selection'), details=$('workspace-details');
  const canvas=$('workspace-canvas'), exportButton=$('workspace-export');
  const yaw=$('workspace-yaw'), zoom=$('workspace-zoom');
  const inventory=$('workspace-inventory'), inventoryRows=$('workspace-inventory-rows');
  const inventoryStatus=$('workspace-inventory-status');
  function clearInventory(){
    inventory.hidden=true;inventoryRows.replaceChildren();
    inventoryStatus.textContent='Topology inventory unavailable until validation succeeds.';
  }
  function showInventory(){
    inventoryRows.replaceChildren();
    for(const item of architectureRows(layout)){
      const row=document.createElement('tr');
      for(const value of [item.kind,item.name,item.label,item.connections.join(', ')||'None declared']){
        const cell=document.createElement('td');cell.textContent=value;row.appendChild(cell);
      }
      const cell=document.createElement('td'), button=document.createElement('button');
      button.type='button';button.className='tool';button.textContent='Inspect';
      button.setAttribute('aria-label','Inspect '+item.kind+' '+item.name);
      button.addEventListener('click',()=>{selection.value=item.key;inspect();});
      cell.appendChild(button);row.appendChild(cell);inventoryRows.appendChild(row);
    }
    inventoryStatus.textContent=layout.nodes.length+' ECUs · '+layout.buses.length+
      ' networks · '+layout.links.length+' declared memberships. Execution NOT RUN.';
    inventory.hidden=false;
  }
  const eventEcu=$('workspace-event-ecu'), eventPort=$('workspace-event-port');
  const eventTick=$('workspace-event-tick'), eventValue=$('workspace-event-value');
  const eventAdd=$('workspace-event-add'), eventRows=$('workspace-event-rows');
  const eventList=$('workspace-event-list'), eventRange=$('workspace-event-range');
  const portAdd=$('workspace-port-add'), portRemove=$('workspace-port-remove');
  let authored=null;
  function setOptions(select,items){
    const prior=select.value;
    select.replaceChildren();
    for(const item of items){
      const option=document.createElement('option');option.value=item;option.textContent=item;
      select.appendChild(option);
    }
    if(items.includes(prior))select.value=prior;
  }
  function clearEvents(){
    authored=null;eventRows.replaceChildren();eventList.hidden=true;eventAdd.disabled=true;
    portAdd.disabled=true;portRemove.disabled=true;eventEcu.disabled=true;eventPort.disabled=true;
    eventEcu.replaceChildren();eventPort.replaceChildren();
    eventRange.textContent='Validate a functional workspace to edit stimuli.';
  }
  function eventPorts(){
    const ecu=authored&&authored.configuration.find(x=>x.id===eventEcu.value);
    setOptions(eventPort,ecu?Object.keys(ecu.peripherals):[]);
    eventBounds();
  }
  function eventBounds(){
    const ecu=authored&&authored.configuration.find(x=>x.id===eventEcu.value);
    const kind=ecu&&Object.hasOwn(ecu.peripherals,eventPort.value)?ecu.peripherals[eventPort.value]:null;
    eventAdd.disabled=!kind||mode.value!=='functional'||authored.events.length>=1024;
    portAdd.disabled=!ecu||mode.value!=='functional'||Object.keys(ecu.peripherals).length>=128;
    portRemove.disabled=!kind||mode.value!=='functional'||Object.keys(ecu.peripherals).length<=1||
      authored.events.some(x=>x.ecu===ecu.id&&x.port===eventPort.value);
    if(kind){eventValue.max=String(limits[kind]);eventRange.textContent=kind+' raw range: 0–'+limits[kind]+'.';}
    else{eventValue.removeAttribute('max');eventRange.textContent='No allocated peripheral selected.';}
  }
  function showEvents(value){
    if(mode.value!=='functional'){clearEvents();eventRange.textContent='Native fixture is read-only in this editor.';return;}
    authored=value;eventEcu.disabled=false;eventPort.disabled=false;
    setOptions(eventEcu,value.configuration.map(x=>x.id));eventPorts();
    eventRows.replaceChildren();
    for(const [index,event] of value.events.entries()){
      const row=document.createElement('tr');
      for(const field of [event.tick,event.ecu,event.port,event.value]){
        const cell=document.createElement('td');cell.textContent=String(field);row.appendChild(cell);
      }
      const cell=document.createElement('td'), button=document.createElement('button');
      button.type='button';button.className='tool';button.textContent='Remove';
      button.setAttribute('aria-label','Remove stimulus '+(index+1));
      button.addEventListener('click',()=>action(()=>apply(removeEvent(current(),revision,index))));
      cell.appendChild(button);row.appendChild(cell);eventRows.appendChild(row);
    }
    eventList.hidden=false;
  }
  let renderer=null, scene=null, camera=null, meshes=[], layout=null, contextLost=false;
  function current(){
    return validate({schema,source_commit:revision,configuration:JSON.parse(configuration.value),
      events:JSON.parse(events.value)},revision);
  }
  function apply(value){
    configuration.value=JSON.stringify(value.configuration,null,2);
    events.value=JSON.stringify(value.events,null,2);
    update();
  }
  function clearScene(){
    if(!scene)return;
    for(const child of [...scene.children]){
      if(child.geometry)child.geometry.dispose();
      if(child.material)child.material.dispose();
      scene.remove(child);
    }
    meshes=[];
  }
  function draw(){
    const T=window.THREE;
    if(!T||!layout||contextLost){canvas.hidden=true;viewStatus.textContent='3D unavailable; ECU details remain accessible.';return;}
    try{
      if(!renderer){
        renderer=new T.WebGLRenderer({canvas,antialias:true});
        scene=new T.Scene();scene.background=new T.Color(0x142436);
        camera=new T.PerspectiveCamera(42,1,.1,100);
      }
      clearScene();
      const list=[...layout.nodes,...layout.buses];
      const columns=Math.max(1,Math.ceil(Math.sqrt(list.length)));
      const rows=Math.ceil(list.length/columns);
      const positions=new Map();
      for(const [index,item] of list.entries()){
        const isBus=index>=layout.nodes.length;
        const x=(index%columns-(columns-1)/2)*1.6;
        const z=(Math.floor(index/columns)-(rows-1)/2)*1.6;
        const key=(isBus?'bus:':'ecu:')+item.id;
        const material=new T.MeshBasicMaterial({color:key===selection.value?0xf0b95d:isBus?0x2ec4b6:0x649bdb});
        const mesh=new T.Mesh(new T.BoxGeometry(1.05,isBus?.22:.65,.9),material);
        mesh.position.set(x,isBus?.12:.35,z);mesh.userData.key=key;
        scene.add(mesh);meshes.push(mesh);positions.set(key,mesh.position.clone());
      }
      for(const link of layout.links){
        const a=positions.get('bus:'+link.id), b=positions.get('ecu:'+link.member);
        if(a&&b)scene.add(new T.Line(new T.BufferGeometry().setFromPoints([a,b]),
          new T.LineBasicMaterial({color:0x80e0d7})));
      }
      const width=Math.max(280,Math.min(1100,Math.floor(root.clientWidth||800)));
      const height=Math.round(width*.53);
      renderer.setSize(width,height,false);
      camera.aspect=width/height;camera.updateProjectionMatrix();
      const angle=Number(yaw.value)*Math.PI/180;
      const radius=Math.max(4,columns*2.7)/Number(zoom.value);
      camera.position.set(Math.sin(angle)*radius,radius*.7,Math.cos(angle)*radius);
      camera.lookAt(0,0,0);
      canvas.hidden=false;renderer.render(scene,camera);
      viewStatus.textContent=mode.value==='native'?
        'Validated fixed native fixture topology — execution NOT RUN':
        'Functional ECU configuration — no network or CPU emulation';
    }catch(error){
      canvas.hidden=true;viewStatus.textContent='3D rendering unavailable; use the ECU detail selector.';
    }
  }
  function inspect(){
    if(!layout)return;
    const all=[...layout.nodes.map(x=>['ecu:'+x.id,x]),...layout.buses.map(x=>['bus:'+x.id,x])];
    const found=all.find(([key])=>key===selection.value);
    details.textContent=found?JSON.stringify(found[1].detail,null,2):'No component selected';
    draw();
  }
  function update(){
    try{
      const value=current();
      exportButton.disabled=false;
      status.textContent='Valid functional workspace — execution NOT RUN';
      const previous=selection.value;
      layout=architecture(value,revision,mode.value==='native'?nativeTopology:null);
      selection.replaceChildren();
      for(const [prefix,list] of [['ecu:',layout.nodes],['bus:',layout.buses]]){
        for(const item of list){
          const option=document.createElement('option');
          option.value=prefix+item.id;option.textContent=item.id+' ('+item.label+')';
          selection.appendChild(option);
        }
      }
      if([...selection.options].some(x=>x.value===previous))selection.value=previous;
      showInventory();
      showEvents(value);
      inspect();
    }catch(error){
      clearInventory();clearEvents();
      status.textContent=error.message;exportButton.disabled=true;
      layout=null;canvas.hidden=true;selection.replaceChildren();details.textContent='';
      viewStatus.textContent='Correct workspace input to update the view.';
    }
  }
  function action(task){try{task();}catch(error){status.textContent=error.message;}}
  function storageAction(task){
    try{storageStatus.textContent=task(store(window.localStorage,revision));}
    catch(error){storageStatus.textContent='Local draft refused: '+error.message+'. JSON export remains available.';}
  }
  root.addEventListener('submit',event=>event.preventDefault());
  for(const field of [configuration,events])field.addEventListener('input',()=>{
    exportButton.disabled=true;layout=null;canvas.hidden=true;selection.replaceChildren();details.textContent='';
    clearInventory();clearEvents();
    status.textContent='Edited — validate and update architecture before export.';
    viewStatus.textContent='Architecture needs validation.';
  });
  $('workspace-update').addEventListener('click',update);
  $('workspace-new').addEventListener('click',()=>apply(fresh(revision)));
  $('workspace-add').addEventListener('click',()=>action(()=>{
    require(mode.value==='functional','Switch to functional architecture to add an ECU');
    apply(addEcu(current(),revision,$('workspace-id').value,$('workspace-isa').value,Number($('workspace-memory').value)));
  }));
  $('workspace-remove').addEventListener('click',()=>action(()=>{
    require(mode.value==='functional'&&selection.value.startsWith('ecu:'),'Select a functional ECU');
    apply(removeEcu(current(),revision,selection.value.slice(4)));
  }));
  portAdd.addEventListener('click',()=>action(()=>{
    require(mode.value==='functional'&&authored,'Validate a functional workspace first');
    apply(addPeripheral(current(),revision,eventEcu.value,$('workspace-port-name').value,$('workspace-port-kind').value));
  }));
  portRemove.addEventListener('click',()=>action(()=>{
    require(mode.value==='functional'&&authored,'Validate a functional workspace first');
    apply(removePeripheral(current(),revision,eventEcu.value,eventPort.value));
  }));
  eventEcu.addEventListener('change',eventPorts);
  eventPort.addEventListener('change',eventBounds);
  eventAdd.addEventListener('click',()=>action(()=>{
    require(mode.value==='functional'&&authored,'Validate a functional workspace first');
    require(eventTick.value!==''&&eventValue.value!=='','Enter a tick and raw value');
    apply(addEvent(current(),revision,{tick:Number(eventTick.value),ecu:eventEcu.value,
      port:eventPort.value,value:Number(eventValue.value)}));
  }));
  mode.addEventListener('change',update);
  selection.addEventListener('change',inspect);
  yaw.addEventListener('input',draw);zoom.addEventListener('input',draw);
  canvas.addEventListener('webglcontextlost',event=>{
    event.preventDefault();contextLost=true;canvas.hidden=true;viewStatus.textContent='3D context lost; reload or use component details.';
  });
  canvas.addEventListener('click',event=>{
    if(!renderer||!layout||!window.THREE)return;
    const rect=canvas.getBoundingClientRect();
    const ray=new window.THREE.Raycaster();
    ray.setFromCamera({x:(event.clientX-rect.left)/rect.width*2-1,y:-(event.clientY-rect.top)/rect.height*2+1},camera);
    const hit=ray.intersectObjects(meshes)[0];
    if(hit){selection.value=hit.object.userData.key;inspect();}
  });
  $('workspace-import').addEventListener('change',async event=>{
    try{
      const file=event.target.files[0];
      require(file&&file.size<=2000000,'Select a JSON workspace no larger than 2 MB');
      apply(validate(JSON.parse(await file.text()),revision));
    }catch(error){status.textContent='Import refused: '+error.message;}
    finally{event.target.value='';}
  });
  exportButton.addEventListener('click',()=>action(()=>{
    const raw=JSON.stringify(current(),null,2)+'\n';
    require(new Blob([raw]).size<=2000000,'Workspace exceeds local reader limit');
    const url=URL.createObjectURL(new Blob([raw],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='zarc-functional-workspace.json';
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }));
  $('workspace-save').addEventListener('click',()=>storageAction(s=>{s.save(current());return 'Workspace draft saved.';}));
  $('workspace-restore').addEventListener('click',()=>storageAction(s=>{
    const value=s.restore();if(!value)return 'No saved draft for this revision.';apply(value);return 'Workspace draft restored.';
  }));
  $('workspace-clear').addEventListener('click',()=>storageAction(s=>{s.clear();return 'Saved workspace draft cleared.';}));
  apply(fresh(revision));
}());
