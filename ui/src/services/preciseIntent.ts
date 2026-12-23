/** Read-only itinerary constraints. All times are epoch seconds on the Beijing calendar. */
export type PreciseIntent = {
  day:string
  from?:string
  departAt?:number
  to?:string
  arriveBy?:number
  via:string[]
  avoidSteps:boolean
  theme?:string
  gap?:number
}
export type PreciseResult = {kind:'skip'} | {kind:'clarify';question:string} | {kind:'plan';intent:PreciseIntent}
const clarify=(question:string):PreciseResult=>({kind:'clarify',question})
const skip:PreciseResult={kind:'skip'}
const weekdays=['sun','mon','tue','wed','thu','fri','sat']
const offset=28800, daySec=86400
const midnight=(time:number)=>Math.floor((time+offset)/daySec)*daySec-offset
const clock=/(凌晨|清晨|早上|上午|中午|下午|傍晚|晚上)?([0-9]{1,2}|[零〇一二两三四五六七八九十]{1,3})(?::(\d{1,2})(?::(\d{1,2}))?|[点时](?:钟|(半|一刻|三刻|[零〇一二两三四五六七八九十]{1,3}|\d{1,2})分?)?)/g
import {calendarPlaces} from './calendarImport'
const venue=new RegExp([...calendarPlaces,'总馆','东馆','西北门','东门','北门','南门','逸夫楼']
 .sort((a,b)=>b.length-a.length).map(n=>n.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'g')
const themes=['羽毛球','讲座','阅读','摄影','音乐','志愿','运动','能源','检索','科技','社团']
const uncertain='请核对准确时间，可写“明天 14:10 下课，17:30 前到体育馆”。'
function numeric(raw:string){
  if(!raw)return 0
  if(/^\d+$/.test(raw))return Number(raw)
  if(raw==='半')return 30
  if(raw==='一刻')return 15
  if(raw==='三刻')return 45
  const digits=raw.replace(/两/g,'二').replace(/〇/g,'零').replace(/[零一二三四五六七八九]/g,c=>String('零一二三四五六七八九'.indexOf(c)))
  const match=digits.match(/^([1-9]?)十([1-9]?)$/)
  return match?Number(match[1]||1)*10+Number(match[2]||0):/^\d$|^0\d$/.test(digits)?Number(digits):NaN
}

export function parsePreciseIntent(text:string,now:number,previous?:PreciseIntent):PreciseResult {
  let q=text.normalize('NFKC').trim().replace(/星期|礼拜/g,'周').replace(/\s+/g,'')
  // A planning edit must never execute an action or change a real duty assignment.
  const clearEnd=/(?:取消|去掉|移除|解除)(?:之前的|原来的)?(?:值班|到达|终点|目的地)(?:时间)?(?:约束|限制|条件|要求)|(?:不用|不必|无需)(?:再)?去?值班了?/
  const clearStart=/(?:取消|去掉|移除|解除)(?:下课|出发|起点)(?:时间)?(?:约束|限制|条件|要求)/
  const allowSteps=/(?:取消|去掉)(?:避开|避让|避)?(?:台阶|楼梯)(?:限制|约束)?|(?:可以|能|允许)走(?:台阶|楼梯)|(?:不用|无需)避开(?:台阶|楼梯)/
  const withoutEdits=q.replace(clearEnd,'').replace(clearStart,'').replace(allowSteps,'')
  if(/转让|请帮我换岗|换岗|排班|报名|退票|签到|候补|审批|预约|代办|通知|提醒我|删除|保存|取消|发送|同意|拒绝|请假|换班|接班|确认值班|日历|密码|验证码|手机号|密钥|#/.test(withoutEdits))return skip
  if(/^(?:今天|明天|后天|周[一二三四五六日天])(?:上午|下午|晚上)(?:临时)?(?:有课|没空|有事)/.test(q)&&!q.includes(':'))return skip
  if(!q||(!/(?:下课|出发|启程|最晚|必须到|值班|行程|规划|重排)/.test(q)&&/天气|是谁|几点了|票夹|我的收藏|如何使用|是谁的|什么是|是什么|在哪里|有哪些[？?]?$/.test(q)))return skip
  const precise=/\d:|[\d零〇一二两三四五六七八九十][点时](?!间)|下课|出发|启程|最晚|必须到|到达|途经|路过|经过|台阶|阶梯|楼梯|无障碍|值班|到岗/.test(q)
  const planning=/安排|规划|行程|计划|排活动|帮我排|想参加|想去|下课|出发|启程|最晚|必须到|到岗|值班|有空|途经|路过/.test(q)
  if(!previous&&(!precise||!planning))return skip
  if(previous&&!planning&&!precise&&!/^(?:那就|再|请|帮我|只看|换|调整|改|避开|去掉|取消|不用|无需|不必|可以走|允许走|今天|明天|后天|周|上午|下午|晚上|间隔|留|缓冲|不限)/.test(q))return skip
  if(!Number.isFinite(now)||now<1e9||now>=1e11)return clarify('需要先同步服务器时间，请刷新后重试。')
  if(/(?:\d{7,}|[\w.-]+@[\w.-]+)/.test(q))return clarify('请移除联系方式或编号，仅保留时间、场馆和行程要求。')
  if(/[@%]/.test(q))return clarify('请只填写日期、场馆和时间，不要包含其他标记。')
  if(text.length>400)return clarify('条件较多，请先告诉我出发时间和需要到达的地点。')
  if(/途经|路过|经过|顺道|顺路|中途|绕道|先去|先到|再去|再到|途径|经停|停留/.test(q)||previous?.via.length)
    return clarify('途经点需要预留停留时间。请先把途经地点、到达和离开时间添加为手动日程，再安排活动。')
  if(/大概|大约|左右|好像|估计|可能|记不|不确定|差不多|忘记|忘了|约莫|不太清楚|前后|[或还]是|或者|也许|也行|\d或|约\d/.test(q))return clarify(uncertain)
  if(/图书馆(?!总馆|东馆)|图书楼/.test(q))return clarify('你指图书馆总馆还是图书馆东馆？请补全馆名。')
  if(/(?:不限日期|未来[7七]天|这周末|周末|每天|下个月|下个周|跨天|隔天|次日|第二天|大后天|昨天)/.test(q))
    return clarify('精确行程需要指定同一天，请选未来七天内的一个日期。')
  const intent:PreciseIntent=previous?{...previous,via:[...previous.via]}:{day:'',avoidSteps:false,via:[]}
  const today=midnight(now), wd=(Math.floor((today+offset)/daySec)+4)%7
  const ref=previous?.departAt??previous?.arriveBy
  let base=ref==null?undefined:midnight(ref)
  let day:number|undefined
  q=q.replace(/(?:(?:\d{4}[-年])?\d{1,2}月\d{1,2}[日号]|\d{4}-\d{1,2}-\d{1,2})|今天|今日|明天|明日|后天|(?:本|这|下)?周[一二三四五六日天]/g,token=>{
    let d=0
    if(token.includes('周')){
      const target=('一二三四五六日天'.indexOf(token.slice(-1))+1)%7
      const dow=token.endsWith('天')?0:target
      d=(dow-wd+7)%7
      if(token.startsWith('下')||token.startsWith('本')||token.startsWith('这'))
        d=(dow+6)%7-(wd+6)%7+(token.startsWith('下')?7:0)
    } else if(/^\d/.test(token)){
      const parts=token.match(/\d+/g)!.map(Number)
      const [m,date]=parts.slice(-2)
      let year=parts.length===3?parts[0]:new Date((today+offset)*1000).getUTCFullYear()
      if(parts.length===2&&m===1&&new Date((today+offset)*1000).getUTCMonth()===11)year++
      const stamp=Date.UTC(year,m-1,date)/1000-offset
      const check=new Date((stamp+offset)*1000)
      d=check.getUTCMonth()===m-1&&check.getUTCDate()===date?(stamp-today)/daySec:NaN
    }else d=token==='后天'?2:token.startsWith('明')?1:0
    day=day==null||day===d?d:NaN
    return ''
  })
  if(day!=null){
    if(!Number.isInteger(day)||day<0||day>6)return clarify('请给出未来七天内同一天的日期，出发和到达不能跨天。')
    const target=today+day*daySec
    if(base!=null){
      if(intent.departAt!=null)intent.departAt+=target-base
      if(intent.arriveBy!=null)intent.arriveBy+=target-base
    }
    base=target
  }
  if(base==null||base<today||base>=today+7*daySec)return clarify('要安排哪一天？请带上日期和时间，例如“明天 14:10 从南教楼出发”。')
  const difference=(base-today)/daySec
  intent.day=['today','tomorrow','after'][difference]??weekdays[(wd+difference)%7]

  const removeEnd=clearEnd.test(q),removeStart=clearStart.test(q)
  if(removeEnd){
    if(!previous?.arriveBy)return clarify('目前没有到达时间限制。你想修改哪个行程条件？')
    delete intent.to; delete intent.arriveBy; q=q.replace(clearEnd,'')
  }
  if(removeStart){
    if(!previous?.departAt)return clarify('目前没有出发时间限制。你想修改哪个行程条件？')
    delete intent.from; delete intent.departAt; q=q.replace(clearStart,'')
  }
  if(allowSteps.test(q)){intent.avoidSteps=false;q=q.replace(allowSteps,'')}
  const avoid=/(?:避开|避让|避免|不要走|不走|不能走|别走|绕开|避|不爬|不要)(?:台阶|楼梯|阶梯)/g
  if(q.match(avoid)){intent.avoidSteps=true;q=q.replace(avoid,'')}
  if(/无障碍|轮椅|台阶|楼梯|阶梯|爬坡|坡道|步行不超过|骑车|开车|公交|打车/.test(q))
    return clarify('步行路网只能排除已标注的台阶段，无法保证无障碍。是否只要求避开台阶？')
  const gaps=[...q.matchAll(/(?:缓冲|间隔|预留|留出|留)(?:至少|为|改为|改成)?(\d+分钟|半小时|一小时)/g)]
  if(gaps.length){
    const value=gaps[0][1]
    const minutes=value==='半小时'?30:value==='一小时'?60:parseInt(value)
    if(gaps.length!==1||minutes>120)return clarify('请指定一个 0 到 120 分钟的转场缓冲时间。')
    intent.gap=minutes;q=q.replace(gaps[0][0],'')
  }
  if(/不限主题|不限类型/.test(q)){intent.theme='';q=q.replace(/不限主题|不限类型/g,'')}
  const selected=themes.filter(t=>q.includes(t))
  if(selected.length>1||/排除|不想|不要|不看|不去|避开|别去|只排\d|最多|至少|不超过|提前|推迟|延后|\d+分钟|半小时|一小时/.test(q))
    return clarify('请单独说明一个活动主题和准确时段。需要排除的场次请在计划中手动排除。')
  if(selected.length)intent.theme=selected[0]
  for(const t of selected)q=q.replaceAll(t,'')
  if(/\d{3,}:|:\d{3,}|\d{3,}点|\d{3,}时|点\d{3,}/.test(q))return clarify(uncertain)
  const times:number[]=[]
  let problem=''
  q=q.replace(clock,(raw:string,period:string,h:string,m:string,s:string,min:string)=>{
    let hour=numeric(h)
    const minute=numeric(m||min), second=numeric(s)
    if(!Number.isInteger(hour)||!Number.isInteger(minute)||hour>23||minute>59||second>59||
       (m&&m.length!==2)||(s&&s.length!==2))problem=uncertain
    if(period){
      if(/下午|晚上|傍晚/.test(period)){
        if(hour===0||hour===12)problem='请用 24 小时制说明是中午还是午夜。'
        else if(hour<12)hour+=12
      }else if(period==='中午'){
        if(hour===1||hour===2)hour+=12
        else if(hour<11||hour>14)problem=uncertain
      }else if(hour>=12)problem=uncertain
    }else if(hour>0&&hour<12&&(!raw.includes(':')||h.length===1)){
      problem='“'+raw+'”是上午还是下午？请写明时段或用两位小时的 24 小时制。'
    }
    times.push(base!+hour*3600+minute*60+second)
    return '@'+(times.length-1)
  })
  if(problem)return clarify(problem)
  if(times.length>2||/:|上午|下午|晚上|中午|凌晨|\d点|\d时|小时|点多|半夜|傍晚|一会儿|一会|没空|有课|有事/.test(q))
    return clarify('请只指定一段可安排的起止时间，额外的忙碌时段请另加手动日程。')
  if(/图书馆东馆|(?<!图书馆)东馆/.test(q))return clarify('图书馆东馆的步行入口尚未核实，无法可靠估时。请改用已核实的附近参考点。')
  const places:string[]=[]
  q=q.replace(venue,name=>{places.push(name==='总馆'?'图书馆总馆':name==='逸夫楼'?'逸夫实验楼':name);return '%'+(places.length-1)})
  if(/(?:从|由|离开|出发地(?:改为|改成|是)?)(?!%|@|出发地)(?:[一-龥]{1,8})(?:出发|下课|动身|启程)/.test(q))
    return clarify('未识别出发地点。请使用路网里的完整场馆名，例如南教楼。')
  if(/(?:赶到|回到|到达|到)(?!%|@|达)[一-龥]{1,10}(?:值班|上课|集合|开会)/.test(q))
    return clarify('未识别目的地。请使用路网里的完整场馆名，例如体育馆。')
  const range=q.match(/(?:从)?@0(?:到|至|[-~—–])@1/)
  let departure=range?times[0]:undefined,arrival=range?times[1]:undefined
  if(range)q=q.replace(range[0],'')
  let origin='',destination=''
  const route=q.match(/(?:从|由)%0(?:出发)?(?:到达|到|前往|去)%1/)
  if(route){origin=places[0];destination=places[1];q=q.replace(route[0],'')}
  // Split compact phrases such as “14:10南教楼下课17:30前必须到体育馆”.
  q=q.replace(/(下课|出发|离开|启程|动身)(?=@|最晚|必须)/g,'$1,')
  for(const clause of q.split(/[,。;!、！再]/).filter(Boolean)){
    const tm=clause.match(/@\d/g)||[],pl=clause.match(/%\d/g)||[]
    if(tm.length>1||pl.length>1)return clarify('请分开说出发地、下课时间和必须到达的目的地、时间。')
    const left=/下课|出发|离开|启程|起点|出发地|动身|@\d(?:以|之)?后|从%|由%/.test(clause)
    const right=/最晚|截止|回到|终点|目的地|到达|赶到|到%|去%|到岗|值班|@\d(?:以|之)?前/.test(clause)
    if(!tm.length&&!pl.length){
      if((left||right)&&!range&&!route)return clarify(left?'请把确切时间和出发地点写在一起。':'请把最晚到达时间和目的地写在一起。')
      continue
    }
    if(left===right)return clarify('这是最早可以出发的时间，还是最晚必须到达的时间？请分别写“下课”或“前到”。')
    const t=tm.length?times[Number(tm[0]![1])]:undefined
    const p=pl.length?places[Number(pl[0]![1])]:''
    if(left){
      if((departure!=null&&t!=null)||(origin&&p))return clarify('有多个出发条件，请确认唯一的出发地和时间。')
      departure=t??departure;origin=p||origin
    }else{
      if((arrival!=null&&t!=null)||(destination&&p))return clarify('有多个到达条件，请确认唯一的目的地和最晚到达时间。')
      arrival=t??arrival;destination=p||destination
    }
  }
  const residual=q.replace(/[@%]\d|[,。:;!、！?？~—–-]/g,'')
    .replace(/下课|出发地|出发|离开|启程|起点|动身|最晚|截止|回到|终点|目的地|到达|赶到|值班|上课|集合|开会|到场|之前|之后|以前|以后|开始|结束|先前|之间|有空|空闲|空档|可用|时段|时间|最早|才有空|到岗|才能|可以|必须|需要|安排|帮我|麻烦|规划|活动|行程|计划|日程|校园|推荐|参加|选择|一下|一些|一个|主题|类型|想要|改为|改成|换为|换成|换到|改到|调整为|调整到|调整|只看|那就|重新|重排|再排|给我|帮忙|给|请|想|我|有|是|就|要|得|能|才|仅|只|的|在|前|后|从|到|由|去|排|个|吧|了|内|间|再|可|帮|能|把|和/g,'')
  if(residual)return clarify('还有未识别的要求。请分别说明校内场馆、可用时间和活动主题。')
  if(origin)intent.from=origin
  if(destination)intent.to=destination
  if(departure!=null)intent.departAt=departure
  if(arrival!=null)intent.arriveBy=arrival
  if(intent.from&&intent.departAt==null)return clarify('最早几点可以从'+intent.from+'出发？')
  if(intent.to&&intent.arriveBy==null)return clarify('最晚几点要到'+intent.to+'？')
  if(!intent.to&&/值班|到岗|到达|赶到|目的地|回到|到[^@]*[楼馆场园室区]/.test(q))return clarify('最晚需要到哪个场馆？请写出场馆全名。')
  if(!intent.from&&/从|离开|出发地|起点|由|出发/.test(q))return clarify('请写明出发地，例如“从南教楼出发”。')
  if(intent.departAt==null&&intent.arriveBy==null)return clarify('请指定至少一个时间边界，例如“14:10 后有空”或“17:30 前结束”。')
  if(intent.departAt!=null&&intent.arriveBy!=null&&intent.departAt>=intent.arriveBy)return clarify('到达时间必须晚于出发时间，请重新确认当天的起止时间。')
  if(intent.arriveBy!=null&&intent.arriveBy<=now)return clarify('所选时段已结束，请重新选择日期或更晚的截止时间。')
  if(intent.from&&intent.departAt!=null&&intent.departAt<now)return clarify('出发时间已过，请确认目前出发地点和时间。')
  return {kind:'plan',intent}
}
