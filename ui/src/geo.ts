export type XY=[number,number]
export interface Geo{
 scene?:'neutral'
 boundary:XY[];roads:[number,number,string][];points:Record<number,XY>
 buildings:[number,XY[],number][];green:XY[][]
 pois:{name:string,id:number,pos:XY,anchor:number|null,gap:number,note?:string}[]
 pitches?:{id:number;rings:XY[][]}[]
 track?:{outer:XY[];inner:XY[]}
}
export function walk(g:Geo,from:string,to:string,noStairs:boolean){
 const a=g.pois.find(p=>p.name===from)?.anchor,b=g.pois.find(p=>p.name===to)?.anchor
 if(a===undefined||b===undefined||a===null||b===null||a===b)return null
 const edges=new Map<number,number[]>()
 function link(i:number,j:number){if(!edges.has(i))edges.set(i,[]);edges.get(i)!.push(j)}
 for(const [i,j,type] of g.roads){
  if(noStairs&&type==='steps')continue
  link(i,j);link(j,i)
 }
 const distance=(i:number,j:number)=>Math.hypot(g.points[i][0]-g.points[j][0],g.points[i][1]-g.points[j][1])
 const open=new Set([a]),prev=new Map<number,number>(),cost=new Map([[a,0]])
 const score=(i:number)=>cost.get(i)!+distance(i,b)
 while(open.size){
  let cur=[...open].reduce((i,j)=>score(i)<score(j)?i:j)
  if(cur===b){
   const nodes=[cur],path=[g.points[cur]]
   while(cur!==a){cur=prev.get(cur)!;nodes.unshift(cur);path.unshift(g.points[cur])}
   return {path,nodes,meters:Math.round(cost.get(b)!)}
  }
  open.delete(cur)
  for(const j of edges.get(cur)||[]){
   const next=cost.get(cur)!+distance(cur,j)
   if(next<(cost.get(j)??Infinity)){cost.set(j,next);prev.set(j,cur);open.add(j)}
  }
 }
 return null
}
