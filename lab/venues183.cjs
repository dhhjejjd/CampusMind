// Additive venue checks. Uses reviewed OSM geometry and a temporary H2 schema only.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const os=require('node:os'),cp=require('node:child_process')
const {buildSync}=require('esbuild')
const venues=require('../ui/src/assets/data/venueExtensions.json')
const geo=require('../src/main/webapp/assets/upc-geo.json')
function moduleFor(name){
 const m={exports:{}}
 new Function('module',buildSync({entryPoints:['ui/src/services/'+name+'.ts'],bundle:true,write:false,platform:'node'}).outputFiles[0].text)(m)
 return m.exports
}
const {parseICS}=moduleFor('calendarImport'),{parsePreciseIntent}=moduleFor('preciseIntent'),{walk}=moduleFor('geo')
const read=file=>fs.readFileSync(file,'utf8').replaceAll('\r\n','\n')
const seed=read('lab/venue183.sql'),schema=read('init.sql')
for(const file of ['init.sql','lab/venue-migration.sql'])assert.ok(read(file).includes(seed))
assert.equal(new Set(venues.map(v=>v.name)).size,venues.length)
for(const v of venues){
 const p=geo.pois.find(p=>p.name===v.name)
 assert.ok(seed.includes("'"+v.id+"','"+v.name+"',"+v.seats+","))
 assert.ok(p.anchor===v.anchor&&p.id===v.ways[0]&&p.note===v.note&&p.gap<=40)
 assert.ok(v.kind==='pitch'?geo.pitches.find(x=>x.id===p.id).rings.length===v.ways.length:geo.buildings.some(b=>b[0]===p.id))
 const ics=['BEGIN:VCALENDAR','VERSION:2.0','BEGIN:VEVENT','DTSTART:20261215T000000Z','DTEND:20261215T010000Z','LOCATION:'+v.name,'END:VEVENT','END:VCALENDAR'].join('\r\n')
 assert.equal(parseICS(ics).slots[0].place,v.name)
 const intent=parsePreciseIntent('明天14:10我从'+v.name+'下课，17:30前必须到体育馆值班，帮我安排摄影活动。',1797292800)
 assert.equal(intent.intent?.from,v.name,JSON.stringify(intent))
 for(const stairless of [false,true])assert.ok(walk(geo,'南门',v.name,stairless).meters>0)
}
assert.equal(walk(geo,'南门','未核实场所',false),null)
assert.equal(walk(geo,'南门','图书馆东馆',false),null)
assert.ok(read('ui/src/services/store.ts').includes('s.data.venues'))
assert.ok(read('src/main/java/campus/service/EventQueries.java').includes('SELECT id,name FROM campus_venues ORDER BY name'))
console.log('PASS 4 matching map features, roads, calendar locations, natural language departures, SQL parity and private directory')
if(process.argv.includes('--h2')){
 const jar=process.env.CM_H2||path.join(os.homedir(),'.m2/repository/com/h2database/h2/2.2.224/h2-2.2.224.jar')
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'venue183-')),file=path.join(temp,'fixture.sql')
 try{
  const ddl=schema.match(/CREATE TABLE IF NOT EXISTS campus_venues \([\s\S]*?\);/)[0]
  fs.writeFileSync(file,ddl+"\nINSERT INTO campus_venues VALUES ('external','文理楼',3,'','maintenance','保留',9),('custom','自定义教学室',4,'','open','',1);\n"+seed+seed+
    "\nSELECT 1 / CASE WHEN COUNT(*)=5 THEN 1 ELSE 0 END FROM campus_venues;\nSELECT 1 / CASE WHEN COUNT(*)=1 THEN 1 ELSE 0 END FROM campus_venues WHERE name='文理楼' AND seats=3 AND version=9 AND availability='maintenance';\n")
  cp.execFileSync('java',['-cp',jar,'org.h2.tools.RunScript','-url','jdbc:h2:mem:venue183;MODE=MySQL;DATABASE_TO_LOWER=TRUE','-user','sa','-script',file])
  console.log('PASS H2 duplicate insert, existing capacity, version and maintenance preserved')
 }finally{if(fs.existsSync(file))fs.unlinkSync(file);fs.rmdirSync(temp)}
}
