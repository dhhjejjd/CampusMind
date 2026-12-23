// Offline cross-check of the study's exhaustive scorer and the actual Studio setup.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const { transformSync } = require('esbuild')
const html = fs.readFileSync('competition/study.html', 'utf8')
const source = html.match(/<script id="reference">([\s\S]*?)<\/script>/)[1]
const ref = vm.runInNewContext(source + '\n;({benchmark,parseIds,grade,orderFor,pairs,catalog})')
function compile(code) {
  const box = { exports: {} }
  const js = transformSync(code, {loader:'ts',format:'cjs',target:'es2020'}).code
  vm.runInNewContext(js,{module:box,exports:box.exports})
  return box.exports
}
const {walk} = compile(fs.readFileSync('ui/src/services/geo.ts','utf8'))
const {journeys} = compile(fs.readFileSync('ui/src/services/journey.ts','utf8'))
const setup = fs.readFileSync('competition/planner/Studio.vue','utf8')
  .split('<script setup lang="ts">')[1].split('</script>')[0].replace(/^import .*$/gm,'')
const {studio} = compile([
  'export function studio(variant,closure,walk){',
  'const ref=value=>({value}),computed=fn=>({get value(){return fn()}})',
  setup,
  'scenario.value=variant;closed.value=closure;return {locations,items:items.value,distance,start}}'
].join('\n'))
const summary = []
for(const scene of ['X','Y'])for(const closed of [false,true]){
  const {items,distance,locations,start}=studio(scene,closed,walk)
  for(const [from,to,open,blocked] of ref.pairs){
    assert.equal(distance(locations[from],locations[to]),closed?blocked:open)
    assert.equal(distance(locations[to],locations[from]),closed?blocked:open)
  }
  assert.equal(items[0].ends,start+840*60)
  for(const [id,title,where,begin,end] of ref.catalog(scene)){
    const actual=items.find(x=>x.id===id)
    assert.equal(actual.title,'#'+id+' '+title)
    assert.equal(actual.place,locations[where])
    assert.equal(actual.starts,start+60*begin)
    assert.equal(actual.ends,start+60*end)
  }
  const expected=ref.benchmark(scene,closed)
  assert.equal(expected.count,41)
  const scored=items.map(e=>({...e,points:e.title.includes('摄影')?4:1}))
  const routes=journeys(scored,distance,300,[]).routes
  assert.equal(routes.length,3)
  for(const r of routes){
    const ids=r.rows.filter(e=>!e.fixed).map(e=>e.id)
    const checked=ref.grade(scene,closed,ids)
    assert.equal(checked.feasible,true)
    assert.equal(checked.points,r.benefit)
    assert.equal(checked.walk,r.walk)
  }
  const best=expected.best
  const ids=routes[0].rows.filter(e=>!e.fixed).map(e=>e.id).join('|')
  assert.equal(ids,best.ids.join('|'))
  assert.equal(ids,scene==='Y'&&!closed?'1|3|4':'1|4')
  assert.equal(best.walk,scene==='Y'&&!closed?1751:415)
  summary.push({scene,closed,checked:expected.count,feasible:expected.ranked.length,ids,points:best.points,walk:best.walk})
}
for(const invalid of ['','0 1','1 2 3 4','1 1','1,7','-1','1.2','1;2'])assert.equal(ref.parseIds(invalid),null)
assert.equal(ref.parseIds('1， 3 4').join('|'),'1|3|4')
assert.equal(ref.grade('Y',true,[1,3,4]).reason,'transfer')
assert.equal(ref.grade('Y',true,[4,1]).reason,'overlap_or_order')
assert.equal(ref.grade('X',false,[]).reason,'unfinished')
assert.equal(ref.grade('X',false,[1]).optimal,false)
const cells=['AX','AY','BX','BY']
const orders=['AB','BA'].flatMap(m=>['XY','YX'].map(s=>ref.orderFor(m,s)))
for(const order of orders)assert.equal([...order].sort().join(),cells.join())
for(let i=0;i<4;i++)assert.equal(orders.map(o=>o[i]).sort().join(),cells.join())
console.log(JSON.stringify({version:'bridge179',source:'synthetic',summary,orders},null,2))
