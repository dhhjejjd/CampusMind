/** Read-only evidence extractor for a *single* event. Never synthesize missing fields. */
const keys = [
  'title',
  'place',
  'date',
  'start',
  'end',
  'deadline',
  'capacity',
  'team',
  'devices',
  'assistants',
] as const
type Key = (typeof keys)[number]
type Draft = Record<Key, string>
type Hit = { value: string; raw: string }
const dayMs = 86400000
const numberText = '[0-9零〇一二两三四五六七八九十百千]+'
const digits = '零一二三四五六七八九'
const pad = (x: number) => String(x).padStart(2, '0')
function integer(s: string): number {
  if (/^[0-9]+$/.test(s)) return Number(s)
  const n = s.replaceAll('两', '二').replaceAll('〇', '零')
  if (/^[零一二三四五六七八九]+$/.test(n)) return Number([...n].map((c) => digits.indexOf(c)).join(''))
  // Reject colloquial truncated hundreds such as 一百二 (102 or 120).
  const m = n.match(
    /^(?:([一二三四五六七八九])千)?(?:零?([一二三四五六七八九])百)?(?:零?([一二三四五六七八九]?)十)?(零?)([一二三四五六七八九])?$/,
  )
  if (!m || ((m[1] || m[2]) && m[3] == null && !m[4] && m[5])) return NaN
  return (
    digits.indexOf(m[1] || '零') * 1000 +
    digits.indexOf(m[2] || '零') * 100 +
    (m[3] == null ? 0 : digits.indexOf(m[3] || '一')) * 10 +
    digits.indexOf(m[5] || '零')
  )
}

// Preserve offsets even when OCR inserts spaces, Unicode full-width punctuation, etc.
function source(raw: string) {
  const offsets: number[] = []
  let text = ''
  for (let i = 0; i < raw.length; i++) {
    let c = raw[i].normalize('NFKC').replace(/[－–—~～]/g, '-')
    if (/[^\S\r\n]/.test(c)) {
      // Keep the separator between an ISO day and a clock.
      if (!(/\d{1,2}[-/:.]\d{1,2}$/.test(text) && /^[0-9０-９]/.test(raw[i + 1] || ''))) continue
      c = ' '
    }
    for (let j = 0; j < c.length; j++) offsets.push(i)
    text += c
  }
  return { text, span: (i: number, length: number) => raw.slice(offsets[i], offsets[i + length - 1] + 1).trim() }
}
const dateRE =
  /(?<![0-9])(?:(?:\d{4}|[零〇一二三四五六七八九]{4})[年/.-])?(?:\d{1,2}|[一二三四五六七八九十]{1,2})[月/.-](?:\d{1,2}|[一二三四五六七八九十]{1,3})(?:日|号)?|(?:本|这|下)?(?:周|星期|礼拜)[一二三四五六日天]|今天|今日|明天|明日|后天/g
function toDate(d: string, today: Date) {
  if (!Number.isFinite(today.getTime())) return ''
  let stamp: number
  if (/今|明|后/.test(d)) stamp = today.getTime() + dayMs * (d.startsWith('后') ? 2 : d.startsWith('明') ? 1 : 0)
  else if (/周|星期|礼拜/.test(d)) {
    const wd = (today.getUTCDay() + 6) % 7
    const target = '一二三四五六日'.indexOf(d.slice(-1).replace('天', '日'))
    const delta = target - wd
    stamp = today.getTime() + dayMs * (delta + (d.startsWith('下') || (!/^本|^这/.test(d) && delta < 0) ? 7 : 0))
  } else {
    const parts = d
      .replace(/[日号]$/, '')
      .split(/[年月/.-]/)
      .map(integer)
    const [year, month, day] = parts.length === 3 ? parts : [today.getUTCFullYear(), ...parts]
    stamp = Date.UTC(year, month - 1, day)
    const check = new Date(stamp)
    if (check.getUTCFullYear() !== year || check.getUTCMonth() !== month - 1 || check.getUTCDate() !== day)
      return ''
  }
  return new Date(stamp).toISOString().slice(0, 10)
}

const clockRE =
  /(?<!\d)(凌晨|早上|上午|中午|下午|傍晚|晚上|晚|早)?(\d{1,2}|[零一二两三四五六七八九十]{1,3})(?::(\d{1,2})(?::(\d{1,2}))?|(?=(?:-|至|到)(?:\d{1,2}|[一二三四五六七八九十]{1,3})点)|[点时](?!间)(?:钟|(半|一刻|三刻|\d{1,2}|[零一二三四五六七八九十]{1,3})分?)?)/g
function clock(m: RegExpMatchArray, period: string) {
  let h = integer(m[2])
  const mins = m[3] || m[5] || '0'
  const mm = mins === '半' ? 30 : mins === '一刻' ? 15 : mins === '三刻' ? 45 : integer(mins)
  if (m[3]?.length === 1 || Number(m[4] || 0) !== 0 || !(mm >= 0 && mm < 60 && h >= 0 && h < 24)) return ''
  if (/下午|晚|中午/.test(period) && h < 12) {
    if (!h || (period === '中午' && h > 2)) return ''
    h += 12
  }
  if (/凌晨|早|上午/.test(period) && h > 12) return ''
  return pad(h) + ':' + pad(mm)
}

export function parseNotice(
  raw: string,
  now: number,
  venues: string[],
  cloud?: Record<string, string>,
): {
  values: Record<string, string>
  evidence: Record<string, string>
  conflicts: string[]
} {
  const { text, span } = source(raw)
  const values = Object.fromEntries(keys.map((k) => [k, ''])) as Draft,
    evidence = { ...values }
  const blocked = new Set<Key>()
  function record(k: Key, value: string, proof: string) {
    if (!proof || !raw.includes(proof)) return
    if (!value || (values[k] && values[k] !== value)) blocked.add(k)
    if (!evidence[k]) {
      values[k] = value
      evidence[k] = proof
    }
  }
  const today = new Date(Math.floor((now + 28800) / 86400) * dayMs)
  // Split deadlines from event times even on the same printed line.
  const sections = [
    ...text.matchAll(
      /(?:报名|申请|提交)?(?:截止|截至)(?:时间|日期)?|报名结束(?:时间)?|报名(?:开始|时间|开放|:)|活动时间|上课时间|开课时间|活动日期|开始时间|结束时间|开场时间|开课日期|[\r\n;。!?]/g,
    ),
  ]
  function timing(body: string, offset: number, label: string) {
    if (/^报名(?:开始|时间|开放|:)/.test(label)) return
    if (/截止|截至|报名结束/.test(label)) {
      const comma = body.indexOf(',')
      if (comma > 0 && body.slice(0, comma).match(clockRE)) {
        timing(body.slice(0, comma), offset, label)
        timing(body.slice(comma + 1), offset + comma + 1, '')
        return
      }
    }
    const dates: Hit[] = [],
      times: Hit[] = []
    let period = ''
    for (const m of body.matchAll(dateRE)) {
      // Exclude the tail of a printed time range, e.g. 00-16 in 14:00-16:00.
      const i = m.index!
      if (
        (/(?:\d:|(?:人数|队|组|助教|机位|电脑|计算机|容量|名额|设备):?)$/.test(body.slice(0, i)) &&
          /^\d{1,2}[./-]\d{1,2}$/.test(m[0])) ||
        (!/[年月日号]/.test(m[0]) &&
          /^\d{1,2}[./-]\d{1,2}$/.test(m[0]) &&
          /^[人位名台组个点时]/.test(body.slice(i + m[0].length)))
      )
        continue
      const uncertain =
        /(?:下|上|暂定|可能|或许)$/.test(body.slice(0, i)) || /^(?:暂定|待定|\?)/.test(body.slice(i + m[0].length))
      dates.push({ value: uncertain ? '' : toDate(m[0], today), raw: span(offset + i, m[0].length) })
    }
    for (const m of body.matchAll(clockRE)) {
      period = m[1] || period
      const i = m.index!
      times.push({ value: clock(m, period), raw: span(offset + i, m[0].length) })
    }
    const fuzzy =
      /(?:暂定|待定|大约|待确认|或)(?=[^,;]*(?:点|时|\d:))|(?:点|时|:\d{2})(?:钟|半)?(?:左右|待确认|待定|\?)/.test(
        body,
      )
    if (/截止|截至|报名结束/.test(label)) {
      const stamp = dates.length === 1 && times.length === 1 && dates[0].value && times[0].value && !fuzzy
      if (body) {
        const prefix = body.match(/^[:\r\n]+/)?.[0].length || 0
        record(
          'deadline',
          stamp ? dates[0].value + 'T' + times[0].value : '',
          span(offset + prefix, body.length - prefix),
        )
      }
      return
    }
    for (const d of dates) record('date', d.value, d.raw)
    const vague = body.match(/凌晨|早上|上午|中午|下午|傍晚|晚上/)
    if (!times.length && vague) {
      for (const k of ['start', 'end'] as const) record(k, '', span(offset + vague.index!, vague[0].length))
    }
    for (const [i, t] of times.entries()) {
      const k = i === 0 && !/结束/.test(label) ? 'start' : 'end'
      record(k, times.length > 2 || fuzzy ? '' : t.value, t.raw)
    }
    if (
      times.length > 2 ||
      (times.length === 2 && (times[0].value >= times[1].value || new Set(dates.map((d) => d.value)).size > 1))
    ) {
      blocked.add('start')
      blocked.add('end')
    }
  }
  let cursor = 0,
    label = ''
  for (const m of sections) {
    const body = text.slice(cursor, m.index!)
    if (/截止|截至|报名结束/.test(label) && /^:?[\r\n]*$/.test(body) && /[\r\n]/.test(m[0])) continue
    // A deadline may follow the timestamp, e.g. 「周四下午六点报名截止」.
    if (
      /截止|截至/.test(m[0]) &&
      /^(?:[,;。\r\n]|$)/.test(text.slice(m.index! + m[0].length)) &&
      body.match(clockRE)
    ) {
      const split = body.lastIndexOf(',') + 1
      timing(body.slice(0, split), cursor, label)
      timing(body.slice(split), cursor + split, m[0])
      cursor = m.index! + m[0].length
      label = ''
      continue
    }
    timing(body, cursor, label)
    label = m[0]
    cursor = m.index! + label.length
  }
  timing(text.slice(cursor), cursor, label)

  // Venue membership must be decided by the caller's live list, never by the model.
  const choices = venues
    .map((name) => ({ name, normal: source(name).text }))
    .filter((v) => v.normal)
    .sort((a, b) => b.normal.length - a.normal.length)
  const locations = [
    ...text.matchAll(
      /(?:活动地点|上课地点|举办地点|集合地点|地点|地址|场馆|场地)(?:为|在|是|:)?([^,;。\r\n!?]*)/g,
    ),
  ]
  const meeting = /(?:附近|旁边|旁的|对面|外面|门口|周边|隔壁|以外|集合|斜对|后面|旁|或|待定|待确认|\?)/
  function findPlace(part: string, offset: number, explicit: boolean) {
    let found = false
    for (let i = 0; i < part.length; i++) {
      const v = choices.find((x) => part.startsWith(x.normal, i))
      if (!v) continue
      found = true
      const uncertain =
        /(?:不在|改出|取消|暂定|可能|或|备选)[:为]?$/.test(part.slice(0, i)) ||
        meeting.test(part.slice(i + v.normal.length).split(/[,;。\r\n]/)[0]) ||
        /(?:集合|附近|对面|旁边)/.test(
          part
            .slice(0, i)
            .split(/[,;。\r\n]/)
            .at(-1)!,
        )
      record(
        'place',
        uncertain ? '' : v.name,
        uncertain ? span(offset, part.length) : span(offset + i, v.normal.length),
      )
      i += v.normal.length - 1
    }
    if (explicit && !found && part) record('place', '', span(offset, part.length))
  }
  if (locations.length) {
    const explicitVenue = locations.some((m) => !m[0].startsWith('集合'))
    for (const m of locations) {
      if (m[0].startsWith('集合')) {
        if (!explicitVenue) record('place', '', span(m.index!, m[0].length))
      } else findPlace(m[1], m.index! + m[0].length - m[1].length, true)
    }
  } else {
    for (const m of text.matchAll(/[^,;。\r\n!?]+/g)) {
      if (/^(?:活动(?:名称|主题|标题)?|课程(?:名称|主题)?|题目|课题|标题|主题)[:为]/.test(m[0])) continue
      if (m.index === 0 && /(?:课|工作坊|讲座|比赛|读书会|沙龙)$/.test(m[0]) && !/在|于/.test(m[0])) continue
      findPlace(m[0], m.index!, false)
    }
  }

  const tail = '(?:人数|数量|台数)?(?:为|约|共|需|需要|[:x×]){0,2}$'
  const quantities = [
    ['assistants', new RegExp('(?:助教|助理教师)' + tail), /^(?:个|名|位|人)?(?:助教|助理教师)/],
    [
      'team',
      new RegExp('(?:每组|每队|小组人数|组队人数|每个小组)' + tail),
      /^(?:个)?人(?:一组|一队|组队|\/组|\/队|为一组|成组)/,
    ],
    ['devices', new RegExp('(?:笔记本电脑|电脑|计算机|机位)' + tail), /^(?:台(?:笔记本电脑|电脑|计算机)|个?机位)/],
    [
      'capacity',
      new RegExp('(?:学生人数|参与人数|活动人数|学生|人数|容量|限额|限招|限报|名额|招收|招募|招生)' + tail),
      /^(?:名学生|个学生|个同学|名同学|位同学|位学生|人(?!员|次|民币)|名额)/,
    ],
  ] as const
  for (const m of text.matchAll(new RegExp(numberText, 'g'))) {
    const i = m.index!,
      n = m[0],
      before = text.slice(Math.max(0, i - 18), i),
      after = text.slice(i + n.length, i + n.length + 18)
    if (/^[年月日号点时:]/.test(after) || /周$|星期$|礼拜$/.test(before)) continue
    if (/^(?:名|个|位|人)?(?:工作人员|志愿者|老师|教师|讲师|负责人|签到员)/.test(after)) continue
    for (const [field, prefix, suffix] of quantities) {
      const left = before.match(prefix)?.[0] || '',
        right = after.match(suffix)?.[0] || ''
      if (!left && !right) continue
      if (field === 'capacity' && /(?:每组|每队|助教|组队)[^,;。\r\n]{1,8}(?:或|到|至|-)$/.test(before)) continue
      // An item count per group isn't an attendee count or a total equipment order.
      if (field !== 'devices' && /^台|^个机位/.test(after)) continue
      if (field === 'devices' && /^(?:人|名|位|组|队|台(?:设备|投影|相机|打印机))/.test(after)) continue
      if (!right && /^(?:组|队|份|号|个小组)/.test(after)) continue
      const unit = right || after.match(/^(?:名|个|位|人|台)/)?.[0] || ''
      const start = i - left.length,
        length = left.length + n.length + unit.length
      const perGroup =
        (field === 'devices' || field === 'assistants') &&
        /每(?:个)?(?:小组|组|队|人|位|名|台|两人|二人)(?:[0-9一二两三四五六]+人)?(?:(?:学生|同学|电脑|设备|助教|计算机|机位|笔记本电脑|安排|配备|配置|分配|配|需|需要|各|共用|用|共享|:|数量|人数|有)){0,5}$/.test(
          before,
        )
      const uncertain =
        perGroup ||
        /(?:约|大概|至少|最多|超|不到|不少于|超过|或|至|到|暂定|预计|近|大致|不超过|[<>-]|[0-9][.、])$/.test(
          before,
        ) ||
        /^(?:[-+.]|、(?=[0-9])|或|至|到|多|余|左右|以上|以下|以内|起|待定|\?)/.test(after.slice(unit.length)) ||
        (/\d[:/.]$/.test(before) && !left)
      const count = integer(n)
      if (field === 'assistants' && count === 0) break
      const leftContext = before.match(/[^,;。\r\n]*$/)?.[0].length || 0
      const rightContext = after.match(/^[^,;。\r\n]*/)?.[0].length || 0
      record(
        field,
        Number.isSafeInteger(count) && count > 0 && !uncertain ? String(count) : '',
        uncertain ? span(i - leftContext, leftContext + n.length + rightContext) : span(start, length),
      )
      break
    }
  }
  for (const [field, pattern] of [
    ['capacity', /(?:十几|几|多|余|若干)(?:名学生|位同学|名同学|人)/],
    ['devices', /(?:几|多|余|若干)(?:台(?:电脑|笔记本电脑|计算机)|个机位)/],
    ['team', /(?:每组|每队)(?:若干|几|十几)人/],
  ] as const) {
    const m = text.match(pattern)
    if (m) record(field, '', span(m.index!, m[0].length))
  }
  if (!evidence.assistants) {
    const m = text.match(/(?:无需|不需要|需要|需|安排|配备|要求)?助教(?:待定|若干)?/)
    if (m && !/(?:无需|不需要)助教|助教:?0人|0名助教/.test(text))
      record('assistants', '', span(m.index!, m[0].length))
  }

  const noTitle =
    /活动时间|活动地点|人数|报名|截止|场地|助教|每组|课时|\d{1,2}[:月]|(?:周|星期)[一二三四五六日天]|明天|今天|后天/
  const heading =
    /^(?:活动(?:名称|主题|标题)?|课程(?:名称|主题)?|项目名称|题目|课题|标题|主题|讲座(?:名称|主题)?)[:为]/
  function acceptTitle(title: string) {
    return title.length >= 2 && title.length <= 80 && !noTitle.test(title) && !/[<>，,；;。\r\n]/.test(title)
  }
  for (const m of text.matchAll(/[^,;\r\n。!?]+/g)) {
    const body = m[0].split(
      /(?=(?:本|这|下)?(?:周|星期|礼拜)[一二三四五六日天]|今天|明天|后天|活动时间|活动地点)/,
    )[0]
    const leader = body.match(heading)?.[0] || ''
    if (
      !leader &&
      (m.index !== 0 ||
        !/(?:实践课|课|工作坊|实验|培训|讲座|活动|大赛|读书会|分享会|研讨会|比赛|论坛|沙龙|展览|展|开放日|训练营|挑战赛|研学|讲堂)$/.test(
          body,
        ))
    )
      continue
    const proof = span(m.index! + leader.length, body.length - leader.length)
    if (acceptTitle(proof)) record('title', proof, proof)
  }

  // Cloud suggestions are only pointers to literal excerpts. A Chinese book title
  // inside prose is an extra possible title. Number/time/place hints cannot change
  // the role assigned to a token by its original context.
  const title = cloud?.title
  if (!evidence.title && typeof title === 'string' && acceptTitle(title) && raw.includes(title)) {
    const quoted = ['《' + title + '》', '“' + title + '”', '【' + title + '】'].some((q) => raw.includes(q))
    if (
      quoted &&
      /(?:题目|主题|活动|开设|举办|举办一场|开展|课程|讲座)(?:是|为|[:：])?[《“【]/.test(raw) &&
      !/[《》“”【】]/.test(title)
    )
      record('title', title, title)
  }
  if (
    !blocked.has('date') &&
    !blocked.has('start') &&
    values.date &&
    values.start &&
    values.deadline > values.date + 'T' + values.start
  )
    blocked.add('deadline')
  if (!blocked.has('capacity') && values.capacity && Number(values.team) > Number(values.capacity))
    blocked.add('team')
  for (const k of blocked) values[k] = ''
  return { values, evidence, conflicts: keys.filter((k) => blocked.has(k)) }
}
