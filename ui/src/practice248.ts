/** Device-only, consented practice. These prompts are different from the server variants. */
export const exercises = {
  boundary: {
    label: '首尾相接',
    question: '图书角按“含开始、不含结束”分配。甲借到 14:25，乙从 14:25 借。重叠几分钟？',
    options: ['0 分钟', '1 分钟'], correct: 0,
    why: '14:25 只属于乙，甲的使用区间已经结束。'
  },
  containment: {
    label: '区间包含',
    question: '场地检修 13:00 至 17:00，快递取件点借用 15:00 至 15:25。会占用检修时间吗？',
    options: ['不会，两个起点不同', '会，整段借用都在检修期内'], correct: 1,
    why: '较晚的开始时间 15:00 早于较早的结束时间 15:25，两段有交集。'
  },
  travel: {
    label: '转场时间',
    question: '演讲 16:00 结束，16:12 要在另一栋楼上课。走路需 9 分钟，进楼需 4 分钟。最少差几分钟？',
    options: ['差 1 分钟', '还有 3 分钟富余'], correct: 0,
    why: '走路和进楼共 13 分钟，课间只有 12 分钟。'
  },
  and: {
    label: '同时满足',
    question: '筛选“可外借 AND 带插图”。一本带插图、仅限馆内阅读的书会入选吗？',
    options: ['会', '不会'], correct: 1,
    why: '满足一项还不够，这本书不满足可外借。'
  },
  or: {
    label: '至少一项',
    question: '筛选“含实验数据 OR 含源代码”。同时提供数据和代码的论文能入选吗？',
    options: ['可以', '不可以，只能满足一项'], correct: 0,
    why: '任意一项满足就可以，两项都满足也可以。'
  }
} as const

export type Concept = keyof typeof exercises
export function isConcept(value: unknown):value is Concept {
  return typeof value==='string' && Object.hasOwn(exercises,value)
}
export type Review = { concept:Concept; day:number }
export function shanghaiDay(now:number){
  return Math.floor((now+8*3600000)/86400000)
}
export async function deviceKey(owner:string){
  if(!owner)throw Error('missing student')
  const bytes=new TextEncoder().encode('local-review/248/'+owner)
  const hash=await crypto.subtle.digest('SHA-256',bytes)
  return 'practice248:'+Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')
}
export function readReview(key:string,now:number):Review|undefined{
  const raw=localStorage.getItem(key)
  if(!raw)return
  let row:Review|undefined
  try{row=JSON.parse(raw)}catch{ /* discard unreadable entry */ }
  const age=row?shanghaiDay(now)-row.day:NaN
  if(!row||!isConcept(row.concept)||!Number.isSafeInteger(row.day)||age<0||age>7||Object.keys(row).length!==2){
    localStorage.removeItem(key)
    return
  }
  return row
}
