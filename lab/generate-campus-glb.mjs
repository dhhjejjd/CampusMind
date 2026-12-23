import * as T from 'three'
import { GLTFExporter } from 'three/examples/jsm/exporters/GLTFExporter.js'
import fs from 'node:fs'
import path from 'node:path'

globalThis.FileReader = class { readAsArrayBuffer(blob){ blob.arrayBuffer().then(x=>{this.result=x;this.onloadend?.()}) } readAsDataURL(blob){ blob.arrayBuffer().then(x=>{this.result='data:application/octet-stream;base64,'+Buffer.from(x).toString('base64');this.onloadend?.()}) } }
const out = path.resolve('src/main/webapp/assets/twin-models'); fs.mkdirSync(out,{recursive:true})
const mat=(color,opts={})=>new T.MeshStandardMaterial({color,roughness:.55,metalness:.12,...opts})
function box(g,size,pos,m){const o=new T.Mesh(new T.BoxGeometry(...size),m);o.position.set(...pos);o.castShadow=o.receiveShadow=true;g.add(o);return o}
function windows(g,w,d,h,m){for(const side of [-1,1]) for(let i=0;i<5;i++){const x=-w*.4+i*w*.2;box(g,[w*.12,h*.42,.8],[x,h*.48,side*d/2+.4],m)} for(const side of [-1,1]) for(let i=0;i<3;i++){const z=-d*.3+i*d*.3;box(g,[.8,h*.42,d*.14],[side*w/2+.4,h*.48,z],m)}}
function make(name,kind){const g=new T.Group(); const wall=mat(kind==='library'?0xdbe8ea:kind==='hall'?0xe5d0b3:kind==='arena'?0x7993a3:0xd5dfd8); const roof=mat(kind==='library'?0x6e899c:kind==='hall'?0x92684e:kind==='arena'?0x355f74:0x69877b); const glass=mat(0x78c7d4,{emissive:0x3a9cad,emissiveIntensity:.2,metalness:.35,roughness:.18}); const trim=mat(kind==='hall'?0xe5a15d:kind==='arena'?0xf0b64a:0x62b59d,{metalness:.25,roughness:.35});
 if(kind==='field'){const grass=mat(0x4b9b6d);box(g,[100,3,100],[0,1,0],grass);const ring=new T.Mesh(new T.TorusGeometry(36,7,12,64),mat(0xd85d48));ring.rotation.x=Math.PI/2;ring.position.y=3;g.add(ring);box(g,[42,2,42],[0,3,0],mat(0x4eaa70));}
 else {box(g,[100,62,70],[0,31,0],wall); windows(g,100,70,62,glass); box(g,[106,5,76],[0,65,0],roof); box(g,[58,4,8],[0,67,-38],trim);box(g,[38,5,8],[0,17,-40],trim);box(g,[36,2,13],[0,12,-47],glass); if(kind==='library'){box(g,[84,10,64],[0,72,0],wall);box(g,[68,9,54],[0,81,0],wall);box(g,[50,8,42],[0,89,0],wall)} if(kind==='arena'){const dome=new T.Mesh(new T.SphereGeometry(52,32,16,0,Math.PI*2,0,Math.PI/2),roof);dome.scale.y=.62;dome.position.y=66;g.add(dome);for(let i=-2;i<=2;i++)box(g,[2,54,76],[i*18,35,0],trim)} if(kind==='hall'){for(let i=0;i<3;i++)box(g,[86-i*12,3,5],[0,20+i*20,-38],trim);box(g,[72,10,12],[0,32,-45],glass)}}
 g.traverse(o=>{if(o.isMesh){o.castShadow=o.receiveShadow=true}});return g}
const models=[['体育馆','arena'],['田径场','field'],['图书馆总馆','library'],['图书馆东馆','library'],['讲堂群','hall'],['南教楼','teaching']]
const exporter=new GLTFExporter()
for(const [name,kind] of models){const file={体育馆:'sports-hall',田径场:'athletics-field',图书馆总馆:'library-main',图书馆东馆:'library-east',讲堂群:'lecture-halls',南教楼:'south-teaching'}[name];await new Promise((resolve,reject)=>exporter.parse(make(name,kind),data=>{fs.writeFileSync(path.join(out,file+'.glb'),Buffer.from(data));resolve()},reject,{binary:true}))}
console.log('generated',models.length,'GLB assets in',out)
