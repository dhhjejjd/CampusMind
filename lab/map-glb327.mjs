// Reproduce and load generated venue models with the installed Three.js version.
import assert from 'node:assert/strict'
import {spawnSync} from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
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
for (const name of assets) {
  const loaded = await load(fs.readFileSync(path.join(assetDir, name)))
  let meshes = 0
  let windows = 0
  loaded.scene.traverse(child => {
    if (!child.isMesh) return
    meshes++
    for (const material of Array.isArray(child.material) ? child.material : [child.material])
      if (material.isMeshStandardMaterial && material.emissive.getHex() !== 0 && material.emissiveIntensity > 0) windows++
  })
  assert.ok(meshes > 0, `${name} loads through GLTFLoader`)
  if (name !== 'athletics-field.glb') assert.ok(windows > 0, `${name} has emissive window materials`)
}

const generated = fs.mkdtempSync(path.join(os.tmpdir(), 'campus-glb-'))
try {
  const result = spawnSync(process.execPath, [path.resolve('lab/generate-campus-glb.mjs')], {cwd: generated, encoding: 'utf8'})
  assert.equal(result.status, 0, result.stderr || result.stdout)
  for (const name of assets) {
    assert.equal(
      fs.readFileSync(path.join(generated, 'src/main/webapp/assets/twin-models', name)).compare(fs.readFileSync(path.join(assetDir, name))),
      0,
      `${name} reproduces from the checked-in generator`,
    )
  }
} finally {
  fs.rmSync(generated, {recursive: true, force: true})
}

console.log('PASS map-glb327 loaded six generated assets and reproduced their bytes')
