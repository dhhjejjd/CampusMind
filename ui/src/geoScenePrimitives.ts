import * as T from 'three'
import { displayCopy } from './campusProfile'
import type { XY } from './geo'
import type { VenueStat } from './venueStats'

export const LABEL_ASPECT = 560 / 124

export type NeutralPbrMaps = Partial<Record<'facade' | 'roof' | 'paving' | 'landscape' | 'road', T.Texture>>

export const styleFor = (name: string) =>
  name.includes('体育')
    ? { wall: 0x7893a2, roof: 0x365f74, accent: 0xf0b64a, kind: 'arena' }
    : name.includes('田径')
      ? { wall: 0x579772, roof: 0x438060, accent: 0xe06a4d, kind: 'field' }
      : name.includes('图书馆')
        ? { wall: 0xd9e5e7, roof: 0x6d899b, accent: 0x54b7c7, kind: 'library' }
        : name.includes('讲堂')
          ? { wall: 0xe1cfb8, roof: 0x91664e, accent: 0xe6a05c, kind: 'hall' }
          : { wall: 0xd4ded7, roof: 0x6c887c, accent: 0x65b89a, kind: 'teaching' }

export const shape = (points: XY[]) => {
  const s = new T.Shape()
  points.forEach(([x, z], i) => (i ? s.lineTo(x, -z) : s.moveTo(x, -z)))
  s.closePath()
  return s
}

export const center = (p: XY[]): XY => [
  p.reduce((a, v) => a + v[0], 0) / p.length,
  p.reduce((a, v) => a + v[1], 0) / p.length,
]

export const bounds = (p: XY[]) => {
  const xs = p.map((v) => v[0]),
    zs = p.map((v) => v[1])
  return { minX: Math.min(...xs), maxX: Math.max(...xs), minZ: Math.min(...zs), maxZ: Math.max(...zs) }
}

export function texture(color: string, line = '#ffffff', alpha = 0.12) {
  const c = document.createElement('canvas')
  c.width = c.height = 256
  const x = c.getContext('2d')!
  x.fillStyle = color
  x.fillRect(0, 0, 256, 256)
  x.strokeStyle = line
  x.globalAlpha = alpha
  x.lineWidth = 2
  for (let i = -256; i < 512; i += 24) {
    x.beginPath()
    x.moveTo(i, 0)
    x.lineTo(i + 256, 256)
    x.stroke()
  }
  const t = new T.CanvasTexture(c)
  t.wrapS = t.wrapT = T.RepeatWrapping
  t.repeat.set(2, 2)
  t.colorSpace = T.SRGBColorSpace
  return t
}

/** Configure a downloaded tile for a large architectural surface. */
export function preparePbrTile(tile: T.Texture, repeat = 6) {
  tile.wrapS = tile.wrapT = T.RepeatWrapping
  tile.repeat.set(repeat, repeat)
  tile.colorSpace = T.SRGBColorSpace
  tile.anisotropy = 4
  tile.needsUpdate = true
  return tile
}

/** Load a tiny local tile without delaying first paint. The procedural canvas
 * remains visible until the file arrives or the asset is unavailable. */
export function tiledTexture(url: string, fallback: [string, string, number], invalidate?: () => void) {
  const target = texture(...fallback)
  const loader = new T.TextureLoader()
  loader.load(url, loaded => {
    target.image = loaded.image
    preparePbrTile(target, 2)
    loaded.dispose()
    invalidate?.()
  }, undefined, () => { /* keep the deterministic procedural fallback */ })
  return target
}

export function skyTexture(top: string, horizon: string, bottom: string) {
  const c = document.createElement('canvas')
  c.width = 16
  c.height = 256
  const x = c.getContext('2d')!
  const g = x.createLinearGradient(0, 0, 0, 256)
  g.addColorStop(0, top)
  g.addColorStop(0.54, horizon)
  g.addColorStop(1, bottom)
  x.fillStyle = g
  x.fillRect(0, 0, 16, 256)
  const t = new T.CanvasTexture(c)
  t.colorSpace = T.SRGBColorSpace
  return t
}

export function labelTexture(name: string, stat?: VenueStat) {
  const c = document.createElement('canvas')
  c.width = 560
  c.height = 124
  const x = c.getContext('2d')!
  x.fillStyle = 'rgba(10,27,47,.88)'
  x.strokeStyle = 'rgba(152,216,224,.82)'
  x.lineWidth = 4
  x.roundRect(8, 8, 544, 108, 22)
  x.fill()
  x.stroke()
  x.fillStyle = '#fff'
  x.textAlign = 'center'
  x.font = 'bold 31px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(displayCopy(name), 280, 48)
  x.fillStyle = '#c4edf0'
  x.font = '20px Microsoft YaHei, PingFang SC, sans-serif'
  x.fillText(stat ? `${stat.events} 场 · 余 ${Math.max(0, stat.capacity - stat.booked)} 席` : '今日暂无场次', 280, 87)
  const map = new T.CanvasTexture(c)
  map.colorSpace = T.SRGBColorSpace
  return map
}

export const material = (color: number, options: T.MeshStandardMaterialParameters = {}) =>
  new T.MeshStandardMaterial({ color, roughness: 0.68, metalness: 0.05, ...options })

export function box(parent: T.Object3D, size: [number, number, number], pos: [number, number, number], m: T.Material) {
  const o = new T.Mesh(new T.BoxGeometry(...size), m)
  o.position.set(...pos)
  o.castShadow = true
  o.receiveShadow = true
  parent.add(o)
  return o
}

export function disposeObject(object: T.Object3D) {
  object.traverse((child) => {
    if (child instanceof T.Mesh || child instanceof T.Line) {
      child.geometry.dispose()
      const m = child.material
      Array.isArray(m) ? m.forEach((x) => x.dispose()) : m.dispose()
    } else if (child instanceof T.Sprite) {
      child.material.map?.dispose()
      child.material.dispose()
    }
  })
}

export function facadeDetails(
  parent: T.Group,
  width: number,
  depth: number,
  height: number,
  style: ReturnType<typeof styleFor>,
  glass: T.MeshStandardMaterial,
) {
  const trim = material(style.accent, { roughness: 0.34, metalness: 0.3 })
  const sill = material(0xe4e9e7, { roughness: 0.58, metalness: 0.08 })
  const levels = Math.max(2, Math.min(6, Math.floor(height / 28)))
  for (let level = 1; level <= levels; level++) {
    const y = (height * level) / (levels + 1)
    box(parent, [width * 0.94, 1.8, 1.5], [0, y, -depth / 2 - 1.1], trim)
    box(parent, [width * 0.94, 1.8, 1.5], [0, y, depth / 2 + 1.1], trim)
  }
  const columns = Math.max(2, Math.min(7, Math.round(width / 24)))
  for (let i = 0; i < columns; i++) {
    const x = -width / 2 + (width * (i + 0.5)) / columns
    box(parent, [1.4, height * 0.72, 1.8], [x, height * 0.46, -depth / 2 - 1.35], sill)
    box(parent, [1.4, height * 0.72, 1.8], [x, height * 0.46, depth / 2 + 1.35], sill)
  }
  const sideBays = Math.max(2, Math.min(5, Math.round(depth / 22)))
  for (let i = 0; i < sideBays; i++) {
    const z = -depth / 2 + (depth * (i + 0.5)) / sideBays
    box(parent, [1.2, height * 0.42, Math.max(4, (depth / sideBays) * 0.44)], [-width / 2 - 1.1, height * 0.48, z], glass)
    box(parent, [1.2, height * 0.42, Math.max(4, (depth / sideBays) * 0.44)], [width / 2 + 1.1, height * 0.48, z], glass)
  }
  box(parent, [Math.min(width * 0.42, 48), 3, 7], [0, height * 0.28, -depth / 2 - 4], trim)
  box(parent, [Math.min(width * 0.42, 48), 1.2, 7], [0, height * 0.28 - 4, -depth / 2 - 4], glass)
  const roofRail = material(style.roof, { roughness: 0.38, metalness: 0.45 })
  box(parent, [width * 1.02, 2.2, 2.2], [0, height + 4.5, -depth / 2], roofRail)
  box(parent, [width * 1.02, 2.2, 2.2], [0, height + 4.5, depth / 2], roofRail)
  box(parent, [Math.min(width * 0.5, 58), 2, 2], [0, height + 6.8, 0], roofRail)
}

export function ornamentalTrees(parent: T.Group, patches: XY[][], reduced: boolean) {
  const sample = patches.slice(0, 12)
  const total = sample.length * 4
  if (!total) return
  const trunkMat = material(0x6b4d39, { roughness: 0.9 })
  const leafMat = material(0x2f765b, { roughness: 0.92 })
  const stems = new T.InstancedMesh(new T.CylinderGeometry(2.2, 3.2, 16, 7), trunkMat, total)
  const crowns = new T.InstancedMesh(new T.IcosahedronGeometry(12.5, 1), leafMat, total)
  stems.castShadow = !reduced
  stems.receiveShadow = true
  crowns.castShadow = !reduced
  crowns.receiveShadow = true
  const dummy = new T.Object3D()
  let idx = 0
  sample.forEach((patch, patchIndex) => {
    const [cx, cz] = center(patch)
    for (let i = 0; i < 4; i++) {
      const tx = cx + ((i * 29 + patchIndex * 11) % 74) - 37
      const tz = cz + ((i * 41 + patchIndex * 7) % 68) - 34
      dummy.position.set(tx, 8, tz)
      dummy.scale.set(1, 1, 1)
      dummy.updateMatrix()
      stems.setMatrixAt(idx, dummy.matrix)
      const s = 1 + (i % 2) * 0.22
      dummy.position.set(tx, 22, tz)
      dummy.scale.set(s, s * 1.18, s)
      dummy.updateMatrix()
      crowns.setMatrixAt(idx, dummy.matrix)
      idx++
    }
  })
  stems.instanceMatrix.needsUpdate = true
  crowns.instanceMatrix.needsUpdate = true
  parent.add(stems, crowns)
}

const BLENDER_PALETTE: Record<
  string,
  { color: number; roughness: number; metalness?: number; side?: T.Side; emissive?: number; dayEmissive?: number; nightEmissive?: number }
> = {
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
  Mat_Turf_Stripe: { color: 0x427f45, roughness: 0.9 },
  Mat_Turf_Green: { color: 0x337039, roughness: 0.9 },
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
  Mat_Sculpture_Steel: { color: 0xc8cdd1, roughness: 0.2, metalness: 0.88 },
  Mat_Lamp_Pole: { color: 0x2e3338, roughness: 0.42, metalness: 0.72 },
  Mat_Lamp_Glow: { color: 0xffe8ba, roughness: 0.25, emissive: 0xffd27d, dayEmissive: 0.15, nightEmissive: 1.6 },
  Mat_Bench_Wood: { color: 0x7a4b2a, roughness: 0.78 },
}

export function applyBlenderWorldPalette(world: T.Object3D, reduced: boolean, maps: NeutralPbrMaps = {}) {
  const matCache = new Map<string, T.MeshStandardMaterial>()
  const replacedOld = new Set<T.Material>()
  world.traverse((child) => {
    if (child instanceof T.Mesh) {
      const nm = (child.name || '').toLowerCase()
      const isGround = nm.includes('terrain') || nm.includes('road') || nm.includes('athletics')
      child.castShadow = !reduced && !isGround
      child.receiveShadow = !reduced
      const applyPal = (m: T.Material): T.Material => {
        const baseName = (m.name || '').split('.')[0]
        const spec = BLENDER_PALETTE[baseName]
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
          const tile = baseName.includes('Sandstone') || baseName.includes('Terracotta') || baseName.includes('Cream')
            ? maps.facade
            : baseName.includes('Slate') || baseName.includes('Roof') || baseName.includes('Shell')
              ? maps.roof
              : baseName.includes('Asphalt')
                ? maps.road
                : baseName.includes('Granite') || baseName.includes('Paver')
                  ? maps.paving
                  : baseName.includes('Lawn') || baseName.includes('Ground') || baseName.includes('Foliage')
                    ? maps.landscape
                    : undefined
          if (tile) nextMat.map = tile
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
  replacedOld.forEach((m) => m.dispose())
}

/** Apply a tile that arrived after the GLB was parsed, without rebuilding the scene. */
export function applyBlenderPbrMaps(world: T.Object3D, maps: NeutralPbrMaps) {
  world.traverse((child) => {
    if (!(child instanceof T.Mesh)) return
    const materials = Array.isArray(child.material) ? child.material : [child.material]
    materials.forEach((m) => {
      if (!(m instanceof T.MeshStandardMaterial)) return
      const n = (m.name || '').toLowerCase()
      const tile = n.includes('sandstone') || n.includes('terracotta') || n.includes('cream')
        ? maps.facade
        : n.includes('slate') || n.includes('roof') || n.includes('shell')
          ? maps.roof
          : n.includes('asphalt')
            ? maps.road
            : n.includes('granite') || n.includes('paver')
              ? maps.paving
              : n.includes('lawn') || n.includes('ground') || n.includes('foliage')
                ? maps.landscape
                : undefined
      if (tile && m.map !== tile) {
        m.map = tile
        m.needsUpdate = true
      }
    })
  })
}
