import * as T from 'three'
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js'
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import type {Geo,XY} from './geo'
export function draw(el:HTMLElement,g:Geo,path:XY[],focus:string,select:(name:string)=>void){
 const renderer=new T.WebGLRenderer({antialias:true})
 renderer.setPixelRatio(Math.min(devicePixelRatio,2))
 el.append(renderer.domElement)
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(43,1,1,6000)
 scene.background=new T.Color(0xe8eeef)
 const ctrl=new OrbitControls(camera,renderer.domElement)
 const xs=path.map(p=>p[0]),ys=path.map(p=>p[1])
 const mid=(v:number[])=>(Math.min(...v)+Math.max(...v))/2
 const [x,y]=path.length?[mid(xs),mid(ys)]:g.pois.find(p=>p.name===focus)?.pos||[720,780]
 const size=path.length?Math.max(260,Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys))*1.55:focus?440:1570
 ctrl.target.set(x,0,y);camera.position.set(x,size,y+size*.78)
 ctrl.maxPolarAngle=1.38;ctrl.maxDistance=3200;ctrl.minDistance=80
 ctrl.update()
 scene.add(new T.HemisphereLight(0xffffff,0xb3b9b9,2))
 const sun=new T.DirectionalLight(0xfff2d5,2);sun.position.set(-500,800,600);scene.add(sun)
 const shape=(pts:XY[])=>new T.Shape(pts.map(([x,y])=>new T.Vector2(x,-y)))
 const models:T.Mesh[]=[]
 const sites=new Map(g.pois.map(p=>[p.id,p.name]))
 function meshes(parts:T.BufferGeometry[],color:number,owners?:number[]){
  if(!parts.length)return
  const merged=mergeGeometries(parts)
  const mesh=new T.Mesh(merged,new T.MeshStandardMaterial({color,side:T.DoubleSide}))
  if(owners){
   // mergeGeometries retains triangle order. Preserve picking without one draw per building.
   let end=0
   mesh.userData.ranges=parts.map((part,i)=>({end:end+=(part.index?.count??part.attributes.position.count)/3,id:owners[i]}))
   models.push(mesh)
  }
  parts.forEach(p=>p.dispose())
  scene.add(mesh)
 }
 meshes([new T.ShapeGeometry(shape(g.boundary)).rotateX(-Math.PI/2)],0xbcd5b7)
 meshes(g.green.map(p=>new T.ShapeGeometry(shape(p)).rotateX(-Math.PI/2).translate(0,.35,0)),0x79b793)
 if(g.track){
  const ring=shape(g.track.outer)
  ring.holes.push(new T.Path(g.track.inner.map(([x,y])=>new T.Vector2(x,-y))))
  meshes([new T.ShapeGeometry(ring).rotateX(-Math.PI/2).translate(0,.52,0)],focus==='田径场'?0xe67d3b:0xb95745,[g.pois.find(p=>p.name==='田径场')?.id??0])
 }
 const id=g.pois.find(p=>p.name===focus)?.id
 for(const group of g.pitches??[]){
  meshes(group.rings.map(pts=>new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI/2).translate(0,.5,0)),id===group.id?0xe68743:0x54966c,group.rings.map(()=>group.id))
 }
 for(const selected of [false,true]){
  const parts=g.buildings.filter(([i])=>(i===id)===selected)
  meshes(parts.map(([,pts,n])=>new T.ExtrudeGeometry(shape(pts),{depth:n?n*3.5:11,bevelEnabled:false}).rotateX(-Math.PI/2)),selected?0xe87b34:0xe7e3d7,parts.map(([i])=>i))
 }
 const strip=([a,b]:[XY,XY],width:number,h:number)=>{
  const dx=b[0]-a[0],dy=b[1]-a[1]
  return new T.PlaneGeometry(Math.hypot(dx,dy),width).rotateX(-Math.PI/2).rotateY(-Math.atan2(dy,dx)).translate((a[0]+b[0])/2,h,(a[1]+b[1])/2)
 }
 meshes(g.roads.map(([a,b,k])=>strip([g.points[a],g.points[b]],k==='footway'?3:6,1)),0xfffdf2)
 meshes(path.slice(1).map((p,i)=>strip([path[i],p],7,2)),0x304bdf)
 const labels:T.Sprite[]=[]
 for(const poi of g.pois){
  if(path.length)break
  const canvas=document.createElement('canvas')
  canvas.width=320;canvas.height=96
  const ctx=canvas.getContext('2d')!
  ctx.fillStyle=poi.name===focus?'#414ab3':'#1c3047'
  ctx.beginPath();ctx.roundRect(4,4,312,88,16);ctx.fill()
  ctx.fillStyle='white';ctx.textAlign='center';ctx.font='bold 52px Microsoft YaHei,sans-serif';ctx.fillText(poi.name,160,65)
  const texture=new T.CanvasTexture(canvas);texture.colorSpace=T.SRGBColorSpace
  const sprite=new T.Sprite(new T.SpriteMaterial({map:texture,depthTest:false,depthWrite:false}))
  sprite.position.set(poi.pos[0],48,poi.pos[1]);sprite.name=poi.name;sprite.renderOrder=10
  labels.push(sprite);scene.add(sprite)
 }
 if(path.length){
  for(const [i,pt] of [path[0],path[path.length-1]].entries()){
   const mark=new T.Mesh(new T.CylinderGeometry(8,8,28),new T.MeshBasicMaterial({color:i?0xba4920:0x162844}))
   mark.position.set(pt[0],15,pt[1]);scene.add(mark)
  }
 }
 let start=[0,0]
 renderer.domElement.onpointerdown=e=>{start=[e.clientX,e.clientY]}
 renderer.domElement.onclick=e=>{
  if(Math.hypot(e.clientX-start[0],e.clientY-start[1])>5)return
  const rect=renderer.domElement.getBoundingClientRect(),ray=new T.Raycaster()
  ray.setFromCamera(new T.Vector2(2*(e.clientX-rect.left)/rect.width-1,1-2*(e.clientY-rect.top)/rect.height),camera)
  const hit=ray.intersectObjects(labels.filter(label=>label.visible))[0]
  if(hit)return select(hit.object.name)
  const surface=ray.intersectObjects(models,false)[0]
  if(surface?.faceIndex==null)return
  const face=surface.faceIndex
  const range=surface.object.userData.ranges.find((part:{end:number})=>face<part.end)
  const name=range&&sites.get(range.id)
  if(name)select(name)
 }
 // Prefer the selected place, hide collisions while zoomed out. Geometry remains clickable.
 labels.sort((a,b)=>Number(b.name===focus)-Number(a.name===focus))
 const projected=new T.Vector3()
 const render=()=>{
  camera.updateMatrixWorld()
  const reserved:{x:number,y:number,w:number,h:number}[]=[]
  for(const label of labels){
   const width=label.position.distanceTo(camera.position)*.105
   label.scale.set(width,width*.3,1)
   projected.copy(label.position).project(camera)
   const halfHeight=width/(2*Math.tan(T.MathUtils.degToRad(camera.fov/2))*Math.max(.01,-label.position.clone().applyMatrix4(camera.matrixWorldInverse).z))
   const w=halfHeight/camera.aspect,h=halfHeight*.3
   label.visible=projected.z>=-1&&projected.z<1&&Math.abs(projected.x)+w<1&&Math.abs(projected.y)+h<1&&
     !reserved.some(r=>Math.abs(r.x-projected.x)<r.w+w+.006&&Math.abs(r.y-projected.y)<r.h+h+.006)
   if(label.visible)reserved.push({x:projected.x,y:projected.y,w,h})
  }
  renderer.render(scene,camera)
 }
 ctrl.addEventListener('change',render)
 const ro=new ResizeObserver(()=>{if(!el.clientHeight)return;camera.aspect=el.clientWidth/el.clientHeight;camera.updateProjectionMatrix();renderer.setSize(el.clientWidth,el.clientHeight);render()})
 ro.observe(el)
 return ()=>{ro.disconnect();ctrl.dispose();labels.forEach(l=>{l.material.map?.dispose();l.material.dispose()});scene.traverse(o=>{if(o instanceof T.Mesh){o.geometry.dispose();o.material.dispose()}});renderer.dispose();renderer.forceContextLoss();renderer.domElement.remove()}
}
