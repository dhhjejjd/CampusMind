import type { Geo } from './geo'
import { shanghai } from './places'
import type { EventRow } from './store'

export const ROLE_GUIDES: Record<string, string[]> = {
  club: ['社团筹备', '我有多少草稿和退回事项？', '帮我拟一份活动筹备清单', '帮我把草稿送交校方审核'],
  gate: ['现场签到', '现在有几场可以核验？', '学生的票码过期了怎么办？'],
  admin: ['校方审核', '待审核中有几场即将开始？', '帮我整理审核注意事项', '帮我批准并发布一份待审申请'],
  system: ['系统运维', '当前节点内存和主库连接如何？', '如何判断是否需要排查内存？'],
  auditor: ['审计复核', '近24小时有多少审计记录？', '如何制定抽样复核计划？'],
}

export const BOOKING_STATES: Record<string, string> = {
  booked: '已确认正式席位',
  expired: '已过期，请重新核对',
  changed: '场次已变更',
  dismissed: '已放弃申请',
  superseded: '已被后续报名请求替代，未办理',
  already: '已有报名记录',
  conflict: '行程冲突',
  full: '已满，未加入候补',
}

export function buildModeChoices(role: string) {
  return [
    { v: 'regular', n: role === 'student' ? '问校园' : '小知对话' },
    ...(['club', 'admin', 'gate'].includes(role) ? [{ v: 'work', n: '快捷查询' }] : []),
    { v: 'rag', n: '查文档' },
    { v: 'local', n: '找关联' },
    { v: 'global', n: '归纳主题' },
    { v: 'hybrid', n: '综合问答' },
  ]
}

// UUIDv8: event id + namespace + 74 random bits. Only match the authenticated owner's thread list.
export function eventPrefix(id: number): string {
  return Number.isInteger(id) && id > 0 && id <= 0xffffffff ? id.toString(16).padStart(8, '0') + '-7ac1-8' : ''
}

export function createEventThreadId(focusId: number): string {
  const uuid = crypto.randomUUID()
  const prefix = eventPrefix(focusId)
  return prefix ? prefix + uuid.slice(prefix.length) : uuid
}

export function formatEventFactAnswer(
  e: EventRow | undefined,
  quick: string,
  seats: number,
  overlaps: EventRow[],
): string {
  if (!e || !quick) return ''
  switch (quick) {
    case '地点':
      return [e.place, e.floor_no ? e.floor_no + ' 楼' : '', e.room_name].filter(Boolean).join(' · ')
    case '时间':
      return shanghai(e.starts) + ' 至 ' + shanghai(e.ends) + '（北京时间）'
    case '截止':
      return '报名截止 ' + shanghai(e.deadline) + '（北京时间）'
    case '余位':
      return (
        '容量 ' +
        e.capacity +
        ' 人，已确认 ' +
        e.booked +
        ' 人，预留 ' +
        Number(e.offered || 0) +
        ' 席，剩余 ' +
        seats +
        ' 席。'
      )
    default:
      return overlaps.length
        ? '有时间重叠：' + overlaps.map((x) => x.title + ' · ' + shanghai(x.starts)).join('、')
        : '与已报名和有效预留的活动时间无冲突。'
  }
}

export function matchLocalEventQuestion(input: string): string {
  const plain = input.replace(/[？?。！!， ]/g, '').replace(/^(请问|那|这场活动|这场|这个活动|活动|它)/, '')
  for (const [kind, pattern] of [
    ['地点', /^(在哪儿?|在哪里|地点|地址|在哪举行|在哪举办|在哪个教室)$/],
    ['时间', /^(时间|什么时候|什么时候开始|几点|几点开始|几点结束|什么时候结束)$/],
    ['截止', /^(报名截止|报名什么时候截止|什么时候截止|几点截止)$/],
    ['余位', /^(余位|还剩几席|还有名额吗|还有余位吗|还剩多少名额|还有多少名额)$/],
    ['冲突', /^(冲突|有冲突吗|时间冲突吗|和我的行程冲突吗)$/],
  ] as const) {
    if (pattern.test(plain.replace(/呢$/, ''))) return kind
  }
  return ''
}

function formatIcsStamp(sec: number): string {
  return new Date(sec * 1000).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '')
}

function escapeIcsValue(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/[\r\n]+/g, '\\n').replace(/[,;]/g, '\\$&')
}

export function buildSingleEventIcsBlob(event: EventRow, host: string): Blob {
  return new Blob(
    [
      [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//CampusMind//Daily Copilot//ZH',
        'BEGIN:VEVENT',
        `UID:event-${event.id}@${host}`,
        `DTSTAMP:${formatIcsStamp(Date.now() / 1000)}`,
        `DTSTART:${formatIcsStamp(event.starts)}`,
        `DTEND:${formatIcsStamp(event.ends)}`,
        `SUMMARY:${escapeIcsValue(event.title)}`,
        `LOCATION:${escapeIcsValue(event.place)}`,
        'END:VEVENT',
        'END:VCALENDAR',
        '',
      ].join('\r\n'),
    ],
    { type: 'text/calendar;charset=utf-8' },
  )
}

export function buildItineraryIcsBlob(picks: EventRow[], hostname: string, nowSec: number): Blob {
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//CampusMind//Itinerary//CN']
  for (const e of picks) {
    lines.push(
      'BEGIN:VEVENT',
      'UID:event-' + e.id + '@' + hostname,
      'DTSTAMP:' + formatIcsStamp(nowSec),
      'DTSTART:' + formatIcsStamp(e.starts),
      'DTEND:' + formatIcsStamp(e.ends),
      'SUMMARY:' + escapeIcsValue(e.title),
      'LOCATION:' + escapeIcsValue(e.place),
      'STATUS:TENTATIVE',
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR', '')
  return new Blob([lines.join('\r\n')], { type: 'text/calendar;charset=utf-8' })
}

export function computeDefaultRouteOrigin(
  dest: string,
  nowSec: number,
  tickets: any[],
  events: EventRow[],
): string {
  const upcoming = tickets
    .filter((t) => ['booked', 'in'].includes(t.state))
    .map((t) => events.find((e) => e.id === t.event_id))
    .filter((e): e is EventRow => !!e && e.phase === 'live' && e.ends > nowSec && !!e.place && e.place !== dest)
    .sort((a, b) => a.starts - b.starts)[0]
  if (upcoming?.place) return upcoming.place
  return dest === '南门' ? '北门' : '南门'
}

export function isJointReply(m: any): boolean {
  return String(m.model_name || '').endsWith('校园联查') && /^1 · /.test(m.reply)
}

export function splitJointBlocks(reply: string): { title: string; lines: string[] }[] {
  return reply.split(/\n(?=[2-4] · )/).map((part) => {
    const [title, ...lines] = part.split('\n')
    return { title, lines }
  })
}

export function findJointRowFact(m: any, line: string): any {
  const matches = m.facts?.filter((f: any) => line.startsWith('• ' + f.starts + '  ' + f.title + ' · ' + f.place + ' · '))
  return matches?.length === 1 ? matches[0] : null
}

export type SearchWindow = '今天' | '明天' | '未来七天' | '行程'
export type ActivityQuery = { day: SearchWindow; space: boolean }
export const RECENT_ACTIVITY_FILTER_KEY = 'zx:activity-filter'

export function readSavedActivityFilter(user: string, role: string): ActivityQuery | undefined {
  try {
    const x = JSON.parse(sessionStorage.getItem(RECENT_ACTIVITY_FILTER_KEY) || 'null')
    if (
      x &&
      x.user === user &&
      x.role === role &&
      Date.now() - x.time < 1800000 &&
      ['今天', '明天', '未来七天', '行程'].includes(x.day) &&
      typeof x.space === 'boolean'
    ) {
      return { day: x.day, space: x.space }
    }
  } catch {}
  return undefined
}

export function persistActivityFilter(query: ActivityQuery, user: string, role: string): void {
  try {
    sessionStorage.setItem(RECENT_ACTIVITY_FILTER_KEY, JSON.stringify({ ...query, user, role, time: Date.now() }))
  } catch {}
}

export function clearSavedActivityFilter(): void {
  try {
    sessionStorage.removeItem(RECENT_ACTIVITY_FILTER_KEY)
  } catch {}
}

export function parseActivitySearch(input: string, current?: ActivityQuery): ActivityQuery | undefined {
  const text = input.replace(/[？?！!。\s]/g, '')
  if (/^(我报名了哪些活动|我的行程|已确认行程)$/.test(text)) return { day: '行程', space: false }
  const day = text.match(/^(今天|今日|明天|未来七天|未来7天)(有哪些活动|有什么活动|活动|呢)?$/)
  if (day) {
    return {
      day: day[1] === '今日' ? '今天' : day[1] === '未来7天' ? '未来七天' : (day[1] as SearchWindow),
      space: !!current?.space && day[2] === '呢',
    }
  }
  if (current && current.day !== '行程' && /^(只看有余位|只看有余票的|还有余票的|取消筛选|显示全部)$/.test(text)) {
    return { ...current, space: !['取消筛选', '显示全部'].includes(text) }
  }
  return undefined
}

export async function loadCampusGeoNetwork(signal?: AbortSignal): Promise<Geo> {
  const response = await fetch('/assets/campus-geo.json', { signal })
  if (!response.ok) throw Error('路网加载失败')
  const g = await response.json()
  if (!Array.isArray(g.pois) || !Array.isArray(g.roads) || !g.points) throw Error('路网数据不完整')
  return g as Geo
}
