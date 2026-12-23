const assert=require('node:assert/strict')
const bundle=require('esbuild').buildSync({
 stdin:{contents:"export * from './noticeTime';export * from './calendarImport'",resolveDir:require('path').resolve('ui/src/services')},
 write:false,platform:'node',bundle:true,format:'cjs'
}).outputFiles[0].text
const box={}
new Function('module','crypto',bundle)(box,require('node:crypto').webcrypto)
const {extractTime,agenda,reviewSlots,parseICS,manualSlot}=box.exports
const x=extractTime('讲堂群\n2027年3月5日 9：30—11：00')
assert.deepEqual(x,{start:'2027-03-05T09:30',end:'2027-03-05T11:00',place:'讲堂群',deadline:false})
assert.equal(extractTime('讲堂群、体育馆').place,'')
assert.equal(extractTime('实验 2028-02-29 18:00 前截止').deadline,true)
for(const bad of ['2027-02-29 08:00-09:00','明天 8:00-09:00','2027-04-01 08:00-07:00','2027/01/01 下午3:00-4:00','2027年3月1日 9:00-11:00 2027年3月2日'])assert.equal(extractTime(bad).start,'')
assert.equal(extractTime('2027年1月1日 00:00 截止').end,'2027-01-01T00:00')
for(const bad of ['09:15:30','09:15 UTC','09:15Z','09:15 GMT'])assert.equal(extractTime('2027年3月5日 '+bad+' 截止').end,'')
const rows=reviewSlots('2028-02-28T23:50',[0,1,3])
assert.equal(rows[2].starts-rows[0].starts,259200)
assert.equal(rows[1].ends-rows[1].starts,1200)
const body=agenda('实验'.repeat(35)+'\nATTENDEE:fake,;',rows)
assert.ok(!body.includes('\nATTENDEE:'))
assert.ok(body.split('\r\n').every(line=>Buffer.byteLength(line)<=75))
assert.deepEqual(parseICS(body).slots.map(x=>x.starts),rows.map(x=>x.starts))
assert.equal(parseICS(agenda('课程',[manualSlot(x.start,x.end,x.place)])).slots[0].place,x.place)
console.log('PASS notice extraction, ambiguous dates, venue checks, deadline, review intervals and safe ICS round trip')
