// node ui/tests/wallet300.cjs [--bench] from the project root. Synthetic data only.
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { transformSync } = require('esbuild')
const { reactive, computed } = require('vue')
const mod = {exports:{}}
new Function('module', transformSync(readFileSync('ui/src/ticketView.ts','utf8'),
  {loader:'ts',format:'cjs'}).code)(mod)
const { indexTickets, ticketDays } = mod.exports
const stamp = t => new Date((t+28800)*1000).toISOString().slice(0,10)
const start = Date.UTC(2028,1,29)/1000-28800
const grid = Array.from({length:42},(_,i)=>stamp(start+(i-20)*86400))

function original(events,tickets){
  return grid.map(day=>events.filter(e=>tickets.find(t=>t.event_id===e.id)
    && e.phase!=='cancelled' && stamp(e.starts)===day).length)
}
function indexed(events,tickets){
  const counts = ticketDays(events,indexTickets(tickets),stamp)
  return grid.map(day=>counts.get(day)??0)
}
function sample(n){
  const events = Array.from({length:n},(_,i)=>({
    id:i+1, starts:start+((i*17)%56-28)*86400-(i%2), phase:i%11?'live':'cancelled'
  }))
  return [events, events.filter(e=>e.id%3===1).map(e=>({event_id:e.id}))]
}
for(const n of [0,1,2,4,20,135,500]) {
  const args=sample(n)
  assert.deepEqual(indexed(...args),original(...args))
}
for(const id of [NaN,Infinity,-Infinity,0,-0]){
  const tickets=[{event_id:id}]
  assert.equal(indexTickets(tickets).get(id),tickets.find(t=>t.event_id===id))
}
const s=reactive({tickets:[{event_id:1,state:'booked'},{event_id:1,state:'in'}],
  events:[{id:1,starts:start-1,phase:'live'},{id:2,starts:start,phase:'live'}]})
let stamps=0
const byId=computed(()=>indexTickets(s.tickets))
const days=computed(()=>ticketDays(s.events,byId.value,t=>{stamps++;return stamp(t)}))
assert.equal(byId.value.get(1),s.tickets[0])
assert.equal(days.value.get('2028-02-28'),1)
s.tickets[0].state='in'
assert.equal(byId.value.get(1).state,'in')
assert.equal(days.value.size,1)
assert.equal(stamps,1)
s.tickets[0].event_id=2
assert.equal(days.value.size,2)
s.events[0].starts++
assert.equal(days.value.get('2028-02-29'),2)
s.events[1].phase='cancelled'
assert.equal(days.value.get('2028-02-29'),1)
s.tickets.reverse()
assert.equal(byId.value.get(1),s.tickets[0])
s.tickets.splice(0,1)
assert.equal(days.value.size,0)
s.tickets.push({event_id:1,state:'booked'})
assert.equal(days.value.size,1)
s.tickets=[]
assert.equal(days.value.size,0)
assert.equal(byId.value.size,0)
console.log('PASS wallet calendar reference, duplicates, midnight, leap day, live mutations and account reset')
if(process.argv.includes('--bench')){
  const args=sample(500)
  const expected=original(...args)
  console.log(process.version,require('node:os').cpus()[0].model)
  const samples=[[],[]]
  for(let i=0;i<25;i++){
    for(const k of (i%2?[1,0]:[0,1])){
      const fn=[original,indexed][k]
      const t=performance.now(),result=fn(...args),elapsed=performance.now()-t
      assert.deepEqual(result,expected)
      if(i>=5)samples[k].push(elapsed)
    }
  }
  for(const times of samples){
    times.sort((a,b)=>a-b)
    console.log({medianMs:(times[9]+times[10])/2,p95Ms:times[18]})
  }
}

// Run the actual view model, with an isolated student and in-memory URL/storage.
// In particular, an active offer must leave the invitation view at its deadline.
async function catalogRegression() {
  const {effectScope, nextTick, ref} = require('vue')
  const route = reactive({path:'/events', query:{wallet:'1', pocket:'offered', calendar:'1'}})
  const now = ref(start)
  const rows = [1,2,3].map(id => ({
    id, phase:'live', title:'活动' + id, starts:start+3600, ends:start+5400,
    capacity:3, booked:1, deadline:start+1800, public_catalog:1,
  }))
  const store = reactive({user:'fixture-a', role:'student', catalog:rows, events:rows,
    tickets:[{event_id:1, state:'offered', expires:start+30}, {event_id:2, state:'booked'}]})
  const bookmarks = new Map()
  const storage = {getItem:k => bookmarks.get(k), setItem:(k,v) => bookmarks.set(k,v)}
  const mocks = {
    './store': {useCampus:() => store},
    'element-plus': {ElMessage:{error:message => assert.fail(message)}},
    'vue-router': {useRoute:() => route, useRouter:() => ({replace:({query}) => {route.query=query}})},
    './ticketView':mod.exports,
  }
  function load(name) {
    if (Object.hasOwn(mocks, name)) return mocks[name]
    if (!name.startsWith('./')) return require(name)
    const source = readFileSync('ui/src/' + name.slice(2) + '.ts','utf8')
    const target = {exports:{}}
    new Function('module','require','localStorage', transformSync(source, {loader:'ts', format:'cjs'}).code)(target, load, storage)
    return target.exports
  }
  const scope = effectScope()
  try {
    const view = scope.run(() => load('./useEventCatalog').useEventCatalog(now))
    const ids = () => view.filtered.value.map(event => event.id)
    assert.deepEqual(ids(),[1])
    assert.equal(view.calendarOpen.value,true)
    assert.equal(view.days.value.find(day => day.stamp === stamp(start)).count,2)
    now.value += 30
    assert.deepEqual(ids(),[])
    assert.equal(view.state(rows[0]),'邀请已过期')
    view.selectPocket('past')
    await nextTick()
    assert.deepEqual(ids(),[1])
    view.selectPocket('booked')
    await nextTick()
    assert.deepEqual(ids(),[2])
    route.query = {}
    await nextTick()
    assert.equal(view.calendarOpen.value,false)
    view.bookmark(3)
    view.onlySaved.value = true
    assert.deepEqual(ids(),[3])
    store.user = 'fixture-b'
    store.tickets = []
    await nextTick()
    assert.deepEqual(view.saved.value,[])
    assert.equal(view.onlySaved.value,false)
    assert.equal(view.pocketRows.value.length,0)
    console.log('PASS live wallet tabs, expiry, calendar, bookmark and account isolation')
  } finally {
    scope.stop()
  }
}
catalogRegression().catch(error => { console.error(error); process.exitCode=1 })
