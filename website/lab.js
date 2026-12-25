/* Original ZARC concept sedan and laboratory. All vehicle geometry is authored here.
 * SPDX-License-Identifier: Apache-2.0
 * Illustrative placements, candidate bindings and synthetic packets; no vehicle telemetry.
 *
 * Loaded as <script type="module"> by src/website/overview.py. The three.js dependency is
 * the locally vendored ES-module build of the r160 release; the UMD build that used to be
 * script-tagged here prints its own deprecation console.warn on every page load.
 * vendor/gltf-loader.min.js destructures its classes off `window.THREE` when it is imported,
 * so the module namespace is published there as well as used directly.
 */
import * as THREE from "./vendor/three.module.min.js";
"use strict";
window.THREE=THREE;
(() => {
  const T=window.THREE, $=id=>document.getElementById(id);
  const root=$("vehicle-scene"), canvas=$("vehicle-canvas"), viewport=$("vehicle-viewport");
  const fallback=$("lab-fallback"), hotspots=$("lab-hotspots"), controls=$("model-controls");
  if(!canvas||!root)return;
  function showUnavailable(){
    if(!fallback)return;
    fallback.hidden=false;
    fallback.querySelector("strong").textContent="3D architecture unavailable";
    fallback.querySelector("p").textContent="The 3D laboratory could not start on this device. The complete architecture and profile explorer remain accessible below.";
  }
  if(!T){root.dataset.renderer="unavailable";showUnavailable();return;}
  const poster=$("r35-poster"), loadButton=$("r35-load"), r35Views=$("r35-views");
  const exterior=()=>root.dataset.r35View==="exterior";
  const cameraTarget=new T.Vector3(0,1.03,0);
  let r35Model, loadingR35=false;
  const V=(x,y,z)=>new T.Vector3(x,y,z), TAU=Math.PI*2;
  const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const colors={ethernet:0x18e5ff,service:0xdc65ff,can:0xffcf37,lin:0x37f09b,ipc:0x458fff};
  const busNames={ethernet:"Automotive Ethernet",service:"SOME/IP service overlay",can:"CAN / CAN FD",lin:"Illustrative LIN",ipc:"Local IPC"};
  const busInfo={
    ethernet:"Illustrative high-bandwidth vehicle backbone. Selected Ethernet bindings require configuration-specific evidence.",
    service:"Candidate service-oriented messages over the selected Ethernet binding. SOME/IP is not a separate physical bus; edition selection remains open.",
    can:"Illustrative local control links. Timing, ownership and safety decisions remain with the selected product.",
    lin:"Example external low-speed comfort-device link. This is not a claim of a native ZARC LIN implementation.",
    ipc:"Illustrative local inter-processor boundary. It is not a vehicle-wide physical bus."
  };
  const enabled=Object.fromEntries(Object.keys(colors).map(k=>[k,true]));
  let renderer,scene,camera,car,network,envMap,materialBody,materialRoof,materialGlass;
  let azimuth=1.05,elevation=.23,distance=7.35,cutaway=true,selected=null;
  let modelWidth=1,modelHeight=1,visible=true,frame=0,lastPaint=0,phase=0,activeTopology="";
  let nodeMap=new Map(),routes=[],packets=[],labels=[],nodeMeshes=[];
  const reduced=matchMedia("(prefers-reduced-motion: reduce)");

  const mat=(color,metalness=0,roughness=.5,extra={})=>new T.MeshStandardMaterial({color,metalness,roughness,...extra});
  const physical=(color,metalness,roughness,extra={})=>new T.MeshPhysicalMaterial({color,metalness,roughness,clearcoat:.65,clearcoatRoughness:.16,...extra});
  const glow=(color,intensity=2)=>new T.MeshStandardMaterial({color,emissive:color,emissiveIntensity:intensity,metalness:.15,roughness:.28});
  const mesh=(g,m,parent=scene,x=0,y=0,z=0)=>{const a=new T.Mesh(g,m);a.position.set(x,y,z);parent.add(a);return a;};
  const cube=(w,h,l,m,parent=scene,x=0,y=0,z=0)=>mesh(new T.BoxGeometry(w,h,l),m,parent,x,y,z);
  const sphere=(r,m,parent,x,y,z)=>mesh(new T.SphereGeometry(r,12,8),m,parent,x,y,z);
  function roundedShape(w,l,r){
    const s=new T.Shape(),x=-w/2,y=-l/2;
    s.moveTo(x+r,y);s.lineTo(x+w-r,y);s.quadraticCurveTo(x+w,y,x+w,y+r);
    s.lineTo(x+w,y+l-r);s.quadraticCurveTo(x+w,y+l,x+w-r,y+l);
    s.lineTo(x+r,y+l);s.quadraticCurveTo(x,y+l,x,y+l-r);
    s.lineTo(x,y+r);s.quadraticCurveTo(x,y,x+r,y);return s;
  }
  function rounded(w,h,l,r,m,parent,x,y,z){
    const g=new T.ExtrudeGeometry(roundedShape(w,l,r),{depth:Math.max(.001,h-.02),bevelEnabled:true,bevelSegments:3,steps:1,bevelSize:.01,bevelThickness:.01,curveSegments:12});
    g.rotateX(-Math.PI/2);g.translate(0,-h/2+.01,0);
    return mesh(g,m,parent,x,y,z);
  }
  function tube(points,r,m,parent=scene,closed=false){
    const pts=points.map(p=>p.isVector3?p:V(...p)).filter((p,i,a)=>!i||p.distanceTo(a[i-1])>.0001);
    if(closed&&pts[0].distanceTo(pts[pts.length-1])<.0001)pts.pop();
    const curve=new T.CatmullRomCurve3(pts,closed,"centripetal");
    const g=new T.TubeGeometry(curve,Math.max(12,points.length*7),r,6,closed);
    return mesh(g,m,parent);
  }
  function line(points,m,parent=scene){
    const g=new T.BufferGeometry().setFromPoints(points.map(p=>p.isVector3?p:V(...p)));
    const o=new T.Line(g,m);parent.add(o);return o;
  }
  function texture(w,h,paint){
    const a=document.createElement("canvas");a.width=w;a.height=h;const c=a.getContext("2d");paint(c,w,h);
    const tex=new T.CanvasTexture(a);tex.colorSpace=T.SRGBColorSpace;return tex;
  }
  function sign(text,sub){
    return texture(1024,256,(c,w,h)=>{
      c.fillStyle="#101e2b";c.fillRect(0,0,w,h);c.fillStyle="#42e6fa";
      c.font="bold 112px system-ui";c.fillText(text,40,130);c.fillStyle="#d4e5ef";c.font="36px system-ui";c.fillText(sub,46,195);
    });
  }
  function screenTexture(){
    return texture(512,256,(c,w,h)=>{
      c.fillStyle="#081624";c.fillRect(0,0,w,h);c.strokeStyle="#173a4b";
      for(let x=0;x<w;x+=24){c.beginPath();c.moveTo(x,0);c.lineTo(x,h);c.stroke();}
      for(let y=0;y<h;y+=24){c.beginPath();c.moveTo(0,y);c.lineTo(w,y);c.stroke();}
      c.strokeStyle="#46e7f2";c.lineWidth=3;c.beginPath();c.moveTo(24,160);
      for(let x=24;x<490;x+=10)c.lineTo(x,125+28*Math.sin(x*.035)+17*Math.sin(x*.11));c.stroke();
      c.fillStyle="#d6e7ef";c.font="bold 20px system-ui";c.fillText("ZARC / CONCEPT LAB",18,28);
      c.fillStyle="#58d9ec";c.font="13px monospace";c.fillText("SYNTHETIC SIGNAL VIEW",18,49);
      for(let i=0;i<5;i++){c.fillStyle="#1d5670";c.fillRect(30+i*35,200,24,30-i*4);}
      c.fillStyle="#e0f2f6";c.fillText("NOT LIVE",398,230);
    });
  }
  function makeEnvironment(){
    const studio=new T.Scene();studio.background=new T.Color(0x1e3448);
    const soft=(color,intensity,w,h,p,target)=>{
      const m=new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(intensity),side:T.DoubleSide});
      const a=new T.Mesh(new T.PlaneGeometry(w,h),m);a.position.copy(V(...p));a.lookAt(V(...target));studio.add(a);
    };
    soft(0xf5f8ff,3.8,6,1.3,[0,5,0],[0,0,0]);
    soft(0xd8efff,3.7,5,.9,[4,2,2],[0,0,0]);
    soft(0xf4f9ff,3.5,5,.75,[-4,2,-1],[0,0,0]);
    soft(0x37c7f5,2.4,1.2,4,[-3,1,4],[0,0,0]);
    soft(0xf5b36c,1.1,2,2,[3,1,-4],[0,0,0]);
    const gen=new T.PMREMGenerator(renderer);envMap=gen.fromScene(studio,.04).texture;gen.dispose();
    studio.traverse(a=>{if(a.isMesh){a.geometry.dispose();a.material.dispose();}});scene.environment=envMap;
  }
  function shadowTexture(){
    return texture(128,128,(c,w,h)=>{const g=c.createRadialGradient(w/2,h/2,4,w/2,h/2,w/2);g.addColorStop(0,"rgba(0,0,0,.65)");g.addColorStop(.55,"rgba(0,0,0,.38)");g.addColorStop(1,"rgba(0,0,0,0)");c.fillStyle=g;c.fillRect(0,0,w,h);});
  }
  function lab(){
    const floor=physical(0x0a1520,.77,.31),dark=mat(0x080f18,.55,.43),wall=mat(0x152531,.62,.44),steel=physical(0x40566c,.96,.20),black=mat(0x0a1119,.38,.55),cyan=new T.MeshBasicMaterial({color:0x18eaff,toneMapped:false}),white=new T.MeshBasicMaterial({color:0xe4f6ff,toneMapped:false});
    const tile=new T.Mesh(new T.PlaneGeometry(34,34),floor);tile.rotation.x=-Math.PI/2;scene.add(tile);
    const grid=new T.GridHelper(34,34,0x233949,0x182b39);grid.position.y=.006;scene.add(grid);
    // Industrial glass partitions and structural beams sit beyond the orbit radius.
    for(const z of [-8.7,8.7]){
      cube(17,4.3,.15,wall,scene,0,2.15,z);
      for(let x=-7.8;x<=7.9;x+=2.6){
        cube(2.42,2.6,.035,physical(0x102436,.68,.18),scene,x,2.35,z+(z<0?.12:-.12));
        cube(.11,4.3,.24,dark,scene,x-1.26,2.15,z);
        cube(2.35,.055,.04,cyan,scene,x,3.54,z+(z<0?.15:-.15));
      }
    }
    for(const x of [-9,9]){
      cube(.15,4.3,17,wall,scene,x,2.15,0);
      for(let z=-7.5;z<=7.6;z+=3){
        cube(.035,2.45,2.7,physical(0x102535,.68,.21),scene,x+(x<0?.12:-.12),2.3,z);
        cube(.24,4.3,.13,dark,scene,x,2.15,z-1.45);
      }
    }
    for(let i=-2;i<=2;i++){
      cube(.12,.12,12,white,scene,i*3,4.8,0);
      cube(.18,.16,12,dark,scene,i*3,4.95,0);
    }
    // Suspended rectangular softbox and a perimeter light over the display.
    const overhead=[[-2.8,3.95,-3.6],[2.8,3.95,-3.6],[2.8,3.95,3.6],[-2.8,3.95,3.6]];
    tube(overhead,.035,white,scene,true);
    for(const p of overhead)cube(.025,.85,.025,steel,scene,p[0],4.38,p[2]);
    const displayMat=new T.MeshBasicMaterial({map:sign("ZARC","AUTOMOTIVE INNOVATION LAB")});
    const banner=mesh(new T.PlaneGeometry(3.6,.9),displayMat,scene,-2.8,3.0,-8.46);
    banner.position.z=-8.43;
    const screenMat=new T.MeshBasicMaterial({map:screenTexture()});
    // Benches, instrumentation and monitors on either side of the display.
    for(const x of [-5.7,5.7]){
      const z=-4.5;
      rounded(2.7,.12,.95,.07,steel,scene,x,1.03,z);
      for(const dx of [-1.12,1.12])for(const dz of [-.32,.32])cube(.085,.98,.085,dark,scene,x+dx,.51,z+dz);
      for(const dx of [-.65,.65]){
        cube(.055,.37,.075,steel,scene,x+dx,1.24,z-.14);
        rounded(1.05,.60,.075,.035,black,scene,x+dx,1.65,z-.16);
        mesh(new T.PlaneGeometry(.96,.50),screenMat,scene,x+dx,1.65,z-.105);
      }
      rounded(.75,.18,.45,.045,dark,scene,x,.14,z+.7);
      cube(.06,.68,.06,steel,scene,x,.52,z+.7);
      rounded(.48,.1,.42,.07,black,scene,x,.86,z+.7);
    }
    for(const x of [-6.9,6.9]){
      rounded(1.1,1.3,1.1,.08,dark,scene,x,.66,2.4);
      cube(.8,.025,.025,cyan,scene,x,1.18,2.96);
      for(let y=.32;y<1.12;y+=.22)cube(.85,.018,.025,steel,scene,x,y,2.96);
    }
    // Raised brushed-metal examination platform, with luminous perimeter and a dark top.
    rounded(3.75,.28,6.65,.38,dark,scene,0,.14,0);
    rounded(3.88,.12,6.78,.40,steel,scene,0,.32,0);
    rounded(3.76,.10,6.66,.38,physical(0x1d3145,.96,.17),scene,0,.40,0);
    const deck=roundedShape(3.65,6.56,.36).getPoints(32).map(p=>V(p.x,.39,-p.y));
    tube(deck,.025,cyan,scene,true);
    tube(deck,.052,new T.MeshBasicMaterial({color:0x0bd4ff,transparent:true,opacity:.18,depthWrite:false,blending:T.AdditiveBlending,toneMapped:false}),scene,true);
    for(const x of [-2.15,2.15]){cube(.025,.008,6.0,cyan,scene,x,.015,0);}
    const ring=roundedShape(3.37,6.20,.31).getPoints(24).map(p=>V(p.x,.459,-p.y));
    tube(ring,.006,mat(0x84b9d1,.8,.24),scene,true);
    const shadow=mesh(new T.PlaneGeometry(2.9,5.5),new T.MeshBasicMaterial({map:shadowTexture(),transparent:true,depthWrite:false}),scene,0,.463,0);shadow.rotation.x=-Math.PI/2;
  }
  // Smooth variable-width body and glass lofts. X=width, Y=height, Z=longitudinal.
  const bodyKnots=[[-2.58,.72,.24,.64],[-2.45,.89,.19,.76],[-2.15,.98,.18,.85],[-1.60,1.035,.18,.92],[-1.05,.985,.18,.89],[-.25,.98,.18,.86],[.70,.985,.18,.88],[1.45,1.035,.19,.89],[1.98,.99,.20,.82],[2.38,.88,.22,.71],[2.58,.69,.27,.61]];
  const cabinKnots=[[-1.75,.75,.83,.84],[-1.40,.80,.85,1.03],[-.95,.77,.85,1.32],[-.52,.73,.85,1.46],[.28,.72,.85,1.49],[.68,.74,.85,1.39],[1.08,.79,.84,1.12],[1.37,.81,.84,.85]];
  const wheelZ=[-1.54,1.52],wheelY=.365,wheelR=.365;
  function sample(knots,z){
    let i=0;while(i<knots.length-2&&z>knots[i+1][0])i++;
    const a=knots[i],b=knots[i+1],p=knots[Math.max(0,i-1)],q=knots[Math.min(knots.length-1,i+2)];
    const f=clamp((z-a[0])/(b[0]-a[0]),0,1);
    const v=k=>{const m0=(b[k]-p[k])/(b[0]-p[0])*(b[0]-a[0]),m1=(q[k]-a[k])/(q[0]-a[0])*(b[0]-a[0]);
      const t2=f*f,t3=t2*f;return (2*t3-3*t2+1)*a[k]+(t3-2*t2+f)*m0+(-2*t3+3*t2)*b[k]+(t3-t2)*m1;};
    return [v(1),v(2),v(3)];
  }
  function signedPow(v,n){return Math.sign(v)*Math.pow(Math.abs(v),n);}
  function bodyPoint(z,angle,knots=bodyKnots,isBody=true){
    const [w,b,t]=sample(knots,z),s=Math.sin(angle),co=Math.cos(angle);
    const x=w*signedPow(s,.67)*(co<-.35?.96:1);
    let y=(b+t)/2+(t-b)/2*signedPow(co,.67);
    if(isBody){
      for(const wz of wheelZ){
        const dz=z-wz,archR=.425;
        if(Math.abs(dz)<archR&&co<.50){
          const arch=wheelY+Math.sqrt(archR*archR-dz*dz);
          const blend=Math.pow(Math.abs(s),.7);
          y=Math.max(y,arch-(1-blend)*.58);
        }
      }
    }
    return V(x,y,z);
  }
  function loft(knots,body,theta0=0,theta1=TAU,segments=125,sides=64){
    const p=[],idx=[],first=knots[0][0],last=knots[knots.length-1][0];
    for(let i=0;i<=segments;i++){
      const z=first+(last-first)*i/segments;
      for(let j=0;j<=sides;j++){const v=bodyPoint(z,theta0+(theta1-theta0)*j/sides,knots,body);p.push(v.x,v.y,v.z);}
    }
    for(let i=0;i<segments;i++)for(let j=0;j<sides;j++){
      const a=i*(sides+1)+j,b=a+1,c=a+sides+1,d=c+1;idx.push(a,c,b,b,c,d);
    }
    if(Math.abs(theta1-theta0-TAU)<.001){
      for(const row of [0,segments]){const z=row===0?first:last,[,bottom,top]=sample(knots,z);const center=p.length/3;p.push(0,(bottom+top)/2,z);
        for(let j=0;j<sides;j++){const a=row*(sides+1)+j,b=a+1;idx.push(center,row===0?b:a,row===0?a:b);}}
    }
    const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(p,3));g.setIndex(idx);g.computeVertexNormals();return g;
  }
  function shapeSkin(material,knots,body,a,b){
    const m=mesh(loft(knots,body,a,b),material,car);return m;
  }
  function panelCurve(side,z0,z1,angle,r,material){
    const pts=[];for(let i=0;i<22;i++){const z=z0+(z1-z0)*i/21;const p=bodyPoint(z,angle);p.x+=side*.012;pts.push(p);}
    return tube(pts,r,material,car);
  }
  function createCar(){
    car=new T.Group();car.position.y=.46;scene.add(car);
    materialBody=physical(0x243e56,.92,.16,{side:T.DoubleSide,transparent:true,opacity:.37,depthWrite:false,clearcoat:1,clearcoatRoughness:.09});
    materialRoof=physical(0x304b63,.94,.13,{side:T.DoubleSide,transparent:true,opacity:.43,depthWrite:false,clearcoat:1,clearcoatRoughness:.09});
    materialGlass=physical(0x1a3b58,.52,.085,{side:T.DoubleSide,transparent:true,opacity:.25,depthWrite:false,clearcoat:1});
    const trim=physical(0xb7d2df,.95,.15),darkTrim=mat(0x121e29,.45,.28),rubber=mat(0x13151a,.08,.83),steel=physical(0x7d93a3,.92,.19);
    const leather=mat(0x444b52,.07,.55),seatInset=mat(0x1e2d38,.05,.76),plastic=mat(0x0a1823,.2,.53);
    const aluminum=mat(0x71879a,.88,.29),pcb=mat(0x0c2836,.42,.46),head=new T.MeshBasicMaterial({color:0x9df6ff,toneMapped:false}),tail=new T.MeshBasicMaterial({color:0xff254e,toneMapped:false}),yellow=glow(0xe9a14b,1.8);
    shapeSkin(materialBody,bodyKnots,true,0,TAU);shapeSkin(materialGlass,cabinKnots,false,0,TAU);
    // Sculpted roof crown, slender rails and window pillars.
    shapeSkin(materialRoof,cabinKnots,false,-.40,.40);
    for(const side of [-1,1]){
      const sign=side===1?1:-1;
      panelCurve(side,-2.27,2.27,sign*1.12,.009,trim);
      panelCurve(side,-2.20,2.28,sign*2.15,.014,darkTrim);
      const windowPts=[];
      for(let i=0;i<24;i++){const z=-1.52+2.72*i/23;const p=bodyPoint(z,sign*1.57,cabinKnots,false);p.x+=side*.013;windowPts.push(p);}
      tube(windowPts,.015,trim,car);
      const roofPts=[];for(let i=0;i<18;i++){const z=-1.37+2.55*i/17;const p=bodyPoint(z,sign*.55,cabinKnots,false);roofPts.push(p);}
      tube(roofPts,.019,materialRoof,car);
      for(const z of [-.30,.65,-1.02]){
        const a=bodyPoint(z,sign*1.56,cabinKnots,false),bb=bodyPoint(z,sign*.63,cabinKnots,false);
        tube([a,a.clone().lerp(bb,.45),bb],z===-.30?.027:.016,darkTrim,car);
      }
      for(const z of [-1.13,-.30,.88]){
        const pts=[V(side*.974,.40,z-.03),V(side*.993,.60,z),bodyPoint(z,sign*1.18)];
        tube(pts,.007,darkTrim,car);
      }
      for(const z of [-.83,.38]){
        const h=rounded(.055,.034,.18,.012,trim,car,side*1.005,.75,z);h.rotation.z=side*.09;
      }
      const rocker=rounded(.075,.085,2.1,.035,steel,car,side*.98,.29,0);
      rocker.rotation.z=side*.04;
      for(const z of wheelZ){
        const arc=[];for(let i=0;i<=25;i++){const a=i*Math.PI/25;arc.push(V(side*1.02,wheelY+.424*Math.sin(a),z+.424*Math.cos(a)));}
        tube(arc,.018,darkTrim,car);
      }
      const mirror=rounded(.24,.115,.22,.05,materialRoof,car,side*1.065,1.01,.92);mirror.rotation.y=side*.25;
      cube(.12,.075,.03,trim,car,side*1.095,1.01,.81);
    }
    // Faceted front and rear end closures, grille, lamps and splitters.
    rounded(1.58,.22,.13,.09,materialBody,car,0,.47,2.48);
    rounded(1.60,.20,.13,.09,materialBody,car,0,.49,-2.47);
    rounded(1.09,.24,.055,.08,darkTrim,car,0,.47,2.565);
    for(let i=-9;i<=9;i++)cube(.010,.17,.018,trim,car,i*.053,.47,2.60);
    tube([[-.59,.48,2.59],[-.50,.60,2.60],[0,.62,2.60],[.50,.60,2.60],[.59,.48,2.59],[.48,.35,2.60],[0,.34,2.60],[-.48,.35,2.60]],.009,trim,car,true);
    rounded(1.78,.055,.22,.045,darkTrim,car,0,.23,2.40);
    rounded(1.68,.055,.23,.04,darkTrim,car,0,.24,-2.42);
    for(const side of [-1,1]){
      const hpts=[[side*.31,.69,2.57],[side*.61,.72,2.49],[side*.86,.74,2.33],[side*.95,.79,2.15]];
      tube(hpts,.032,darkTrim,car);tube(hpts,.019,head,car);
      const tpts=[[side*.08,.69,-2.57],[side*.56,.75,-2.47],[side*.86,.79,-2.27],[side*.97,.82,-2.10]];
      tube(tpts,.029,darkTrim,car);tube(tpts,.016,tail,car);
      tube([[side*.57,.34,2.53],[side*.81,.38,2.48],[side*.94,.47,2.33]],.018,yellow,car);
    }
    const plateMap=texture(256,96,(ctx,w,h)=>{ctx.fillStyle="#07131c";ctx.fillRect(0,0,w,h);ctx.fillStyle="#d4f7ff";ctx.font="bold 48px system-ui";ctx.textAlign="center";ctx.fillText("ZARC",w/2,64);});
    mesh(new T.PlaneGeometry(.34,.115),new T.MeshBasicMaterial({map:plateMap}),car,0,.365,2.615);
    const rearPlate=mesh(new T.PlaneGeometry(.34,.115),new T.MeshBasicMaterial({map:plateMap}),car,0,.49,-2.56);rearPlate.rotation.y=Math.PI;
    // Chassis and visible engineering internals.
    rounded(1.59,.105,3.65,.13,aluminum,car,0,.26,0);
    rounded(1.48,.105,2.14,.10,mat(0x234758,.7,.35),car,0,.35,-.18);
    for(let i=0;i<10;i++)cube(1.37,.027,.014,steel,car,0,.413,-1.14+i*.20);
    rounded(.69,.26,.54,.08,steel,car,0,.48,1.80);
    for(let i=0;i<11;i++)cube(.018,.28,.46,aluminum,car,-.29+i*.058,.50,1.80);
    rounded(.58,.14,.42,.04,pcb,car,0,.68,1.65);
    rounded(.58,.20,.50,.05,steel,car,0,.46,-1.76);
    // Four individual seat volumes, sculpted bolsters, headrests and interior trim.
    for(const side of [-1,1]){
      for(const z of [-.80,.38]){
        rounded(.49,.15,.52,.085,leather,car,side*.37,.55,z);
        rounded(.34,.055,.39,.07,seatInset,car,side*.37,.64,z+.01);
        const back=rounded(.50,.57,.17,.08,leather,car,side*.37,.86,z-.24);back.rotation.x=-.14;
        const pad=rounded(.34,.41,.035,.065,seatInset,car,side*.37,.87,z-.132);pad.rotation.x=-.14;
        rounded(.27,.20,.14,.055,leather,car,side*.37,1.19,z-.28);
        for(const x of [-.10,.10])cube(.014,.12,.015,trim,car,side*.37+x,1.05,z-.27);
      }
    }
    rounded(.28,.28,1.63,.045,plastic,car,0,.59,-.02);
    rounded(.21,.08,.38,.035,trim,car,0,.76,.35);
    rounded(1.59,.25,.35,.08,plastic,car,0,.91,.93);
    const dashScreen=mesh(new T.PlaneGeometry(.57,.19),new T.MeshBasicMaterial({map:screenTexture()}),car,0,1.04,.747);dashScreen.rotation.y=Math.PI;
    const steering=mesh(new T.TorusGeometry(.15,.024,12,48),leather,car,.38,1.00,.68);steering.rotation.x=-.25;
    cube(.21,.033,.03,trim,car,.38,1,.68);cube(.034,.12,.03,trim,car,.38,.96,.68);
    for(const side of [-1,1])rounded(.10,.18,2.22,.04,leather,car,side*.82,.73,-.03);
    // Four detailed tires: lathed sidewalls, rims, brake rotors, paired spokes and hubs.
    const tireProfile=[[.238,-.126],[.285,-.145],[.333,-.137],[.357,-.105],[.369,-.067],[.371,0],[.369,.067],[.357,.105],[.333,.137],[.285,.145],[.238,.126],[.238,-.126]].map(p=>new T.Vector2(...p));
    const tireGeo=new T.LatheGeometry(tireProfile,96);
    const rimGeo=new T.CylinderGeometry(.255,.255,.14,72);
    const diskGeo=new T.CylinderGeometry(.216,.216,.025,64);
    const torusGeo=new T.TorusGeometry(.255,.014,10,80);
    for(const z of wheelZ)for(const side of [-1,1]){
      const wx=side*.944;
      let a=mesh(tireGeo,rubber,car,wx,wheelY,z);a.rotation.z=Math.PI/2;
      a=mesh(rimGeo,darkTrim,car,wx,wheelY,z);a.rotation.z=Math.PI/2;
      a=mesh(diskGeo,steel,car,wx+side*.079,wheelY,z);a.rotation.z=Math.PI/2;
      a=mesh(torusGeo,trim,car,wx+side*.145,wheelY,z);a.rotation.y=Math.PI/2;
      a=mesh(new T.TorusGeometry(.236,.006,8,64),steel,car,wx+side*.15,wheelY,z);a.rotation.y=Math.PI/2;
      for(let i=0;i<10;i++){
        const angle=i*TAU/10;
        for(const offset of [-.11,.11]){
          const q=angle+offset;
          const spoke=cube(.026,.193,.026,trim,car,wx+side*.146,wheelY+Math.cos(q)*.132,z+Math.sin(q)*.132);
          spoke.rotation.x=q+offset*.9;
        }
        const hole=mesh(new T.CircleGeometry(.010,8),darkTrim,car,wx+side*.101,wheelY+Math.cos(angle)*.181,z+Math.sin(angle)*.181);hole.rotation.y=side*Math.PI/2;
      }
      a=mesh(new T.CylinderGeometry(.068,.073,.038,32),trim,car,wx+side*.159,wheelY,z);a.rotation.z=Math.PI/2;
      for(let i=0;i<5;i++){
        const q=i*TAU/5;const bolt=mesh(new T.CylinderGeometry(.009,.009,.014,6),darkTrim,car,wx+side*.184,wheelY+.045*Math.cos(q),z+.045*Math.sin(q));bolt.rotation.z=Math.PI/2;
      }
      rounded(.068,.14,.09,.02,yellow,car,wx+side*.066,wheelY+.09,z+.15);
      // Subtle shoulder tread lines, separated from the metallic rim.
      for(let i=0;i<40;i++){const q=i*TAU/40;const p1=V(wx-.071,wheelY+.369*Math.cos(q),z+.369*Math.sin(q));const p2=V(wx+.071,wheelY+.369*Math.cos(q+.018),z+.369*Math.sin(q+.018));line([p1,p2],new T.LineBasicMaterial({color:0x272b30}),car);}
    }
    network=new T.Group();car.add(network);
  }
  // Component inventory is conceptual and independent of a particular vehicle or binding.
  const common=[
    ["front-camera","Front camera","Perception input; sensor and ADAS implementation are product-owned.",[0,1.18,1.04],"sensor","camera"],
    ["surround","Surround cameras","Illustrative surround-view inputs; no perception performance claim.",[-1.02,1.01,.90],"sensor","camera"],
    ["rear-camera","Rear camera","Illustrative rear-view input.",[0,.77,-2.37],"sensor","camera"],
    ["lidar","LiDAR","Optional three-dimensional perception sensor; no mandated sensor suite.",[0,1.49,.02],"sensor","camera"],
    ["radar","Radar","Illustrative range sensor; local interface and evidence are product-owned.",[0,.53,2.52],"sensor","camera"],
    ["ultrasonic","Ultrasonic","Illustrative close-range sensors and local integration.",[-.72,.47,2.30],"sensor","camera"],
    ["gnss","GNSS","Positioning input; no navigation performance claim.",[-.37,1.52,-.72],"sensor","camera"],
    ["imu","IMU","Motion and orientation input; configuration-specific calibration.",[.34,.86,.27],"sensor","camera"],
    ["telematics","Telematics","External connectivity and selected update handoff; backend is optional.",[.34,1.48,-.77],"service","camera"],
    ["cockpit","Digital cockpit","HMI is a guest/application concern; no direct real-time or safety authority.",[.43,1.05,.77],"service","display"],
    ["infotainment","Infotainment","Media and applications via declared host boundary.",[-.30,1.03,.76],"service","display"],
    ["hvac","HVAC","Illustrative local comfort controller.",[0,.69,1.09],"comfort","small"],
    ["doors","Doors / windows","Illustrative body and comfort I/O; LIN is an external example.",[.87,.69,-.38],"comfort","small"],
    ["lights","Lights","Illustrative local lighting functions.",[-.69,.55,-2.13],"comfort","small"],
    ["powertrain","Powertrain / inverter","Product-owned drive authority and independent deterministic control.",[0,.72,1.78],"control","device"],
    ["brakes","Brake system","Local deterministic authority; no direct AI or host control claim.",[-.76,.55,1.55],"control","device"],
    ["bms","Battery management","Product-owned battery monitoring and protection.",[0,.46,-.68],"control","device"],
    ["steering","Steering","Product-owned steering authority; illustrative local network only.",[.73,.54,1.55],"control","device"],
    ["cloud","External cloud","Optional fleet backend, telemetry and campaign handoff; not a mandatory ZARC service.",[0,2.20,-1.45],"service","cloud"]
  ];
  const zones=[
    ["zfl","Zone FL","Illustrative front-left zone controller; terminates local I/O.",[-.68,.76,1.27],"zone","chip"],
    ["zfr","Zone FR","Illustrative front-right zone controller; local functions and budgets.",[.68,.76,1.27],"zone","chip"],
    ["zrl","Zone RL","Illustrative rear-left zone controller; local authority remains product-owned.",[-.69,.73,-1.38],"zone","chip"],
    ["zrr","Zone RR","Illustrative rear-right zone controller; selected configuration only.",[.69,.73,-1.38],"zone","chip"]
  ];
  const edges=[
    ["iofl","Edge I/O FL","Selected edge or companion interface near local sensors; not a mandatory ZARC component.",[-.69,.67,.42],"edge","chip"],
    ["iofr","Edge I/O FR","Local edge interface under the selected resource and timeout rules.",[.69,.67,.42],"edge","chip"],
    ["iorl","Edge I/O RL","Local edge interface and declared mapping.",[-.69,.67,-.63],"edge","chip"],
    ["iorr","Edge I/O RR","Local edge interface and declared mapping.",[.69,.67,-.63],"edge","chip"]
  ];
  const controller={
    gateway:["gateway","Gateway","Declared transport mapping; local authority remains with the product.",[0,.79,.10],"core","chip"],
    host:["host","Optional host","Optional service broker or host; guest isolation and binding evidence remain configuration-specific.",[0,.93,-.33],"service","chip"],
    hpc:["hpc","HPC","Optional heterogeneous central compute and advisory AI; no direct physical authority.",[0,.82,.04],"core","chip"],
    rt:["rt","Independent RT","Independent deterministic real-time domain with explicit timing and resource ownership.",[.48,.78,-.31],"control","chip"]
  };
  const distributed=[
    ["ecu-front","Front ECU","Existing local controller with optional ZARC adapter and evidence exchange.",[-.62,.73,1.23],"zone","chip"],
    ["ecu-drive","Drive ECU","Existing local deterministic drive controller.",[.60,.73,1.23],"zone","chip"],
    ["ecu-body","Body ECU","Existing comfort controller; no mandatory stack replacement.",[.62,.67,-.28],"zone","chip"],
    ["ecu-rear","Rear ECU","Existing rear controller; optional coexistence boundary.",[-.60,.72,-1.38],"zone","chip"]
  ];
  function definitions(mode){
    return mode==="distributed"?[...common,...distributed]:mode==="central"?[...common,...zones,...edges,controller.hpc,controller.rt]:[...common,...zones,...edges,controller.gateway,controller.host];
  }
  function nodeColor(kind){
    return kind==="zone"?0xd569ff:kind==="core"?0x31caff:kind==="edge"?0x5ca7ff:kind==="control"?0xffcf37:kind==="comfort"?0x37f09b:0x57e8ff;
  }
  function makeNode(def){
    const [id,name,info,pos,kind,form]=def,loc=V(...pos),color=nodeColor(kind);
    const group=new T.Group();group.position.copy(loc);network.add(group);
    const metal=mat(0x1b2f3c,.65,.31),chipMat=mat(0x163446,.67,.27),em=glow(color,1.75);
    if(form==="chip"||form==="device"){
      const core=kind==="core",large=core?.42:form==="device"?.23:.20,deep=core?.31:.16;
      rounded(large,.052,deep,.021,metal,group,0,0,0);
      rounded(large*.72,.033,deep*.70,.014,chipMat,group,0,.037,0);
      for(let i=0;i<7;i++){
        cube(.012,.012,deep*.89,em,group,(i-3)*large/8,.061,0);
      }
      const rim=roundedShape(large+.025,deep+.025,.02).getPoints(8).map(p=>V(p.x,.04,-p.y));
      tube(rim,.006,em,group,true);
    }else if(form==="camera"){
      const a=mesh(new T.CylinderGeometry(.042,.055,.045,20),metal,group);a.position.y=.008;
      mesh(new T.SphereGeometry(.035,16,10),em,group,0,.035,0);
    }else if(form==="display"){
      rounded(.22,.07,.13,.014,metal,group,0,0,0);rounded(.17,.015,.10,.01,em,group,0,.041,0);
    }else if(form==="cloud"){
      const c=glow(color,.85);
      for(const p of [[-.16,0,0],[0,.09,0],[.17,0,0],[0,-.05,0]]){const s=sphere(.13,c,group,...p);s.scale.z=.45;}
    }else{
      rounded(.15,.045,.11,.015,metal,group,0,0,0);sphere(.021,em,group,0,.035,0);
    }
    group.userData.node=id;
    const button=document.createElement("button");button.type="button";button.className="lab-hotspot";button.dataset.kind=kind;button.textContent=name;button.setAttribute("aria-label","Inspect "+name);button.setAttribute("aria-pressed","false");
    button.addEventListener("click",()=>selectNode(id));hotspots.append(button);
    const p={id,name,info,loc,kind,form,group,button,em,color};
    nodeMap.set(id,p);labels.push(p);nodeMeshes.push(group);
  }
  function addRoute(a,b,bus){
    const first=nodeMap.get(a),last=nodeMap.get(b);if(!first||!last)return;
    const p=first.loc.clone(),q=last.loc.clone();
    const h=bus==="ethernet"?.46:bus==="service"?.58:bus==="can"?.53:bus==="lin"?.62:.70;
    let points;
    if(a==="cloud"||b==="cloud"){
      points=[p,p.clone().lerp(q,.33).add(V(0,.15,.12)),p.clone().lerp(q,.70).add(V(0,.16,.12)),q];
    }else if(bus==="ipc"){
      points=[p,p.clone().lerp(q,.4).add(V(0,.12,0)),q];
    }else{
      const spine=bus==="ethernet"?.18:bus==="service"?-.18:bus==="can"?(p.x+q.x)/2:((p.x+q.x)/2)*.88;
      points=[p,V(p.x,h,p.z),V(spine,h,p.z),V(spine,h,q.z),V(q.x,h,q.z),q];
      points=points.filter((v,i)=>!i||v.distanceTo(points[i-1])>.015);
    }
    const curve=new T.CatmullRomCurve3(points,false,"centripetal");
    const color=colors[bus],r=bus==="ethernet"?.015:bus==="service"?.011:.011;
    const m=new T.MeshBasicMaterial({color,transparent:true,opacity:.98,depthWrite:false,toneMapped:false});
    const cable=mesh(new T.TubeGeometry(curve,Math.max(20,points.length*9),r,5,false),m,network);
    cable.renderOrder=3;
    const halo=mesh(new T.TubeGeometry(curve,Math.max(20,points.length*9),r*2.2,5,false),new T.MeshBasicMaterial({color,transparent:true,opacity:.16,depthWrite:false,toneMapped:false,blending:T.AdditiveBlending}),network);halo.renderOrder=2;
    const route={a,b,bus,curve,cable,halo,pulses:[]};routes.push(route);
    for(let i=0;i<2;i++){
      const dot=sphere(bus==="ethernet"?.029:.022,new T.MeshBasicMaterial({color:0xf0ffff,toneMapped:false}),network,0,0,0);dot.renderOrder=5;
      const aura=sphere(bus==="ethernet"?.049:.038,new T.MeshBasicMaterial({color,transparent:true,opacity:.35,depthWrite:false,toneMapped:false,blending:T.AdditiveBlending}),network,0,0,0);aura.renderOrder=4;
      const pulse={route,dot,aura,offset:(i/2+(routes.length%7)*.127)%1};route.pulses.push(pulse);packets.push(pulse);
    }
  }
  function connections(mode){
    if(mode==="distributed"){
      [["ecu-front","ecu-drive"],["ecu-drive","ecu-body"],["ecu-body","ecu-rear"],["ecu-rear","ecu-front"]].forEach(([a,b])=>addRoute(a,b,"can"));
      [["front-camera","ecu-front"],["radar","ecu-front"],["ultrasonic","ecu-front"],["brakes","ecu-front"],["powertrain","ecu-drive"],["steering","ecu-drive"],["bms","ecu-rear"]].forEach(([a,b])=>addRoute(a,b,"can"));
      [["hvac","ecu-body"],["doors","ecu-body"],["lights","ecu-rear"]].forEach(([a,b])=>addRoute(a,b,"lin"));
      [["cockpit","infotainment"],["telematics","cloud"],["rear-camera","ecu-rear"],["surround","ecu-front"]].forEach(([a,b])=>addRoute(a,b,"ethernet"));
    }else{
      const core=mode==="central"?"hpc":"gateway",host=mode==="central"?"hpc":"host";
      for(const z of ["zfl","zfr","zrl","zrr"])addRoute(z,core,"ethernet");
      for(const [a,b] of [["zfl","iofl"],["zfr","iofr"],["zrl","iorl"],["zrr","iorr"],["powertrain","zfr"],["brakes","zfl"],["steering","zfr"],["bms","zrr"],["radar","zfl"],["ultrasonic","zfl"],["imu","iofr"]])addRoute(a,b,"can");
      for(const [a,b] of [["hvac","iofl"],["doors","iorr"],["lights","zrl"]])addRoute(a,b,"lin");
      for(const [a,b] of [["front-camera","zfl"],["surround","iofl"],["rear-camera","zrl"],["lidar","iofr"],["gnss","iorl"],["telematics",host],["telematics","cloud"]])addRoute(a,b,"ethernet");
      for(const [a,b] of [["cockpit",host],["infotainment",host],["hvac",host],["telematics",host]])addRoute(a,b,"service");
      if(mode==="central")addRoute("hpc","rt","ipc");else addRoute("gateway","host","ipc");
      if(mode==="zonal")addRoute("gateway","host","ethernet");
    }
  }
  function destroyNetwork(){
    while(network.children.length){
      const o=network.children.pop();o.traverse(a=>{if(a.geometry)a.geometry.dispose();if(a.material){for(const m of Array.isArray(a.material)?a.material:[a.material])m.dispose();}});
    }
    hotspots.replaceChildren();nodeMap.clear();routes=[];packets=[];labels=[];nodeMeshes=[];
  }
  function selectNode(id){
    if(!nodeMap.has(id))return;selected=selected===id?null:id;
    const n=selected?nodeMap.get(selected):null;
    cameraTarget.set(0,1.03,0);
    if(n&&poster&&n.kind!=="cloud"){
      cameraTarget.lerp(n.loc.clone().add(car.position),.38);
    }
    $("lab-selected").textContent=n?n.name:"Vehicle architecture";
    $("component-info").textContent=n?n.info:"Select a component or network to inspect the conceptual placement.";
    for(const item of labels)item.button.setAttribute("aria-pressed",String(item.id===selected));
    Array.from($("component-controls").children).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.component===selected)));
    refresh();
  }
  function componentButtons(){
    const a=$("component-controls");a.replaceChildren();
    for(const n of nodeMap.values()){
      const b=document.createElement("button");b.type="button";b.dataset.component=n.id;b.textContent=n.name;b.setAttribute("aria-pressed","false");b.addEventListener("click",()=>selectNode(n.id));a.append(b);
    }a.hidden=false;
  }
  function rebuild(){
    const mode=root.dataset.topology;if(activeTopology===mode)return;
    activeTopology=mode;selected=null;cameraTarget.set(0,1.03,0);destroyNetwork();
    definitions(mode).forEach(makeNode);connections(mode);componentButtons();
    $("lab-selected").textContent=mode==="distributed"?"Distributed ECUs":mode==="central"?"Central compute + local RT":"Zone controllers";
    $("component-info").textContent="Select a component or network to inspect the conceptual placement.";
  }
  function routeVisible(r){
    const mode=root.dataset.labMode;
    if(!cutaway||!enabled[r.bus])return false;
    if(mode==="zones")return [r.a,r.b].some(id=>["zone","edge","core"].includes(nodeMap.get(id)?.kind))&&r.bus!=="service";
    if(mode==="services")return r.bus==="service"||(r.bus==="ethernet"&&[r.a,r.b].some(id=>["cloud","telematics","host","hpc"].includes(id)));
    return true;
  }
  function nodeVisible(n){
    if(!cutaway)return false;
    const mode=root.dataset.labMode;
    if(selected===n.id)return true;
    if(mode==="zones")return ["zone","edge","core","control"].includes(n.kind);
    if(mode==="services")return ["service","comfort","core"].includes(n.kind);
    if(mode==="buses")return ["zone","edge","core","control","service"].includes(n.kind);
    return true;
  }
  function labelPriority(n){
    if(n.id===selected)return 100;
    const mode=root.dataset.labMode;
    if(n.kind==="core")return 85;
    if(n.kind==="zone")return 75;
    if(n.id==="cloud")return 70;
    if(mode==="zones"&&n.kind==="edge")return 65;
    if(mode==="services"&&n.kind==="service")return 65;
    if(["front-camera","radar","lidar","telematics","rear-camera","bms","powertrain","brakes","steering"].includes(n.id))return 45;
    return 20;
  }
  function updateLabels(){
    const occupied=[];const origin=car.position;
    for(const n of [...labels].sort((a,b)=>labelPriority(b)-labelPriority(a))){
      const show=nodeVisible(n),world=n.loc.clone().add(origin).add(V(0,.095,0)),p=world.project(camera);
      const x=(p.x*.5+.5)*modelWidth,y=(-p.y*.5+.5)*modelHeight;
      n.group.visible=show;n.button.hidden=true;
      if(!show||p.z< -1||p.z>1||x<20||x>modelWidth-20||y<30||y>modelHeight-22)continue;
      if(modelWidth<520&&labelPriority(n)<60)continue;
      if(root.dataset.labMode==="architecture"&&labelPriority(n)<40)continue;
      const optional=root.dataset.zarc==="on"&&["core","zone","edge"].includes(n.kind);
      const text=n.name+(optional?" · ZARC opt.":"");
      const bw=Math.max(42,text.length*(modelWidth<520?4.7:5.8)+12),bh=22;
      const box=[x-bw/2,y-bh-7,x+bw/2,y-7];
      if(occupied.some(b=>!(box[2]<b[0]||box[0]>b[2]||box[3]<b[1]||box[1]>b[3])))continue;
      occupied.push(box);n.button.hidden=false;n.button.style.transform="translate("+x+"px,"+(y-8)+"px) translate(-50%,-100%)";
      n.button.textContent=text;
      n.button.classList.toggle("zarc-node",optional);
      n.button.setAttribute("aria-label","Inspect "+n.name+(optional?", optional ZARC integration":""));
    }
  }
  function setMaterials(){
    materialBody.opacity=cutaway?.37:1;materialBody.transparent=cutaway;materialBody.depthWrite=!cutaway;
    materialRoof.opacity=cutaway?.43:1;materialRoof.transparent=cutaway;materialRoof.depthWrite=!cutaway;
    materialGlass.opacity=cutaway?.25:.63;
    materialBody.needsUpdate=true;materialRoof.needsUpdate=true;
    $("lab-view-label").textContent=exterior()?"GT-R R35 EXTERIOR":cutaway?"TRANSPARENT VIEW":"METALLIC EXTERIOR";
    const b=document.querySelector('[data-view="cutaway"]');b.setAttribute("aria-pressed",String(cutaway));b.textContent=cutaway?"Cutaway":"Exterior";
  }
  function updateCamera(){
    // Portrait displays pull back to retain the complete sedan and turntable.
    const fit=clamp(1.48/(modelWidth/modelHeight),.80,1.85);
    const r=distance*fit;
    camera.position.set(Math.sin(azimuth)*Math.cos(elevation)*r,Math.sin(elevation)*r,Math.cos(azimuth)*Math.cos(elevation)*r).add(cameraTarget);
    camera.lookAt(cameraTarget);camera.updateMatrixWorld();
  }
  function paint(time,advance){
    if(!renderer||!modelWidth||!modelHeight||(poster&&exterior()&&!r35Model))return;
    if(advance){const dt=Math.min(.07,Math.max(0,(time-lastPaint)/1000));phase=(phase+dt*.66)%1;}lastPaint=time;
    updateCamera();
    const mode=root.dataset.labMode,zarc=root.dataset.zarc==="on";
    for(const r of routes){
      const show=routeVisible(r),related=!selected||r.a===selected||r.b===selected;
      r.cable.visible=show;r.halo.visible=show;
      r.cable.material.opacity=related?(mode==="flow"?.72:.90):.20;
      r.halo.material.opacity=related?.15:.045;
      for(const p of r.pulses){
        p.dot.visible=show&&(related||mode!=="flow");p.aura.visible=p.dot.visible;
        if(p.dot.visible){const pt=r.curve.getPointAt((phase+p.offset)%1);p.dot.position.copy(pt);p.aura.position.copy(pt);}
      }
    }
    for(const n of nodeMap.values()){
      n.group.visible=nodeVisible(n);
      const candidate=["core","zone","edge"].includes(n.kind);
      if(candidate){n.em.color.setHex(zarc?n.color:0x9caebd);n.em.emissive.setHex(zarc?n.color:0x6a8292);}
    }
    $("lab-zarc-state").textContent=zarc?"OPTIONAL ZARC · ON":"EXISTING STACK · ZARC OFF";
    root.dataset.visibleRoutes=String(routes.filter(routeVisible).length);
    root.dataset.packetPhase=phase.toFixed(3);
    network.visible=cutaway;
    root.classList.toggle("zarc-active",zarc);hotspots.hidden=!cutaway;
    renderer.render(scene,camera);updateLabels();
    if(!root.dataset.triangles)root.dataset.triangles=String(renderer.info.render.triangles);
  }
  function animate(time){
    frame=0;if(exterior()||!visible||document.hidden||reduced.matches||root.dataset.paused==="true")return;
    if(time-lastPaint>32)paint(time,true);frame=requestAnimationFrame(animate);
  }
  function refresh(){
    if(!renderer||root.dataset.renderer==="unavailable")return;rebuild();paint(performance.now(),false);
    if(frame&&(exterior()||reduced.matches||root.dataset.paused==="true"||!visible)){cancelAnimationFrame(frame);frame=0;}
    if(!frame&&!exterior()&&visible&&!document.hidden&&!reduced.matches&&root.dataset.paused!=="true")frame=requestAnimationFrame(animate);
  }
  function resize(){
    const rect=viewport.getBoundingClientRect();modelWidth=Math.max(1,Math.floor(rect.width));modelHeight=Math.max(1,Math.floor(rect.height));
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,modelWidth<650?1.25:1.55));
    renderer.setSize(modelWidth,modelHeight,false);camera.aspect=modelWidth/modelHeight;camera.updateProjectionMatrix();refresh();
  }
  function setR35View(view){
    root.dataset.r35View=view;
    const showExterior=exterior();
    cutaway=!showExterior;
    cameraTarget.set(0,1.03,0);
    car.visible=!showExterior;
    if(r35Model)r35Model.visible=showExterior;
    poster.hidden=!showExterior||Boolean(r35Model);
    canvas.hidden=showExterior&&!r35Model;
    controls.hidden=canvas.hidden;
    $("lab-overlay").hidden=canvas.hidden;
    hotspots.hidden=showExterior;
    $("component-controls").hidden=showExterior;
    canvas.setAttribute("aria-label",showExterior
      ?"Interactive Nissan GT-R R35 exterior. Rotate and zoom using the camera controls."
      :"Conceptual ZARC architecture with illustrative component placements and simulated bus activity.");
    for(const button of r35Views.querySelectorAll("button")){
      button.setAttribute("aria-pressed",String(button.dataset.r35View===view));
    }
    setMaterials();
    refresh();
  }
  async function loadR35(){
    if(loadingR35||r35Model)return;
    const status=$("r35-status");
    loadingR35=true;
    loadButton.disabled=true;
    status.textContent="Loading the GT-R R35...";
    try{
      const {GLTFLoader}=await import("./vendor/gltf-loader.min.js");
      const {scene:model}=await new GLTFLoader().loadAsync(poster.dataset.model);
      if(root.dataset.renderer!=="webgl")return;
      const bounds=new T.Box3().setFromObject(model);
      const center=bounds.getCenter(new T.Vector3());
      model.position.set(-center.x,.46-bounds.min.y,-center.z);
      r35Model=new T.Group();
      r35Model.add(model);
      scene.add(r35Model);
      setR35View(root.dataset.r35View);
      if(exterior())r35Views.querySelector('[data-r35-view="exterior"]').focus();
      status.textContent="";
    }catch(error){
      status.textContent="Unable to load the 3D model. Try again or open Architecture.";
      console.error("R35 exterior:",error);
    }finally{
      loadingR35=false;
      loadButton.disabled=false;
    }
  }
  function fail(error){
    if(frame)cancelAnimationFrame(frame);
    root.dataset.renderer="unavailable";canvas.hidden=true;controls.hidden=true;hotspots.hidden=true;$("lab-overlay").hidden=true;fallback.hidden=false;
    $("component-controls").hidden=true;
    if(poster){poster.hidden=true;loadButton.hidden=true;r35Views.hidden=true;}
    showUnavailable();
    console.error("ZARC laboratory:",error);
  }
  try{
    renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:"high-performance"});
    renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=.92;
    scene=new T.Scene();scene.background=new T.Color(0x101f2d);scene.fog=new T.Fog(0x101f2d,11,30);
    camera=new T.PerspectiveCamera(36,1,.08,45);
    makeEnvironment();
    const ambient=new T.HemisphereLight(0xbde3ff,0x101d29,.82);scene.add(ambient);
    for(const [color,intensity,pos] of [[0xf1f8ff,2.1,[1,7,3]],[0x9acfff,1.35,[-5,4,1]],[0xe4f3ff,1.6,[5,3,-4]]]){
      const light=new T.DirectionalLight(color,intensity);light.position.copy(V(...pos));scene.add(light);
    }
    lab();createCar();setMaterials();rebuild();canvas.hidden=false;fallback.hidden=true;controls.hidden=false;$("lab-overlay").hidden=false;
    root.dataset.renderer="webgl";
    if(poster){
      document.querySelector('[data-view="cutaway"]').hidden=true;
      for(const name of ["front","rear"])document.querySelector('[data-view="'+name+'"]').hidden=false;
      loadButton.hidden=false;
      r35Views.hidden=false;
      loadButton.addEventListener("click",loadR35);
      r35Views.querySelectorAll("button").forEach(button=>button.addEventListener("click",()=>setR35View(button.dataset.r35View)));
      setR35View("architecture");
    }
    resize();
    canvas.addEventListener("webglcontextlost",event=>{event.preventDefault();fail("context lost");});
    if("ResizeObserver" in window)new ResizeObserver(()=>{if(root.dataset.renderer==="webgl")resize();}).observe(viewport);
    else window.addEventListener("resize",resize);
    if("IntersectionObserver" in window)new IntersectionObserver(entries=>{
      visible=entries[0].isIntersecting;if(!visible&&frame){cancelAnimationFrame(frame);frame=0;}else refresh();
    }).observe(viewport);
    document.addEventListener("visibilitychange",()=>{if(document.hidden&&frame){cancelAnimationFrame(frame);frame=0;}else refresh();});
    if(reduced.addEventListener)reduced.addEventListener("change",refresh);
    new MutationObserver(refresh).observe(root,{attributes:true,attributeFilter:["data-topology","data-zarc","data-paused"]});
    document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>{
      switch(b.dataset.view){
        case "left":azimuth-=.24;break;case "right":azimuth+=.24;break;
        case "up":elevation=clamp(elevation+.12,.08,1.25);break;case "down":elevation=clamp(elevation-.12,.08,1.25);break;
        case "zoom-in":distance=clamp(distance-.6,4.7,12);break;case "zoom-out":distance=clamp(distance+.6,4.7,12);break;
        case "cutaway":cutaway=!cutaway;setMaterials();break;
        case "front":azimuth=0;elevation=.16;break;
        case "rear":azimuth=Math.PI;elevation=.16;break;
        case "reset":azimuth=1.05;distance=7.35;elevation=.23;cameraTarget.set(0,1.03,0);if(!poster){cutaway=true;setMaterials();}break;
      }refresh();
    }));
    document.querySelectorAll("[data-lab-mode]").forEach(b=>{
      if(b.tagName!=="BUTTON")return;
      b.addEventListener("click",()=>{root.dataset.labMode=b.dataset.labMode;document.querySelectorAll("button[data-lab-mode]").forEach(x=>x.setAttribute("aria-pressed",String(x===b)));refresh();});
    });
    document.querySelectorAll("[data-bus]").forEach(b=>b.addEventListener("click",()=>{
      const k=b.dataset.bus;enabled[k]=!enabled[k];b.setAttribute("aria-pressed",String(enabled[k]));
      $("lab-selected").textContent=busNames[k];$("component-info").textContent=busInfo[k];refresh();
    }));
    let drag=null;
    canvas.addEventListener("pointerdown",e=>{drag={x:e.clientX,y:e.clientY,id:e.pointerId};canvas.setPointerCapture(e.pointerId);});
    canvas.addEventListener("pointermove",e=>{if(!drag||drag.id!==e.pointerId)return;azimuth-=(e.clientX-drag.x)*.006;elevation=clamp(elevation+(e.clientY-drag.y)*.005,.08,1.25);drag.x=e.clientX;drag.y=e.clientY;refresh();});
    for(const event of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(event,()=>{drag=null;});
    canvas.addEventListener("wheel",e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();distance=clamp(distance+e.deltaY*.008,4.7,12);refresh();},{passive:false});
    refresh();
  }catch(error){fail(error);}
})();
