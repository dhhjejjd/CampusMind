import * as T from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { GLTFLoader, type GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js'
import { gsap } from 'gsap'
import type { Geo, XY } from './geo'
import type { VenueStat } from './venueStats'
import { createAssetGate, loadGatedAsset } from './assetGate'

export type { VenueStat } from './venueStats'
export type SceneOptions = { stats?: VenueStat[]; night?: boolean }

const DAY_WINDOW_EMISSIVE = .16
const NIGHT_WINDOW_EMISSIVE = 1.15
const BUSINESS_VENUES = new Set(['体育馆', '田径场', '图书馆总馆', '图书馆东馆', '讲堂群', '南教楼'])
const VENUE_ASSETS: Record<string, string> = { '体育馆': 'sports-hall', '田径场': 'athletics-field', '图书馆总馆': 'library-main', '图书馆东馆': 'library-east', '讲堂群': 'lecture-halls', '南教楼': 'south-teaching' }

const styleFor = (name: string) => name.includes('体育') ? { wall: 0x7893a2, roof: 0x365f74, accent: 0xf0b64a, kind: 'arena' } : name.includes('田径') ? { wall: 0x579772, roof: 0x438060, accent: 0xe06a4d, kind: 'field' } : name.includes('图书馆') ? { wall: 0xd9e5e7, roof: 0x6d899b, accent: 0x54b7c7, kind: 'library' } : name.includes('讲堂') ? { wall: 0xe1cfb8, roof: 0x91664e, accent: 0xe6a05c, kind: 'hall' } : { wall: 0xd4ded7, roof: 0x6c887c, accent: 0x65b89a, kind: 'teaching' }
const shape = (points: XY[]) => { const s = new T.Shape(); points.forEach(([x, z], i) => i ? s.lineTo(x, -z) : s.moveTo(x, -z)); s.closePath(); return s }
const center = (p: XY[]): XY => [p.reduce((a, v) => a + v[0], 0) / p.length, p.reduce((a, v) => a + v[1], 0) / p.length]
const bounds = (p: XY[]) => { const xs = p.map(v => v[0]), zs = p.map(v => v[1]); return { minX: Math.min(...xs), maxX: Math.max(...xs), minZ: Math.min(...zs), maxZ: Math.max(...zs) } }
function texture(color: string, line = '#ffffff', alpha = .12) { const c = document.createElement('canvas'); c.width = c.height = 256; const x = c.getContext('2d')!; x.fillStyle = color; x.fillRect(0, 0, 256, 256); x.strokeStyle = line; x.globalAlpha = alpha; x.lineWidth = 2; for (let i = -256; i < 512; i += 24) { x.beginPath(); x.moveTo(i, 0); x.lineTo(i + 256, 256); x.stroke() }; const t = new T.CanvasTexture(c); t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(2, 2); t.colorSpace = T.SRGBColorSpace; return t }
const material = (color: number, options: T.MeshStandardMaterialParameters = {}) => new T.MeshStandardMaterial({ color, roughness: .68, metalness: .05, ...options })
function box(parent: T.Object3D, size: [number, number, number], pos: [number, number, number], m: T.Material) { const o = new T.Mesh(new T.BoxGeometry(...size), m); o.position.set(...pos); o.castShadow = true; o.receiveShadow = true; parent.add(o); return o }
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
function ornamentalTrees(parent: T.Group, patches: XY[][]) {
  const trunk = material(0x6b4d39, { roughness: .9 })
  const leaf = material(0x2f765b, { roughness: .92 })
  patches.slice(0, 12).forEach((patch, patchIndex) => {
    const [cx, cz] = center(patch)
    for (let i = 0; i < 4; i++) {
      const tree = new T.Group()
      tree.position.set(cx + (i * 29 + patchIndex * 11) % 74 - 37, 0, cz + (i * 41 + patchIndex * 7) % 68 - 34)
      const stem = new T.Mesh(new T.CylinderGeometry(2.2, 3.2, 16, 7), trunk)
      stem.position.y = 8
      const crown = new T.Mesh(new T.IcosahedronGeometry(12 + (i % 2) * 3, 1), leaf)
      crown.position.y = 22
      crown.scale.y = 1.18
      tree.add(stem, crown)
      tree.traverse(o => { if (o instanceof T.Mesh) { o.castShadow = true; o.receiveShadow = true } })
      parent.add(tree)
    }
  })
}

export function draw(el: HTMLElement, g: Geo, route: XY[], focus: string, select: (name: string) => void, options: SceneOptions = {}) {
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || (navigator.hardwareConcurrency || 8) <= 2
  const renderer = new T.WebGLRenderer({ antialias: !reduced, powerPreference: 'high-performance' }); renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2)); renderer.shadowMap.enabled = !reduced; renderer.shadowMap.type = T.PCFSoftShadowMap; renderer.outputColorSpace = T.SRGBColorSpace; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.24; el.append(renderer.domElement)
  let night = Boolean(options.night)
  const scene = new T.Scene(); scene.background = new T.Color(night ? 0x081425 : 0xc9d4d6); scene.fog = new T.FogExp2(night ? 0x081425 : 0xc9d4d6, .00026)
  const camera = new T.PerspectiveCamera(42, 1, 1, 6000), controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true; controls.dampingFactor = .07; controls.minDistance = 120; controls.maxDistance = 3200; controls.maxPolarAngle = 1.42
  const points = [...g.boundary, ...g.pois.map(p => p.pos)], xs = points.map(p => p[0]), zs = points.map(p => p[1]), cx = (Math.min(...xs) + Math.max(...xs)) / 2, cz = (Math.min(...zs) + Math.max(...zs)) / 2, span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...zs) - Math.min(...zs))
  const homeTarget = new T.Vector3(cx, 30, cz), homePosition = new T.Vector3(cx + span * .52, span * .58, cz + span * .68); controls.target.copy(homeTarget); camera.position.copy(homePosition); controls.update()
  const hemi = new T.HemisphereLight(0xe6f4ff, 0x3f554a, night ? .5 : 1.55); scene.add(hemi); const sun = new T.DirectionalLight(0xffe7bd, night ? .3 : 2.25); sun.position.set(-span * .45, span * .85, span * .4); sun.castShadow = !reduced; sun.shadow.mapSize.set(2048, 2048); sun.shadow.camera.left = -span; sun.shadow.camera.right = span; sun.shadow.camera.top = span; sun.shadow.camera.bottom = -span; scene.add(sun)
  const groundTex = texture('#8fae8d', '#eaf2de', .16), roadTex = texture('#b9bec0', '#f7f5ec', .18), roofTex = texture('#7f98a2', '#dce9ed', .16); const groundMat = material(0x98b79b, { map: groundTex, roughness: 1 }), roadMat = material(0xaeb6b8, { map: roadTex, roughness: .93 }), pathMat = material(0xd8d1bc, { roughness: .98 })
  const root = new T.Group(); scene.add(root); const clickables: T.Object3D[] = []; const register = (o: T.Object3D, venue?: string) => { if (venue) o.traverse(child => { child.userData.venue = venue; if ((child instanceof T.Mesh || child instanceof T.Sprite) && !clickables.includes(child)) clickables.push(child) }); root.add(o); return o }; const flat = (pts: XY[], m: T.Material, y: number) => { const o = new T.Mesh(new T.ShapeGeometry(shape(pts)).rotateX(-Math.PI / 2).translate(0, y, 0), m); o.receiveShadow = true; return register(o) }
  const venueLoader = new GLTFLoader(), assetGate = createAssetGate()
  const releaseMaterial = (m: T.Material) => { for (const value of Object.values(m)) if (value instanceof T.Texture) value.dispose(); m.dispose() }
  const releaseObject = (object: T.Object3D) => object.traverse(child => {
    if (child instanceof T.Mesh || child instanceof T.Line) {
      child.geometry.dispose()
      const material = child.material
      ;(Array.isArray(material) ? material : [material]).forEach(releaseMaterial)
    } else if (child instanceof T.Sprite) {
      child.material.map?.dispose()
      child.material.dispose()
    }
  })
  flat(g.boundary, groundMat, -2)
  for (const green of g.green) { flat(green, material(0x73a678, { roughness: 1 }), -.4); const [x, z] = center(green), tree = new T.InstancedMesh(new T.ConeGeometry(8, 29, 7), material(0x2d765b, { roughness: 1 }), 10); for (let i = 0; i < 10; i++) { const o = new T.Object3D(); o.position.set(x + ((i * 31) % 70) - 35, 13, z + ((i * 47) % 70) - 35); o.scale.setScalar(.58 + (i % 3) * .13); o.updateMatrix(); tree.setMatrixAt(i, o.matrix) }; tree.instanceMatrix.needsUpdate = true; tree.castShadow = !reduced; register(tree) }
  ornamentalTrees(root, g.green)
  const water = new T.Mesh(new T.PlaneGeometry(span * .48, span * .11, 24, 8), new T.MeshStandardMaterial({ color: 0x4d9fb3, roughness: .18, metalness: .4, transparent: true, opacity: .42 })); water.rotation.x = -Math.PI / 2; water.position.set(cx + span * .12, -1.1, Math.max(...zs) + span * .18); register(water)
  for (const [a, b, kind] of g.roads) { const p = g.points[a], q = g.points[b], dx = q[0] - p[0], dz = q[1] - p[1], length = Math.hypot(dx, dz), angle = Math.atan2(dz, dx); const road = new T.Mesh(new T.PlaneGeometry(length, kind === 'footway' ? 4.5 : 10).rotateX(-Math.PI / 2).rotateY(-angle), kind === 'footway' ? pathMat : roadMat); road.position.set((p[0] + q[0]) / 2, .1, (p[1] + q[1]) / 2); road.receiveShadow = true; register(road) }
  if (g.track) { const outer = new T.Mesh(new T.ShapeGeometry(shape(g.track.outer)), material(0xc65545, { roughness: .85 })); outer.rotation.x = -Math.PI / 2; outer.position.y = .35; register(outer, '田径场'); const inner = flat(g.track.inner, material(0x4c9a6c, { roughness: .9 }), .5); inner.userData.venue = '田径场'; clickables.push(inner) }
  const stats = new Map<string, VenueStat>()
  const venueVisuals = new Map<string, { paintLabel: (stat?: VenueStat) => void; paintBeam?: (stat?: VenueStat) => void }>()
  const setStats = (next: VenueStat[]) => {
    if (assetGate.disposed) return
    stats.clear()
    for (const stat of next || []) stats.set(stat.venue, stat)
    for (const [name, visual] of venueVisuals) {
      const stat = stats.get(name)
      visual.paintLabel(stat)
      visual.paintBeam?.(stat)
    }
  }
  for (const stat of options.stats || []) stats.set(stat.venue, stat)
  const applyNight = (object: T.Object3D) => object.traverse(child => { const material = child instanceof T.Mesh ? child.material : null; for (const m of Array.isArray(material) ? material : material ? [material] : []) if (m instanceof T.MeshStandardMaterial && typeof m.userData.dayEmissiveIntensity === 'number') m.emissiveIntensity = night ? Number(m.userData.nightEmissiveIntensity) : m.userData.dayEmissiveIntensity })
  const statLabel = (name: string) => {
    const canvas = document.createElement('canvas'); canvas.width = 560; canvas.height = 124
    const x = canvas.getContext('2d')!
    const map = new T.CanvasTexture(canvas); map.colorSpace = T.SRGBColorSpace
    const sprite = new T.Sprite(new T.SpriteMaterial({ map, transparent: true, depthTest: false }))
    sprite.scale.set(150, 33, 1); sprite.renderOrder = 30
    const paint = (stat?: VenueStat) => {
      x.clearRect(0, 0, canvas.width, canvas.height)
      x.fillStyle = 'rgba(10,27,47,.86)'; x.strokeStyle = 'rgba(152,216,224,.76)'; x.lineWidth = 4; x.roundRect(8, 8, 544, 108, 22); x.fill(); x.stroke()
      x.fillStyle = '#fff'; x.textAlign = 'center'; x.font = 'bold 31px Microsoft YaHei'; x.fillText(name, 280, 48)
      x.fillStyle = '#c4edf0'; x.font = '20px Microsoft YaHei'; x.fillText(stat ? `${stat.events} 场 · 余 ${Math.max(0, stat.capacity - stat.booked)} 席` : '今日暂无场次', 280, 87)
      map.needsUpdate = true
    }
    return { sprite, paint }
  }
  const poiLabel = (name: string) => {
    const canvas = document.createElement('canvas'); canvas.width = 320; canvas.height = 96
    const x = canvas.getContext('2d')!; x.fillStyle = 'rgba(10,27,47,.86)'; x.strokeStyle = 'rgba(152,216,224,.76)'; x.lineWidth = 4; x.roundRect(4, 4, 312, 88, 16); x.fill(); x.stroke()
    x.fillStyle = '#fff'; x.textAlign = 'center'; x.font = 'bold 44px Microsoft YaHei'; x.fillText(name, 160, 62)
    const map = new T.CanvasTexture(canvas); map.colorSpace = T.SRGBColorSpace
    const sprite = new T.Sprite(new T.SpriteMaterial({ map, transparent: true, depthTest: false, depthWrite: false }))
    sprite.scale.set(92, 27.6, 1); sprite.renderOrder = 30
    return sprite
  }
  const makeBeam = () => {
    const beamMat = new T.MeshBasicMaterial({ color: 0x38b985, transparent: true, opacity: .23, side: T.DoubleSide })
    const beam = new T.Mesh(new T.CylinderGeometry(8, 15, 143, 20, 1, true), beamMat)
    const paint = (stat?: VenueStat) => {
      const ratio = stat?.capacity ? Math.min(1, (stat.booked || 0) / stat.capacity) : 0
      beam.userData.beam = true
      beam.userData.beamHeight = 48 + ratio * 95
      beam.scale.y = beam.userData.beamHeight / 143
      beam.position.y = beam.userData.beamHeight / 2
      beamMat.color.setHex(ratio > .85 ? 0xe05252 : ratio > .55 ? 0xe6b343 : 0x38b985)
    }
    return { beam, paint }
  }
  let venueLabelIndex = 0
  const anchors = new Map<string, { x: number; z: number; height: number }>()
  for (const [venueId, pts, floors] of g.buildings) {
    const poi = g.pois.find(p => p.id === venueId), name = poi && BUSINESS_VENUES.has(poi.name) ? poi.name : undefined
    const poiName = poi?.name, b = bounds(pts), [x, z] = center(pts)
    // Six configured venues use detailed models; every mapped POI still keeps its
    // clickable footprint and a readable name without exposing source OSM ids.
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
    group.position.set(x, 0, z); register(group, poiName)
    if (poiName) anchors.set(poiName, { x, z, height })
    if (name && VENUE_ASSETS[name]) loadGatedAsset<GLTF>(venueLoader, `/assets/twin-models/${VENUE_ASSETS[name]}.glb`, assetGate, gltf => { const asset = gltf.scene, assetBox = new T.Box3().setFromObject(asset), assetSize = assetBox.getSize(new T.Vector3()); asset.scale.set(width / Math.max(assetSize.x, 1), height / Math.max(assetSize.y, 1), depth / Math.max(assetSize.z, 1)); asset.position.set(x, 0, z); asset.traverse(child => { child.userData.venue = name; if (child instanceof T.Mesh) { child.castShadow = true; child.receiveShadow = true; const material = child.material, materials = Array.isArray(material) ? material : [material]; materials.forEach(m => { if (m instanceof T.MeshStandardMaterial && m.emissive.getHex() !== 0 && typeof m.userData.dayEmissiveIntensity !== 'number') { m.userData.dayEmissiveIntensity = m.emissiveIntensity; m.userData.nightEmissiveIntensity = Math.max(m.emissiveIntensity, NIGHT_WINDOW_EMISSIVE) } }); clickables.push(child) } }); applyNight(asset); register(asset, name); group.visible = false; render() }, gltf => releaseObject(gltf.scene))
  }
  const poiNames = new Map(g.pois.map(p => [p.id, p.name]))
  for (const pitch of g.pitches || []) {
    const name = poiNames.get(pitch.id)
    const group = new T.Group()
    for (const ring of pitch.rings) {
      const patch = new T.Mesh(new T.ShapeGeometry(shape(ring)).rotateX(-Math.PI / 2).translate(0, .5, 0), material(0x4f9b6c, { roughness: .9 }))
      patch.receiveShadow = true; group.add(patch)
    }
    register(group, name)
  }
  for (const poi of g.pois) {
    const anchor = anchors.get(poi.name), landmark = BUSINESS_VENUES.has(poi.name)
    const x = anchor?.x ?? poi.pos[0], z = anchor?.z ?? poi.pos[1], height = anchor?.height ?? 0
    if (landmark) {
      const tag = statLabel(poi.name), beam = makeBeam()
      const offsets: XY[] = [[0, -24], [42, -18], [-42, -18], [48, 24], [-48, 24], [0, 36]]
      const [ox, oz] = offsets[venueLabelIndex++ % offsets.length]
      tag.sprite.position.set(x + ox, height + 58, z + oz); tag.paint(stats.get(poi.name)); register(tag.sprite, poi.name)
      beam.beam.position.set(x, 0, z); beam.paint(stats.get(poi.name)); register(beam.beam, poi.name)
      venueVisuals.set(poi.name, { paintLabel: tag.paint, paintBeam: beam.paint })
    } else {
      const tag = poiLabel(poi.name)
      tag.position.set(x, height + 48, z); register(tag, poi.name)
    }
  }
  applyNight(root)
  const routeLayer = new T.Group(); root.add(routeLayer); let routeObjects: T.Object3D[] = []; const setRoute = (path: XY[]) => { routeObjects.forEach(o => { o.traverse(child => { if (child instanceof T.Mesh || child instanceof T.Line) { child.geometry.dispose(); const m = child.material; Array.isArray(m) ? m.forEach(x => x.dispose()) : m.dispose() } }); routeLayer.remove(o) }); routeObjects = []; if (path.length < 2) return; const line = new T.Line(new T.BufferGeometry().setFromPoints(path.map(([x, z]) => new T.Vector3(x, 8, z))), new T.LineBasicMaterial({ color: 0x4e7dff })); routeLayer.add(line); routeObjects.push(line); path.forEach(([x, z], i) => { if (i % 2 === 0) { const marker = new T.Mesh(new T.SphereGeometry(5, 12, 8), material(0x79baff, { emissive: 0x2a65de, emissiveIntensity: .7 })); marker.position.set(x, 10, z); routeLayer.add(marker); routeObjects.push(marker) } }) }; setRoute(route)
  const resetOverview = () => { gsap.to(controls.target, { duration: .7, x: homeTarget.x, y: homeTarget.y, z: homeTarget.z }); gsap.to(camera.position, { duration: .7, x: homePosition.x, y: homePosition.y, z: homePosition.z, onUpdate: () => { controls.update() } }) }
  const focusVenue = (name: string) => { if (!name) { resetOverview(); return }; const p = g.pois.find(v => v.name === name); if (!p) return; gsap.to(controls.target, { duration: .7, x: p.pos[0], y: 20, z: p.pos[1] }); gsap.to(camera.position, { duration: .7, x: p.pos[0] + 180, y: 170, z: p.pos[1] + 220, onUpdate: () => { controls.update() } }) }; if (focus) focusVenue(focus)
  const onNight = (e: Event) => { night = Boolean((e as CustomEvent).detail?.night); scene.background = new T.Color(night ? 0x081425 : 0xc9d4d6); scene.fog = new T.FogExp2(night ? 0x081425 : 0xc9d4d6, .00026); sun.intensity = night ? .3 : 2.25; hemi.intensity = night ? .5 : 1.55; applyNight(root) }; addEventListener('zx-map-night', onNight)
  let down: [number, number] = [0, 0]; renderer.domElement.onpointerdown = e => { down = [e.clientX, e.clientY] }; renderer.domElement.onclick = e => { if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return; const r = renderer.domElement.getBoundingClientRect(), ray = new T.Raycaster(); ray.setFromCamera(new T.Vector2(2 * (e.clientX - r.left) / r.width - 1, 1 - 2 * (e.clientY - r.top) / r.height), camera); const hit = ray.intersectObjects(clickables, false)[0]; if (hit?.object.userData.venue) { select(hit.object.userData.venue); focusVenue(hit.object.userData.venue) } }
  const render = () => { controls.update(); renderer.render(scene, camera) }; let raf = 0, running = true, visible = true; const animate = () => { if (!running) return; if (document.hidden || !visible) { running = false; return }; raf = requestAnimationFrame(animate); const pulse = 1 + Math.sin(performance.now() / 520) * .08; clickables.forEach(o => { if (o instanceof T.Mesh && o.userData.beam) o.scale.set(pulse, Number(o.userData.beamHeight) / 143, pulse) }); render() }; const onVisibility = () => { if (document.hidden) { running = false; cancelAnimationFrame(raf) } else if (visible && !running) { running = true; animate() } }; const onContextLost = (event: Event) => { event.preventDefault(); running = false; cancelAnimationFrame(raf); el.dispatchEvent(new CustomEvent('zx-map-context-lost')) }; const onContextRestored = () => { el.dispatchEvent(new CustomEvent('zx-map-context-restored')); if (visible && !document.hidden) { running = true; animate() } }; renderer.domElement.addEventListener('webglcontextlost', onContextLost, false); renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false); document.addEventListener('visibilitychange', onVisibility); const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible && !document.hidden && !running) { running = true; animate() } else if (!visible) { running = false; cancelAnimationFrame(raf) } }); observer.observe(el); const ro = new ResizeObserver(() => { if (!el.clientWidth || !el.clientHeight) return; camera.aspect = el.clientWidth / el.clientHeight; camera.updateProjectionMatrix(); renderer.setSize(el.clientWidth, el.clientHeight); render() }); ro.observe(el); animate()
  return { focus: focusVenue, overview: resetOverview, setRoute, setStats, dispose: () => { assetGate.dispose(); cancelAnimationFrame(raf); running = false; removeEventListener('zx-map-night', onNight); document.removeEventListener('visibilitychange', onVisibility); renderer.domElement.removeEventListener('webglcontextlost', onContextLost); renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored); observer.disconnect(); ro.disconnect(); controls.dispose(); renderer.domElement.onpointerdown = null; renderer.domElement.onclick = null; gsap.killTweensOf(controls.target); gsap.killTweensOf(camera.position); releaseObject(scene); [groundTex, roadTex, roofTex].forEach(t => t.dispose()); renderer.dispose(); renderer.forceContextLoss(); renderer.domElement.remove() } }
}
