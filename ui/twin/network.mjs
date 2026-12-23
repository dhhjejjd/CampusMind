// Illustrated guide units only. No uniform scale on a perspective drawing.
export function network(buildings) {
  const nodes = new Map(),
    edges = []
  const add = (id, x, z) => nodes.set(id, { id, x, z, adj: [] })
  function link(a, b) {
    const u = nodes.get(a),
      v = nodes.get(b),
      length = Math.hypot(u.x - v.x, u.z - v.z)
    u.adj.push([b, length])
    v.adj.push([a, length])
    edges.push([u, v])
  }
  // Hand-traced corridors and plazas in the official illustration (not GPS entrances).
  const waypoints = {
    'venue-gym': [1000, 391],
    courts: [1090, 404],
    canteen: [1140, 440],
    'venue-field': [1215, 460],
    west: [1195, 490],
    lane: [1130, 660],
    corner: [1095, 793],
    'venue-library': [1290, 593],
    plaza: [1290, 670],
    crossing: [1255, 810],
    'venue-south': [1400, 817],
    garden: [1520, 836],
    fork: [1752, 720],
    'venue-east': [1850, 670],
    'venue-halls': [1765, 606],
  }
  for (const b of buildings)
    if (!waypoints[b.id]) throw Error('Missing illustrated entrance')
  for (const [id, [px, py]] of Object.entries(waypoints))
    add(id, (px - 1410) / 16, (py - 720) / 16)
  for (const chain of [
    [
      'venue-gym',
      'courts',
      'canteen',
      'venue-field',
      'west',
      'lane',
      'corner',
      'crossing',
      'venue-south',
      'garden',
      'fork',
      'venue-east',
    ],
    ['crossing', 'plaza', 'venue-library'],
    ['plaza', 'fork', 'venue-halls'],
  ])
    for (let i = 1; i < chain.length; i++) link(chain[i - 1], chain[i])
  return { nodes, edges }
}
export function shortest({ nodes }, start, end) {
  if (!nodes.has(start) || !nodes.has(end)) return null
  const goal = nodes.get(end),
    g = new Map([[start, 0]]),
    from = new Map(),
    open = new Set([start])
  const score = (id) =>
    g.get(id) + Math.hypot(nodes.get(id).x - goal.x, nodes.get(id).z - goal.z)
  while (open.size) {
    const id = [...open].reduce((a, b) => (score(a) <= score(b) ? a : b))
    if (id === end) {
      const ids = [id]
      while (from.has(ids[0])) ids.unshift(from.get(ids[0]))
      return {
        points: ids.map((i) => nodes.get(i)),
        cost: g.get(id),
      }
    }
    open.delete(id)
    for (const [next, length] of nodes.get(id).adj) {
      const d = g.get(id) + length
      if (d >= (g.get(next) ?? Infinity)) continue
      g.set(next, d)
      from.set(next, id)
      open.add(next)
    }
  }
  return null
}
export function stats(events, name, now = Date.now() / 1000) {
  const rows = events.filter(
      (e) => e.place === name && ['live', 'ended'].includes(e.phase),
    ),
    active = rows.filter(
      (e) => e.phase === 'live' && e.starts <= now && now < e.ends,
    )
  const sum = (list, k) => list.reduce((n, e) => n + Number(e[k] || 0), 0)
  const capacity = sum(active, 'capacity'),
    used = sum(active, 'booked') + sum(active, 'offered')
  return {
    active,
    ratio: capacity ? Math.min(1, used / capacity) : 0,
    arrived: sum(rows, 'arrived'),
    remaining: active.reduce(
      (n, e) => n + Math.max(0, e.capacity - e.booked - (e.offered || 0)),
      0,
    ),
    capacity,
  }
}
