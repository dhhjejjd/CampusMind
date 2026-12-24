import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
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
  const c = document.createElement('canvas'); c.width = 768; c.height = 176; const x = c.getContext('2d')!
  x.fillStyle = 'rgba(11,26,46,.92)'; x.strokeStyle = 'rgba(125,211,252,.9)'; x.lineWidth = 6
  x.roundRect(10, 10, 748, 156, 30); x.fill(); x.stroke()
  x.fillStyle = '#ffffff'; x.textAlign = 'center'; x.font = 'bold 48px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(displayCopy(name), 384, 74)
  x.fillStyle = '#bae6fd'; x.font = '600 30px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(stat ? `${stat.events} 场 · 余 ${Math.max(0, stat.capacity - stat.booked)} 席` : '今日暂无场次', 384, 130)
  const map = new T.CanvasTexture(c); map.colorSpace = T.SRGBColorSpace; map.generateMipmaps = false; map.minFilter = T.LinearFilter; map.magFilter = T.LinearFilter; return map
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
  const gl = renderer.getContext()
  const dbg = gl.getExtension('WEBGL_debug_renderer_info')
  const gpu = dbg ? String(gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || '') : ''
  const software = reduced || /swiftshader|llvmpipe|software|mesa offscreen/i.test(gpu)
  renderer.setPixelRatio(software ? 1 : Math.min(window.devicePixelRatio || 1, 2))
  renderer.shadowMap.enabled = !software
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.18
  el.append(renderer.domElement)

  const scene = new T.Scene()
  scene.background = new T.Color(0xdbe9f4)
  scene.fog = new T.FogExp2(0xdbe9f4, .00011)

  // Some CI/WebGL software contexts cannot compile the PMREM environment
  // shader. Keep the scene usable with lights and a plain background there.
  let pmrem: T.PMREMGenerator | undefined
  let envTarget: T.WebGLRenderTarget | undefined
  try {
    pmrem = software ? undefined : new T.PMREMGenerator(renderer)
    envTarget = pmrem ? pmrem.fromScene(new RoomEnvironment(), 0.04) : undefined
    if (envTarget) scene.environment = envTarget.texture
    scene.environmentIntensity = 0.55
  } catch {
    envTarget?.dispose(); envTarget = undefined
    pmrem?.dispose(); pmrem = undefined
  }

  const camera = new T.PerspectiveCamera(42, 1, 10, 6500)
  const controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true; controls.dampingFactor = .07; controls.minDistance = 120; controls.maxDistance = 3200; controls.maxPolarAngle = 1.42

  const points = [...g.boundary, ...g.pois.map(p => p.pos)]
  const xs = points.map(p => p[0]), zs = points.map(p => p[1])
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cz = (Math.min(...zs) + Math.max(...zs)) / 2
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs))
  controls.target.set(cx, 30, cz)
  camera.position.set(cx + span * .52, span * .58, cz + span * .68)
  controls.update()

  const daySkyTex = skyTexture('#5c95c9', '#c9dfe6', '#dde6dc')
  const nightSkyTex = skyTexture('#061022', '#102542', '#0b182a')
  const skyMat = new T.MeshBasicMaterial({ map: daySkyTex, side: T.BackSide, depthWrite: false, fog: false })
  const skyDome = new T.Mesh(new T.SphereGeometry(Math.max(span * 2.2, 3600), 24, 16), skyMat)
  skyDome.position.set(cx, 0, cz)
  scene.add(skyDome)

  const hemi = new T.HemisphereLight(0xe6f4ff, 0x3f554a, 1.85); scene.add(hemi)
  const sun = new T.DirectionalLight(0xffe7bd, 2.55)
  sun.position.set(-span * .45, span * .85, span * .4)
  sun.castShadow = !software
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
  const clickables: T.Object3D[] = []
  const beams: T.Mesh[] = []
  const register = (o: T.Object3D, venue?: string) => {
    if (venue) o.traverse(child => { child.userData.venue = venue; if ((child instanceof T.Mesh || child instanceof T.Sprite) && !clickables.includes(child)) clickables.push(child) })
    root.add(o); return o
  }
  const unregister = (o: T.Object3D) => {
    const doomed = new Set<T.Object3D>()
    o.traverse(child => doomed.add(child))
    for (let i = clickables.length - 1; i >= 0; i--) if (doomed.has(clickables[i])) clickables.splice(i, 1)
    root.remove(o)
    disposeObject(o)
  }
  const flat = (pts: XY[], m: T.Material, y: number) => {
    const o = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, y, 0), m)
    o.receiveShadow = true; return register(o)
  }

  let disposed = false
  const venueLoader = new GLTFLoader(), loadedAssets: T.Object3D[] = []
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
  if (greenCones) { greenCones.instanceMatrix.needsUpdate = true; greenCones.castShadow = !software; register(greenCones) }
  ornamentalTrees(root, g.green, software)

  const horizonBase = new T.Mesh(new T.CircleGeometry(span * 2.6, 48), material(0xc4d5cf, { roughness: 1, metalness: 0 }))
  horizonBase.rotation.x = -Math.PI / 2; horizonBase.position.set(cx, -3.6, cz); horizonBase.receiveShadow = true; register(horizonBase)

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
  const overlays = new Map<string, { sprite: T.Sprite; beam: T.Mesh; x: number; z: number }>()
  let night = false
  const applyNight = (object: T.Object3D) => object.traverse(child => {
    const material = child instanceof T.Mesh ? child.material : null
    for (const m of Array.isArray(material) ? material : material ? [material] : [])
      if (m instanceof T.MeshStandardMaterial && typeof m.userData.dayEmissiveIntensity === 'number')
        m.emissiveIntensity = night ? Number(m.userData.nightEmissiveIntensity) : m.userData.dayEmissiveIntensity
  })

  const label = (name: string, stat?: VenueStat) => {
    const s = new T.Sprite(new T.SpriteMaterial({ map: labelTexture(name, stat), transparent: true, depthTest: false }))
    s.scale.set(168, 38, 1); s.renderOrder = 30; return s
  }

  let venueLabelIndex = 0
  for (const [venueId, pts, floors] of g.buildings) {
    const poi = g.pois.find(p => p.id === venueId), name = poi && BUSINESS_VENUES.has(poi.name) ? poi.name : undefined, b = bounds(pts), [x, z] = center(pts)
    // Only the six configured venues are business landmarks. Other footprints remain
    // as quiet context blocks and must never expose their source OSM ids as labels.
    const style = styleFor(name || ''), baseHeight = style.kind === 'field' ? 8 : style.kind === 'arena' ? 105 : style.kind === 'library' ? 125 : style.kind === 'hall' ? 92 : 48
    const fw = Math.max(8, b.maxX - b.minX), fd = Math.max(8, b.maxZ - b.minZ)
    const height = name ? Math.max(baseHeight, (floors || 3) * 18) : Math.max(12, Math.min(Math.max(20, (floors || 3) * 14), Math.min(fw, fd) * 1.45, 46))
    const group = new T.Group(), local = pts.map(([px, pz]) => [px - x, pz - z] as XY)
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
      if (disposed) { disposeObject(asset); return }
      const assetBox = new T.Box3().setFromObject(asset), assetSize = assetBox.getSize(new T.Vector3()), assetCenter = assetBox.getCenter(new T.Vector3())
      let bestLen = 0, yaw = 0
      for (let i = 0; i < pts.length; i++) {
        const p1 = pts[i], p2 = pts[(i + 1) % pts.length]
        const elen = Math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if (elen > bestLen) { bestLen = elen; yaw = -Math.atan2(p2[1] - p1[1], p2[0] - p1[0]) }
      }
      const horizScale = Math.min(width / Math.max(assetSize.x, 1), depth / Math.max(assetSize.z, 1)) * 0.86
      const vertScale = Math.min(height / Math.max(assetSize.y, 1), horizScale * 1.35)
      asset.scale.set(horizScale, vertScale, horizScale)
      asset.rotation.y = Math.abs(Math.sin(yaw * 2)) > 0.25 ? yaw : 0
      const alignedBox = new T.Box3().setFromObject(asset), alignedCenter = alignedBox.getCenter(new T.Vector3())
      asset.position.set(x - alignedCenter.x, -alignedBox.min.y, z - alignedCenter.z)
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
      tag.position.set(x + ox, height + 58, z + oz); register(tag, name)
      const ratio = stats.get(name)?.capacity ? Math.min(1, (stats.get(name)!.booked || 0) / stats.get(name)!.capacity) : 0
      const beam = new T.Mesh(new T.CylinderGeometry(8, 15, 1, 20, 1, true), new T.MeshBasicMaterial({ color: ratio > .85 ? 0xe05252 : ratio > .55 ? 0xe6b343 : 0x38b985, transparent: true, opacity: .25, side: T.DoubleSide }))
      const bh = 48 + ratio * 95
      beam.scale.set(1, bh, 1); beam.position.set(x, bh / 2 + 2, z); register(beam, name); beams.push(beam)
      overlays.set(name, { sprite: tag, beam, x, z })
    }
  }

  const updateStats = (next: VenueStat[]) => {
    const map = new Map(next.map(s => [s.venue, s]))
    overlays.forEach(({ sprite, beam, x, z }, name) => {
      const stat = map.get(name)
      const oldMap = sprite.material.map
      sprite.material.map = labelTexture(name, stat)
      sprite.material.needsUpdate = true
      oldMap?.dispose()
      const ratio = stat?.capacity ? Math.min(1, (stat.booked || 0) / stat.capacity) : 0
      const bh = 48 + ratio * 95
      beam.scale.set(1, bh, 1); beam.position.set(x, bh / 2 + 2, z)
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
    gsap.to(controls.target, { duration: .7, x: p.pos[0], y: 20, z: p.pos[1] })
    gsap.to(camera.position, { duration: .7, x: p.pos[0] + 180, y: 170, z: p.pos[1] + 220, onUpdate: () => { controls.update() } })
  }
  if (focus) focusVenue(focus)

  const onNight = (e: Event) => {
    night = Boolean((e as CustomEvent).detail?.night)
    scene.background = new T.Color(night ? 0x081425 : 0xdbe9f4)
    scene.fog = new T.FogExp2(night ? 0x081425 : 0xdbe9f4, night ? .00022 : .00011)
    skyMat.map = night ? nightSkyTex : daySkyTex; skyMat.needsUpdate = true
    scene.environmentIntensity = night ? 0.18 : 0.55
    sun.intensity = night ? .3 : 2.25; hemi.intensity = night ? .5 : 1.55
    applyNight(root); render()
  }
  addEventListener('zx-map-night', onNight)

  let down: [number, number] = [0, 0]
  renderer.domElement.onpointerdown = e => { stopTour(); down = [e.clientX, e.clientY] }
  renderer.domElement.onclick = e => {
    if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return
    const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster()
    ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera)
    const hit = ray.intersectObjects(clickables, false)[0]
    if (hit?.object.userData.venue) { select(hit.object.userData.venue); focusVenue(hit.object.userData.venue) }
  }

  function render() { controls.update(); renderer.render(scene, camera) }
  let raf = 0, running = true, visible = true, lastFrame = 0
  const animate = () => {
    if (!running) return
    if (document.hidden || !visible) { running = false; return }; raf = requestAnimationFrame(animate)
    const now = performance.now()
    if (software && now - lastFrame < 140) return
    lastFrame = now
    const pulse = 1 + Math.sin(now / 520) * .08
    for (let i = 0; i < beams.length; i++) beams[i].scale.set(pulse, beams[i].scale.y, pulse)
    if (activeCurve && walkerMesh) {
      const pt = activeCurve.getPointAt(((now / 4500) % 1))
      walkerMesh.position.set(pt.x, 13 + Math.sin(now / 260) * 1.6, pt.z)
    }
    render()
  }
  const onVisibility = () => { if (document.hidden) { running = false; cancelAnimationFrame(raf) } else if (visible && !running) { running = true; animate() } }
  const onContextLost = (event: Event) => { event.preventDefault(); running = false; cancelAnimationFrame(raf); el.dispatchEvent(new CustomEvent('zx-map-context-lost')) }
  const onContextRestored = () => { el.dispatchEvent(new CustomEvent('zx-map-context-restored')); if (visible && !document.hidden) { running = true; animate() } }
  renderer.domElement.addEventListener('webglcontextlost', onContextLost, false)
  renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false)
  document.addEventListener('visibilitychange', onVisibility)
  const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible && !document.hidden && !running) { running = true; animate() } else if (!visible) { running = false; cancelAnimationFrame(raf) } })
  observer.observe(el)
  const ro = new ResizeObserver(() => { if (!el.clientWidth || !el.clientHeight) return; camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix(); renderer.setSize(el.clientWidth, el.clientHeight); render() })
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
      document.removeEventListener('visibilitychange', onVisibility)
      renderer.domElement.removeEventListener('webglcontextlost', onContextLost)
      renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored)
      observer.disconnect(); ro.disconnect(); controls.dispose()
      renderer.domElement.onpointerdown = null; renderer.domElement.onclick = null
      gsap.killTweensOf(controls.target); gsap.killTweensOf(camera.position)
      disposeObject(scene)
      ;[groundTex, roadTex, roofTex, daySkyTex, nightSkyTex].forEach(t => t.dispose())
      envTarget?.dispose(); pmrem?.dispose()
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove()
    },
  }
}
