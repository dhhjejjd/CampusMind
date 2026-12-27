// Run from the repository root: node blender-project/generate_neutral_world.mjs
// Six original, synthetic venue designs in metres, Y up. No source map or camera
// coordinates enter this build. Roads and terrain belong to the map renderer.
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync } from 'node:fs'
import * as T from 'three'
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'

const target = new URL('../src/main/webapp/assets/campus-world-neutral.glb', import.meta.url)
const scene = new T.Scene()
const { sin, cos, PI } = Math
const tau = 2 * PI
function finish(name, color, roughness = .76, metalness = .04, emission = 0) {
  return new T.MeshStandardMaterial({
    name: 'Mat_' + name, color, roughness, metalness,
    emissive: emission ? 0xffd599 : 0, emissiveIntensity: emission,
  })
}

const stone = finish('Sandstone_Warm', 0xc2b097)
const brick = finish('Terracotta_Brick', 0x99422f)
const plaster = finish('Cream_Plaster', 0xd0c6b5)
const plinth = finish('Granite_Plinth', 0x5c6166)
const slate = finish('Slate_Roof', 0x3b444f)
const deck = finish('Roof_Deck', 0x585c61)
const seam = finish('Shell_Metal', 0x2c648a, .28, .72)
const canopy = finish('Canopy_White', 0xd8dcde, .36, .2)
const glass = finish('Curtain_Glass', 0x1b435c, .16, .52, .04)
const steel = finish('Mullion_Dark', 0x262b30, .4, .68)
const gold = finish('Louver_Bronze', 0x9e7b52, .36, .68)
const paint = finish('Paint_White', 0xe2e4e0)
const track = finish('Track_Red', 0xb04839)
const turf = finish('Turf_Green', 0x337039)
const light = finish('Lamp_Glow', 0xffe8ba, .25, .04, .15)
const plaza = finish('Granite_Plaza', 0xb0a79a)

// Only the small repeated elements use EXT_mesh_gpu_instancing. Merge
// site-specific solids by finish within each pick root, never across roots.
const batches = new Map()
const details = new Map()
const cube = new T.BoxGeometry()
const layout = new Map()

function venue(id, x, z, build) {
  const root = new T.Group()
  root.name = 'VenuePick_' + id
  root.position.set(x, 0, z)
  layout.set(root.name, [x, z])
  scene.add(root)
  build()
  for (const [material, geometries] of batches) {
    const mesh = new T.Mesh(mergeGeometries(geometries), material)
    mesh.name = id + '_' + material.name
    root.add(mesh)
  }
  for (const [material, matrices] of details) {
    const mesh = new T.InstancedMesh(cube, material, matrices.length)
    matrices.forEach((m, i) => mesh.setMatrixAt(i, m))
    mesh.name = id + '_trim_' + material.name
    root.add(mesh)
  }
  batches.clear()
  details.clear()
}

function solid(material, geometry) {
  if (!batches.has(material)) batches.set(material, [])
  batches.get(material).push(geometry)
}

// UVs are projected in object metres before positioning each building.
// A complete tile spans six metres. Opposite walls share course heights.
function panel(material, x, y, z, w, h, d, yaw = 0, tilt = 0) {
  const geometry = new T.BoxGeometry(w, h, d)
  const { position: p, normal: n, uv } = geometry.attributes
  for (let i = 0; i < p.count; ++i) {
    const u = n.getX(i) ? p.getZ(i) : p.getX(i)
    const v = n.getY(i) ? p.getZ(i) : y + p.getY(i)
    uv.setXY(i, u / 6, v / 6)
  }
  solid(material, geometry.rotateX(tilt).rotateY(yaw).translate(x, y, z))
}

function trim(material, x, y, z, w, h, d, yaw = 0, tilt = 0) {
  if (!details.has(material)) details.set(material, [])
  const matrix = new T.Matrix4().makeRotationFromEuler(new T.Euler(tilt, yaw, 0, 'YXZ'))
  details.get(material).push(matrix.scale(new T.Vector3(w, h, d)).setPosition(x, y, z))
}

// Indexed strips preserve continuous UVs around curved roofs and lane lines.
// Positive winding follows the front face seen from above / outside.
function ribbon(material, count, point, span, reverse = false) {
  const vertices = [], indices = [], tex = []
  let length = 0, previous
  for (let i = 0; i <= count; ++i) {
    const [a, b] = point(i / count)
    if (previous) length += Math.hypot(...a.map((v, k) => v - previous[k]))
    previous = a
    vertices.push(...a, ...b)
    tex.push(length / 6, 0, length / 6, span / 6)
    if (!i) continue
    const k = i * 2
    const faces = [k - 2, k - 1, k, k, k - 1, k + 1]
    indices.push(...(reverse ? faces.reverse() : faces))
  }
  const geometry = new T.BufferGeometry()
  geometry.setAttribute('position', new T.Float32BufferAttribute(vertices, 3))
  geometry.setAttribute('uv', new T.Float32BufferAttribute(tex, 2))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  solid(material, geometry)
}

function drum(material, cx, y, rx, rz, h) {
  ribbon(material, 72, t => {
    const x = cx + cos(t * tau) * rx, z = sin(t * tau) * rz
    return [[x, y, z], [x, y + h, z]]
  }, h)
}

function annulus(material, cx, y, rx, rz, width, reverse = false) {
  ribbon(material, 72, t => {
    const a = t * tau
    return [[cx + rx * cos(a), y, rz * sin(a)], [cx + (rx - width) * cos(a), y, (rz - width) * sin(a)]]
  }, width, reverse)
}

// A recessed vestibule with a cantilevered roof, pairs of sliding doors,
// bronze handles, canopy downlights, and six shallow entrance risers.
function entrance(cx, front, w) {
  for (let i = 0; i < 6; i++) {
    panel(plaza, cx, .08 + i * .16, front + 5.4 - i * .8, w + 4, .16, 10.8 - i * 1.6)
  }
  panel(glass, cx, 3.45, front + .85, w, 5, 2.2)
  for (let i = -3; i <= 3; i++) {
    const x = cx + i * w / 6
    trim(steel, x, 3.4, front + 2.08, .2, 5.2, .27)
    if (Math.abs(i) < 3) trim(gold, x + .38, 2.3, front + 2.22, .1, 1.25, .15)
    trim(light, x, 5.97, front + 5, .8, .12, .32)
  }
  for (const sign of [-1, 1]) trim(steel, cx + sign * w / 2, 3.5, front + 8, .52, 5.5, .52)
  panel(canopy, cx, 6.36, front + 4.4, w + 4, .7, 10.7)
  trim(gold, cx, 6.6, front + 9.82, w + 4.12, .29, .2)
}

// A continuous glass ribbon on each storey is inset between a sill, a
// projecting lintel and full-height piers. All four elevations are modelled.
function wing(cx, cz, w, d, floors, wall, fin, bottom = 0) {
  const rise = 4.5, h = floors * rise
  panel(wall, cx, bottom + h / 2, cz, w, h, d)
  for (let i = 0; i < floors; ++i) {
    const y = bottom + (i + .53) * rise
    for (const sign of [-1, 1]) {
      for (const side of [false, true]) {
        const length = side ? d : w
        const count = Math.round(length / 4)
        const yaw = side ? sign * PI / 2 : sign > 0 ? 0 : PI
        const strip = (m, offset, dy, out, width, height, depth) => {
          const dist = (side ? w : d) / 2 + out
          trim(m, cx + sin(yaw) * dist + cos(yaw) * offset, y + dy,
            cz + cos(yaw) * dist - sin(yaw) * offset, width, height, depth, yaw)
        }
        strip(glass, 0, 0, .06, length - 1.5, 2.95, .2)
        strip(steel, 0, .65, .25, length - 1.4, .1, .16)
        strip(canopy, 0, 1.63, .34, length + 1.55, .27, 1.2)
        strip(steel, 0, -1.5, .24, length, .17, .54)
        for (let j = 0; j <= count; j++) {
          const u = (j / count - .5) * (length - 1.4)
          strip(fin, u, 0, .56, j % 3 === 0 ? .54 : .24, 3.62, 1.2)
          if (j < count) strip(steel, u + .5 * (length - 1.4) / count, 0, .2, .12, 3, .18)
        }
      }
    }
  }
  const y = bottom + h
  panel(deck, cx, y + .33, cz, w + 1.8, .66, d + 1.8)
  for (const sign of [-1, 1]) {
    panel(slate, cx + sign * (w / 2 + .6), y + .99, cz, .53, .7, d + 1.8)
    panel(slate, cx, y + .99, cz + sign * (d / 2 + .6), w + 1.8, .7, .53)
  }
  return y + .66
}

function arena() {
  drum(plinth, 0, 0, 73, 48, 2.4)
  drum(glass, 0, 2.4, 72, 47, 16.6)
  for (const h of [2.4, 8, 13, 18.4]) {
    drum(canopy, 0, h, 73.2, 48.2, .6)
    annulus(canopy, 0, h + .6, 73.2, 48.2, 1.6)
  }
  for (let i = 0; i < 112; i++) {
    const angle = tau * i / 112
    const yaw = Math.atan2(47 * cos(angle), 72 * sin(angle))
    const heavy = i % 4 === 0
    trim(heavy ? canopy : gold, 72.5 * cos(angle), 10.7, 47.5 * sin(angle),
      heavy ? 1.15 : .31, 17.2, heavy ? 3.5 : 1.23, yaw)
  }
  // An elliptic shell with raised seams terminating in a glazed oculus.
  const shell = (a, e, lift = 0) => [77 * cos(e) * cos(a), 19 + 16 * sin(e) + lift, 52 * cos(e) * sin(a)]
  const rise = 1.29
  for (let i = 0; i < 14; i++) {
    ribbon(seam, 72, t => [shell(t * tau, rise * i / 14), shell(t * tau, rise * (i + 1) / 14)], 4)
  }
  for (let i = 0; i < 36; i++) {
    const a = i * tau / 36
    ribbon(canopy, 14, t => [shell(a - .005, t * rise, .22), shell(a + .005, t * rise, .22)], .6, true)
  }
  drum(canopy, 0, 18.52, 77, 52, .48)
  annulus(canopy, 0, 18.52, 77, 52, 6, true)
  drum(gold, 0, 34.25, 21.4, 14.5, 1.35)
  const cap = new T.CircleGeometry(1, 48).rotateX(-PI / 2).scale(21.4, 1, 14.5)
  solid(glass, cap.translate(0, 35.6, 0))
  for (let i = -5; i <= 5; i++) {
    trim(steel, 3.7 * i, 35.7, 0, .21, .25, 29 * Math.sqrt(1 - (3.7 * i / 21.4) ** 2))
  }
  entrance(0, 48, 33)
}

function athletics() {
  panel(turf, 0, .15, 0, 165, .3, 112)
  // Two straights and semicircular bends. The pitch markings and lane
  // boundaries are separate visible geometry, not a satellite image decal.
  function lane(material, radius, width, y) {
    for (const s of [-1, 1]) {
      panel(material, 0, y - .015, s * (radius - width / 2), 76, .03, width)
      ribbon(material, 32, t => {
        const a = (t - .5) * PI
        const pt = r => [s * (38 + cos(a) * r), y, s * sin(a) * r]
        return [pt(radius), pt(radius - width)]
      }, width)
    }
  }
  lane(track, 42, 10, .36)
  for (let i = 0; i <= 8; i++) lane(paint, 42 - i * 1.23, .135, .39)
  const mark = (x, z, w, d) => trim(paint, x, .33, z, w, .04, d)
  mark(0, 0, .2, 56)
  annulus(paint, 0, .35, 8, 8, .22)
  for (const s of [-1, 1]) {
    mark(s * 50, 0, .2, 56)
    mark(0, s * 28, 100, .2)
    for (const [depth, width] of [[15, 34], [5, 16]]) {
      mark(s * (50 - depth), 0, .2, width)
      for (const z of [-1, 1]) mark(s * (50 - depth / 2), z * width / 2, depth, .2)
    }
    for (const z of [-4, 4]) trim(paint, s * 50, 1.6, z, .22, 2.6, .22)
    trim(paint, s * 50, 2.9, 0, .22, .22, 8.2)
    for (let i = 0; i < 9; i++) {
      const z = s * (46 + i * 1.4)
      panel(plinth, 0, (i + 1) * .36, z, 94, (i + 1) * .72, 1.4)
      for (let j = -3; j <= 3; j++) {
        trim(j % 2 ? paint : seam, j * 13, (i + 1) * .72 + .19, z, 11.7, .38, .91)
      }
    }
    for (let j = -4; j <= 4; j++) {
      trim(steel, j * 11.2, 6.3, s * 58, .4, 12.6, .4)
      trim(steel, j * 11.2, 12.4, s * 52, .35, .65, 16, s > 0 ? 0 : PI, .11)
    }
    panel(canopy, 0, 13, s * 52, 96, .7, 17, 0, s * .11)
    for (const x of [-65, 65]) {
      trim(steel, x, 12, s * 44, .6, 24, .6)
      trim(steel, x, 24, s * 44, 7, 2.8, .65)
      for (let j = -2; j <= 2; j++) {
        trim(light, x + j * 1.3, 24, s * 43.5, .94, 2.15, .47)
      }
    }
  }
}

function library() {
  const plinthTop = wing(0, 0, 143, 82, 2, stone, plaster)
  const gallery = wing(0, -5, 124, 62, 4, plaster, gold, plinthTop)
  const roof = wing(0, -9, 88, 46, 2, stone, canopy, gallery)
  // Reading lantern, feathered brise-soleil and sunken entry portico.
  panel(glass, 0, roof + 2, -9, 52, 4, 22)
  for (let i = -7; i <= 7; i++) {
    trim(steel, i * 3.6, roof + 4.23, -9, .28, .46, 22.8)
  }
  for (const s of [-1, 1]) {
    for (let i = 0; i < 10; i++) {
      trim(gold, s * (27 + i * 3.35), 18.3, 27, .5, 17.8, 4.1, .28)
    }
    for (let i = 0; i < 4; i++) {
      panel(stone, s * (20 + i * 5.5), 8, 44, 2.9, 16, 4)
    }
  }
  panel(stone, 0, 16.3, 40, 80, 1.6, 18)
  panel(glass, 0, 12, 37.9, 40, 7, 9)
  for (let i = -5; i <= 5; i++) trim(steel, i * 3.3, 12, 42.6, .27, 7, .5)
  entrance(0, 42, 34)
}

function branch() {
  const roof = wing(26, -5, 91, 73, 4, brick, canopy)
  wing(37, -12, 57, 49, 1, plaster, steel, roof)
  // Circular reading room joined to the rectangular stacks by the east wall.
  const cx = -36
  drum(plinth, cx, 0, 39, 39, 1.5)
  drum(glass, cx, 1.5, 38, 38, 23.5)
  for (let j = 0; j < 5; j++) {
    drum(canopy, cx, 5.4 + j * 4.7, 39.5, 39.5, .6)
    annulus(canopy, cx, 6 + j * 4.7, 39.5, 39.5, 1.6)
  }
  for (let i = 0; i < 84; i++) {
    const a = tau * i / 84
    trim(i % 2 ? gold : plaster, cx + 39 * cos(a), 13.7, 39 * sin(a), .55, 24.4, 2.9, PI / 2 - a + .42)
  }
  drum(slate, cx, 25, 41, 41, 1.2)
  annulus(deck, cx, 26.2, 41, 41, 25)
  drum(gold, cx, 26.2, 16, 16, 1.3)
  solid(glass, new T.CircleGeometry(16, 48).rotateX(-PI / 2).translate(cx, 27.5, 0))
  entrance(19, 32, 23)
}

function halls() {
  const base = wing(0, 4, 148, 81, 2, brick, gold)
  for (const x of [-49, 0, 49]) {
    const y = base + (x === 0 ? 9 : 4)
    panel(stone, x, (base + y) / 2, 1, 47, y - base, 75)
    // Three barrel vaults, each with glazed gables and raised standing seams.
    const arch = t => [x - 23.5 * cos(PI * t), y + 10 * sin(PI * t)]
    ribbon(seam, 28, t => [[...arch(t), -37], [...arch(t), 39]], 76)
    for (const sign of [-1, 1]) {
      const cap = new T.CircleGeometry(1, 28, 0, PI).scale(23.5, 10, 1)
      solid(glass, cap.rotateY(sign === 1 ? 0 : PI).translate(x, y, 1 + sign * 38))
      for (let i = -6; i <= 6; i++) {
        const h = 10 * Math.sqrt(1 - (i / 7) ** 2)
        trim(steel, x + i * 23.5 / 7, y + h / 2, 1 + sign * 38.2, .24, h, .39)
      }
    }
    for (let j = -4; j <= 4; j++) {
      ribbon(canopy, 24, t => {
        const [u, v] = arch(t)
        return [[u, v + .18, .7 + j * 9.25], [u, v + .18, 1.3 + j * 9.25]]
      }, .6)
    }
  }
  entrance(0, 45, 29)
}

function teaching() {
  // Two teaching bars, a daylight atrium and open-sided galleries.
  for (const s of [-1, 1]) {
    const roof = wing(s * 47, 0, 56, 89, 6, brick, plaster)
    panel(plaster, s * 47, roof + 2.1, -22, 25, 4.2, 15)
    panel(slate, s * 47, roof + 4.5, -22, 26, .6, 16)
    for (let i = -3; i <= 3; i++) {
      for (let j = 0; j < 4; j++) {
        trim(glass, s * 47 + 6.2 * i, roof + 2, 4 + j * 9, 5.95, .25, 6.8, 0, .31)
        trim(steel, s * 47 + 6.2 * i, roof + 1, 2 + j * 9, .46, 2, .4)
      }
    }
  }
  panel(glass, 0, 13, -3, 39, 26, 48)
  for (let i = 0; i < 6; i++) {
    const y = i * 4.5 + 1
    panel(canopy, 0, y, 24, 39, .5, 9)
    for (let j = -5; j <= 5; j++) {
      trim(gold, j * 3.4, y + 1, 28, .22, 1.9, .35)
      trim(steel, j * 3.4, y + 2, 21, .2, 4.4, .4)
    }
    trim(steel, 0, y + 2, 28, 38, .15, .26)
  }
  panel(canopy, 0, 26.6, 1, 39, 1.2, 56)
  entrance(0, 27, 25)
}

venue('Arena', -240, -155, arena)
venue('Track', 0, -155, athletics)
venue('LibraryMain', 240, -155, library)
venue('LibraryEast', -240, 155, branch)
venue('LectureHalls', 0, 155, halls)
venue('SouthTeaching', 240, 155, teaching)

// GLTFExporter expects a browser FileReader, even for binary-only assets.
globalThis.FileReader = class {
  async readAsArrayBuffer(blob) {
    this.result = await blob.arrayBuffer()
    this.onloadend()
  }
}
const bytes = Buffer.from(await new GLTFExporter().parseAsync(scene, { binary: true }))
assert.ok(bytes.length < 1_900_000, 'oversize synthetic world')
const json = JSON.parse(bytes.toString('utf8', 20, 20 + bytes.readUInt32LE(12)))
assert.ok(!json.images && !json.buffers.some(b => b.uri))
assert.deepEqual(json.extensionsRequired, ['EXT_mesh_gpu_instancing'])

// Test the serialized asset, including the transforms GLTFLoader reconstructs.
const gltf = await new GLTFLoader().parseAsync(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), '')
const world = gltf.scene
world.updateMatrixWorld(true)
assert.equal(world.children.length, layout.size)
for (const [name, [x, z]] of layout) {
  const root = world.getObjectByName(name)
  assert.equal(root.parent, world)
  const bounds = new T.Box3().setFromObject(root)
  assert.ok(bounds.min.x >= x - 88 && bounds.max.x <= x + 88)
  assert.ok(bounds.min.z >= z - 64 && bounds.max.z <= z + 64)
  assert.ok(Math.abs(bounds.min.y) < .001)
  const ray = new T.Raycaster(new T.Vector3(x, 90, z), new T.Vector3(0, -1, 0))
  assert.equal(ray.intersectObject(world)[0]?.object.parent, root)
  assert.ok(root.children.some(m => m.material.emissiveIntensity > 0 && m.material.emissive.getHex() !== 0))
  assert.ok(root.children.every(m => m.geometry.getAttribute('uv') && m.geometry.getAttribute('normal')))
}
assert.equal(new T.Raycaster(new T.Vector3(0, 90, 0), new T.Vector3(0, -1, 0)).intersectObject(world).length, 0)
if (process.argv.includes('--check')) assert.ok(bytes.equals(readFileSync(target)), 'neutral world differs from generator')
else writeFileSync(target, bytes)
console.log('PASS neutral world:', bytes.length, 'bytes,', layout.size, 'venue roots,', json.meshes.length, 'mesh batches')
