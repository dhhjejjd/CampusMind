import {topic,themes} from './places'
import type {EventRow} from './store'
type Ticket={event_id:number;state:string;expires?:number}
export function plan(events:EventRow[],tickets:Ticket[],now:number,day:number|null,gap:number,preference:string,skip:number[],query?:PlanQuery){
 const mine=new Map(tickets.map(t=>[t.event_id,t]))
 const fixed=events.filter(e=>{
  const t=mine.get(e.id)
  return e.phase==='live'&&t&&(['booked','in'].includes(t.state)||(t.state==='offered'&&Number(t.expires)>now))
 })
 const fits=(a:EventRow,b:EventRow)=>a.ends+(!query&&a.place===b.place?0:60*gap)<=b.starts
 const start=(Math.floor((now+28800)/86400)+(day??0))*86400-28800
 const options=events.filter(e=>Number(e.public_catalog)!==0&&e.phase==='live'&&!mine.has(e.id)&&!skip.includes(e.id)&&
  e.starts>now&&e.starts>=start&&e.starts<start+(day===null?7:1)*86400&&e.ends>e.starts&&
  now>=Number(e.register_at||0)&&now<e.deadline&&e.capacity>Number(e.booked)+Number(e.offered||0)&&
  (!query||matchPlan(e,query))&&fixed.every(f=>fits(f,e)||fits(e,f))).sort((a,b)=>a.starts-b.starts||a.id-b.id)
 // Best chain ending at each candidate for each length, capped at three suggestions.
 type Chain={score:number;rows:EventRow[]}
 const best:Chain[][]=[]
 let winner:Chain={score:0,rows:[]}
 for(const [i,e] of options.entries()){
  const points=themes[topic(e.title)]===preference?5:1
  const row:Chain[]=[{score:points,rows:[e]}]
  for(let j=0;j<i;j++){
   if(!fits(options[j],e))continue
   for(let n=1;n<3;n++){
    const prev=best[j][n-1]
    if(prev&&(!row[n]||row[n].score<prev.score+points))row[n]={score:prev.score+points,rows:[...prev.rows,e]}
   }
  }
  best.push(row)
  for(const item of row)if(item.score>winner.score)winner=item
 }
 return winner.rows
}

export type PlanQuery={day:number|null;period:string;theme:string;gap:number}
function matchPlan(e:EventRow,q:PlanQuery){
 const hour=Math.floor((e.starts+28800)/3600)%24
 const tag=themes[topic(e.title)]
 return (!q.period||q.period===(hour<12?'上午':hour<18?'下午':'晚上'))&&
 (!q.theme||tag===q.theme||(q.theme==='运动'&&tag==='羽毛球'))
}
export function parsePlan(text:string,last?:PlanQuery):PlanQuery|undefined{
 const input=text.replace(/[ ，。！、]/g,'')
 if(/报名|退票|签到|取消|不要|排除|不想|周末|星期|周[一二三四五六日]|第|#/.test(input))return
 const tag=themes.slice(0,-1).find(x=>input.includes(x))
 const date=['今天','明天','后天'].findIndex(d=>input.includes(d))
 const period=input.match(/上午|下午|晚上/)?.[0]
 const mins=input.match(/(半小时|一小时|[0-9]{1,3}分钟)/)?.[0]
 const explicit=/排行程|规划行程|安排行程|安排活动|排一下行程|帮我安排/.test(input)
 if(!explicit&&!(tag&&date>=0&&/想|间隔|留/.test(input))&&!(last&&/^(改|换|只看|不限|间隔|留|今天|明天|后天|上午|下午|晚上|未来七天)/.test(input)&&(date>=0||period||mins||tag||/不限|未来七天/.test(input))))return
 const q=last?{...last}:{day:null,period:'',theme:'',gap:15}
 if(date>=0)q.day=date
 if(/未来七天|不限日期/.test(input))q.day=null
 if(period)q.period=period
 if(/不限时段|全天/.test(input))q.period=''
 if(tag)q.theme=tag
 if(/不限主题|不限类型/.test(input))q.theme=''
 if(mins)q.gap=mins==='半小时'?30:mins==='一小时'?60:parseInt(mins)
 return q
}
