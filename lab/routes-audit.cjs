const fs=require('node:fs'),assert=require('node:assert/strict')
const code=require('esbuild').buildSync({entryPoints:['ui/src/services/geo.ts'],bundle:true,platform:'node',write:false}).outputFiles[0].text
const m={exports:{}}
new Function('module',code)(m)
const g=JSON.parse(fs.readFileSync('src/main/webapp/assets/upc-geo.json'))
let checks=[]
for(const stairs of [false,true]){
 const edges=new Map()
 for(const [i,j,type] of g.roads){
  if(stairs&&type==='steps')continue
  const a=g.points[i],b=g.points[j],cost=Math.hypot(a[0]-b[0],a[1]-b[1])
  for(const [a,b] of [[i,j],[j,i]]){
   if(!edges.has(a))edges.set(a,[])
   edges.get(a).push([b,cost])
  }
 }
 for(const a of g.pois){
  const dist=new Map([[a.anchor,0]]),open=new Set([a.anchor])
  while(open.size){
   const i=[...open].reduce((x,y)=>dist.get(x)<dist.get(y)?x:y)
   open.delete(i)
   for(const [j,v] of edges.get(i)||[])if((dist.get(j)??Infinity)>dist.get(i)+v){
    dist.set(j,dist.get(i)+v);open.add(j)
   }
  }
  for(const b of g.pois){
   const actual=m.exports.walk(g,a.name,b.name,stairs)
   const expected=a===b||!dist.has(b.anchor)?null:Math.round(dist.get(b.anchor))
   assert.equal(actual?.meters??null,expected)
   checks.push({from:a.name,to:b.name,excludeSteps:stairs,meters:expected})
  }
 }
}
console.log(checks.length,checks.filter(x=>x.meters).length)
fs.writeFileSync(process.env.OUT+'/routes.json',JSON.stringify(checks,null,2))
