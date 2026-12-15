import type { EventRow } from './store'
import { journeys, type Distance } from './journey'
import { mandatory, type Ticket } from './planReview'

type Step = { prompt: string; answers: string[]; correct: number; hint: string; why: string }
type Lesson = { name: string; skill: string; related: RegExp; apply: string; steps: [Step,Step] }

// Locally authored examples, not graded coursework or generated assessments.
export const lessons: Lesson[] = [
  {name:'编程',skill:'判断两段时间是否冲突',related:/编程|程序设计|课表工具/,
   apply:'给课表工具补一个小测试。试试首尾相接、部分重叠、完全包含三种情况。',
   steps:[
    {prompt:'课程 14:00–15:00，值班 15:00–16:00。只算时间，结束时刻不占用，两者冲突吗？',
     answers:['冲突','不冲突'],correct:1,hint:'想一想，15:00 这一刻属于哪段安排？',why:'上一段的结束时刻不算在内。实际换场还要单独预留路程。'},
    {prompt:'会议 09:00–11:00。下面哪一项和它冲突？仍然不计路程。',
     answers:['讨论 09:20–09:40','晨读 08:00–09:00','答疑 11:00–11:30'],correct:0,hint:'两段时间有共同占用的部分就算冲突，包含也算。',why:'讨论的 20 分钟全部落在会议时间内。另外两项只在边界相接。'}
   ]},
  {name:'文献检索',skill:'把检索条件组合起来',related:/文献|检索|馆藏/,
   apply:'用同一资料库检索两次。分别要求两个主题同时出现、任一出现，比较结果范围。',
   steps:[
    {prompt:'搜索结果太多，想保留同时提到风能和储能的论文，选择哪个条件？',
     answers:['风能 AND 储能','风能 OR 储能','风能 NOT 储能'],correct:0,hint:'两个条件都要满足，求的是交集。',why:'AND 同时保留两个条件，OR 允许只满足其中一个。'},
    {prompt:'论文可能用“光伏”或“太阳能”描述主题，但必须涉及储能。选择哪种写法？',
     answers:['光伏 AND 太阳能 AND 储能','(光伏 OR 太阳能) AND 储能','光伏 OR 太阳能 OR 储能'],correct:1,hint:'先把两个可替换的词放进括号。',why:'括号里任一词出现都可以，最后再用 AND 要求出现储能。'}
   ]},
  {name:'摄影',skill:'让画面交代人物与环境',related:/摄影|影像|构图/,
   apply:'对同一处窗景拍一张全景和一张细节照，比较它们分别交代了什么信息。',
   steps:[
    {prompt:'想让观众一眼看出主角身处图书馆，哪个开场画面能提供最直接的环境线索？',
     answers:['指尖特写','人物和成排书架的全景','只拍鞋带'],correct:1,hint:'看画面里有没有足够的空间线索。',why:'人物与书架同时入画，更容易交代两者的空间关系。'},
    {prompt:'已经交代了地点，现在想让观众读清书签上的一句话，下一镜拍什么？',
     answers:['校园远景','整排书架','书签文字特写'],correct:2,hint:'想让文字占据更多画面。',why:'特写能让观众注意到文字。信息目标变化时，景别也应改变。'}
   ]}
]

export function workshops(index:number,events:EventRow[],tickets:Ticket[],now:number,distance:Distance){
  const mine=new Map(tickets.map(t=>[t.event_id,t]))
  const held=events.filter(e=>e.phase==='live' && mandatory(mine.get(e.id),now))
  return events.filter(e=>e.phase==='live' && Number(e.public_catalog)===1 &&
    lessons[index].related.test(e.title) && !mine.has(e.id) &&
    e.starts>now && e.starts<now+7*86400 && e.deadline>now &&
    Number(e.register_at||0)<=now && e.waiting===0 && e.capacity>e.booked+Number(e.offered||0))
   .sort((a,b)=>a.starts-b.starts||a.id-b.id)
   .filter(e=>{
     const prev=held.filter(f=>f.ends<=e.starts).sort((a,b)=>b.ends-a.ends)[0]
     const next=held.filter(f=>f.starts>=e.ends).sort((a,b)=>a.starts-b.starts)[0]
     if(held.some(f=>f.starts<e.ends&&e.starts<f.ends))return false
     const fixed=[prev,next].filter(Boolean).map(f=>({...f,fixed:true}))
     return journeys([...fixed,e],distance,15*60,[e.id],1).routes.length===1
   }).slice(0,2)
}
