/* Portaria & Receção — mapa 3D das instalações.
   Os edifícios (nome, cor e descrição) vêm do quadro de chaves; os balões ficam na tabela mapa_baloes.

   Geometria: pontos em píxeis da fotografia (largura 2554). 10 px = 1 unidade.
   h = altura estimada; "parts" são as naves de cada edifício. */
const ZONES={
 ed6:{re:/\b6$/,name:'Edifício 6',color:'#5aa3d6',h:6,parts:[
  [[219,1238],[311,1187],[367,1322],[270,1393]],[[325,1190],[394,1143],[450,1262],[372,1318]],
  [[409,1139],[473,1098],[527,1208],[461,1257]],[[491,1096],[560,1057],[605,1160],[541,1204]],
  [[569,1053],[646,1014],[686,1107],[618,1154]],[[656,1010],[722,974],[760,1060],[697,1100]],
  [[567,950],[655,914],[677,980],[592,1017]]]},
 ed7:{re:/\b7$/,name:'Edifício 7',color:'#62bd6c',h:6.5,parts:[
  [[142,1010],[198,977],[262,1112],[193,1156]],[[219,968],[287,931],[347,1074],[276,1113]],
  [[301,926],[369,889],[432,1030],[361,1071]],[[375,860],[441,824],[516,990],[446,1027]],
  [[453,823],[518,793],[584,933],[528,988]],[[534,797],[603,759],[676,908],[607,924]],
  {h:9,p:[[705,630],[935,539],[1019,707],[795,813]]},[[583,664],[701,631],[733,700],[607,745]],
  [[636,804],[740,753],[786,832],[683,884]]]},
 ed8:{re:/\b8$/,name:'Edifício 8',color:'#f2cb3d',h:6,parts:[
  [[746,965],[796,926],[850,1000],[775,1054]],[[810,934],[864,880],[922,955],[856,997]],
  [[882,878],[938,834],[995,907],[927,951]],[[950,835],[1012,791],[1066,859],[999,903]],
  [[1030,800],[1088,752],[1131,820],[1070,859]],[[1108,770],[1287,668],[1318,705],[1137,819]]]},
 parque:{re:/parque/i,name:'Parque Externo',color:'#e8625c',h:5,parts:[
  [[1545,578],[1955,287],[2027,320],[1600,635]],[[1985,378],[2035,331],[2170,430],[2105,482]]]}
};
const NEAR=[[[1145,375],[1262,325],[1290,385],[1185,430]],[[1270,320],[1350,295],[1380,380],[1310,405]],[[1355,285],[1500,235],[1532,300],[1385,350]],
 [[1210,455],[1275,430],[1310,465],[1250,505]],[[1255,508],[1312,478],[1345,500],[1290,540]],[[1292,547],[1375,480],[1410,520],[1325,585]],
 [[1335,595],[1400,555],[1480,610],[1400,672]],[[1475,530],[1585,465],[1632,505],[1535,572]],[[1670,195],[1740,168],[1860,215],[1810,275]],
 [[1655,440],[1750,375],[1785,398],[1692,462]],[[1870,250],[1905,235],[1950,268],[1905,300]],[[1140,600],[1230,560],[1280,625],[1170,680]],
 [[1050,420],[1110,395],[1140,440],[1090,475]],[[950,470],[1030,440],[1060,500],[985,530]],[[10,1080],[90,1070],[140,1240],[40,1290]],[[610,752],[729,712],[748,745],[640,796]]];
const YARD=[[1400,692],[1545,585],[1965,280],[2180,430],[2212,480],[2315,598],[1620,1036],[1470,862]];
const COURT=[[128,1015],[205,962],[600,750],[590,655],[940,528],[1030,715],[1290,655],[1352,690],[775,1072],[265,1405],[212,1405]];
const TREES='1400,440 1450,480 1500,440 1420,510 1475,425 1600,250 1650,240 1700,290 1620,290 1680,330 1165,540 1100,665 1115,590 1840,120 1900,100 1885,170 1950,150 1120,965 770,1165 1030,1245 1110,1215 1180,1165 965,1310 1045,1298 1255,1285 870,1405 60,1350 130,1380 2045,300'.split(' ').map(s=>s.split(',').map(Number));
const ROWS=[[1650,985,2190,652,19,-58],[1472,735,1590,880,8,-32],[1562,755,1622,822,4,40],[1640,745,1715,820,5,-32],[1765,768,1865,675,7,40],[1930,620,2030,540,6,40],[1570,670,1605,695,3,-40],
 [1675,640,1712,614,2,50,1],[1796,558,1826,536,2,55,1],[1910,440,1910,440,1,-35,1],[1945,497,1945,497,1,-30,1],[2215,620,2250,598,2,-58,1]];

{
const $=i=>document.getElementById(i),stage=$('stage');
const calm=matchMedia('(prefers-reduced-motion:reduce)').matches;
const X=p=>(p-1270)/10,Z=p=>(p-780)/10;
let S; // cena
const st={roof:true,photo:false,mode:null,open:null,list:[],save:null,edit:null,spot:null};

/* ---------- cena ---------- */
function build(){
 const r=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
 r.setPixelRatio(Math.min(devicePixelRatio,2));r.shadowMap.enabled=true;r.shadowMap.type=THREE.PCFSoftShadowMap;r.outputEncoding=THREE.sRGBEncoding;
 stage.prepend(r.domElement);
 const sc=new THREE.Scene(),cam=new THREE.OrthographicCamera(-1,1,1,-1,1,1200);
 const ct=new THREE.OrbitControls(cam,r.domElement);
 ct.maxPolarAngle=1.25;ct.minZoom=.6;ct.maxZoom=12;ct.screenSpacePanning=false;
 ct.mouseButtons={LEFT:THREE.MOUSE.PAN,MIDDLE:THREE.MOUSE.DOLLY,RIGHT:THREE.MOUSE.ROTATE};
 ct.touches={ONE:THREE.TOUCH.PAN,TWO:THREE.TOUCH.DOLLY_ROTATE};
 const hemi=new THREE.HemisphereLight(0xffffff,0xd8d8d4,.72);sc.add(hemi);
 const sun=new THREE.DirectionalLight(0xffffff,.55);sun.position.set(-70,130,-60);sun.castShadow=true;
 sun.shadow.mapSize.set(4096,4096);Object.assign(sun.shadow.camera,{left:-150,right:150,top:110,bottom:-110,far:400});sun.shadow.normalBias=.15;sun.shadow.radius=2;sc.add(sun);
 const M=c=>new THREE.MeshLambertMaterial({color:c}),m={ground:M(0),pave:M(0),road:M(0),near:M(0),wall:M(0),cut:M(0),tree:M(0),car:M(0),grass:M(0)};
 const ctx=new THREE.Group(),roofs=new THREE.Group(),hits=[];sc.add(ctx,roofs);
 const shp=a=>new THREE.Shape(a.map(p=>new THREE.Vector2(p[0],-p[1])));
 const world=a=>a.map(p=>[X(p[0]),Z(p[1])]);
 const flat=(a,y,mat,g=ctx)=>{const e=new THREE.Mesh(new THREE.ShapeGeometry(shp(a)).rotateX(-Math.PI/2),mat);e.position.y=y;e.receiveShadow=true;g.add(e);return e};
 const solid=(s,h,mat,g=ctx)=>{const e=new THREE.Mesh(new THREE.ExtrudeGeometry(s,{depth:h,bevelEnabled:false}).rotateX(-Math.PI/2),mat);e.castShadow=e.receiveShadow=true;g.add(e);return e};
 // contorno paralelo para dentro
 const inset=(a,d)=>{let ar=0;a.forEach((p,i)=>{const q=a[(i+1)%a.length];ar+=p[0]*q[1]-q[0]*p[1]});const s=ar>0?1:-1;
  const L=a.map((p,i)=>{const q=a[(i+1)%a.length],l=Math.hypot(q[0]-p[0],q[1]-p[1]),ux=(q[0]-p[0])/l,uy=(q[1]-p[1])/l;return[p[0]-uy*d*s,p[1]+ux*d*s,ux,uy]});
  return L.map((b,i)=>{const c=L[(i+L.length-1)%L.length],k=c[2]*b[3]-c[3]*b[2],t=((b[0]-c[0])*b[3]-(b[1]-c[1])*b[2])/k;return[c[0]+c[2]*t,c[1]+c[3]*t]})};
 const strip=(a,w,y,mat,closed)=>{const c=new THREE.CatmullRomCurve3(a.map(p=>new THREE.Vector3(X(p[0]),0,Z(p[1]))),closed,'centripetal'),n=120,l=[],k=[];
  for(let i=0;i<=n;i++){const p=c.getPoint(i/n),t=c.getTangent(i/n);l.push([p.x-t.z*w/2,p.z+t.x*w/2]);k.push([p.x+t.z*w/2,p.z-t.x*w/2])}
  const v=[],ix=[];l.forEach((p,i)=>{v.push(p[0],y,p[1],k[i][0],y,k[i][1]);if(i<n){const o=i*2;ix.push(o,o+2,o+1,o+1,o+2,o+3)}});
  const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(v,3));g.setIndex(ix);g.computeVertexNormals();
  if(g.attributes.normal.getY(0)<0){g.setIndex(ix.map((_,i)=>ix[i-i%3+2-i%3]));g.computeVertexNormals()}
  const e=new THREE.Mesh(g,mat);e.receiveShadow=true;ctx.add(e)};
 const fence=(a,h=1.4,w=.5)=>{for(let i=1;i<a.length;i++){const p=[X(a[i-1][0]),Z(a[i-1][1])],q=[X(a[i][0]),Z(a[i][1])],l=Math.hypot(q[0]-p[0],q[1]-p[1]);
  const e=new THREE.Mesh(new THREE.BoxGeometry(l+w,h,w),m.near);e.position.set((p[0]+q[0])/2,h/2,(p[1]+q[1])/2);e.rotation.y=-Math.atan2(q[1]-p[1],q[0]-p[0]);e.castShadow=e.receiveShadow=true;ctx.add(e)}};
 // terreno
 const ground=new THREE.Mesh(new THREE.PlaneGeometry(1400,1400).rotateX(-Math.PI/2),m.ground);ground.position.y=-.12;ground.receiveShadow=true;sc.add(ground);hits.push(ground);
 strip([[560,590],[940,445],[1130,360],[1500,215],[1880,75],[1990,30]],5,-.06,m.road);
 strip([[1150,400],[1215,500],[1375,690],[1455,850],[1540,970],[1625,1075]],3,-.05,m.road);
 const ring=[[2085,100],[2130,20],[2230,5],[2330,90],[2450,200],[2510,310],[2440,395],[2330,400],[2220,320],[2120,210]];
 strip(ring,7,-.04,m.road,true);
 flat(world([[2110,110],[2145,50],[2215,38],[2300,110],[2425,225],[2470,310],[2425,358],[2345,362],[2240,290],[2140,190]]),-.03,m.grass);
 flat(world(YARD),0,m.pave);flat(world(COURT),0,m.pave);
 fence([[1400,692],[1470,862],[1620,1036],[2315,598],[2212,480]]);fence([[1462,872],[1328,975],[1322,1130],[1100,1300],[900,1456]]);
 NEAR.forEach(a=>solid(shp(world(a)),3.2,m.near));
 // árvores e viaturas (ilustrativas)
 const tg=new THREE.IcosahedronGeometry(2,2),ti=new THREE.InstancedMesh(tg,m.tree,TREES.length),o=new THREE.Object3D();
 TREES.forEach((p,i)=>{const s=.8+(i*37%10)/16;o.position.set(X(p[0]),1.6*s,Z(p[1]));o.rotation.set(0,i,0);o.scale.set(s,s*.9,s);o.updateMatrix();ti.setMatrixAt(i,o.matrix)});ti.castShadow=true;ctx.add(ti);
 const cars=[];ROWS.forEach(([a,b,c,d,n,g,v])=>{for(let i=0;i<n;i++){const t=n>1?i/(n-1):0;cars.push([a+(c-a)*t,b+(d-b)*t,g,v])}});
 const body=new THREE.InstancedMesh(new THREE.BoxGeometry(4.1,1,1.8),m.car,cars.length),cab=new THREE.InstancedMesh(new THREE.BoxGeometry(2.1,.7,1.6),m.near,cars.length);
 cars.forEach(([x,y,g,v],i)=>{const k=v?1.5:1;o.scale.set(k,v?2:1,v?1.25:1);o.rotation.set(0,g*Math.PI/180,0);o.position.set(X(x),v?1.1:.6,Z(y));o.updateMatrix();body.setMatrixAt(i,o.matrix);
  o.scale.set(v?.8:1,1,v?1.2:1);o.position.y=v?2.2:1.35;o.updateMatrix();cab.setMatrixAt(i,o.matrix)});body.castShadow=true;ctx.add(body,cab);
 // edifícios
 for(const id in ZONES){const z=ZONES[id];z.mat=M(z.color);z.box=new THREE.Box3();
  z.parts.forEach(q=>{const h=q.h||z.h,cut=h*.5,a=world(q.p||q),inn=inset(a,.55);
   const f=flat(inn,.08,z.mat,sc);f.userData={zone:id};hits.push(f);
   const s=shp(a);s.holes.push(new THREE.Path(inn.map(p=>new THREE.Vector2(p[0],-p[1]))));
   const w=solid(s,cut,[m.cut,m.wall],sc);w.userData={zone:id};hits.push(w);z.box.expandByObject(w);
   const up=solid(shp(a),h-cut,m.wall,roofs);up.position.y=cut;up.userData={zone:id};hits.push(up);
   // telhado de duas águas, cumeeira no sentido do comprimento
   const D=(i,j)=>Math.hypot(a[i][0]-a[j][0],a[i][1]-a[j][1]);let b=a;if(D(0,1)>D(1,2))b=[a[1],a[2],a[3],a[0]];
   const mid=(p,q)=>[(p[0]+q[0])/2,(p[1]+q[1])/2],e=mid(b[0],b[1]),g=mid(b[2],b[3]),R=1.3;
   const P=[[...b[0],0],[...b[1],0],[...b[2],0],[...b[3],0],[...e,R],[...g,R]].map(p=>[p[0],h+p[2],p[1]]);
   const T=[[1,2,5],[1,5,4],[3,0,4],[3,4,5],[0,1,4],[2,3,5]],v=[];T.forEach(t=>t.forEach(i=>v.push(...P[i])));
   const rg=new THREE.BufferGeometry();rg.setAttribute('position',new THREE.Float32BufferAttribute(v,3));rg.computeVertexNormals();
   z.rm=z.rm||new THREE.MeshLambertMaterial({color:z.color,side:THREE.DoubleSide});
   const rf=new THREE.Mesh(rg,z.rm);rf.castShadow=true;rf.userData={zone:id};roofs.add(rf);hits.push(rf)})}
 roofs.visible=true;
 S={r,sc,cam,ct,m,hits,roofs,ctx,ground,sun,hemi,all:new THREE.Box3(new THREE.Vector3(X(128),0,Z(270)),new THREE.Vector3(X(2330),8,Z(1410)))};
 theme();size();view(null,.62,0,true);
 ct.addEventListener('change',draw);
}
function theme(){if(!S)return;
 const c={ground:'#f7f9f8',pave:'#e6ebe9',road:'#d3dad7',near:'#eef1ef',wall:'#ffffff',cut:'#1b2a30',tree:'#b9ceb0',car:'#bcc5c2',grass:'#dde6d5'};
 for(const k in c)S.m[k].color.set(c[k]).convertSRGBToLinear();
 for(const k in ZONES)[ZONES[k].mat,ZONES[k].rm].forEach(x=>x.color.set(ZONES[k].color).convertSRGBToLinear());
 S.sc.background=new THREE.Color('#ffffff').convertSRGBToLinear();draw()}
function size(){const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h)return;S.r.setSize(w,h);const c=S.cam;c.left=-w/2;c.right=w/2;c.top=h/2;c.bottom=-h/2;c.updateProjectionMatrix();draw()}

/* ---------- câmara ---------- */
let anim;
function fit(box,phi,th){const w=stage.clientWidth,h=stage.clientHeight,rt=[Math.cos(th),0,-Math.sin(th)],up=[-Math.sin(th)*Math.cos(phi),Math.sin(phi),-Math.cos(th)*Math.cos(phi)];let a=[1e9,-1e9,1e9,-1e9];
 const c=box.getCenter(new THREE.Vector3());for(let i=0;i<8;i++){const p=[(i&1?box.max:box.min).x-c.x,(i&2?box.max:box.min).y-c.y,(i&4?box.max:box.min).z-c.z],u=p[0]*rt[0]+p[2]*rt[2],v=p[0]*up[0]+p[1]*up[1]+p[2]*up[2];a=[Math.min(a[0],u),Math.max(a[1],u),Math.min(a[2],v),Math.max(a[3],v)]}
 return{t:c,z:Math.min((w-32)/(a[1]-a[0]),(h-(box===S.all?40:150))/(a[3]-a[2]))}}
function view(box,phi,th,now){const {ct,cam}=S,f=fit(box||S.all,phi,th),a={t:ct.target.clone(),z:cam.zoom,p:ct.getPolarAngle(),h:ct.getAzimuthalAngle()};
 const set=k=>{const p=Math.max(.0005,a.p+(phi-a.p)*k),h=a.h+(th-a.h)*k;ct.target.lerpVectors(a.t,f.t,k);cam.zoom=a.z*Math.pow(f.z/a.z,k);
  cam.position.set(Math.sin(p)*Math.sin(h),Math.cos(p),Math.sin(p)*Math.cos(h)).multiplyScalar(500).add(ct.target);cam.updateProjectionMatrix();ct.update();draw()};
 cancelAnimationFrame(anim);if(now||calm)return set(1);const s=performance.now();(function go(){const k=Math.min(1,(performance.now()-s)/600);set(1-Math.pow(1-k,3));if(k<1)anim=requestAnimationFrame(go)})()}
let queued;function draw(){if(queued||!S)return;queued=requestAnimationFrame(()=>{queued=0;S.r.render(S.sc,S.cam);place();$('top').setAttribute('aria-pressed',S.ct.getPolarAngle()<.02)})}

/* ---------- balões ---------- */
const els=new Map(),zc=b=>ZONES[b.zone]?.color||'#8d8d87';
function sync(list){st.list=list;const ids=new Set(list.map(b=>b.id));for(const[id,e]of els)if(!ids.has(id)){e.remove();els.delete(id)}
 list.forEach(b=>{let e=els.get(b.id);if(!e){e=document.createElement('div');e.className='b';e.innerHTML='<i></i><div class="box"><button></button><div class="more" hidden><p></p><div><button data-a="edit">Editar</button><button data-a="move">Mover</button><button data-a="del">Apagar</button></div></div></div>';
   e.querySelector('.box>button').onclick=()=>{st.open=st.open===b.id?null:b.id;refresh()};
   e.querySelector('.more>div').onclick=v=>{const a=v.target.dataset.a,cur=st.list.find(x=>x.id===b.id);if(a==='edit')form(cur);if(a==='del')del(cur);if(a==='move'){st.edit=cur;pick('Clique no novo sítio do balão')}};
   stage.append(e);els.set(b.id,e)}});refresh()}
function refresh(){st.list.forEach(b=>{const e=els.get(b.id),t=e.querySelector('.box>button'),o=st.open===b.id;e.style.setProperty('--c',zc(b));t.textContent=b.title||'';t.setAttribute('aria-expanded',o);t.setAttribute('aria-label',b.title||'');
  const p=e.querySelector('p');p.textContent=b.text||'';p.hidden=!b.text;e.querySelector('.more').hidden=!o;e.querySelector('.more>div').hidden=!admin||b.main;e.classList.remove('dot');const x=e.querySelector('.box');e.w=x.offsetWidth;e.h=x.offsetHeight});draw();if(S)place()}
const V=()=>new THREE.Vector3();
function place(){const W=stage.clientWidth,H=stage.clientHeight,done=[];
 [...st.list].sort((a,b)=>(b.id===st.open)-(a.id===st.open)||(b.main===true)-(a.main===true)).forEach((b,n)=>{const e=els.get(b.id);if(!e)return;const zone=ZONES[b.zone];
  const v=V().set(+b.x||0,zone&&b.inside?(st.roof?(+b.h||zone.h)+.8:.2):.2,+b.z||0).project(S.cam),x=(v.x+1)*W/2,y=(1-v.y)*H/2;
  if(x<-20||x>W+20||y<-20||y>H+20){e.style.visibility='hidden';return}e.style.visibility='';
  const open=b.id===st.open;let stem=open||b.main?34:22,w=e.w,h=e.h,bx=Math.max(6,Math.min(W-w-6,x-w/2)),below=y-stem-h<4,by=below?y+stem:y-stem-h;
  const hit=()=>done.some(r=>bx<r[0]+r[2]+4&&bx+w+4>r[0]&&by<r[1]+r[3]+4&&by+h+4>r[1]);
  // se chocar com outro balão, procura um sítio livre (linha mais comprida, acima ou abaixo, um pouco ao lado):
  // o nome fica sempre visível, rode-se o mapa como se rodar
  let dot=false;
  if(!open&&hit()){const base=[bx,by,below,stem];let ok=false;
   for(const st2 of[22,46,70,94,118,142])for(const desce of[false,true])for(const dx of[0,-.42,.42]){if(ok)break;
    const nbx=Math.max(6,Math.min(W-w-6,x-w/2+dx*w)),nby=desce?y+st2:y-st2-h;if(nby<4||nby+h>H-4)continue;
    bx=nbx;by=nby;below=desce;stem=st2;if(!hit())ok=true}
   if(!ok)[bx,by,below,stem]=base}
  e.classList.toggle('dot',dot);done.push([bx,by,w,h]);
  e.style.zIndex=open?5000:dot?10:1000-n;e.style.transform=`translate(${x}px,${y}px)`;
  const box=e.querySelector('.box'),i=e.querySelector('i');box.style.left=bx-x+'px';box.style.top=by-y+'px';i.style.height=stem+'px';i.style.top=below?0:-stem+'px';i.style.transform=below?'scaleY(-1)':''})}
function pick(msg){st.mode='pick';st.open=null;stage.classList.add('pick');$('hint').hidden=false;$('hint').firstChild.textContent=msg;refresh()}
function stop(){st.mode=null;stage.classList.remove('pick');$('hint').hidden=true}
function spotAt(ev){const r=stage.getBoundingClientRect(),rc=new THREE.Raycaster();rc.setFromCamera(new THREE.Vector2((ev.clientX-r.left)/r.width*2-1,1-(ev.clientY-r.top)/r.height*2),S.cam);
 const h=rc.intersectObjects(S.hits.filter(o=>st.roof||o.parent!==S.roofs))[0];if(!h)return;const z=h.object.userData.zone||'',d={x:+h.point.x.toFixed(2),z:+h.point.z.toFixed(2),zone:z,inside:!!z};
 if(z){const p=ZONES[z].parts.find(q=>{const a=(q.p||q).map(p=>[X(p[0]),Z(p[1])]);let c=false;for(let i=0,j=a.length-1;i<a.length;j=i++)if(a[i][1]>d.z!==a[j][1]>d.z&&d.x<(a[j][0]-a[i][0])*(d.z-a[i][1])/(a[j][1]-a[i][1])+a[i][0])c=!c;return c});d.h=p?.h||ZONES[z].h}return d}
function form(b,spot){st.edit=b||null;st.spot=spot||null;$('dt').textContent=b?'Editar balão':'Novo balão';$('ftitle').value=b?.title||'';$('ftext').value=b?.text||'';$('fzone').value=(b||spot).zone||'';$('dlg').showModal();$('ftitle').focus()}
let tt;function toast(m,fn){clearTimeout(tt);$('toast').hidden=false;$('toast').firstChild.textContent=m;$('undo').hidden=!fn;$('undo').onclick=()=>{$('toast').hidden=true;fn()};tt=setTimeout(()=>$('toast').hidden=true,7000)}
async function put(b,novo){const old=st.list;sync([...old.filter(x=>x.id!==b.id),b]);
 try{const r=await st.save.set(b,novo);if(novo){if(st.open===b.id)st.open='b'+r.id;sync([...st.list.filter(x=>x.id!==b.id),{...b,id:'b'+r.id}])}}catch(e){sync(old);toast(e.message)}}
async function del(b){const old=st.list;st.open=null;sync(old.filter(x=>x.id!==b.id));
 try{await st.save.del(b);toast('Balão apagado',()=>put({...b,id:'novo'+Date.now()},true))}catch(e){sync(old);toast(e.message)}}

/* ---------- dados: API da portaria ---------- */
let admin=false;
const MAIN={ed6:[-80.2,40],ed7:[-41,-11],ed8:[-26,7],parque:[51,-32]};
async function api(m,u,d){const r=await fetch(u,{method:m,credentials:'same-origin',headers:d?{'Content-Type':'application/json'}:{},body:d&&JSON.stringify(d)});
 const j=await r.json().catch(()=>null);if(!r.ok)throw new Error(typeof j?.detail==='string'?j.detail:'Erro '+r.status);return j}
const paraApi=b=>({titulo:b.title,texto:b.text||'',x:b.x,z:b.z,altura:b.h||0,zona:b.zone||'',dentro:!!b.inside});
const daApi=b=>({id:'b'+b.id,title:b.titulo,text:b.texto,x:b.x,z:b.z,h:b.altura,zone:b.zona,inside:!!b.dentro});
async function data(){try{
 const [eu,eds,bs]=await Promise.all([api('GET','/api/eu'),api('GET','/api/edificios'),api('GET','/api/mapa/baloes')]);
 admin=eu.perfil==='admin';$('add').hidden=!admin;const fixos=[];
 for(const k in ZONES){const e=eds.find(e=>ZONES[k].re.test(e.nome));if(!e)continue;ZONES[k].name=e.nome;ZONES[k].color=e.cor;
  fixos.push({id:'z-'+k,title:e.nome,text:(e.descricao||'').split(/\s*,\s*/).join('\n'),x:MAIN[k][0],z:MAIN[k][1],zone:k,inside:true,main:true,h:k==='ed7'?9:0})}
 st.save={set:async(b,novo)=>novo?api('POST','/api/mapa/baloes',paraApi(b)):api('PUT','/api/mapa/baloes/'+b.id.slice(1),paraApi(b)),del:b=>api('DELETE','/api/mapa/baloes/'+b.id.slice(1))};
 botoes();theme();sync([...fixos,...bs.map(daApi)])}catch(e){toast(e.message||'Não foi possível ler os balões.')}}

/* ---------- ligações ---------- */
const esc=v=>String(v).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
function botoes(){$('fzone').innerHTML=Object.entries(ZONES).map(([k,z])=>`<option value="${k}">${esc(z.name)}</option>`).join('')+'<option value="">Exterior</option>';
 $('zones').innerHTML='<button data-z="">Ver tudo</button>'+Object.entries(ZONES).map(([k,z])=>`<button data-z="${k}"><b style="background:${esc(z.color)}"></b>${esc(z.name)}</button>`).join('')}
botoes();
$('zones').onclick=e=>{const b=e.target.closest('button');if(!b||!S)return;st.open=null;refresh();const p=S.ct.getPolarAngle()<.02?0:.62;view(b.dataset.z?ZONES[b.dataset.z].box:null,p,0)};
$('top').onclick=()=>{if(S)view(null,S.ct.getPolarAngle()<.02?.62:0,0)};
$('photo').onclick=()=>{if(!S)return;st.photo=!st.photo;$('photo').setAttribute('aria-pressed',st.photo);
 if(!S.pic){const mt=new THREE.MeshBasicMaterial({map:new THREE.TextureLoader().load('/static/img/mapa-instalacoes.jpg?v=1',t=>{t.encoding=THREE.sRGBEncoding;t.anisotropy=8;mt.needsUpdate=true;draw()})});
  S.pic=new THREE.Mesh(new THREE.PlaneGeometry(255.4,145.6).rotateX(-Math.PI/2),mt);S.pic.position.set(X(1277),-.02,Z(728));S.sc.add(S.pic)}
 S.pic.visible=st.photo;S.ctx.visible=!st.photo;draw()};
$('add').onclick=()=>{if(!S||!st.save)return;st.edit=null;pick('Clique na planta onde quer o balão')};
$('cancel').onclick=stop;addEventListener('keydown',e=>{if(e.key!=='Escape'||$('dlg').open)return;if(st.mode)stop();else if(st.open){st.open=null;refresh()}else window.parent!==window&&window.parent.fecharModal?.()});
let dn;stage.addEventListener('pointerdown',e=>dn=[e.clientX,e.clientY]);
stage.addEventListener('pointerup',e=>{if(e.target.tagName!=='CANVAS'||!dn||e.button||Math.hypot(e.clientX-dn[0],e.clientY-dn[1])>6)return;
 if(st.mode==='pick'){const s=spotAt(e);if(!s)return;stop();if(st.edit){const {x,z,h,zone,inside}=s;put({...st.edit,x,z,h:h||0,zone,inside})}else form(null,s)}
 else if(st.open){st.open=null;refresh()}});
$('fcancel').onclick=()=>$('dlg').close();
$('form').onsubmit=e=>{e.preventDefault();const t=$('ftitle').value.trim();if(!t)return;const v={title:t,text:$('ftext').value.trim(),zone:$('fzone').value};
 const b=st.edit?{...st.edit,...v}:{id:'novo'+Date.now(),h:0,...st.spot,...v};$('dlg').close();st.open=b.id;put(b,!st.edit)};
try{build();$('wait').remove()}catch(e){console.error(e);$('wait').innerHTML='<img src="/static/img/mapa-instalacoes.jpg?v=1" alt="Vista aérea das instalações">';document.querySelector('.tools').hidden=$('zones').hidden=true;document.querySelector('.ajuda').textContent='Este computador não consegue mostrar o mapa em 3D; fica a fotografia aérea.'}
if(S){const ro=new ResizeObserver(size);ro.observe(stage);
 document.fonts?.ready.then(refresh);data()}
}
