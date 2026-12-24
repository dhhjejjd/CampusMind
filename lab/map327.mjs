// Synthetic 3D and crowding contracts. No browser data, server or user records.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import {network, shortest, stats as twinStats} from '../ui/twin/network.mjs'
import {venueStats} from '../ui/src/services/venueStats.ts'

const read = file => fs.readFileSync(file, 'utf8').replace(/\r?\n/g, '\n')
const sources = {
  scene: read('ui/src/services/GeoScene.ts'),
  map: read('ui/src/components/CampusMap.vue'),
  geo: read('ui/src/services/geo.ts'),
  land: read('ui/twin/landscape.js'),
  shore: read('ui/src/assets/styles/shore.css'),
}

function sourceIssues(current) {
  const issues = []
  const need = (condition, name) => {
    if (!condition) issues.push(name)
  }
  const scene = current.scene
  const map = current.map
  const day = Number(scene.match(/DAY_WINDOW_EMISSIVE = ([0-9.]+)/)?.[1])
  const night = Number(scene.match(/NIGHT_WINDOW_EMISSIVE = ([0-9.]+)/)?.[1])

  need(/o\.traverse\(child => \{ child\.userData\.venue = venue;/.test(scene), 'venue propagation')
  need(/\(child instanceof T\.Mesh \|\| child instanceof T\.Sprite\)/.test(scene), 'renderable click target')
  need(scene.includes('ray.intersectObjects(clickables, false)'), 'ray target deduplication')
  need(Number.isFinite(day) && Number.isFinite(night) && night > day * 2, 'night is brighter than day')
  need(scene.includes('glass.userData.dayEmissiveIntensity = DAY_WINDOW_EMISSIVE'), 'day window state')
  need(scene.includes('glass.userData.nightEmissiveIntensity = NIGHT_WINDOW_EMISSIVE'), 'night window state')
  need(scene.includes('night ? Number(m.userData.nightEmissiveIntensity) : m.userData.dayEmissiveIntensity'), 'window switch')
  need(scene.includes('m.emissive.getHex() !== 0') && scene.includes('m.userData.dayEmissiveIntensity = m.emissiveIntensity'), 'generated window material state')
  need(scene.includes('applyNight(asset)'), 'apply current lighting to loaded asset')
  need(scene.includes('applyNight(root)'), 'shared night lighting update')
  need(scene.includes('let night = Boolean(options.night)'), 'restore current night when scene is recreated')
  need(scene.includes('  applyNight(root)\n  const routeLayer'), 'apply initial night state to generated buildings')
  need(scene.includes('const homeTarget = new T.Vector3') && scene.includes('homePosition = new T.Vector3'), 'remember overview camera pose')
  need(scene.includes('if (!name) { resetOverview(); return }'), 'empty focus restores overview')
  need(scene.includes('overview: resetOverview'), 'expose overview reset')
  need(scene.includes('webglcontextlost') && scene.includes('webglcontextrestored'), 'context recovery')
  need(scene.includes('visibilitychange') && scene.includes('IntersectionObserver'), 'visibility pause')
  need(
    /if \(document\.hidden \|\| !visible\) \{ running = false; return \}; raf = requestAnimationFrame\(animate\)/.test(scene),
    'stop hidden frame loop',
  )
  need(map.includes('watch([three,geo,host],async'), 'stable scene watcher')
  need(!map.includes('watch([three,geo,host,route'), 'route must not rebuild scene')
  need(map.includes('sceneController?.setRoute') && map.includes('sceneController?.focus'), 'incremental controls')
  need(map.includes('else sceneController?.overview()'), 'clear focus restores overview incrementally')
  need(map.includes('{stats:venueStats.value,night:night.value}'), 'pass current night state to recreated scene')
  need(scene.includes('for (const pitch of g.pitches || [])') && scene.includes('register(group, name)'), 'pitch click entries')
  need(scene.includes('for (const poi of g.pois)') && scene.includes('register(tag, poi.name)') && scene.includes('register(tag.sprite, poi.name)'), 'all POI click entries')
  need(scene.includes('register(group, poiName)'), 'mapped building POIs stay clickable')
  need(scene.includes('const setStats = (next: VenueStat[]) => {') && scene.includes('visual.paintLabel(stat)') && scene.includes('visual.paintBeam?.(stat)'), 'incremental venue stats update')
  need(scene.includes('beam.userData.beamHeight = 48 + ratio * 95') && scene.includes('beam.scale.y = beam.userData.beamHeight / 143') && scene.includes('beamMat.color.setHex'), 'beam geometry and color update')
  need(scene.includes('beam.userData.beam = true') && scene.includes('beam.userData.beamHeight = 48 + ratio * 95') && scene.includes('Number(o.userData.beamHeight) / 143'), 'pulse preserves beam height')
  need(!scene.includes('o.geometry instanceof T.CylinderGeometry) o.scale.set(pulse'), 'pulse does not rescale GLB meshes')
  need(scene.includes('setRoute, setStats, dispose'), 'controller exposes setStats')
  need(map.includes('watch(venueStats,stats=>{ if(three.value)sceneController?.setStats(stats) })'), 'map updates live venue stats')
  need(map.includes("const venueRows=computed(()=>p.events.filter(e=>p.focus&&e.place===p.focus))"), 'floor options use all venue rows')
  need(map.includes('Math.max(3,...venueRows.value.map(e=>Number(e.floor_no||0)))'), 'floor options preserve floors 1 through 3')
  need(map.includes("import {venueStats as calculateVenueStats} from '../services/venueStats'"), 'shared stats import')
  need(map.includes('computed(()=>calculateVenueStats(p.events))'), 'shared stats use')
  need(map.includes("fetch('/assets/campus-geo.json'"), 'neutral map asset')
  need(map.includes('报名与预留估算'), 'estimate disclosure')
  need(current.geo.includes('a===undefined||b===undefined||a===null||b===null||a===b'), 'zero anchor handling')
  need(current.land.includes('nx = -(v.z - u.z) / length'), 'road normal')
  need(current.shore.includes("url('../images/campus-cover.webp')") && current.shore.includes("url('../images/guide.webp')"), 'resolvable neutral artwork paths')
  need(!current.shore.includes("url('../assets/images/"), 'artwork paths must not double the assets directory')
  return issues
}

assert.deepEqual(sourceIssues(sources), [])

const regressions = [
  ['lost child propagation', {...sources, scene: sources.scene.replace('child.userData.venue = venue;', '')}],
  ['night dimmer than day', {...sources, scene: sources.scene.replace('NIGHT_WINDOW_EMISSIVE = 1.15', 'NIGHT_WINDOW_EMISSIVE = .1')}],
  ['ray target duplicate', {...sources, scene: sources.scene.replace('intersectObjects(clickables, false)', 'intersectObjects(clickables, true)')}],
  ['route rebuilds renderer', {...sources, map: sources.map.replace('watch([three,geo,host],async', 'watch([three,geo,host,route],async')}],
  ['context loss ignored', {...sources, scene: sources.scene.replaceAll('webglcontextlost', 'ignored')}],
  ['generated windows lose night state', {...sources, scene: sources.scene.replace('m.emissive.getHex() !== 0', 'false')}],
  ['loaded asset ignores current night', {...sources, scene: sources.scene.replace('applyNight(asset);', '')}],
  ['recreated scene forgets night', {...sources, scene: sources.scene.replace('Boolean(options.night)', 'false')}],
  ['generated scene skips initial night', {...sources, scene: sources.scene.replace('  applyNight(root)\n  const routeLayer', '  const routeLayer')}],
  ['empty focus does not reset overview', {...sources, scene: sources.scene.replace('if (!name) { resetOverview(); return }', 'if (!name) return')}],
  ['map never calls overview reset', {...sources, map: sources.map.replace('else sceneController?.overview()', 'else {}')}],
  ['recreated scene receives day state', {...sources, map: sources.map.replace('{stats:venueStats.value,night:night.value}', '{stats:venueStats.value}')}],
  ['stylesheet doubles assets directory', {...sources, shore: sources.shore.replace("url('../images/campus-cover.webp')", "url('../assets/images/campus-cover.webp')")}],
  ['pitches lose click entries', {...sources, scene: sources.scene.replace('for (const pitch of g.pitches || [])', 'for (const pitch of [] as typeof g.pitches)')}],
  ['non-business POIs lose labels', {...sources, scene: sources.scene.replace('for (const poi of g.pois)', 'for (const poi of [] as typeof g.pois)')}],
  ['mapped buildings lose POI names', {...sources, scene: sources.scene.replace('register(group, poiName)', 'register(group, name)')}],
  ['stats watcher removed', {...sources, map: sources.map.replace('watch(venueStats,stats=>{ if(three.value)sceneController?.setStats(stats) })', 'watch(venueStats,()=>{})')}],
  ['beam never updates', {...sources, scene: sources.scene.replace('beam.userData.beamHeight = 48 + ratio * 95', 'beam.userData.beamHeight = 143')}],
  ['pulse resets beam height', {...sources, scene: sources.scene.replace('Number(o.userData.beamHeight) / 143', '1')}],
  ['pulse rescales GLB meshes', {...sources, scene: sources.scene.replace('o instanceof T.Mesh && o.userData.beam', 'o instanceof T.Mesh && o.geometry instanceof T.CylinderGeometry')}],
  ['label paint removed', {...sources, scene: sources.scene.replace('visual.paintLabel(stat)', 'void stat')}],
]
for (const [name, changed] of regressions) {
  assert.ok(sourceIssues(changed).length, `negative case was not rejected: ${name}`)
}

const now = 1000
const events = [
  {id: 1, place: '体育馆', phase: 'live', starts: 1000, ends: 1100, capacity: 100, booked: 10, offered: 5},
  {id: 2, place: '体育馆', phase: 'live', starts: 1001, ends: 1100, capacity: 100, booked: 50, offered: 10},
  {id: 3, place: '体育馆', phase: 'live', starts: 900, ends: 1000, capacity: 100, booked: 50, offered: 10},
  {id: 4, place: '体育馆', phase: 'ended', starts: 900, ends: 1100, capacity: 100, booked: 50, offered: 10},
  {id: 5, place: '讲堂群', phase: 'live', starts: 900, ends: 1100, capacity: 50, booked: 45, offered: 15},
]
const counts = venueStats(events, now)
assert.deepEqual(counts, [
  {venue: '体育馆', booked: 15, capacity: 100, events: 1},
  {venue: '讲堂群', booked: 60, capacity: 50, events: 1},
])
assert.deepEqual(
  {capacity: twinStats(events, '体育馆', now).capacity, ratio: twinStats(events, '体育馆', now).ratio, remaining: twinStats(events, '体育馆', now).remaining},
  {capacity: 100, ratio: .15, remaining: 85},
)
assert.deepEqual(
  {capacity: twinStats(events, '讲堂群', now).capacity, ratio: twinStats(events, '讲堂群', now).ratio, remaining: twinStats(events, '讲堂群', now).remaining},
  {capacity: 50, ratio: 1, remaining: 0},
)

const textSuffixes = new Set(['.ts', '.vue', '.js', '.mjs', '.css', '.json'])
function sourceFiles(folder) {
  return fs.readdirSync(folder, {withFileTypes: true}).flatMap(entry => {
    const file = path.join(folder, entry.name)
    return entry.isDirectory() ? sourceFiles(file) : textSuffixes.has(path.extname(file)) ? [file] : []
  })
}
const forbidden = ['upc-geo', 'shore-guide', 'bay.webp', 'bay-217.webp']
for (const file of [...sourceFiles('ui/src'), ...sourceFiles('ui/twin')]) {
  const text = read(file)
  for (const term of forbidden) assert.ok(!text.includes(term), `${file} still contains ${term}`)
}
const retiredFixture = /(?:route\([^\n]*\*\*\/assets\/upc-geo\.json|fixture\.invalid\/assets\/upc-geo\.json)/
for (const folder of ['lab', 'ui/tests'])
  for (const name of fs.readdirSync(folder).filter(name => /\.(?:cjs|mjs)$/.test(name))) {
    const file = path.join(folder, name)
    assert.ok(!retiredFixture.test(read(file)), `${file} still intercepts retired /assets/upc-geo.json`)
  }
assert.ok(!fs.existsSync('ui/src/bay.webp'))
assert.ok(!fs.existsSync('ui/src/bay-217.webp'))
assert.ok(fs.existsSync('ui/src/assets/images/campus-cover.webp'))
assert.equal(fs.readFileSync('src/main/webapp/assets/campus-geo.json').compare(
  fs.readFileSync('src/main/webapp/assets/upc-geo.json'),
), 0)

const assetMapping = [...sources.scene.match(/const VENUE_ASSETS:[\s\S]*?= \{([^}]+)\}/)?.[1].matchAll(/'([^']+)': '([^']+)'/g) || []]
assert.equal(assetMapping.length, 6, 'six generated venue asset mappings')
const expectedAssets = assetMapping.map(match => `${match[2]}.glb`).sort()
const assetDir = 'src/main/webapp/assets/twin-models'
assert.deepEqual(fs.readdirSync(assetDir).filter(name => name.endsWith('.glb')).sort(), expectedAssets)
for (const name of expectedAssets) {
  const bytes = fs.readFileSync(path.join(assetDir, name))
  assert.equal(bytes.toString('ascii', 0, 4), 'glTF', `${name} magic`)
  assert.equal(bytes.readUInt32LE(4), 2, `${name} version`)
  assert.equal(bytes.readUInt32LE(8), bytes.length, `${name} declared length`)
  const jsonLength = bytes.readUInt32LE(12)
  assert.equal(bytes.toString('ascii', 16, 20), 'JSON', `${name} JSON chunk`)
  const model = JSON.parse(bytes.toString('utf8', 20, 20 + jsonLength))
  assert.ok(model.scenes?.length && model.nodes?.length && model.meshes?.length && model.materials?.length, `${name} scene content`)
  assert.ok(!model.images?.length && !(model.buffers || []).some(buffer => buffer.uri), `${name} self-contained binary`)
  const binaryLength = bytes.readUInt32LE(20 + jsonLength)
  assert.equal(bytes.toString('ascii', 24 + jsonLength, 28 + jsonLength), 'BIN\0', `${name} binary chunk`)
  assert.equal(28 + jsonLength + binaryLength, bytes.length, `${name} bounded chunks`)
  const text = JSON.stringify(model)
  for (const term of ['tdw-', 'upc', '唐岛湾', '中国石油大学']) assert.ok(!text.includes(term), `${name} neutral metadata`)
}

const campus = JSON.parse(read('src/main/webapp/assets/campus-config.json'))
const extensions = JSON.parse(read('ui/src/assets/data/venueExtensions.json'))
assert.ok(campus.venues.every(v => v.id.startsWith('tdw-')))
assert.ok(extensions.every(v => v.id.startsWith('tdw-')))
const twinNetwork = network(campus.venues)
assert.ok(campus.venues.every(v => twinNetwork.nodes.has(v.id)))
for (const from of campus.venues)
  for (const to of campus.venues)
    assert.ok(shortest(twinNetwork, from.id, to.id), `missing route: ${from.id} -> ${to.id}`)

console.log(`PASS map327 scene, generated GLB assets, visibility, neutral UI assets, executed crowding stats, twin routes and ${regressions.length} negative regressions`)
