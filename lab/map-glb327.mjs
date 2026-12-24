// Reproduce and load generated venue models with the installed Three.js version.
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import {Box3, Vector3} from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'

const scene = fs.readFileSync('ui/src/services/GeoScene.ts', 'utf8')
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

console.log('PASS map-glb327 loaded six generated assets and reproduced their geometry and materials')
