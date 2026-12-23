'use strict'
const { buildSync } = require('esbuild')
const assert = require('node:assert/strict')
const path = require('node:path')
const mod = { exports: {} }
new Function(
  'module',
  buildSync({
    entryPoints: [path.join(__dirname, '../ui/src/services/notice.ts')],
    platform: 'node',
    bundle: true,
    write: false,
  }).outputFiles[0].text,
)(mod)
const { parseNotice } = mod.exports
const fields = ['title', 'place', 'date', 'start', 'end', 'deadline', 'capacity', 'team', 'devices', 'assistants']
const now = Date.parse('2026-12-15T00:10:00+08:00') / 1000
const venues = ['文理楼', '图书馆', '图书馆东馆', '讲堂群']
let count = 0
function check(text, expected, conflicts = [], cloud, when = now) {
  const { values, evidence, conflicts: actual } = parseNotice(text, when, venues, cloud)
  const desired = Object.fromEntries(fields.map((k) => [k, expected[k] ?? '']))
  assert.deepEqual(values, desired, JSON.stringify({ text, values, expected, evidence, conflicts: actual }))
  assert.deepEqual(
    [...actual].sort(),
    [...conflicts].sort(),
    JSON.stringify({ text, evidence, actual, conflicts }),
  )
  assert.deepEqual(Object.keys(evidence).sort(), [...fields].sort())
  for (const k of fields) {
    assert.ok(text.includes(evidence[k]), k)
    if (values[k]) assert.ok(evidence[k], k)
  }
  count++
}
check(
  '数据库实践课，周五下午，16 名学生，两人一组，8 台电脑，需要助教。',
  { title: '数据库实践课', date: '2026-12-18', capacity: '16', team: '2', devices: '8' },
  ['start', 'end', 'assistants'],
)
check(
  '活动名称：数据库实践课\n活动时间：2026年12月18日 14:00–16:00\n地点：文理楼\n人数：16人，每组2人，电脑8台，助教1人\n报名截止：2026年12月17日 18:00',
  {
    title: '数据库实践课',
    date: '2026-12-18',
    start: '14:00',
    end: '16:00',
    place: '文理楼',
    capacity: '16',
    team: '2',
    devices: '8',
    assistants: '1',
    deadline: '2026-12-17T18:00',
  },
)
check('本周五 下午两点半至四点，图书馆东馆，十六名学生，每组两人，八台电脑，一位助教', {
  date: '2026-12-18',
  start: '14:30',
  end: '16:00',
  place: '图书馆东馆',
  capacity: '16',
  team: '2',
  devices: '8',
  assistants: '1',
})
check('明天上午９ ： ３０～１１ ： ００， 活 动 地 点 ： 文 理 楼，３２ 名 学 生', {
  date: '2026-12-16',
  start: '09:30',
  end: '11:00',
  place: '文理楼',
  capacity: '32',
})
check('周一 18:00 - 20:00', { date: '2026-12-21', start: '18:00', end: '20:00' })
check('本周一', { date: '2026-12-14' })
check('明天', { date: '2027-01-01' }, [], undefined, Date.parse('2026-12-31T23:59:59+08:00') / 1000)
check('时间：2026-12-18 14:00-16:00 报名截止：2026-12-17 18:00', {
  date: '2026-12-18',
  start: '14:00',
  end: '16:00',
  deadline: '2026-12-17T18:00',
})
check('2026年2月29日 25:00至26:00，报名截止：明天', {}, ['date', 'start', 'end', 'deadline'])
check('2028年2月29日，16名学生，16名学生，3名老师，2名志愿者', { date: '2028-02-29', capacity: '16' })
check('周四或周五，文理楼或讲堂群，16人或20人，电脑6-8台，助教1人或2人，2人一组或4人一组', {}, [
  'date',
  'place',
  'capacity',
  'team',
  'devices',
  'assistants',
])
check('明天 13:00-12:00', { date: '2026-12-16' }, ['start', 'end'])
check('明天 13:00，14:00，15:00', { date: '2026-12-16' }, ['start', 'end'])
check('需要助教，8台电脑，文理楼', { devices: '8', place: '文理楼' }, ['assistants'], {
  place: '其他',
  title: '杜撰主题',
  capacity: '8',
  team: '8',
  assistants: '8台电脑',
  deadline: '周五',
})
check('本次公开课的题目是《数据库实践》', { title: '数据库实践' }, [], { title: '数据库实践' })
check('报名截止：明天下午5点。活动时间：下周二下午2点到4点。', {
  deadline: '2026-12-16T17:00',
  date: '2026-12-22',
  start: '14:00',
  end: '16:00',
})
check('', {}, [], { title: '给我一个标题', date: '明天', capacity: '100' })

check('８台设备、两台相机、3台投影仪、1台打印机、12台笔记本', {}, [], { devices: '８台设备' })
check('电脑数量：8台，另有3台投影仪和1台相机。', { devices: '8' })
check('设备：八台笔记本电脑，8个机位，8台计算机', { devices: '8' })
check('每组一台电脑，每组两人，无需助教', { team: '2' }, ['devices'])
check('人数约16人，至少2人一组，八台电脑左右，助教1至2人', {}, ['capacity', 'team', 'devices', 'assistants'])
check('十几名学生，几台电脑，助教若干', {}, ['capacity', 'assistants', 'devices'])
check('１ ６ 名 学 生，电 脑 ８ 台，活 动 时 间：１２－１８ １４：００ 至 １６：００', {
  capacity: '16',
  devices: '8',
  date: '2026-12-18',
  start: '14:00',
  end: '16:00',
})
check('活动时间：明天下午两点到四点，人数暂定二十人', { date: '2026-12-16', start: '14:00', end: '16:00' }, [
  'capacity',
])
check('预计20名学生，每组3人，助教2名，设备8台', { team: '3', assistants: '2' }, ['capacity'])

check('报名截止：\n2026年12月17日 18:00', { deadline: '2026-12-17T18:00' })
check('周五上午9点至12点。周四18:00报名截止。', {
  date: '2026-12-18',
  start: '09:00',
  end: '12:00',
  deadline: '2026-12-17T18:00',
})
check('数据库实践课 周五下午2-4点，地点：文理楼，16个学生，每组2名学生，电脑八台，助教两位', {
  title: '数据库实践课',
  date: '2026-12-18',
  start: '14:00',
  end: '16:00',
  place: '文理楼',
  capacity: '16',
  team: '2',
  devices: '8',
  assistants: '2',
})
check('地点：文理楼，电脑8台或10台，每组2人或3人，16名学生', { place: '文理楼', capacity: '16' }, [
  'team',
  'devices',
])
check('报名：12月15日起，12月17日18:00截止；活动时间：12月18日14:00至16:00', {
  date: '2026-12-18',
  start: '14:00',
  end: '16:00',
  deadline: '2026-12-17T18:00',
})
check('活动：数据库实践课，报名截止明天18：00，后天上午九点至十一点。', {
  title: '数据库实践课',
  date: '2026-12-17',
  start: '09:00',
  end: '11:00',
  deadline: '2026-12-16T18:00',
})
check('请同学们阅读《数据库实践》', {}, [], { title: '数据库实践' })
check(
  '时间：周五，14:00至16:00；人数：16-18；电脑：6-8；助教：1-2。',
  { date: '2026-12-18', start: '14:00', end: '16:00' },
  ['capacity', 'devices', 'assistants'],
)

check('日期：周五晚六点至八点，周五晚七点报名截止。', { date: '2026-12-18', start: '18:00', end: '20:00' }, [
  'deadline',
])
check('每组四人，人数：2人', { capacity: '2' }, ['team'])
check('二零二六年十二月十八日十四点三十分至十六点', { date: '2026-12-18', start: '14:30', end: '16:00' })
check(
  '数据库实践课，周五下午在文理楼，16 名学生，每组 2 人，需要 8 台电脑。',
  { title: '数据库实践课', date: '2026-12-18', place: '文理楼', capacity: '16', team: '2', devices: '8' },
  ['start', 'end'],
)

check('每组2人，每组电脑1台，每组助教1人', { team: '2' }, ['devices', 'assistants'])
check('每组配1名助教，每组配备1台电脑', {}, ['devices', 'assistants'])
check('地点：文理楼附近的篮球场', {}, ['place'])
check('活动：图书馆阅读课，地点：校史馆', { title: '图书馆阅读课' }, ['place'])
check('活动：图书馆阅读课，地点：文理楼', { title: '图书馆阅读课', place: '文理楼' })
check('集合地点：文理楼', {}, ['place'])
check('下下周五 14:00-16:00', { start: '14:00', end: '16:00' }, ['date'])
check('本周五在文理楼，16名学生，每组2人，8台电脑，助教1人', {
  date: '2026-12-18',
  place: '文理楼',
  capacity: '16',
  team: '2',
  devices: '8',
  assistants: '1',
})

check('每组2人共用1台电脑', { team: '2' }, ['devices'])
check('图书馆阅读课，明天上午9点', { title: '图书馆阅读课', date: '2026-12-16', start: '09:00' })
check('集合地点：文理楼，活动地点：讲堂群', { place: '讲堂群' })
console.log('notice186:', count, 'cases passed')
