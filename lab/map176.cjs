// node lab/map176.cjs [path/to/OSM-map.json] — offline regression for the reviewed snapshot.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const { transformSync } = require('esbuild')
const map = require('../src/main/webapp/assets/upc-geo.json')
const hash = x => crypto.createHash('sha256').update(JSON.stringify(x)).digest('hex')
const byName = name => map.pois.find(p => p.name === name)
const lib = byName('图书馆总馆'), track = byName('田径场')
const dist = (a,b) => Math.hypot(a[0]-b[0], a[1]-b[1])
const xy = (lon,lat) => [+((lon-120.163)*90120).toFixed(2), +((35.950-lat)*111000).toFixed(2)]
const gate = xy(120.1695305,35.9428397)
assert.equal(hash([map.roads,map.points]), '0e04ce075fa4bc6629584501f6be04c108964e8476a7cf3112934e3ce30a08e8')
assert.equal(hash(map.track), '6718b9cd3e7b677357c543d42ca07cfb821bc3bb26bb37c28e803199eff97544')
assert.equal(new Set(map.pois.map(p=>p.name)).size, map.pois.length)
assert.equal(byName('图书馆东馆'),undefined)
assert.equal(byName('图书馆'),undefined)
assert.deepEqual([lib.id,lib.anchor,lib.gap],[924350767,2317863651,21])
assert.deepEqual([track.id,track.anchor,track.gap],[10606154,7984106885,8])
assert.match(lib.note,/南门/)
assert.match(track.note,/步道/)
assert.ok(!map.points[8629536078] && !map.points[8629536079])
assert.equal(Math.round(dist(gate,map.points[lib.anchor])),lib.gap)
assert.ok(map.buildings.find(b=>b[0]===lib.id)[1].some(p=>dist(p,gate)<0.01))
assert.equal(Math.round(Math.min(...map.track.outer.map(p=>dist(p,map.points[track.anchor])))),track.gap)
assert.ok(map.roads.filter(([a,b])=>a===track.anchor || b===track.anchor).every(r=>r[2]==='footway'))
for (const ring of Object.values(map.track)) assert.deepEqual(ring[0],ring.at(-1))

// Raw data are optional. When supplied, compare the downloaded relation, each vertex and the gates.
if (process.argv[2]) {
  const raw = JSON.parse(fs.readFileSync(process.argv[2],'utf8')).elements
  const find = (type,id)=>raw.find(e=>e.type===type && e.id===id)
  const node = id=>find('node',id), way = id=>find('way',id)
  const point = id=>xy(node(id).lon,node(id).lat)
  const relation = find('relation',track.id)
  assert.equal(relation.tags.sport,'running')
  assert.equal(relation.tags.leisure,'track')
  for (const [role,id] of [['outer',764688531],['inner',764688532]]) {
    assert.ok(relation.members.some(m=>m.type==='way' && m.role===role && m.ref===id))
    assert.deepEqual(way(id).nodes.map(point),map.track[role])
  }
  assert.equal(way(lib.id).tags.amenity,'library')
  for (const id of [8629536078,8629536079]) {
    assert.ok(way(lib.id).nodes.includes(id))
    assert.equal(node(id).tags.barrier,'gate')
  }
  assert.equal(node(8629536078).tags.access,'no')
  assert.deepEqual(point(8629536079),gate)
  assert.ok(way(222840514).nodes.includes(lib.anchor))
  for (const id of [856272990,924350898]) {
    assert.equal(way(id).tags.highway,'footway')
    assert.ok(way(id).nodes.includes(track.anchor))
  }
}

// Compare the actual UI A* walk with independent shortest distances and every travelled edge.
function reference(start,noStairs) {
  const graph = new Map(), segments = new Set()
  for (const [i,j,type] of map.roads) {
    if (noStairs && type==='steps') continue
    for (const [u,v] of [[i,j],[j,i]]) {
      if (!graph.has(u)) graph.set(u,[])
      graph.get(u).push(v)
      segments.add([map.points[u],map.points[v]].join('|'))
    }
  }
  const costs = new Map([[start,0]]), queue = new Set([start])
  while (queue.size) {
    let u
    for (const v of queue) if (u===undefined || costs.get(v)<costs.get(u)) u=v
    queue.delete(u)
    for (const v of graph.get(u)||[]) {
      const k = costs.get(u) + dist(map.points[u],map.points[v])
      if (k<(costs.get(v)??Infinity)) {
        costs.set(v,k)
        queue.add(v)
      }
    }
  }
  return {costs,segments}
}
async function run() {
  const code = transformSync(fs.readFileSync(path.join(__dirname,'../ui/src/services/geo.ts'),'utf8'),{loader:'ts',format:'esm'}).code
  const {walk} = await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'))
  let routed=0,disconnected=0
  for (const noStairs of [false,true]) for (const from of map.pois) {
    const {costs,segments} = reference(from.anchor,noStairs)
    for (const to of map.pois) {
      if (to===from) continue
      const r = walk(map,from.name,to.name,noStairs)
      if (!costs.has(to.anchor)) {
        assert.ok(noStairs && [from.name,to.name].includes('体育馆'))
        assert.equal(r,null)
        disconnected++
        continue
      }
      assert.deepEqual(r.path[0],map.points[from.anchor])
      assert.deepEqual(r.path.at(-1),map.points[to.anchor])
      assert.equal(r.meters,Math.round(costs.get(to.anchor)))
      let length=0
      for (let i=1;i<r.path.length;i++) {
        assert.ok(segments.has([r.path[i-1],r.path[i]].join('|')))
        length+=dist(r.path[i-1],r.path[i])
      }
      assert.equal(Math.round(length),r.meters)
      routed++
    }
  }
  assert.equal(walk(map,'南门','图书馆东馆',false),null)
  assert.equal(map.pois.length,13)
  const directed=map.pois.length*(map.pois.length-1)
  assert.deepEqual([routed,disconnected],[2*directed-2*(map.pois.length-1),2*(map.pois.length-1)])
  console.log(JSON.stringify({routed,disconnected,rawChecked:!!process.argv[2],southToLibrary:walk(map,'南门',lib.name,false).meters,northwestToTrack:walk(map,'西北门',track.name,false).meters}))
}
run().catch(e=>{ console.error(e); process.exitCode=1 })
