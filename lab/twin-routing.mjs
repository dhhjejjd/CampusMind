import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { network, shortest, stats } from '../ui/twin/network.mjs'
const buildings = JSON.parse(
  readFileSync(
    new URL('../src/main/webapp/assets/campus-landmarks.json', import.meta.url),
  ),
).buildings
const net = network(buildings)
const guide = new URL('../src/main/webapp/assets/', import.meta.url)
const manifest = JSON.parse(readFileSync(new URL('campus-landmarks.json', guide)))
const { createHash } = await import('node:crypto')
assert.equal(
  createHash('sha256')
    .update(readFileSync(new URL('campus-overview-source.jpg', guide)))
    .digest('hex'),
  manifest.guide.sha256,
)
for (const b of buildings) {
  assert.deepEqual([b.x * 16 + 1410, b.z * 16 + 720], b.guidePixel)
  for (const [a, c] of net.edges)
    for (let i = 0; i <= 100; i++) {
      const x = a.x + ((c.x - a.x) * i) / 100,
        z = a.z + ((c.z - a.z) * i) / 100
      assert(
        Math.abs(x - b.x) >= b.w / 2 || Math.abs(z - b.z) >= b.d / 2,
        'road crosses ' + b.name,
      )
    }
}
for (const source of buildings) {
  const dist = new Map([[source.id, 0]])
  for (let i = 0; i < net.nodes.size; i++) {
    for (const [a, b] of net.edges)
      for (const [u, v] of [
        [a, b],
        [b, a],
      ]) {
        const d =
          (dist.get(u.id) ?? Infinity) + Math.hypot(u.x - v.x, u.z - v.z)
        if (d < (dist.get(v.id) ?? Infinity)) dist.set(v.id, d)
      }
  }
  for (const target of buildings) {
    const r = shortest(net, source.id, target.id)
    assert.equal(r.points[0].id, source.id)
    assert.equal(r.points.at(-1).id, target.id)
    assert(Math.abs(r.cost - dist.get(target.id)) < 1e-7)
    for (let i = 1; i < r.points.length; i++)
      assert(r.points[i - 1].adj.some(([id]) => id === r.points[i].id))
  }
}
assert.equal(shortest(net, 'missing', buildings[0].id), null)
const event = {
  place: '体育馆',
  phase: 'live',
  starts: 12,
  ends: 14,
  capacity: 10,
  booked: 6,
  offered: 1,
  arrived: 4,
}
assert.equal(stats([event], '体育馆', 12).remaining, 3)
assert.equal(stats([event], '体育馆', 12).ratio, 0.7)
assert.equal(stats([event], '体育馆', 14).active.length, 0)
assert.equal(stats([event], '讲堂群', 12).arrived, 0)
console.log(
  'PASS 36 ordered venue routes, optimum distance, continuous edges, and occupancy/time boundaries',
)
