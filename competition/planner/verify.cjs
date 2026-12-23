const assert = require('node:assert/strict'),
  fs = require('node:fs'),
  ts = require('typescript')
function load(n) {
  const exports = {}
  new Function(
    'exports',
    ts.transpile(fs.readFileSync('ui/src/services/' + n + '.ts', 'utf8'), {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    }),
  )(exports)
  return exports
}
const { journeys } = load('journey'),
  { walk } = load('geo')
const g = require('../../src/main/webapp/assets/upc-geo.json')
// Independent repeated relaxation, without A* queue or heuristic.
let paths = 0,
  unreachable = 0
for (const a of g.pois) {
  const dist = { [a.anchor]: 0 }
  for (let pass = 0; pass < Object.keys(g.points).length; pass++) {
    let changed = false
    for (const [i, j] of g.roads) {
      const m = Math.hypot(...g.points[i].map((v, k) => v - g.points[j][k]))
      if (dist[i] + m < (dist[j] ?? Infinity)) {
        dist[j] = dist[i] + m
        changed = true
      }
      if (dist[j] + m < (dist[i] ?? Infinity)) {
        dist[i] = dist[j] + m
        changed = true
      }
    }
    if (!changed) break
  }
  for (const b of g.pois)
    if (a !== b) {
      const found = walk(g, a.name, b.name, false)?.meters
      if (found === undefined) unreachable++
      assert.equal(
        found,
        dist[b.anchor] == null ? undefined : Math.round(dist[b.anchor]),
      )
      paths++
    }
}
let seed = 173
const rand = (n) => {
  seed = (Math.imul(1664525, seed) + 1013904223) >>> 0
  return Math.floor((seed / 2 ** 32) * n)
}
const travel = (a, b) =>
  a === b ? 0 : a === 4 || b === 4 ? undefined : Math.abs(a - b) * 300
const signature = (r) => [
  r.benefit,
  r.walk,
  r.meters,
  r.rows.map((x) => x.id).join(','),
]
function brute(items, locked, gap, noPath = false) {
  const all = []
  for (let mask = 0; mask < 2 ** items.length; mask++) {
    const seq = items
      .filter((_, i) => (mask >> i) & 1)
      .sort((a, b) => a.starts - b.starts || a.id - b.id)
    const picks = seq.filter((x) => !x.fixed)
    if (
      !picks.length ||
      picks.length > 3 ||
      items.some(
        (x) => (x.fixed || locked.includes(x.id)) && !seq.includes(x),
      ) ||
      seq.some((x) => x.blocked)
    )
      continue
    const sig = score(seq, gap, noPath)
    if (sig) all.push(sig)
  }
  return all.sort(
    (a, b) =>
      b[0] - a[0] ||
      a[1] - b[1] ||
      a[2] - b[2] ||
      a[3].localeCompare(b[3], 'en'),
  )
}
function score(seq, gap, ignore) {
  let meters = 0,
    walk = 0
  for (let i = 1; i < seq.length; i++) {
    const a = seq[i - 1],
      b = seq[i],
      m = ignore ? 0 : travel(a.place, b.place)
    if (m == null || b.starts - a.ends - gap < Math.ceil((m * 5) / 6))
      return null
    meters += m
    walk += Math.ceil((m * 5) / 6)
  }
  return [
    seq.reduce((n, x) => n + (x.fixed ? 0 : x.points), 0),
    walk,
    meters,
    seq.map((x) => x.id).join(','),
  ]
}
let feasible = 0,
  greedyLoss = 0,
  ignoredInvalid = 0,
  ignoredReturned = 0,
  walkTotal = 0
let matched=0, selected=0, ordinaryLoss=0, rerouteSuccess=0
const timings = [], replan = []
function baseline(items, locked, gap, order) {
  let plan = items.filter(x => x.fixed || locked.includes(x.id)).sort((a,b)=>a.starts-b.starts)
  for (const e of [...items].sort(order)) {
    if (e.blocked || plan.includes(e) || plan.length===4) continue
    const trial = [...plan,e].sort((a,b)=>a.starts-b.starts)
    if (score(trial,gap,false)) plan=trial
  }
  return score(plan,gap,false)?.[0] ?? 0
}
for (let run = 0; run < 500; run++) {
  const items = Array.from({ length: 8 }, (_, i) => {
    const starts = rand(60) * 60
    return {
      id: i + 1,
      title: 'E' + i,
      place: 1 + rand(4),
      starts,
      ends: starts + 60 * (1 + rand(15)),
      fixed: i === 0,
      points: rand(2) ? 1 : 4,
      blocked: i && rand(8) === 0 ? 'full' : '',
    }
  })
  const locked = rand(3) ? [] : [2],
    gap = 60 * rand(6)
  const reference = brute(items, locked, gap)
  const start = performance.now()
  const actual = journeys(items, travel, gap, locked).routes.map(signature)
  timings.push(performance.now() - start)
  assert.deepEqual(actual, reference.slice(0, 3))
  const noPath = brute(items, locked, gap, true)[0]
  if (noPath) {
    ignoredReturned++
    if (
      !score(
        noPath[3].split(',').map((i) => items[i - 1]),
        gap,
        false,
      )
    )
      ignoredInvalid++
  }
  if (!actual.length) continue
  feasible++
  walkTotal += actual[0][1]
  const chosen=actual[0][3].split(',').map(Number).filter(id=>id!==1)
  selected+=chosen.length
  matched+=chosen.filter(id=>items[id-1].points===4).length
  if(baseline(items,locked,gap,(a,b)=>a.ends-b.ends)<actual[0][0])greedyLoss++
  if(baseline(items,locked,gap,(a,b)=>b.points-a.points||a.starts-b.starts)<actual[0][0])ordinaryLoss++
  const changed=items.map(e=>e.id===chosen[0]?{...e,blocked:'cancel'}:e)
  const before=performance.now()
  const after=journeys(changed,travel,gap,locked).routes.map(signature)
  replan.push(performance.now()-before)
  assert.deepEqual(after,brute(changed,locked,gap).slice(0,3))
  if(after.length)rerouteSuccess++
}
const x = { id: 1, place: 'a', starts: 0, ends: 1, fixed: true },
  y = { id: 2, place: 'b', starts: 61, ends: 99 }
assert.equal(journeys([x, y], () => 72, 0).routes.length, 1)
assert.equal(journeys([x, y], () => 72, 1).routes.length, 0)
assert.equal(journeys([x, y], () => undefined, 0).routes.length, 0)
assert.equal(journeys([x, y], () => 0, 0, [3]).routes.length, 0)
assert.equal(
  journeys([x, { ...y, blocked: 'cancel' }], () => 0, 0, [2]).routes.length,
  0,
)
console.log(
  JSON.stringify({
    seed: 173,
    node: process.version,
    cases: 500,
    feasible,
    greedyLoss, ordinaryLoss, matched, selected, rerouteSuccess, replanCases:replan.length,
    replanP95ms:replan.sort((a,b)=>a-b)[Math.ceil(replan.length*.95)-1],
    ignoredInvalid,
    ignoredReturned,
    meanWalkSeconds: walkTotal / feasible,
    p95ms: timings.sort((a, b) => a - b)[474],
    paths,
    unreachable,
  }),
)
