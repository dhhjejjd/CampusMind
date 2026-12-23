import {newDeparture,type Stop,type Distance} from './journey'
import {walk,type Geo} from './geo'
export type BlockedSegment={from:number;to:number;label:string}
export function closeRoad(g:Geo,blocked?:BlockedSegment):Geo{
 if(!blocked)return g
 const {from,to}=blocked
 return {...g,roads:g.roads.filter(([a,b])=>!(a===from&&b===to||a===to&&b===from))}
}
export function legs(rows:Stop[],distance:Distance,gap:number){
 return rows.slice(1).map((to,j)=>{
  const from=rows[j],span=to.starts-from.ends
  const reset=newDeparture(from.ends,to.starts)
  const meters=reset?undefined:from.place===to.place?0:distance(from.place,to.place)
  const seconds=meters==null?undefined:Math.ceil(meters/1.2)
  const slack=seconds==null?undefined:span-seconds-gap*60
  return {from,to,meters,span,seconds,slack,reset}
 })
}
export function duration(n:number){
 const m=Math.floor(Math.abs(n)/60),s=Math.abs(n)%60
 return (m?m+' 分 ':'')+(s||!m?s+' 秒':'')
}
export function midpoint(g:Geo,from:string,to:string,avoid:boolean):BlockedSegment|undefined{
 const route=walk(g,from,to,avoid)
 if(!route||route.nodes.length<2)return
 const i=Math.floor(route.nodes.length/2)
 return {from:route.nodes[i-1],to:route.nodes[i],label:from+' → '+to}
}
export function compareRows(before:Stop[],after:Stop[]){
 const a=new Set(before.filter(x=>!x.fixed).map(x=>x.id))
 const b=new Set(after.filter(x=>!x.fixed).map(x=>x.id))
 return {lost:before.filter(x=>!x.fixed&&!b.has(x.id)),added:after.filter(x=>!x.fixed&&!a.has(x.id))}
}