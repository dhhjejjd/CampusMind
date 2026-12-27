import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { DRACOLoader } from 'three/examples/jsm/loaders/DRACOLoader.js'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { gsap } from 'gsap'
import type { Geo, XY } from './geo'
import type { VenueStat } from './venueStats'
import {
  LABEL_ASPECT,
  applyBlenderWorldPalette,
  applyBlenderPbrMaps,
  bounds,
  box,
  center,
  disposeObject,
  facadeDetails,
  labelTexture,
  material,
  ornamentalTrees,
  shape,
  skyTexture,
  styleFor,
  texture,
  tiledTexture,
} from './geoScenePrimitives'
import type { NeutralPbrMaps } from './geoScenePrimitives'
import { buildCameraPresets, createWasdWalkController, mountCameraPresetBar } from './geoSceneHud'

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
const LEGACY_FOG_DENSITY = 0.00028
const BLENDER_FOG_DENSITY = 0.00034
const BUSINESS_VENUES = new Set(['体育馆', '田径场', '图书馆总馆', '图书馆东馆', '讲堂群', '南教楼'])
const VENUE_ASSETS: Record<string, string> = { '体育馆': 'sports-hall', '田径场': 'athletics-field', '图书馆总馆': 'library-main', '图书馆东馆': 'library-east', '讲堂群': 'lecture-halls', '南教楼': 'south-teaching' }
// GLB objects intentionally use stable neutral identifiers.  Picking is based on
// the exact node name, never a distance guess against an unrelated POI.
const WORLD_PICK_NODES: Record<string, string> = {
  VenuePick_Arena: '体育馆', VenuePick_Track: '田径场', VenuePick_LibraryMain: '图书馆总馆',
  VenuePick_LibraryEast: '图书馆东馆', VenuePick_LectureHalls: '讲堂群', VenuePick_SouthTeaching: '南教楼',
}

export function draw(el: HTMLElement, g: Geo, route: XY[], focus: string, select: (name: string) => void, options: SceneOptions = {}): SceneController {
  const lowPower = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || (navigator.hardwareConcurrency || 8) <= 2
  const renderer = new T.WebGLRenderer({ antialias: !lowPower, powerPreference: 'high-performance' })
  // A software WebGL context can stall the live board for seconds per shadow pass.
  // Keep renderer information local and retain the same interactive scene.
  const gl = renderer.getContext()
  const info = gl.getExtension('WEBGL_debug_renderer_info')
  const reduced = lowPower || !!(info && /swiftshader|llvmpipe|softpipe|software rasterizer/i.test(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)))
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, reduced ? 1 : 2))
  renderer.shadowMap.enabled = !reduced
  renderer.shadowMap.type = T.PCFSoftShadowMap
  renderer.outputColorSpace = T.SRGBColorSpace
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 0.94
  el.append(renderer.domElement)

  const scene = new T.Scene()
  scene.background = new T.Color(0xc9d4d6)
  scene.fog = new T.FogExp2(0xc9d4d6, LEGACY_FOG_DENSITY)

  const pmrem = reduced ? null : new T.PMREMGenerator(renderer)
  const room = pmrem ? new RoomEnvironment() : null
  const envTarget = room && pmrem ? pmrem.fromScene(room, 0.04) : null
  room?.dispose()
  scene.environment = envTarget?.texture ?? null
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
    const pulse = reduced ? 1 : 1 + Math.sin(now / 520) * 0.08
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
      ;(beam.material as T.MeshBasicMaterial).opacity = T.MathUtils.clamp(0.10 + (beamDist / 900) * 0.14, 0.10, 0.24)
    })
  }
  // Model callbacks, resizing and a board refresh can all run in one turn.
  // Coalesce them into the next visible frame instead of blocking Vue's updates.
  let dirty = true
  const invalidate = () => { dirty = true }
  controls.addEventListener('change', invalidate)

  const daySkyTex = skyTexture('#5c95c9', '#c9dfe6', '#dde6dc')
  const nightSkyTex = skyTexture('#061022', '#102542', '#0b182a')
  const skyMat = new T.MeshBasicMaterial({ map: daySkyTex, side: T.BackSide, depthWrite: false, fog: false })
  const skyDome = new T.Mesh(new T.SphereGeometry(Math.max(span * 2.2, 15500), 24, 16), skyMat)
  skyDome.position.set(cx, 0, cz); scene.add(skyDome)

  const hemi = new T.HemisphereLight(0xdceeff, 0x3d4f3f, 0.92); scene.add(hemi)
  const sun = new T.DirectionalLight(0xffe2b0, 2.05)
  sun.position.set(-span * .45, span * .85, span * .4); sun.castShadow = !reduced
  sun.shadow.mapSize.set(2048, 2048)
  sun.shadow.camera.left = -span; sun.shadow.camera.right = span; sun.shadow.camera.top = span; sun.shadow.camera.bottom = -span
  scene.add(sun)

  const groundTex = tiledTexture('/assets/pbr/landscape-neutral.webp', ['#8fae8d', '#eaf2de', .16])
  const roadTex = tiledTexture('/assets/pbr/road-neutral.webp', ['#b9bec0', '#f7f5ec', .18])
  const roofTex = tiledTexture('/assets/pbr/roof-neutral.webp', ['#7f98a2', '#dce9ed', .16])
  const pavingTex = tiledTexture('/assets/pbr/paving-neutral.webp', ['#d8d1bc', '#f4ede0', .12])
  const facadeTex = tiledTexture('/assets/pbr/facade-neutral.webp', ['#d7e2df', '#ffffff', .1])
  const pbrMaps: NeutralPbrMaps = { facade: facadeTex, roof: roofTex, paving: pavingTex, landscape: groundTex, road: roadTex }
  const groundMat = material(0x98b79b, { map: groundTex, roughness: 1 })
  const roadMat = material(0xaeb6b8, { map: roadTex, roughness: .93 })
  const pathMat = material(0xd8d1bc, { map: pavingTex, roughness: .98 })
  const greenMat = material(0x73a678, { map: groundTex, roughness: 1 })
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
    legacyWorld.remove(o); overlayLayer.remove(o); root.remove(o); disposeObject(o)
  }
  const flat = (pts: XY[], m: T.Material, y: number) => {
    const o = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, y, 0), m)
    o.receiveShadow = true; return register(o)
  }

  let disposed = false
  const dracoLoader = new DRACOLoader().setDecoderPath('/assets/twin-codecs/draco/')
  const venueLoader = new GLTFLoader().setDRACOLoader(dracoLoader)
  const venueAssetState = new Map<string, 'loading' | 'loaded' | 'failed'>()
  const loadedAssets: T.Object3D[] = []
  flat(g.boundary, groundMat, -2)

  const coneCount = g.green.length * 10
  const greenCones = coneCount ? new T.InstancedMesh(new T.ConeGeometry(8, 29, 7), coneMat, coneCount) : null
  let coneIdx = 0
  const treeDummy = new T.Object3D()
  for (const green of g.green) {
    flat(green, greenMat, -.4)
    const [x, z] = center(green)
    for (let i = 0; i < 10; i++) {
      treeDummy.position.set(x + ((i * 31) % 70) - 35, 13, z + ((i * 47) % 70) - 35)
      treeDummy.scale.setScalar(.58 + (i % 3) * .13); treeDummy.updateMatrix()
      greenCones?.setMatrixAt(coneIdx++, treeDummy.matrix)
    }
  }
  if (greenCones) { greenCones.instanceMatrix.needsUpdate = true; greenCones.castShadow = !reduced; register(greenCones) }
  ornamentalTrees(legacyWorld, g.green, reduced)

  const water = new T.Mesh(new T.PlaneGeometry(span * .48, span * .11, 24, 8), new T.MeshStandardMaterial({ color: 0x4d9fb3, roughness: .18, metalness: .4, transparent: true, opacity: .48 }))
  water.rotation.x = -Math.PI / 2; water.position.set(cx + span * .12, -1.1, Math.max(...zs) + span * .18); register(water)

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

  let blenderWorld: T.Object3D | null = null
  let venueLabelIndex = 0
  const venueFallbackMeta = new Map<string, { x: number; z: number; width: number; depth: number; height: number; group: T.Group }>()
  for (const [venueId, pts, floors] of g.buildings) {
    const poi = g.pois.find(p => p.id === venueId), name = poi && BUSINESS_VENUES.has(poi.name) ? poi.name : undefined, b = bounds(pts), [x, z] = center(pts)
    const style = styleFor(name || ''), baseHeight = style.kind === 'field' ? 8 : style.kind === 'arena' ? 105 : style.kind === 'library' ? 125 : style.kind === 'hall' ? 92 : 48
    const height = Math.max(baseHeight, (floors || 3) * 18), group = new T.Group(), local = pts.map(([px, pz]) => [px - x, pz - z] as XY)
    const body = new T.Mesh(new T.ExtrudeGeometry(shape(local), { depth: height, bevelEnabled: true, bevelSegments: 5, bevelSize: 3, bevelThickness: 3 }).rotateX(-Math.PI / 2), material(style.wall, { map: facadeTex, roughness: .48, metalness: .12 })); body.castShadow = true; body.receiveShadow = true; group.add(body)
    const roof = new T.Mesh(new T.ExtrudeGeometry(shape(local), { depth: 4, bevelEnabled: true, bevelSegments: 2, bevelSize: 2, bevelThickness: 1 }).rotateX(-Math.PI / 2), material(style.roof, { map: roofTex, roughness: .42, metalness: .26 })); roof.position.y = height + 2; roof.castShadow = true; group.add(roof)
    const width = Math.max(24, b.maxX - b.minX), depth = Math.max(20, b.maxZ - b.minZ)
    if (name) venueFallbackMeta.set(name, { x, z, width, depth, height, group })
    if (name) {
      const glass = material(0x86c2ce, { emissive: style.accent, emissiveIntensity: DAY_WINDOW_EMISSIVE, metalness: .42, roughness: .2, transparent: true, opacity: .92 }); glass.userData.dayEmissiveIntensity = DAY_WINDOW_EMISSIVE; glass.userData.nightEmissiveIntensity = NIGHT_WINDOW_EMISSIVE
      const bays = Math.max(2, Math.min(8, Math.round(width / 20)))
      for (let i = 0; i < bays; i++) { const wx = b.minX + width * (i + .5) / bays; box(group, [Math.max(4, width / bays * .46), height * .48, 1.2], [wx - x, height * .47, -depth / 2], glass); box(group, [Math.max(4, width / bays * .46), height * .48, 1.2], [wx - x, height * .47, depth / 2], glass) }
      facadeDetails(group, width, depth, height, style, glass)
      if (style.kind === 'arena') { const dome = new T.Mesh(new T.SphereGeometry(Math.max(width, depth) * .45, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), material(style.roof, { roughness: .28, metalness: .38 })); dome.scale.y = .62; dome.position.set(0, height + 4, 0); dome.castShadow = true; group.add(dome) }
      if (style.kind === 'hall') for (let i = 0; i < 3; i++) box(group, [width * .86, 2, 2], [0, height * (.35 + i * .2), -depth / 2 - 1], material(style.accent, { roughness: .38, metalness: .2 }))
    }
    group.position.set(x, 0, z); register(group, name)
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

  // Keep a deterministic, transparent hit surface for each venue.  It is also
  // the offline fallback when an older GLB has no named pick nodes.  The hit
  // surface carries the same exact node identifier used by the authored GLB,
  // so a click can never be reassigned to the nearest unrelated POI.
  const pickLayer = new T.Group(); pickLayer.name = 'ExactVenuePickLayer'; root.add(pickLayer)
  const pickMaterial = new T.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false, side: T.DoubleSide })
  const pickNodeForVenue = Object.fromEntries(Object.entries(WORLD_PICK_NODES).map(([node, venue]) => [venue, node])) as Record<string, string>
  for (const [venueId, pts] of g.buildings) {
    const poi = g.pois.find(p => p.id === venueId)
    if (!poi || !BUSINESS_VENUES.has(poi.name) || !pickNodeForVenue[poi.name]) continue
    const mesh = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, .18, 0), pickMaterial)
    mesh.name = pickNodeForVenue[poi.name]; mesh.userData.venue = poi.name; mesh.visible = true
    pickLayer.add(mesh); clickables.push(mesh)
  }

  const bxs = g.boundary.map(p => p[0]), bzs = g.boundary.map(p => p[1])
  const bcx = (Math.min(...bxs) + Math.max(...bxs)) / 2, bcz = (Math.min(...bzs) + Math.max(...bzs)) / 2
  const loadWorld = (url: string, retryLegacy = true) => venueLoader.load(url, gltf => {
    const world = gltf.scene
    if (disposed) { disposeObject(world); return }
    world.position.set(bcx, 0, bcz)
    world.traverse(child => {
      const venue = WORLD_PICK_NODES[child.name]
      if (!venue) return
      child.userData.venue = venue
      if (child instanceof T.Mesh && !clickables.includes(child)) clickables.push(child)
    })
    applyBlenderWorldPalette(world, reduced, pbrMaps)
    applyBlenderPbrMaps(world, pbrMaps)
    blenderWorld = world; root.add(world); legacyWorld.visible = false
    scene.fog = new T.FogExp2(night ? 0x081425 : 0xbdd2e0, BLENDER_FOG_DENSITY)
    applyNight(world)
    overlays.forEach(({ sprite }) => { sprite.position.y = Math.min(sprite.position.y, 56) })
    invalidate()
  }, undefined, () => {
    if (retryLegacy && !disposed) loadWorld('/assets/campus-world-v3.glb', false)
  })
  // The neutral asset is the blind-review contract.  V3 remains a compatibility
  // fallback for existing local caches that predate the neutral export.
  loadWorld('/assets/campus-world-neutral.glb')

  const updateStats = (next: VenueStat[]) => {
    const map = new Map(next.map(s => [s.venue, s]))
    overlays.forEach((entry, name) => {
      const { sprite, beam } = entry, stat = map.get(name), oldMap = sprite.material.map
      const previous = stats.get(name)
      if (previous?.booked === stat?.booked && previous?.capacity === stat?.capacity && previous?.events === stat?.events) return
      if (stat) stats.set(name, stat)
      else stats.delete(name)
      sprite.material.map = labelTexture(name, stat); sprite.material.needsUpdate = true; oldMap?.dispose()
      const ratio = stat?.capacity ? Math.min(1, (stat.booked || 0) / stat.capacity) : 0
      entry.baseHeight = 32 + ratio * 50
      ;(beam.material as T.MeshBasicMaterial).color.setHex(ratio > .85 ? 0xe05252 : ratio > .55 ? 0xe6b343 : 0x38b985)
      invalidate()
    })
  }

  // Venue detail meshes are a fallback only.  Loading them on demand keeps the
  // first frame light and avoids six parallel GLB downloads when the authored
  // campus world is available.
  const ensureVenueAsset = (name: string) => {
    if (blenderWorld || !VENUE_ASSETS[name] || venueAssetState.has(name)) return
    const meta = venueFallbackMeta.get(name)
    if (!meta) return
    venueAssetState.set(name, 'loading')
    venueLoader.load(`/assets/twin-models/${VENUE_ASSETS[name]}.glb`, gltf => {
      const asset = gltf.scene
      if (disposed || blenderWorld) { disposeObject(asset); venueAssetState.set(name, 'failed'); return }
      const assetBox = new T.Box3().setFromObject(asset)
      const assetSize = assetBox.getSize(new T.Vector3()), assetCenter = assetBox.getCenter(new T.Vector3())
      const horizontal = Math.min(meta.width / Math.max(assetSize.x, 1), meta.depth / Math.max(assetSize.z, 1))
      const vertical = Math.min(meta.height / Math.max(assetSize.y, 1), horizontal * 1.45)
      asset.scale.set(horizontal, vertical, horizontal)
      asset.position.set(meta.x - assetCenter.x * horizontal, -assetBox.min.y * vertical, meta.z - assetCenter.z * horizontal)
      asset.traverse(child => {
        child.userData.venue = name
        if (child instanceof T.Mesh) {
          child.castShadow = !reduced; child.receiveShadow = true
          const materials = Array.isArray(child.material) ? child.material : [child.material]
          materials.forEach(m => {
            if (m instanceof T.MeshStandardMaterial && m.emissive.getHex() !== 0 && typeof m.userData.dayEmissiveIntensity !== 'number') {
              m.userData.dayEmissiveIntensity = m.emissiveIntensity
              m.userData.nightEmissiveIntensity = Math.max(m.emissiveIntensity, NIGHT_WINDOW_EMISSIVE)
            }
          })
        }
      })
      applyNight(asset); register(asset, name); meta.group.visible = false
      venueAssetState.set(name, 'loaded'); invalidate()
    }, undefined, () => venueAssetState.set(name, 'failed'))
  }

  const routeLayer = new T.Group(); root.add(routeLayer)
  let routeObjects: T.Object3D[] = [], activeCurve: T.CatmullRomCurve3 | null = null, walkerMesh: T.Mesh | null = null, tourTween: gsap.core.Tween | null = null
  const stopTour = () => { tourTween?.kill(); tourTween = null }

  const setRoute = (path: XY[]) => {
    stopTour()
    routeObjects.forEach(o => { disposeObject(o); routeLayer.remove(o) })
    routeObjects = []; activeCurve = null; walkerMesh = null
    invalidate()
    if (path.length < 2) return
    const pts3 = path.map(([x, z]) => new T.Vector3(x, 7.5, z))
    const curve = new T.CatmullRomCurve3(pts3); activeCurve = curve
    const tube = new T.Mesh(new T.TubeGeometry(curve, Math.max(24, path.length * 4), 3.2, 8, false), material(0x38bdf8, { emissive: 0x2563eb, emissiveIntensity: .85, roughness: .25, metalness: .1 }))
    const startPin = new T.Mesh(new T.SphereGeometry(7, 14, 10), material(0x22c55e, { emissive: 0x16a34a, emissiveIntensity: .6 }))
    startPin.position.copy(pts3[0]).setY(11)
    const endPin = new T.Mesh(new T.SphereGeometry(8.5, 14, 10), material(0xf97316, { emissive: 0xea580c, emissiveIntensity: .8 }))
    endPin.position.copy(pts3[pts3.length - 1]).setY(12)
    const walker = new T.Mesh(new T.SphereGeometry(6.5, 16, 12), material(0xfef08a, { emissive: 0xfacc15, emissiveIntensity: 1.2 }))
    walker.position.copy(pts3[0]).setY(13); walkerMesh = walker
    routeLayer.add(tube, startPin, endPin, walker); routeObjects.push(tube, startPin, endPin, walker)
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
        const pos = activeCurve.getPointAt(state.t), ahead = activeCurve.getPointAt(Math.min(1, state.t + 0.06))
        const dir = ahead.clone().sub(pos).normalize()
        camera.position.set(pos.x - dir.x * 130, 88, pos.z - dir.z * 130)
        controls.target.set(ahead.x, 14, ahead.z); controls.update()
      },
      onComplete: () => { tourTween = null },
    })
  }

  const focusVenue = (name: string) => {
    stopTour()
    const p = g.pois.find(v => v.name === name); if (!p) return
    ensureVenueAsset(name)
    gsap.killTweensOf(camera.position); gsap.killTweensOf(controls.target)
    gsap.to(controls.target, { duration: .7, x: p.pos[0], y: 20, z: p.pos[1] })
    gsap.to(camera.position, { duration: .7, x: p.pos[0] + 180, y: 170, z: p.pos[1] + 220, onUpdate: () => { controls.update() } })
  }
  if (focus) focusVenue(focus)

  const flyTo = (pos: [number, number, number], target: [number, number, number], dur = 0.9) => {
    stopTour()
    gsap.killTweensOf(camera.position); gsap.killTweensOf(controls.target)
    gsap.to(controls.target, { duration: dur, x: target[0], y: target[1], z: target[2], ease: 'power2.out' })
    gsap.to(camera.position, { duration: dur, x: pos[0], y: pos[1], z: pos[2], ease: 'power2.out', onUpdate: () => { controls.update() } })
  }
  const { camBar, syncLayout: syncCamBarLayout } = mountCameraPresetBar(el, buildCameraPresets(g, bcx, bcz), flyTo)
  const walkController = createWasdWalkController(camera, controls.target, stopTour)
  let lastFrameMs = performance.now()

  const cancelMotion = () => { stopTour(); gsap.killTweensOf(camera.position); gsap.killTweensOf(controls.target) }
  const isObjectVisible = (obj: T.Object3D): boolean => {
    let cur: T.Object3D | null = obj
    while (cur) { if (!cur.visible) return false; cur = cur.parent }
    return true
  }
  const venueFromNode = (object: T.Object3D | undefined) => {
    let current: T.Object3D | null | undefined = object
    while (current) {
      const byName = WORLD_PICK_NODES[current.name]
      if (byName) return byName
      const byData = current.userData.venue
      if (typeof byData === 'string' && BUSINESS_VENUES.has(byData)) return byData
      current = current.parent
    }
    return undefined
  }

  const onNight = (e: Event) => {
    night = Boolean((e as CustomEvent).detail?.night)
    scene.background = new T.Color(night ? 0x081425 : 0xc9d4d6)
    scene.fog = new T.FogExp2(night ? 0x081425 : (blenderWorld ? 0xbdd2e0 : 0xc9d4d6), blenderWorld ? BLENDER_FOG_DENSITY : LEGACY_FOG_DENSITY)
    skyMat.map = night ? nightSkyTex : daySkyTex; skyMat.needsUpdate = true
    scene.environmentIntensity = night ? 0.14 : 0.34
    sun.intensity = night ? 0.28 : 2.05; hemi.intensity = night ? 0.42 : 0.92
    applyNight(root); invalidate()
  }
  addEventListener('zx-map-night', onNight)

  const onWheelCancel = () => { cancelMotion() }
  renderer.domElement.addEventListener('wheel', onWheelCancel, { passive: true })
  renderer.domElement.ondblclick = e => {
    const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster()
    ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera)
    const hit = ray.intersectObjects(blenderWorld ? [blenderWorld] : clickables.filter(isObjectVisible), true)[0]
    if (!hit) return
    const p = hit.point, offset = camera.position.clone().sub(controls.target)
    offset.normalize().multiplyScalar(Math.min(Math.max(offset.length() * 0.65, 38), 260))
    flyTo([p.x + offset.x, Math.max(10, p.y + offset.y), p.z + offset.z], [p.x, Math.max(2, p.y), p.z], 0.75)
  }
  let down: [number, number] = [0, 0]
  renderer.domElement.onpointerdown = e => { cancelMotion(); down = [e.clientX, e.clientY] }
  renderer.domElement.onclick = e => {
    if (e.detail >= 2 || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return
    const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster()
    ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera)
    const hit = ray.intersectObjects(clickables, false).find(h => isObjectVisible(h.object))
    const picked = venueFromNode(hit?.object)
    if (picked) { select(picked); focusVenue(picked); return }
    if (blenderWorld) {
      const worldHit = ray.intersectObjects([blenderWorld], true)[0]
      const venue = venueFromNode(worldHit?.object)
      if (worldHit && venue && BUSINESS_VENUES.has(venue)) { select(venue); focusVenue(venue) }
    }
  }

  let raf = 0, running = false, visible = false, contextLost = false
  const animate = () => {
    if (!running || disposed || contextLost) return
    if (document.hidden || !visible) { running = false; return }; raf = requestAnimationFrame(animate)
    const now = performance.now()
    const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameMs) / 1000))
    lastFrameMs = now
    walkController.step(dt)
    controls.update()
    if (reduced && !dirty) return
    dirty = false
    if (activeCurve && walkerMesh && !reduced) {
      const pt = activeCurve.getPointAt(((now / 4500) % 1))
      walkerMesh.position.set(pt.x, 13 + Math.sin(now / 260) * 1.6, pt.z)
    }
    updateOverlaysScale(now)
    renderer.render(scene, camera)
  }
  const onVisibility = () => {
    if (disposed || document.hidden || !visible || contextLost) { running = false; cancelAnimationFrame(raf) }
    else if (!running) { running = true; invalidate(); raf = requestAnimationFrame(animate) }
  }
  const onContextLost = (event: Event) => { event.preventDefault(); contextLost = true; onVisibility(); el.dispatchEvent(new CustomEvent('zx-map-context-lost')) }
  const onContextRestored = () => { contextLost = false; onVisibility(); el.dispatchEvent(new CustomEvent('zx-map-context-restored')) }
  renderer.domElement.addEventListener('webglcontextlost', onContextLost, false)
  renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false)
  document.addEventListener('visibilitychange', onVisibility)
  const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; onVisibility() })
  observer.observe(el)
  const ro = new ResizeObserver(() => { if (!el.clientWidth || !el.clientHeight) return; syncCamBarLayout(); camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix(); renderer.setSize(el.clientWidth, el.clientHeight); invalidate() })
  ro.observe(el)

  return {
    focus: focusVenue,
    setRoute,
    updateStats,
    tourRoute,
    dispose: () => {
      disposed = true; stopTour(); cancelAnimationFrame(raf); running = false
      removeEventListener('zx-map-night', onNight)
      walkController.dispose(); camBar.remove()
      document.removeEventListener('visibilitychange', onVisibility)
      renderer.domElement.removeEventListener('webglcontextlost', onContextLost)
      renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored)
      renderer.domElement.removeEventListener('wheel', onWheelCancel)
      observer.disconnect(); ro.disconnect(); controls.removeEventListener('change', invalidate); controls.dispose()
      renderer.domElement.onpointerdown = null; renderer.domElement.onclick = null; renderer.domElement.ondblclick = null
      gsap.killTweensOf(controls.target); gsap.killTweensOf(camera.position)
      disposeObject(scene)
      ;[groundTex, roadTex, roofTex, pavingTex, facadeTex, daySkyTex, nightSkyTex].forEach(t => t.dispose())
      dracoLoader.dispose(); envTarget?.dispose(); pmrem?.dispose()
      renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove()
    },
  }
}
