// Reproduce and load generated venue models with the installed Three.js version.
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {Box3, Raycaster, Vector3} from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'

const scene = fs.readFileSync('ui/src/GeoScene.ts', 'utf8')
const assetMapping = [...scene.match(/const VENUE_ASSETS:[\s\S]*?= \{([^}]+)\}/)?.[1].matchAll(/'([^']+)': '([^']+)'/g) || []]
assert.equal(assetMapping.length, 6, 'six generated venue asset mappings')
const assets = assetMapping.map(match => `${match[2]}.glb`).sort()
const assetDir = 'src/main/webapp/assets/twin-models'
assert.deepEqual(fs.readdirSync(assetDir).filter(name => name.endsWith('.glb')).sort(), assets)

const load = buffer => new Promise((resolve, reject) => new GLTFLoader().parse(
  buffer.buffer.slice(buffer.byteOffset, buffer.byteOffset + buffer.byteLength),
  '',
  resolve,
  reject,
))
const summarize = gltf => {
  let meshes = 0
  let vertices = 0
  let indices = 0
  let windowMeshes = 0
  gltf.scene.traverse(child => {
    if (!child.isMesh) return
    meshes++
    vertices += child.geometry.attributes.position?.count || 0
    indices += child.geometry.index?.count || child.geometry.attributes.position?.count || 0
    const materials = Array.isArray(child.material) ? child.material : [child.material]
    if (materials.some(material => material.isMeshStandardMaterial && material.emissive.getHex() !== 0 && material.emissiveIntensity > 0)) windowMeshes++
  })
  const size = new Box3().setFromObject(gltf.scene).getSize(new Vector3())
  return {meshes, vertices, indices, windowMeshes, size: [size.x, size.y, size.z]}
}
const close = (actual, expected, name) => actual.forEach((value, index) =>
  assert.ok(Math.abs(value - expected[index]) <= Math.max(1, Math.abs(expected[index])) * 1e-6, `${name} bounding box component ${index}`))
const checked = new Map()
for (const name of assets) {
  const loaded = await load(fs.readFileSync(path.join(assetDir, name)))
  const summary = summarize(loaded)
  assert.ok(summary.meshes > 0, `${name} loads through GLTFLoader`)
  if (name !== 'athletics-field.glb') assert.ok(summary.windowMeshes > 0, `${name} has emissive window materials`)
  checked.set(name, summary)
}

const generated = fs.mkdtempSync(path.join(os.tmpdir(), 'campus-glb-'))
try {
  const result = spawnSync(process.execPath, [path.resolve('lab/generate-campus-glb.mjs')], {cwd: generated, encoding: 'utf8'})
  assert.equal(result.status, 0, result.stderr || result.stdout)
  for (const name of assets) {
    const regenerated = summarize(await load(fs.readFileSync(path.join(generated, 'src/main/webapp/assets/twin-models', name))))
    const expected = checked.get(name)
    for (const field of ['meshes', 'vertices', 'indices', 'windowMeshes'])
      assert.equal(regenerated[field], expected[field], `${name} reproduces ${field}`)
    close(regenerated.size, expected.size, name)
  }
} finally {
  fs.rmSync(generated, {recursive: true, force: true})
}

const neutral = await load(fs.readFileSync('src/main/webapp/assets/campus-world-neutral.glb'))
const standardBytes = fs.readFileSync('src/main/webapp/assets/campus-world-v3.glb')
const standardJsonLength = standardBytes.readUInt32LE(12)
const standardJson = JSON.parse(standardBytes.toString('utf8', 20, 20 + standardJsonLength))
assert.deepEqual(
  standardJson.nodes.map(node => node.name).filter(name => /^VenuePick_[A-Za-z]+$/.test(name)).sort(),
  ['VenuePick_Arena', 'VenuePick_LectureHalls', 'VenuePick_LibraryMain', 'VenuePick_SouthTeaching', 'VenuePick_Track'].sort(),
  'standard world names only authored venues',
)
assert.ok(!standardJson.nodes.some(node => node.name === 'VenuePick_LibraryEast'), 'standard world has no invented east library anchor')
const neutralNodes = new Map()
neutral.scene.traverse(node => {
  if (node.name.startsWith('VenuePick_')) neutralNodes.set(node.name, node)
})
const pickMapping = Object.fromEntries(
  [...scene.match(/const WORLD_PICK_NODES:[\s\S]*?= \{([\s\S]*?)\n\}/)?.[1].matchAll(/\b(VenuePick_[A-Za-z]+)\s*:\s*'([^']+)'/g) || []]
    .map(match => [match[1], match[2]]),
)
assert.deepEqual([...neutralNodes.keys()].sort(), Object.keys(pickMapping).sort(),
  'neutral GLB anchors and UI pick mapping use the same names')

const neutralGeo = JSON.parse(fs.readFileSync('src/main/webapp/assets/campus-geo-neutral.json', 'utf8'))
const neutralPois = new Map(neutralGeo.pois.map(poi => [poi.anchor, poi.name]))
const roadAnchors = new Set(neutralGeo.roads.flatMap(road => road.slice(0, 2)))
const neutralCenter = [0, 1].map(axis => {
  const values = neutralGeo.boundary.map(point => point[axis])
  return (Math.min(...values) + Math.max(...values)) / 2
})
const expectedAnchors = {
  VenuePick_Arena: 1,
  VenuePick_Track: 2,
  VenuePick_LibraryMain: 3,
  VenuePick_LibraryEast: 4,
  VenuePick_LectureHalls: 5,
  VenuePick_SouthTeaching: 6,
}
for (const [name, node] of neutralNodes) {
  const anchor = expectedAnchors[name]
  const venue = pickMapping[name]
  assert.equal(neutralPois.get(anchor), venue, `${name} resolves to the same road-network venue name`)
  assert.ok(neutralGeo.points[String(anchor)] && roadAnchors.has(anchor), `${name} participates in the neutral road network`)
  const poi = neutralGeo.pois.find(value => value.name === venue)
  assert.ok(poi, `${name} route POI`)
  assert.deepEqual(node.position.toArray(), [poi.pos[0] - neutralCenter[0], 0, poi.pos[1] - neutralCenter[1]], `${name} route/model position`)
  const ray = new Raycaster(new Vector3(node.position.x, 100, node.position.z), new Vector3(0, -1, 0))
  const hit = ray.intersectObject(neutral.scene, true)[0]
  assert.ok(hit, `${name} ray hit`)
  let owner = hit.object
  while (owner && owner.name !== name) owner = owner.parent
  assert.equal(owner?.name, name, `${name} exact ray owner`)
  let emissive = false
  node.traverse(object => {
    if (!object.isMesh) return
    assert.ok(object.geometry.getAttribute('normal'), `${name} normals`)
    const uv = object.geometry.getAttribute('uv')
    assert.ok(uv && Array.from(uv.array).every(Number.isFinite), `${name} finite UVs`)
    const materials = Array.isArray(object.material) ? object.material : [object.material]
    emissive ||= materials.some(material => material.emissive?.getHex?.() !== 0 && material.emissiveIntensity > 0)
  })
  assert.ok(emissive, `${name} window/emissive detail`)
}
assert.equal(new Raycaster(new Vector3(0, 100, 0), new Vector3(0, -1, 0)).intersectObject(neutral.scene, true).length, 0,
  'neutral center has no unrelated venue hit')
const neutralBytes = fs.readFileSync('src/main/webapp/assets/campus-world-neutral.glb')
assert.equal(neutralBytes.toString('ascii', 0, 4), 'glTF', 'neutral GLB magic')
assert.equal(neutralBytes.readUInt32LE(4), 2, 'neutral GLB version')
assert.equal(neutralBytes.readUInt32LE(8), neutralBytes.length, 'neutral GLB declared length')
const neutralJsonLength = neutralBytes.readUInt32LE(12)
assert.equal(neutralBytes.toString('ascii', 16, 20), 'JSON', 'neutral GLB JSON chunk')
const neutralText = neutralBytes.toString('utf8', 20, 20 + neutralJsonLength)
const neutralJson = JSON.parse(neutralText)
assert.ok(!neutralJson.images && (neutralJson.buffers || []).every(buffer => !buffer.uri), 'neutral GLB external resources')
const neutralBinaryLength = neutralBytes.readUInt32LE(20 + neutralJsonLength)
assert.equal(neutralBytes.toString('ascii', 24 + neutralJsonLength, 28 + neutralJsonLength), 'BIN\0', 'neutral GLB binary chunk')
assert.equal(28 + neutralJsonLength + neutralBinaryLength, neutralBytes.length, 'neutral GLB bounded chunks')
for (const forbidden of ['tdw-', 'upc', '唐岛湾', '中国石油大学']) {
  assert.ok(!neutralText.toLowerCase().includes(forbidden.toLowerCase()), `neutral GLB contains ${forbidden}`)
}

console.log('PASS map-glb327 loaded generated assets, reproduced geometry, and verified strict neutral anchors, bounds and road-name picking')
