import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { gsap } from 'gsap'
import { displayCopy } from './campusProfile'
import type { Geo, XY } from './geo'
import type { VenueStat } from './venueStats'

export type { VenueStat } from './venueStats'
export type SceneOptions = { stats?: VenueStat[] }
export type SceneController = {
  focus: (name: string) => void
  setRoute: (path: XY[]) => void
  updateStats: (next: VenueStat[]) => void
  tourRoute: () => void
  dispose: () => void
}

const DAY_WINDOW_EMISSIVE = .16
const NIGHT_WINDOW_EMISSIVE = 1.15
const LABEL_ASPECT = 560 / 124
const LEGACY_FOG_DENSITY = 0.00028
const BLENDER_FOG_DENSITY = 0.00034
const BUSINESS_VENUES = new Set(['体育馆', '田径场', '图书馆总馆', '图书馆东馆', '讲堂群', '南教楼'])
const VENUE_ASSETS: Record<string, string> = { '体育馆': 'sports-hall', '田径场': 'athletics-field', '图书馆总馆': 'library-main', '图书馆东馆': 'library-east', '讲堂群': 'lecture-halls', '南教楼': 'south-teaching' }

const styleFor = (name: string) => name.includes('体育') ? { wall: 0x7893a2, roof: 0x365f74, accent: 0xf0b64a, kind: 'arena' } : name.includes('田径') ? { wall: 0x579772, roof: 0x438060, accent: 0xe06a4d, kind: 'field' } : name.includes('图书馆') ? { wall: 0xd9e5e7, roof: 0x6d899b, accent: 0x54b7c7, kind: 'library' } : name.includes('讲堂') ? { wall: 0xe1cfb8, roof: 0x91664e, accent: 0xe6a05c, kind: 'hall' } : { wall: 0xd4ded7, roof: 0x6c887c, accent: 0x65b89a, kind: 'teaching' }
const shape = (points: XY[]) => { const s = new T.Shape(); points.forEach(([x, z], i) => i ? s.lineTo(x, -z) : s.moveTo(x, -z)); s.closePath(); return s }
const center = (p: XY[]): XY => [p.reduce((a, v) => a + v[0], 0) / p.length, p.reduce((a, v) => a + v[1], 0) / p.length]
const bounds = (p: XY[]) => { const xs = p.map(v => v[0]), zs = p.map(v => v[1]); return { minX: Math.min(...xs), maxX: Math.max(...xs), minZ: Math.min(...zs), maxZ: Math.max(...zs) } }

function texture(color: string, line = '#ffffff', alpha = .12) {
  const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d')!
  x.fillStyle = color; x.fillRect(0, 0, 256, 256); x.strokeStyle = line; x.globalAlpha = alpha; x.lineWidth = 2
  for (let i = -256; i < 512; i += 24) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + 256, 256); x.stroke() }
  const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(2, 2); t.colorSpace = T.SRGBColorSpace; return t
}

function skyTexture(top: string, horizon: string, bottom: string) {
  const c = document.createElement('canvas'); c.width = 16; c.height = 256; const x = c.getContext('2d')!
  const g = x.createLinearGradient(0, 0, 0, 256)
  g.addColorStop(0, top); g.addColorStop(0.54, horizon); g.addColorStop(1, bottom)
  x.fillStyle = g; x.fillRect(0, 0, 16, 256)
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t
}

function labelTexture(name: string, stat?: VenueStat) {
  const c = document.createElement('canvas'); c.width = 560; c.height = 124; const x = c.getContext('2d')!
  x.fillStyle = 'rgba(10,27,47,.88)'; x.strokeStyle = 'rgba(152,216,224,.82)'; x.lineWidth = 4
  x.roundRect(8, 8, 544, 108, 22); x.fill(); x.stroke()
  x.fillStyle = '#fff'; x.textAlign = 'center'; x.font = 'bold 31px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(displayCopy(name), 280, 48)
  x.fillStyle = '#c4edf0'; x.font = '20px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(stat ? `${stat.events} 场 · 余 ${Math.max(0, stat.capacity - stat.booked)} 席` : '今日暂无场次', 280, 87)
  const map = new T.CanvasTexture(c); map.colorSpace = T.SRGBColorSpace; return map
}

const material = (color: number, options: T.MeshStandardMaterialParameters = {}) => new T.MeshStandardMaterial({ color, roughness: .68, metalness: .05, ...options })
function box(parent: T.Object3D, size: [number, number, number], pos: [number, number, number], m: T.Material) { const o = new T.Mesh(new T.BoxGeometry(...size), m); o.position.set(...pos); o.castShadow = true; o.receiveShadow = true; parent.add(o); return o }

function disposeObject(object: T.Object3D) {
  object.traverse(child => {
    if (child instanceof T.Mesh || child instanceof T.Line) {
      child.geometry.dispose()
      const m = child.material
      Array.isArray(m) ? m.forEach(x => x.dispose()) : m.dispose()
    } else if (child instanceof T.Sprite) {
      child.material.map?.dispose()
      child.material.dispose()
    }
  })
}

function facadeDetails(parent: T.Group, width: number, depth: number, height: number, style: ReturnType<typeof styleFor>, glass: T.MeshStandardMaterial) {
  const trim = material(style.accent, { roughness: .34, metalness: .3 })
  const sill = material(0xe4e9e7, { roughness: .58, metalness: .08 })
  const levels = Math.max(2, Math.min(6, Math.floor(height / 28)))
  for (let level = 1; level <= levels; level++) {
    const y = height * level / (levels + 1)
    box(parent, [width * .94, 1.8, 1.5], [0, y, -depth / 2 - 1.1], trim)
    box(parent, [width * .94, 1.8, 1.5], [0, y, depth / 2 + 1.1], trim)
  }
  const columns = Math.max(2, Math.min(7, Math.round(width / 24)))
  for (let i = 0; i < columns; i++) {
    const x = -width / 2 + width * (i + .5) / columns
    box(parent, [1.4, height * .72, 1.8], [x, height * .46, -depth / 2 - 1.35], sill)
    box(parent, [1.4, height * .72, 1.8], [x, height * .46, depth / 2 + 1.35], sill)
  }
  const sideBays = Math.max(2, Math.min(5, Math.round(depth / 22)))
  for (let i = 0; i < sideBays; i++) {
    const z = -depth / 2 + depth * (i + .5) / sideBays
    box(parent, [1.2, height * .42, Math.max(4, depth / sideBays * .44)], [-width / 2 - 1.1, height * .48, z], glass)
    box(parent, [1.2, height * .42, Math.max(4, depth / sideBays * .44)], [width / 2 + 1.1, height * .48, z], glass)
  }
  box(parent, [Math.min(width * .42, 48), 3, 7], [0, height * .28, -depth / 2 - 4], trim)
  box(parent, [Math.min(width * .42, 48), 1.2, 7], [0, height * .28 - 4, -depth / 2 - 4], glass)
  const roofRail = material(style.roof, { roughness: .38, metalness: .45 })
  box(parent, [width * 1.02, 2.2, 2.2], [0, height + 4.5, -depth / 2], roofRail)
  box(parent, [width * 1.02, 2.2, 2.2], [0, height + 4.5, depth / 2], roofRail)
  box(parent, [Math.min(width * .5, 58), 2, 2], [0, height + 6.8, 0], roofRail)
}

function ornamentalTrees(parent: T.Group, patches: XY[][], reduced: boolean) {
  const sample = patches.slice(0, 12)
  const total = sample.length * 4
  if (!total) return
  const trunkMat = material(0x6b4d39, { roughness: .9 })
  const leafMat = material(0x2f765b, { roughness: .92 })
  const stems = new T.InstancedMesh(new T.CylinderGeometry(2.2, 3.2, 16, 7), trunkMat, total)
  const crowns = new T.InstancedMesh(new T.IcosahedronGeometry(12.5, 1), leafMat, total)
  stems.castShadow = !reduced; stems.receiveShadow = true
  crowns.castShadow = !reduced; crowns.receiveShadow = true
  const dummy = new T.Object3D()
  let idx = 0
  sample.forEach((patch, patchIndex) => {
    const [cx, cz] = center(patch)
    for (let i = 0; i < 4; i++) {
      const tx = cx + (i * 29 + patchIndex * 11) % 74 - 37
      const tz = cz + (i * 41 + patchIndex * 7) % 68 - 34
      dummy.position.set(tx, 8, tz); dummy.scale.set(1, 1, 1); dummy.updateMatrix()
      stems.setMatrixAt(idx, dummy.matrix)
      const s = 1 + (i % 2) * .22
      dummy.position.set(tx, 22, tz); dummy.scale.set(s, s * 1.18, s); dummy.updateMatrix()
      crowns.setMatrixAt(idx, dummy.matrix)
      idx++
    }
  })
  stems.instanceMatrix.needsUpdate = true
  crowns.instanceMatrix.needsUpdate = true
  parent.add(stems, crowns)
}

export function draw(el: HTMLElement, g: Geo, route: XY[], focus: string, select: (name: string) => void, options: SceneOptions = {}): SceneController {
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || (navigator.hardwareConcurrency || 8) <= 2
  const renderer = new T.WebGLRenderer({ antialias: !reduced, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.shadowMap.enabled = !reduced
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 0.94
  el.append(renderer.domElement)

  const scene = new T.Scene()
  scene.background = new T.Color(0xc9d4d6)
  scene.fog = new T.FogExp2(0xc9d4d6, LEGACY_FOG_DENSITY)

  const pmrem = new T.PMREMGenerator(renderer)
  const envTarget = pmrem.fromScene(new RoomEnvironment(), 0.04)
  scene.environment = envTarget.texture
  scene.environmentIntensity = 0.34

  const camera = new T.PerspectiveCamera(42, 1, 2, 18000)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true; controls.dampingFactor = .085; controls.screenSpacePanning = false; controls.rotateSpeed = 0.68; controls.panSpeed = 0.9; controls.zoomSpeed = 0.95; controls.minDistance = 12; controls.maxDistance = 1450; controls.maxPolarAngle = 1.50

  const points = [...g.boundary, ...g.pois.map(p => p.pos)]
  const xs = points.map(p => p[0]), zs = points.map(p => p[1])
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cz = (Math.min(...zs) + Math.max(...zs)) / 2
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs))
  controls.target.set(cx, 30, cz)
  camera.position.set(cx + span * .52, span * .58, cz + span * .68)
  controls.update()

  type VenueOverlay = { sprite: T.Sprite; beam: T.Mesh; x: number; z: number; baseHeight: number }
  const overlays = new Map<string, VenueOverlay>()
  const overlayAnchor = new T.Vector3()
  const updateOverlaysScale = (now: number) => {
    const pulse = 1 + Math.sin(now / 520) * 0.08
    overlays.forEach(({ sprite, beam, x, z, baseHeight }) => {
      const spriteDist = camera.position.distanceTo(sprite.position)
      const spriteH = T.MathUtils.clamp(spriteDist * 0.042, 3.0, 30)
      sprite.scale.set(spriteH * LABEL_ASPECT, spriteH, 1)

      overlayAnchor.set(x, baseHeight * 0.5 + 2, z)
      const beamDist = camera.position.distanceTo(overlayAnchor)
      const radiusScale = T.MathUtils.clamp(beamDist / 480, 0.35, 1.3) * pulse
      const heightScale = T.MathUtils.clamp(beamDist / 460, 0.42, 1.1)
      const bh = baseHeight * heightScale
      beam.scale.set(radiusScale, bh, radiusScale)
      beam.position.set(x, bh / 2 + 2, z)
      const beamMat = beam.material as T.MeshBasicMaterial
      beamMat.opacity = T.MathUtils.clamp(0.10 + (beamDist / 900) * 0.14, 0.10, 0.24)
    })
  }
  const render = (now = performance.now()) => {
    controls.update()
    updateOverlaysScale(now)
    renderer.render(scene, camera)
  }

  const daySkyTex = skyTexture('#5c95c9', '#c9dfe6', '#dde6dc')
  const nightSkyTex = skyTexture('#061022', '#102542', '#0b182a')
  const skyMat = new T.MeshBasicMaterial({ map: daySkyTex, side: T.BackSide, depthWrite: false, fog: false })
  const skyDome = new T.Mesh(new T.SphereGeometry(Math.max(span * 2.2, 15500), 24, 16), skyMat)
  skyDome.position.set(cx, 0, cz)
  scene.add(skyDome)

  const hemi = new T.HemisphereLight(0xdceeff, 0x3d4f3f, 0.92); scene.add(hemi)
  const sun = new T.DirectionalLight(0xffe2b0, 2.05)
  sun.position.set(-span * .45, span * .85, span * .4)
  sun.castShadow = !reduced
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.camera.left = -span; sun.shadow.camera.right = span; sun.shadow.camera.top = span; sun.shadow.camera.bottom = -span
  scene.add(sun)

  const groundTex = texture('#8fae8d', '#eaf2de', .16)
  const roadTex = texture('#b9bec0', '#f7f5ec', .18)
  const roofTex = texture('#7f98a2', '#dce9ed', .16)
  const groundMat = material(0x98b79b, { map: groundTex, roughness: 1 })
  const roadMat = material(0xaeb6b8, { map: roadTex, roughness: .93 })
  const pathMat = material(0xd8d1bc, { roughness: .98 })
  const greenMat = material(0x73a678, { roughness: 1 })
  const coneMat = material(0x2d765b, { roughness: 1 })

  const root = new T.Group(); scene.add(root)
  const legacyWorld = new T.Group(); root.add(legacyWorld)
  const overlayLayer = new T.Group(); root.add(overlayLayer)
  const clickables: T.Object3D[] = []
  const register = (o: T.Object3D, venue?: string, target: T.Group = legacyWorld) => {
    if (venue) o.traverse(child => { child.userData.venue = venue; if ((child instanceof T.Mesh || child instanceof T.Sprite) && !clickables.includes(child)) clickables.push(child) })
    target.add(o); return o
  }
  const unregister = (o: T.Object3D) => {
    const doomed = new Set<T.Object3D>()
    o.traverse(child => doomed.add(child))
    for (let i = clickables.length - 1; i >= 0; i--) if (doomed.has(clickables[i])) clickables.splice(i, 1)
    legacyWorld.remove(o)
    overlayLayer.remove(o)
    root.remove(o)
    disposeObject(o)
  }
  const flat = (pts: XY[], m: T.Material, y: number) => {
    const o = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, y, 0), m)
    o.receiveShadow = true; return register(o)
  }

  let disposed = false
  const dracoLoader = new DRACOLoader().setDecoderPath('/assets/twin-codecs/draco/')
  const venueLoader = new GLTFLoader().setDRACOLoader(dracoLoader), loadedAssets: T.Object3D[] = []
  flat(g.boundary, groundMat, -2)

  // Merge green trees into one shared InstancedMesh to cut draw calls.
  const coneCount = g.green.length * 10
  const greenCones = coneCount ? new T.InstancedMesh(new T.ConeGeometry(8, 29, 7), coneMat, coneCount) : null
  let coneIdx = 0
  const treeDummy = new T.Object3D()
  for (const green of g.green) {
    flat(green, greenMat, -.4)
    const [x, z] = center(green)
    for (let i = 0; i < 10; i++) {
      treeDummy.position.set(x + ((i * 31) % 70) - 35, 13, z + ((i * 47) % 70) - 35)
      treeDummy.scale.setScalar(.58 + (i % 3) * .13)
      treeDummy.updateMatrix()
      greenCones?.setMatrixAt(coneIdx++, treeDummy.matrix)
    }
  }
  if (greenCones) { greenCones.instanceMatrix.needsUpdate = true; greenCones.castShadow = !reduced; register(greenCones) }
  ornamentalTrees(legacyWorld, g.green, reduced)

  const water = new T.Mesh(new T.PlaneGeometry(span * .48, span * .11, 24, 8), new T.MeshStandardMaterial({ color: 0x4d9fb3, roughness: .18, metalness: .4, transparent: true, opacity: .48 }))
  water.rotation.x = -Math.PI / 2; water.position.set(cx + span * .12, -1.1, Math.max(...zs) + span * .18); register(water)

  // Merge all road segments into 2 draw calls (main roads + footways).
  const roadGeos: T.BufferGeometry[] = [], pathGeos: T.BufferGeometry[] = []
  for (const [a, b, kind] of g.roads) {
    const p = g.points[a], q = g.points[b]
    if (!p || !q) continue
    const dx = q[0] - p[0], dz = q[1] - p[1], length = Math.hypot(dx, dz)
    if (length < .5) continue
    const angle = Math.atan2(dz, dx)
    const seg = new T.PlaneGeometry(length, kind === 'footway' ? 4.5 : 10)
      .rotateX(-Math.PI / 2).rotateY(-angle).translate((p[0] + q[0]) / 2, .1, (p[1] + q[1]) / 2)
    ;(kind === 'footway' ? pathGeos : roadGeos).push(seg)
  }
  if (roadGeos.length) {
    const merged = mergeGeometries(roadGeos, false); roadGeos.forEach(s => s.dispose())
    if (merged) { const m = new T.Mesh(merged, roadMat); m.receiveShadow = true; register(m) }
  }
  if (pathGeos.length) {
    const merged = mergeGeometries(pathGeos, false); pathGeos.forEach(s => s.dispose())
    if (merged) { const m = new T.Mesh(merged, pathMat); m.receiveShadow = true; register(m) }
  }

  if (g.track) {
    const outer = new T.Mesh(new T.ShapeGeometry(shape(g.track.outer)), material(0xc65545, { roughness: .85 }))
    outer.rotation.x = -Math.PI / 2; outer.position.y = .35; register(outer, '田径场')
    const inner = flat(g.track.inner, material(0x4c9a6c, { roughness: .9 }), .5)
    inner.userData.venue = '田径场'; clickables.push(inner)
  }

  const stats = new Map((options.stats || []).map(s => [s.venue, s]))
  let night = false
  const applyNight = (object: T.Object3D) => object.traverse(child => {
    const material = child instanceof T.Mesh ? child.material : null
    for (const m of Array.isArray(material) ? material : material ? [material] : [])
      if (m instanceof T.MeshStandardMaterial && typeof m.userData.dayEmissiveIntensity === 'number')
        m.emissiveIntensity = night ? Number(m.userData.nightEmissiveIntensity) : m.userData.dayEmissiveIntensity
  })

  const label = (name: string, stat?: VenueStat) => {
    const s = new T.Sprite(new T.SpriteMaterial({ map: labelTexture(name, stat), transparent: true, depthTest: false }))
    s.scale.set(20 * LABEL_ASPECT, 20, 1); s.renderOrder = 30; return s
  }

  let venueLabelIndex = 0
  for (const [venueId, pts, floors] of g.buildings) {
    const poi = g.pois.find(p => p.id === venueId), name = poi && BUSINESS_VENUES.has(poi.name) ? poi.name : undefined, b = bounds(pts), [x, z] = center(pts)
    // Only the six configured venues are business landmarks. Other footprints remain
    // as quiet context blocks and must never expose their source OSM ids as labels.
    const style = styleFor(name || ''), baseHeight = style.kind === 'field' ? 8 : style.kind === 'arena' ? 105 : style.kind === 'library' ? 125 : style.kind === 'hall' ? 92 : 48
    const height = Math.max(baseHeight, (floors || 3) * 18), group = new T.Group(), local = pts.map(([px, pz]) => [px - x, pz - z] as XY)
    const body = new T.Mesh(new T.ExtrudeGeometry(shape(local), { depth: height, bevelEnabled: true, bevelSegments: 5, bevelSize: 3, bevelThickness: 3 }).rotateX(-Math.PI / 2), material(style.wall, { roughness: .48, metalness: .12 })); body.castShadow = true; body.receiveShadow = true; group.add(body)
    const roof = new T.Mesh(new T.ExtrudeGeometry(shape(local), { depth: 4, bevelEnabled: true, bevelSegments: 2, bevelSize: 2, bevelThickness: 1 }).rotateX(-Math.PI / 2), material(style.roof, { map: roofTex, roughness: .42, metalness: .26 })); roof.position.y = height + 2; roof.castShadow = true; group.add(roof)
    const width = Math.max(24, b.maxX - b.minX), depth = Math.max(20, b.maxZ - b.minZ)
    if (name) {
      const glass = material(0x86c2ce, { emissive: style.accent, emissiveIntensity: DAY_WINDOW_EMISSIVE, metalness: .42, roughness: .2, transparent: true, opacity: .92 }); glass.userData.dayEmissiveIntensity = DAY_WINDOW_EMISSIVE; glass.userData.nightEmissiveIntensity = NIGHT_WINDOW_EMISSIVE
      const bays = Math.max(2, Math.min(8, Math.round(width / 20)))
      for (let i = 0; i < bays; i++) { const wx = b.minX + width * (i + .5) / bays; box(group, [Math.max(4, width / bays * .46), height * .48, 1.2], [wx - x, height * .47, -depth / 2], glass); box(group, [Math.max(4, width / bays * .46), height * .48, 1.2], [wx - x, height * .47, depth / 2], glass) }
      facadeDetails(group, width, depth, height, style, glass)
      if (style.kind === 'arena') { const dome = new T.Mesh(new T.SphereGeometry(Math.max(width, depth) * .45, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), material(style.roof, { roughness: .28, metalness: .38 })); dome.scale.y = .62; dome.position.set(0, height + 4, 0); dome.castShadow = true; group.add(dome) }
      if (style.kind === 'hall') for (let i = 0; i < 3; i++) box(group, [width * .86, 2, 2], [0, height * (.35 + i * .2), -depth / 2 - 1], material(style.accent, { roughness: .38, metalness: .2 }))
    }
    group.position.set(x, 0, z); register(group, name)
    if (name && VENUE_ASSETS[name]) venueLoader.load(`/assets/twin-models/${VENUE_ASSETS[name]}.glb`, gltf => {
      const asset = gltf.scene
      if (disposed || blenderWorld) { disposeObject(asset); return }
      const assetBox = new T.Box3().setFromObject(asset), assetSize = assetBox.getSize(new T.Vector3()), assetCenter = assetBox.getCenter(new T.Vector3())
      const horizScale = Math.min(width / Math.max(assetSize.x, 1), depth / Math.max(assetSize.z, 1))
      const vertScale = Math.min(height / Math.max(assetSize.y, 1), horizScale * 1.45)
      asset.scale.set(horizScale, vertScale, horizScale)
      asset.position.set(x - assetCenter.x * horizScale, -assetBox.min.y * vertScale, z - assetCenter.z * horizScale)
      asset.traverse(child => {
        child.userData.venue = name
        if (child instanceof T.Mesh) {
          child.castShadow = true; child.receiveShadow = true
          const material = child.material, materials = Array.isArray(material) ? material : [material]
          materials.forEach(m => { if (m instanceof T.MeshStandardMaterial && m.emissive.getHex() !== 0 && typeof m.userData.dayEmissiveIntensity !== 'number') { m.userData.dayEmissiveIntensity = m.emissiveIntensity; m.userData.nightEmissiveIntensity = Math.max(m.emissiveIntensity, NIGHT_WINDOW_EMISSIVE) } })
          clickables.push(child)
        }
      })
      applyNight(asset); register(asset, name); loadedAssets.push(asset); unregister(group); render()
    }, undefined, () => {})
    if (name) {
      const tag = label(name, stats.get(name))
      const offsets: XY[] = [[0, -24], [42, -18], [-42, -18], [48, 24], [-48, 24], [0, 36]]
      const [ox, oz] = offsets[venueLabelIndex++ % offsets.length]
      tag.position.set(x + ox, height + 58, z + oz); register(tag, name, overlayLayer)
      const ratio = stats.get(name)?.capacity ? Math.min(1, (stats.get(name)!.booked || 0) / stats.get(name)!.capacity) : 0
      const beam = new T.Mesh(new T.CylinderGeometry(2.4, 4.6, 1, 20, 1, true), new T.MeshBasicMaterial({ color: ratio > .85 ? 0xe05252 : ratio > .55 ? 0xe6b343 : 0x38b985, transparent: true, opacity: .18, side: T.DoubleSide }))
      const bh = 32 + ratio * 50
      beam.scale.set(1, bh, 1); beam.position.set(x, bh / 2 + 2, z); register(beam, name, overlayLayer)
      overlays.set(name, { sprite: tag, beam, x, z, baseHeight: bh })
    }
  }

  // High-craft 1:1 Blender campus world loader (replaces legacy procedural blocks when present)
  let blenderWorld: T.Object3D | null = null
  const bxs = g.boundary.map(p => p[0]), bzs = g.boundary.map(p => p[1])
  const bcx = (Math.min(...bxs) + Math.max(...bxs)) / 2, bcz = (Math.min(...bzs) + Math.max(...bzs)) / 2
  venueLoader.load('/assets/campus-world-v3.glb', gltf => {
    const world = gltf.scene
    if (disposed) { disposeObject(world); return }
    world.position.set(bcx, 0, bcz)
    const PALETTE: Record<string, { color: number; roughness: number; metalness?: number; side?: T.Side; emissive?: number; dayEmissive?: number; nightEmissive?: number }> = {
      Mat_Sandstone_Warm: { color: 0xc2b097, roughness: 0.78 },
      Mat_Terracotta_Brick: { color: 0x99422f, roughness: 0.82 },
      Mat_Cream_Plaster: { color: 0xd0c6b5, roughness: 0.74 },
      Mat_Granite_Plinth: { color: 0x5c6166, roughness: 0.68 },
      Mat_Slate_Roof: { color: 0x3b444f, roughness: 0.64 },
      Mat_Roof_Deck: { color: 0x585c61, roughness: 0.86 },
      Mat_Shell_Metal: { color: 0x2c648a, roughness: 0.28, metalness: 0.72 },
      Mat_Canopy_White: { color: 0xd8dcde, roughness: 0.36, metalness: 0.2 },
      Mat_Curtain_Glass: { color: 0x1b435c, roughness: 0.08, metalness: 0.52, emissive: 0xffd599, dayEmissive: 0.04, nightEmissive: 0.72 },
      Mat_Mullion_Dark: { color: 0x262b30, roughness: 0.4, metalness: 0.68 },
      Mat_Louver_Bronze: { color: 0x9e7b52, roughness: 0.36, metalness: 0.68 },
      Mat_Asphalt_Road: { color: 0x32373d, roughness: 0.86 },
      Mat_Granite_Plaza: { color: 0xb0a79a, roughness: 0.78 },
      Mat_Granite_Curb: { color: 0x969490, roughness: 0.76 },
      Mat_Paint_White: { color: 0xe2e4e0, roughness: 0.58 },
      Mat_Track_Red: { color: 0xb04839, roughness: 0.82 },
      Mat_Turf_Green: { color: 0x337039, roughness: 0.90 },
      Mat_Court_Blue: { color: 0x285e8c, roughness: 0.74 },
      Mat_Campus_Lawn: { color: 0x45733b, roughness: 0.94 },
      Mat_Coastal_Ground: { color: 0x586b4a, roughness: 0.96 },
      Mat_Sea_Water: { color: 0x164a70, roughness: 0.14, metalness: 0.26, side: T.DoubleSide },
      Mat_Mountain_Mist: { color: 0x415948, roughness: 0.96 },
      Mat_Tree_Trunk: { color: 0x523c2a, roughness: 0.92 },
      Mat_Foliage_Deep: { color: 0x264f2a, roughness: 0.88 },
      Mat_Foliage_Mid: { color: 0x376930, roughness: 0.86 },
      Mat_Foliage_Gold: { color: 0xb08a35, roughness: 0.86 },
      Mat_Sculpture_Crimson: { color: 0xb52b22, roughness: 0.24, metalness: 0.56 },
      Mat_Sculpture_Steel: { color: 0xc8cdd1, roughness: 0.20, metalness: 0.88 },
      Mat_Lamp_Pole: { color: 0x2e3338, roughness: 0.42, metalness: 0.72 },
      Mat_Lamp_Glow: { color: 0xffe8ba, roughness: 0.25, emissive: 0xffd27d, dayEmissive: 0.15, nightEmissive: 1.6 },
      Mat_Bench_Wood: { color: 0x7a4b2a, roughness: 0.78 },
    }
    const matCache = new Map<string, T.MeshStandardMaterial>()
    const replacedOld = new Set<T.Material>()
    world.traverse(child => {
      if (child instanceof T.Mesh) {
        const nm = (child.name || '').toLowerCase()
        const isGround = nm.includes('terrain') || nm.includes('road') || nm.includes('athletics')
        child.castShadow = !reduced && !isGround
        child.receiveShadow = !reduced
        const applyPal = (m: T.Material): T.Material => {
          const baseName = (m.name || '').split('.')[0]
          const spec = PALETTE[baseName]
          if (!spec) return m
          replacedOld.add(m)
          if (!matCache.has(baseName)) {
            const nextMat = new T.MeshStandardMaterial({
              name: baseName,
              color: spec.color,
              roughness: spec.roughness,
              metalness: spec.metalness ?? 0.04,
              side: spec.side ?? T.FrontSide,
              emissive: spec.emissive ?? 0x000000,
              emissiveIntensity: spec.dayEmissive ?? 0,
            })
            if (typeof spec.dayEmissive === 'number') {
              nextMat.userData.dayEmissiveIntensity = spec.dayEmissive
              nextMat.userData.nightEmissiveIntensity = spec.nightEmissive ?? spec.dayEmissive
            }
            matCache.set(baseName, nextMat)
          }
          return matCache.get(baseName)!
        }
        child.material = Array.isArray(child.material) ? child.material.map(applyPal) : applyPal(child.material)
      }
    })
    replacedOld.forEach(m => m.dispose())
    blenderWorld = world
    root.add(world)
    legacyWorld.visible = false
    scene.fog = new T.FogExp2(night ? 0x081425 : 0xbdd2e0, BLENDER_FOG_DENSITY)
    applyNight(world)
    // Lower floating venue tags slightly to sit cleanly above 1:1 metric Blender rooftops
    overlays.forEach(({ sprite }) => { sprite.position.y = Math.min(sprite.position.y, 56) })
    render()
  }, undefined, () => {
    // Graceful fallback: keep legacyWorld visible when campus-world-v3.glb is absent
  })

  const updateStats = (next: VenueStat[]) => {
    const map = new Map(next.map(s => [s.venue, s]))
    overlays.forEach((entry, name) => {
      const { sprite, beam } = entry
      const stat = map.get(name)
      const oldMap = sprite.material.map
      sprite.material.map = labelTexture(name, stat)
      sprite.material.needsUpdate = true
      oldMap?.dispose()
      const ratio = stat?.capacity ? Math.min(1, (stat.booked || 0) / stat.capacity) : 0
      entry.baseHeight = 32 + ratio * 50
      ;(beam.material as T.MeshBasicMaterial).color.setHex(ratio > .85 ? 0xe05252 : ratio > .55 ? 0xe6b343 : 0x38b985)
    })
    render()
  }

  // 3D glowing TubeGeometry route + animated walker beacon + optional fly-along camera tour.
  const routeLayer = new T.Group(); root.add(routeLayer)
  let routeObjects: T.Object3D[] = []
  let activeCurve: T.CatmullRomCurve3 | null = null
  let walkerMesh: T.Mesh | null = null
  let tourTween: gsap.core.Tween | null = null
  const stopTour = () => { tourTween?.kill(); tourTween = null }

  const setRoute = (path: XY[]) => {
    stopTour()
    routeObjects.forEach(o => { disposeObject(o); routeLayer.remove(o) })
    routeObjects = []; activeCurve = null; walkerMesh = null
    if (path.length < 2) { render(); return }
    const pts3 = path.map(([x, z]) => new T.Vector3(x, 7.5, z))
    const curve = new T.CatmullRomCurve3(pts3)
    activeCurve = curve
    const tube = new T.Mesh(
      new T.TubeGeometry(curve, Math.max(24, path.length * 4), 3.2, 8, false),
      material(0x38bdf8, { emissive: 0x2563eb, emissiveIntensity: .85, roughness: .25, metalness: .1 }),
    )
    routeLayer.add(tube); routeObjects.push(tube)
    const startPin = new T.Mesh(new T.SphereGeometry(7, 14, 10), material(0x22c55e, { emissive: 0x16a34a, emissiveIntensity: .6 }))
    startPin.position.copy(pts3[0]).setY(11)
    const endPin = new T.Mesh(new T.SphereGeometry(8.5, 14, 10), material(0xf97316, { emissive: 0xea580c, emissiveIntensity: .8 }))
    endPin.position.copy(pts3[pts3.length - 1]).setY(12)
    const walker = new T.Mesh(new T.SphereGeometry(6.5, 16, 12), material(0xfef08a, { emissive: 0xfacc15, emissiveIntensity: 1.2 }))
    walker.position.copy(pts3[0]).setY(13)
    walkerMesh = walker
    routeLayer.add(startPin, endPin, walker); routeObjects.push(startPin, endPin, walker)
    render()
  }
  setRoute(route)

  const tourRoute = () => {
    if (!activeCurve) return
    stopTour()
    const state = { t: 0 }
    tourTween = gsap.to(state, {
      t: 1, duration: 5.5, ease: 'power1.inOut',
      onUpdate: () => {
        if (!activeCurve || disposed) return
        const pos = activeCurve.getPointAt(state.t)
        const ahead = activeCurve.getPointAt(Math.min(1, state.t + 0.06))
        const dir = ahead.clone().sub(pos).normalize()
        camera.position.set(pos.x - dir.x * 130, 88, pos.z - dir.z * 130)
        controls.target.set(ahead.x, 14, ahead.z)
        controls.update()
      },
      onComplete: () => { tourTween = null },
    })
  }

  const focusVenue = (name: string) => {
    stopTour()
    const p = g.pois.find(v => v.name === name); if (!p) return
    gsap.killTweensOf(camera.position); gsap.killTweensOf(controls.target)
    gsap.to(controls.target, { duration: .7, x: p.pos[0], y: 20, z: p.pos[1] })
    gsap.to(camera.position, { duration: .7, x: p.pos[0] + 180, y: 170, z: p.pos[1] + 220, onUpdate: () => { controls.update() } })
  }
  if (focus) focusVenue(focus)

  // Free-angle camera presets + WASD/Arrow street walkthrough controls
  const poiPos = (name: string, fbX: number, fbZ: number): [number, number] => {
    const p = g.pois.find(v => v.name === name)
    return p ? [p.pos[0], p.pos[1]] : [bcx + fbX, bcz + fbZ]
  }
  const flyTo = (pos: [number, number, number], target: [number, number, number], dur = 0.9) => {
    stopTour()
    gsap.killTweensOf(camera.position); gsap.killTweensOf(controls.target)
    gsap.to(controls.target, { duration: dur, x: target[0], y: target[1], z: target[2], ease: 'power2.out' })
    gsap.to(camera.position, { duration: dur, x: pos[0], y: pos[1], z: pos[2], ease: 'power2.out', onUpdate: () => { controls.update() } })
  }
  const sg = poiPos('南门', 200, 450), nt = poiPos('南教楼', 150, 150)
  const lib = poiPos('图书馆总馆', -120, 20), trk = poiPos('田径场', -330, -120)
  const gym = poiPos('体育馆', -490, -50), lec = poiPos('讲堂群', 40, -290)
  const plaza: [number, number] = [sg[0] * 0.55 + nt[0] * 0.45, sg[1] * 0.55 + nt[1] * 0.45]

  const cameraPresets: Array<{ label: string; pos: [number, number, number]; target: [number, number, number] }> = [
    { label: '全景鸟瞰', pos: [bcx + 180, 185, bcz + 540], target: [bcx - 80, 10, bcz - 60] },
    { label: '南门步行', pos: [sg[0] + 6, 16, sg[1] + 52], target: [plaza[0], 6, plaza[1]] },
    { label: '图书馆广场', pos: [lib[0] + 78, 22, lib[1] + 96], target: [lib[0], 12, lib[1]] },
    { label: '体育馆跑道', pos: [trk[0] + 60, 24, trk[1] + 78], target: [gym[0], 10, gym[1]] },
    { label: '讲堂群大道', pos: [lec[0] - 110, 22, lec[1] + 105], target: [lec[0], 10, lec[1]] },
    { label: '滨海海景', pos: [bcx - 80, 165, bcz - 460], target: [bcx + 140, 0, bcz + 520] },
  ]

  if (getComputedStyle(el).position === 'static') el.style.position = 'relative'
  const camBar = document.createElement('div')
  camBar.setAttribute('data-campus-cam-bar', '1')
  camBar.title = '左键旋转 · 右键平移 · 滚轮缩放 · 双击飞往 · WASD 漫游'
  Object.assign(camBar.style, {
    position: 'absolute', left: '50%', bottom: '8px', transform: 'translateX(-50%)',
    display: 'flex', flexWrap: 'nowrap', alignItems: 'center', justifyContent: 'flex-start', gap: '4px',
    padding: '4px 7px', borderRadius: '999px', zIndex: '18',
    background: 'rgba(15, 23, 42, 0.72)', backdropFilter: 'blur(10px)',
    border: '1px solid rgba(255, 255, 255, 0.16)', boxShadow: '0 6px 18px rgba(0, 0, 0, 0.26)',
    maxWidth: 'calc(100% - 16px)', overflowX: 'auto', scrollbarWidth: 'none', pointerEvents: 'auto',
  })
  cameraPresets.forEach(preset => {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.textContent = preset.label
    Object.assign(btn.style, {
      border: 'none', borderRadius: '999px', padding: '3px 8px', fontSize: '11px', lineHeight: '1.35', fontWeight: '600',
      color: '#f1f5f9', background: 'rgba(255, 255, 255, 0.12)', cursor: 'pointer',
      whiteSpace: 'nowrap', flexShrink: '0', transition: 'background 0.15s ease',
    })
    btn.onmouseenter = () => { btn.style.background = 'rgba(56, 189, 248, 0.42)' }
    btn.onmouseleave = () => { btn.style.background = 'rgba(255, 255, 255, 0.12)' }
    btn.onclick = ev => { ev.stopPropagation(); flyTo(preset.pos, preset.target) }
    camBar.append(btn)
  })
  const hint = document.createElement('span')
  hint.textContent = '左旋 · 右移 · 滚轮 · 双击'
  Object.assign(hint.style, {
    fontSize: '10px', lineHeight: '1.3', color: '#cbd5e1', opacity: '0.82',
    padding: '0 4px', whiteSpace: 'nowrap', flexShrink: '0',
  })
  camBar.append(hint)
  el.append(camBar)
  const syncCamBarLayout = () => {
    hint.style.display = el.clientWidth >= 680 ? 'inline' : 'none'
  }
  syncCamBarLayout()

  const keys = new Set<string>()
  const onKeyDown = (e: KeyboardEvent) => {
    const tag = (e.target as HTMLElement | null)?.tagName
    if (tag === 'INPUT' || tag === 'TEXTAREA' || (e.target as HTMLElement | null)?.isContentEditable) return
    const k = e.key.toLowerCase()
    if (['w', 'a', 's', 'd', 'q', 'e', 'shift', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].includes(k)) keys.add(k)
  }
  const onKeyUp = (e: KeyboardEvent) => { keys.delete(e.key.toLowerCase()) }
  const onBlur = () => { keys.clear() }
  addEventListener('keydown', onKeyDown)
  addEventListener('keyup', onKeyUp)
  addEventListener('blur', onBlur)
  const walkFwd = new T.Vector3(), walkRight = new T.Vector3(), walkDelta = new T.Vector3()
  let lastFrameMs = performance.now()

  const cancelMotion = () => {
    stopTour()
    gsap.killTweensOf(camera.position)
    gsap.killTweensOf(controls.target)
  }
  const isObjectVisible = (obj: T.Object3D): boolean => {
    let cur: T.Object3D | null = obj
    while (cur) { if (!cur.visible) return false; cur = cur.parent }
    return true
  }

  const onNight = (e: Event) => {
    night = Boolean((e as CustomEvent).detail?.night)
    scene.background = new T.Color(night ? 0x081425 : 0xc9d4d6)
    scene.fog = new T.FogExp2(night ? 0x081425 : (blenderWorld ? 0xbdd2e0 : 0xc9d4d6), blenderWorld ? BLENDER_FOG_DENSITY : LEGACY_FOG_DENSITY)
    skyMat.map = night ? nightSkyTex : daySkyTex; skyMat.needsUpdate = true
    scene.environmentIntensity = night ? 0.14 : 0.34
    sun.intensity = night ? 0.28 : 2.05; hemi.intensity = night ? 0.42 : 0.92
    applyNight(root); render()
  }
  addEventListener('zx-map-night', onNight)

  const onWheelCancel = () => { cancelMotion() }
  renderer.domElement.addEventListener('wheel', onWheelCancel, { passive: true })
  renderer.domElement.ondblclick = e => {
    const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster()
    ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera)
    const targetList = blenderWorld ? [blenderWorld] : clickables.filter(isObjectVisible)
    const hit = ray.intersectObjects(targetList, true)[0]
    if (!hit) return
    const p = hit.point
    const offset = camera.position.clone().sub(controls.target)
    const dist = Math.min(Math.max(offset.length() * 0.65, 38), 260)
    offset.normalize().multiplyScalar(dist)
    flyTo([p.x + offset.x, Math.max(10, p.y + offset.y), p.z + offset.z], [p.x, Math.max(2, p.y), p.z], 0.75)
  }
  let down: [number, number] = [0, 0]
  renderer.domElement.onpointerdown = e => { cancelMotion(); down = [e.clientX, e.clientY] }
  renderer.domElement.onclick = e => {
    if (e.detail >= 2 || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return
    const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster()
    ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera)
    const hit = ray.intersectObjects(clickables, false).find(h => isObjectVisible(h.object))
    if (hit?.object.userData.venue) { select(hit.object.userData.venue); focusVenue(hit.object.userData.venue); return }
    if (blenderWorld) {
      const worldHit = ray.intersectObjects([blenderWorld], true)[0]
      const meshName = (worldHit?.object.name || '').toLowerCase()
      if (worldHit && !meshName.includes('terrain') && !meshName.includes('road')) {
        let nearest = '', bestDist = 105
        for (const poi of g.pois) {
          if (!BUSINESS_VENUES.has(poi.name)) continue
          const d = Math.hypot(poi.pos[0] - worldHit.point.x, poi.pos[1] - worldHit.point.z)
          if (d < bestDist) { bestDist = d; nearest = poi.name }
        }
        if (nearest) { select(nearest); focusVenue(nearest) }
      }
    }
  }

  let raf = 0, running = true, visible = true
  const animate = () => {
    if (!running) return
    if (document.hidden || !visible) { running = false; return }; raf = requestAnimationFrame(animate)
    const now = performance.now()
    const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameMs) / 1000))
    lastFrameMs = now
    if (keys.size > 0) {
      const speed = (keys.has('shift') ? 140 : 48) * dt
      camera.getWorldDirection(walkFwd); walkFwd.y = 0
      if (walkFwd.lengthSq() > 1e-6) walkFwd.normalize()
      walkRight.crossVectors(walkFwd, camera.up).normalize()
      walkDelta.set(0, 0, 0)
      if (keys.has('w') || keys.has('arrowup')) walkDelta.addScaledVector(walkFwd, speed)
      if (keys.has('s') || keys.has('arrowdown')) walkDelta.addScaledVector(walkFwd, -speed)
      if (keys.has('d') || keys.has('arrowright')) walkDelta.addScaledVector(walkRight, speed)
      if (keys.has('a') || keys.has('arrowleft')) walkDelta.addScaledVector(walkRight, -speed)
      if (keys.has('e')) walkDelta.y += speed * 0.6
      if (keys.has('q')) walkDelta.y -= speed * 0.6
      if (walkDelta.lengthSq() > 0) {
        stopTour()
        camera.position.add(walkDelta)
        controls.target.add(walkDelta)
        if (camera.position.y < 1.75) {
          const lift = 1.75 - camera.position.y
          camera.position.y = 1.75
          controls.target.y += lift
        }
      }
    }
    if (activeCurve && walkerMesh) {
      const pt = activeCurve.getPointAt(((now / 4500) % 1))
      walkerMesh.position.set(pt.x, 13 + Math.sin(now / 260) * 1.6, pt.z)
    }
    render(now)
  }
  const onVisibility = () => { if (document.hidden) { running = false; cancelAnimationFrame(raf) } else if (visible && !running) { running = true; animate() } }
  const onContextLost = (event: Event) => { event.preventDefault(); running = false; cancelAnimationFrame(raf); el.dispatchEvent(new CustomEvent('zx-map-context-lost')) }
  const onContextRestored = () => { el.dispatchEvent(new CustomEvent('zx-map-context-restored')); if (visible && !document.hidden) { running = true; animate() } }
  renderer.domElement.addEventListener('webglcontextlost', onContextLost, false)
  renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false)
  document.addEventListener('visibilitychange', onVisibility)
  const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible && !document.hidden && !running) { running = true; animate() } else if (!visible) { running = false; cancelAnimationFrame(raf) } })
  observer.observe(el)
  const ro = new ResizeObserver(() => { if (!el.clientWidth || !el.clientHeight) return; syncCamBarLayout(); camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix(); renderer.setSize(el.clientWidth, el.clientHeight); render() })
  ro.observe(el)
  animate()

  return {
    focus: focusVenue,
    setRoute,
    updateStats,
    tourRoute,
    dispose: () => {
      disposed = true; stopTour(); cancelAnimationFrame(raf); running = false
      removeEventListener('zx-map-night', onNight)
      removeEventListener('keydown', onKeyDown)
      removeEventListener('keyup', onKeyUp)
      removeEventListener('blur', onBlur)
      camBar.remove()
      document.removeEventListener('visibilitychange', onVisibility)
      renderer.domElement.removeEventListener('webglcontextlost', onContextLost)
      renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored)
      renderer.domElement.removeEventListener('wheel', onWheelCancel)
      observer.disconnect(); ro.disconnect(); controls.dispose()
      renderer.domElement.onpointerdown = null; renderer.domElement.onclick = null; renderer.domElement.ondblclick = null
      gsap.killTweensOf(controls.target); gsap.killTweensOf(camera.position)
      disposeObject(scene)
      ;[groundTex, roadTex, roofTex, daySkyTex, nightSkyTex].forEach(t => t.dispose())
      dracoLoader.dispose()
      envTarget.dispose(); pmrem.dispose()
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove()
    },
  }
}
