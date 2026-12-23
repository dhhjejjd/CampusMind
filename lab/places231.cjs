// Compare the shipped A* with an independent non-heuristic shortest path.
const fs=require('node:fs'),assert=require('node:assert/strict')
const g=require('../src/main/webapp/assets/upc-geo.json')
const extensions=require('../ui/src/assets/data/venueExtensions.json')
const box={}
new Function('module',require('esbuild').transformSync(fs.readFileSync('ui/src/services/geo.ts','utf8'),{loader:'ts',format:'cjs'}).code)(box)
const {walk}=box.exports
const names=['体育馆','南教楼','讲堂群','图书馆总馆','田径场','南门','北门','东门','西北门',...extensions.map(e=>e.name)]
assert.deepEqual(g.pois.map(p=>p.name).sort(),names.sort())
assert.equal(new Set(g.pois.map(p=>p.anchor)).size,13)
for(const p of g.pois)assert.ok(g.points[p.anchor],p.name)
for(const ext of extensions){
 const p=g.pois.find(p=>p.name===ext.name)
 assert.equal(p.anchor,ext.anchor)
 assert.ok(ext.ways.includes(p.id))
}
for(const p of Object.values(g.points))assert.ok(p.length===2&&p.every(Number.isFinite))
for(const noStairs of [false,true]){
 const edges=new Map()
 const link=(i,j)=>{
  const [x,y]=g.points[i],[a,b]=g.points[j]
  if(!edges.has(i))edges.set(i,new Map())
  edges.get(i).set(j,Math.hypot(x-a,y-b))
 }
 for(const [i,j,t] of g.roads){
  if(noStairs&&t==='steps')continue
  link(i,j);link(j,i)
 }
 let connected=0,missing=0
 for(const p of g.pois){
  const distances=new Map([[p.anchor,0]]),todo=new Set([p.anchor])
  while(todo.size){
   let best=Infinity,id
   for(const k of todo)if(distances.get(k)<best){best=distances.get(k);id=k}
   todo.delete(id)
   for(const [next,len] of edges.get(id)||[]){
    if(best+len<(distances.get(next)??Infinity)){distances.set(next,best+len);todo.add(next)}
   }
  }
  assert.equal(walk(g,p.name,'图书馆东馆',noStairs),null)
  for(const q of g.pois){
   const result=walk(g,p.name,q.name,noStairs)
   if(p===q){assert.equal(result,null);continue}
   if(!distances.has(q.anchor)){
    assert.ok(noStairs && [p.name,q.name].includes('体育馆'),'unexpected disconnected route')
    assert.equal(result,null);missing++;continue
   }
   assert.ok(result,p.name+' to '+q.name)
   assert.equal(result.meters,Math.round(distances.get(q.anchor)))
   assert.equal(result.nodes[0],p.anchor)
   assert.equal(result.nodes.at(-1),q.anchor)
   let length=0
   result.nodes.forEach((id,i)=>{
    assert.deepEqual(result.path[i],g.points[id])
    if(i)length+=edges.get(result.nodes[i-1]).get(id)
   })
   assert.equal(Math.round(length),result.meters)
   connected++
  }
 }
 console.log({noStairs,connected,missing})
 assert.equal(connected,noStairs?132:156)
 assert.equal(missing,noStairs?24:0)
}
