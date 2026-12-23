export interface Needs {
  team: string
  devices: string
  assistants: string
  perGroup: boolean
}
export interface NoticeForm extends Needs {
  title: string
  place: string
  capacity: number
  starts: string
  ends: string
  deadline: string
}

export function requirements(n: Needs, capacity: number) {
  const team = Number(n.team), devices = Number(n.devices)
  const tasks: string[] = []
  let issue = ''
  for (const [label, value, max] of [
    ['每组人数', n.team, 6], ['电脑数量', n.devices, 10000], ['助教人数', n.assistants, 10000],
  ] as const) {
    if (value && (!/^[1-9]\d{0,4}$/.test(value) || Number(value) > max))
      issue ||= label+'请填 1 至 '+max+' 的整数，或留空。'
  }
  const groups = team > 0 && capacity > 0 ? Math.ceil(capacity/team) : 0
  if (team > capacity) issue ||= '每组人数超过了活动人数，请调整。'
  if (n.perGroup) {
    if (!(team > 0 && devices > 0)) issue ||= '每组一台需要填好每组人数与电脑数量。'
    else if (groups > devices)
      issue ||= '还差 '+(groups-devices)+' 台电脑。按现有数量，一轮最多安排 '+devices*team+' 人。'
  }
  if (n.team) tasks.push('每组最多 '+team+' 人')
  if (n.devices) tasks.push('电脑 '+devices+' 台'+(n.perGroup?'（每组一台）':''))
  if (n.assistants) tasks.push('助教 '+n.assistants+' 人')
  return {issue, tasks, groups}
}

export function planPayload(n: Needs) {
  return {
    noticePlan: 1, noticeTeam:n.team || undefined, noticeDevices:n.devices || undefined,
    noticeAssistants:n.assistants || undefined, noticePerGroup:n.perGroup ? 1 : undefined,
  }
}
