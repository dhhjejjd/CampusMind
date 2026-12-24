/* Run with node ui/tests/assetGate334.cjs. Exercise delayed GLB callbacks after scene disposal. */
const assert = require('node:assert/strict')
const esbuild = require('esbuild')
const fs = require('node:fs')

const source = esbuild.buildSync({
  entryPoints: ['ui/src/services/assetGate.ts'],
  bundle: true,
  platform: 'node',
  format: 'cjs',
  write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', source.outputFiles[0].text)(loaded, loaded.exports)
const { createAssetGate, loadGatedAsset } = loaded.exports

const pending = []
const loader = { load(url, onLoad) { pending.push({ url, onLoad }) } }
const liveEvents = []
const liveGate = createAssetGate()
loadGatedAsset(loader, '/assets/live.glb', liveGate, asset => liveEvents.push(['mount', asset]), asset => liveEvents.push(['release', asset]))
assert.equal(pending[0].url, '/assets/live.glb')
pending[0].onLoad({ scene: 'live' })
assert.deepEqual(liveEvents, [['mount', { scene: 'live' }]])

const lateEvents = []
const lateGate = createAssetGate()
loadGatedAsset(loader, '/assets/late.glb', lateGate, asset => lateEvents.push(['mount', asset]), asset => lateEvents.push(['release', asset]))
lateGate.dispose()
lateGate.dispose()
assert.equal(lateGate.disposed, true)
pending[1].onLoad({ scene: 'late' })
assert.deepEqual(lateEvents, [['release', { scene: 'late' }]])
assert.equal(lateGate.accept('after-dispose', () => { throw new Error('must not mount') }, asset => lateEvents.push(['release', asset])), false)
assert.equal(lateEvents.length, 2)

const scene = fs.readFileSync('ui/src/services/GeoScene.ts', 'utf8')
assert.match(scene, /import \{ createAssetGate, loadGatedAsset \} from '\.\/assetGate'/)
assert.match(scene, /const venueLoader = new GLTFLoader\(\), assetGate = createAssetGate\(\)/)
assert.match(scene, /loadGatedAsset<GLTF>\(venueLoader,[\s\S]*?releaseObject\(gltf\.scene\)\)/)
assert.match(scene, /dispose: \(\) => \{ assetGate\.dispose\(\);[\s\S]*?renderer\.dispose\(\)/)
assert.equal(scene.includes('loadedAssets'), false)

console.log('PASS delayed GLB callbacks release assets and never mount into a disposed scene')
