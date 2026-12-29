#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
import {readFileSync} from 'node:fs';
import {composeArchitecture,exportPortableTopology} from './vehicle-composer.mjs';
import {VehicleLab} from './vehicle-lifecycle.mjs';
try{
  if(process.argv[2]==='--topology'){
    const selection=process.argv[4]?JSON.parse(readFileSync(process.argv[4],'utf8')):
      {useCases:['driving','lighting','climate','media','supply']};
    process.stdout.write(JSON.stringify(exportPortableTopology(composeArchitecture(selection),process.argv[3]),null,2)+'\n');
    process.exit(0);
  }
  const selection=process.argv[2]?JSON.parse(readFileSync(process.argv[2],'utf8')):
    {useCases:['driving','lighting','climate','media','supply']};
  const plan=composeArchitecture(selection),lab=new VehicleLab();
  lab.configure(plan);lab.start();lab.tick();
  if(plan.nodes.some(n=>n.id==='powertrain'))lab.drive(0.7);
  if(plan.nodes.some(n=>n.id==='infotainment'))lab.wake('infotainment');
  for(let i=0;i<10;i++)lab.tick();
  lab.park();for(let i=0;i<30;i++)lab.tick();
  const result={plan,summary:lab.snapshot(),log:lab.exportLog()};
  process.stdout.write(JSON.stringify(result,null,2)+'\n');
}catch(error){process.stderr.write(error.message+'\n');process.exitCode=1;}
