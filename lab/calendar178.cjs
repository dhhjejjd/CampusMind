const assert=require('node:assert/strict')
const path=require('node:path'), fs=require('node:fs')
const dir=fs.existsSync(path.join(__dirname,'calendarImport.ts'))?__dirname:path.resolve(__dirname,'../ui/src/services')
const {buildSync}=require('esbuild')
const out={exports:{}}
new Function('module',buildSync({entryPoints:[path.join(dir,'calendarImport.ts')],bundle:true,platform:'node',write:false}).outputFiles[0].text)(out)
const {parseICS,isCalendarSlot,manualSlot,mergeSlots}=out.exports
const wrap=(...events)=>['BEGIN:VCALENDAR','VERSION:2.0',...events.map(e=>'BEGIN:VEVENT\r\n'+e+'\r\nEND:VEVENT'),'END:VCALENDAR'].join('\r\n')
const row='DTSTART:20261215T000000Z\r\nDTEND:20261215T010000Z'
const personal=row+'\r\nSUMMARY:Private Subject\r\nLOCATION:Private Place\r\nUID:PrivateId@invalid\r\nORGANIZER:mailto:private@example.test\r\nATTACH:https://example.test/private\r\nBEGIN:VALARM\r\nTRIGGER:-PT15M\r\nEND:VALARM'
const base=parseICS(wrap(personal))
const t=Date.UTC(2026,11,15)/1000
assert.deepEqual(base.slots,[{starts:t,ends:t+3600,source:'ics'}])
assert.doesNotMatch(JSON.stringify(base),/private|example|invalid/i)
assert.match(base.warnings.join(),/通勤/)
const exact=manualSlot('2026-12-15T08:00:01','2026-12-15T09:00:04','讲堂群')
assert.equal(exact.starts,t+1);assert.equal(exact.ends,t+3604)
assert.ok(isCalendarSlot(exact))
for(const bad of [{...exact,title:'no'}, {...exact,place:'unknown'}, {...exact,starts:t+.1},null,{...exact,ends:t}, {...exact,source:'secret'}])
 assert.ok(!isCalendarSlot(bad))
assert.throws(()=>manualSlot('2026-12-15T08:00','2026-12-15T08:00'))
assert.throws(()=>manualSlot('2026-02-29T08:00','2026-03-01T08:00'))
const calendar='DTSTART;TZID="Asia/Shanghai":20261215T080000\nDTEND;TZID=Asia/Shanghai:20261215T090000\nLOCATION:图书馆\n 东馆'
const s=parseICS(wrap(calendar))
assert.deepEqual(s.slots,[{starts:t,ends:t+3600,place:'图书馆东馆',source:'ics'}])
assert.equal(parseICS(wrap(calendar,calendar)).slots.length,1)
assert.deepEqual(mergeSlots([exact],[exact,...base.slots]),[...base.slots,exact])
const floating=parseICS(wrap('DTSTART:20261215T080000\nDURATION:PT1H'))
assert.deepEqual(floating.slots,base.slots);assert.match(floating.warnings.join(),/北京时间/)
const daily=parseICS(wrap('DTSTART;VALUE=DATE:20240228\nRRULE:FREQ=DAILY;COUNT=3'))
assert.equal(daily.slots.length,3)
assert.ok(daily.slots.every(x=>x.ends-x.starts===86400))
assert.equal(daily.slots[1].starts,Date.UTC(2024,1,28,16)/1000)
const weekly=parseICS(wrap(row+'\nRRULE:FREQ=WEEKLY;COUNT=4;BYDAY=TU,FR;INTERVAL=2\nEXDATE:20261218T000000Z'))
assert.deepEqual(weekly.slots.map(x=>(x.starts-t)/86400),[0,14,17])
assert.equal(parseICS(wrap(row+'\nRRULE:FREQ=DAILY;UNTIL=20261217T000000Z')).slots.length,3)
assert.equal(parseICS(wrap(row+'\nTRANSP:TRANSPARENT',row+'\nSTATUS:CANCELLED',row)).slots.length,1)
for(const invalid of [
 'DTSTART;TZID=Unknown:20261215T080000\nDURATION:PT1H',
 'DTSTART;TZID=America/New_York:20260308T023000\nDURATION:PT2H',
 'DTSTART:20261215T080000+0800\nDURATION:PT1H',
 'DTSTART:20261215T080000Z',
 'DTSTART:20261215T080000Z\nDURATION:PT0H',
 'DTSTART:20261215T280000Z\nDURATION:PT1H',
 row+'\nRRULE:FREQ=MONTHLY;COUNT=3',row+'\nRRULE:FREQ=WEEKLY',
 row+'\nRRULE:FREQ=DAILY;COUNT=501',row+'\nRRULE:FREQ=WEEKLY;COUNT=2;BYDAY=MO',
 row+'\nRDATE:20261216T000000Z',row+'\nRECURRENCE-ID:20261215T000000Z',
 row+'\nRRULE:FREQ=DAILY;UNTIL=20261217T000000',
 row+'\nEXDATE:20261216T000000Z',row+'\nDTSTART:20261216T000000Z',
])assert.throws(()=>parseICS(wrap(row,invalid)))
assert.throws(()=>parseICS(wrap(row).replace('END:VCALENDAR','')))
assert.throws(()=>parseICS('x'.repeat(1024*1024+1)))
assert.throws(()=>mergeSlots([],Array.from({length:501},(_,i)=>({...exact,starts:exact.starts+i}))))
console.log('PASS local ICS and exact manual times, timezone independence, leap dates, recurrence and exceptions, fail-closed batch, size, privacy, merge')
