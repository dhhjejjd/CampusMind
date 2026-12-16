type Proposal = {
 id:string;title:string;closed:number|boolean;owner?:string;event_id?:number
 minimum_count:number;slot_a:number;slot_b:number
 votes:{answer:string;slot_no:number;total:number}[]
}

// Voters can support both slots. The largest future single slot is a lower
// bound on distinct support, not a count of committed participants.
export function proposalWindow(w:Proposal,now:number){
 const windows=[w.slot_a,w.slot_b].map((starts,i)=>({
  starts,slot:i?'B':'A',
  votes:Number(w.votes.find(v=>v.answer==='yes'&&v.slot_no===i+1)?.total||0)
 })).filter(x=>x.starts>now)
 windows.sort((a,b)=>b.votes-a.votes||a.starts-b.starts)
 if(!windows.length)return
 const best=windows[0]
 return {...best,missing:Math.max(0,w.minimum_count-best.votes)}
}

export function priorities(wishes:Proposal[],now:(w:Proposal)=>number){
 const result=wishes.filter(w=>!w.closed&&!w.owner&&!w.event_id).flatMap(w=>{
  const choice=proposalWindow(w,now(w))
  return choice?[{id:w.id,title:w.title,...choice}]:[]
 })
 result.sort((a,b)=>a.missing-b.missing||b.votes-a.votes||a.starts-b.starts||a.id.localeCompare(b.id))
 return {open:result.length,ready:result.filter(r=>!r.missing).length,rows:result.slice(0,3)}
}
